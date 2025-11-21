__copyright__ = (
    "Copyright Rio Tinto Exploration Pty Ltd (a Rio Tinto Group company), 2024"
)

import logging
import sqlalchemy
from sqlalchemy.orm import sessionmaker, scoped_session
import pandas
import time
import os
from typing import Any, Optional, Union, Dict, List
from pyspark.sql import DataFrame
from abc import ABC, abstractmethod
from functools import wraps
import rtx_vcs.settings as settings
from rtx_dx.dx_databricks import DatabricksConnection 
from rtx_dx.aws import get_secret

# Read environment variables and provide default values if not set
POOL_SIZE = int(os.getenv('POOL_SIZE', default=10))
MAX_OVERFLOW = int(os.getenv('MAX_OVERFLOW', default=20))
POOL_RECYCLE = int(os.getenv('POOL_RECYCLE', default=1800))

logger = logging.getLogger(__name__)
logger_level =settings.log_level_mapping.get(settings.log_level, logging.INFO)
logger.setLevel(logger_level)

class QueryExecutionError(Exception):
    pass

def timing_decorator(method):
    """
    Decorator for measuring the execution time of a function.
    """
    @wraps(method)
    def wrapper(*args, **kwargs):
        log_timings  = os.environ.get("LOG_TIMINGS", default = "OFF") == "ON"
        if log_timings:
            start_time = time.time()
            result = method(*args, **kwargs)
            end_time = time.time()
            execution_time = end_time - start_time
            logger.debug(f"{method.__name__} executed in {execution_time:.6f} seconds")
            return result
        else:
            return method(*args, **kwargs)
    return wrapper



class AppDbConnector(ABC):
    __abstract__ = True  # Moved outside the __init__ to correctly define it
    def __init__(self, secret_name: str):
        """
        Initializes the AppDbConnector with secret and region names.
        Args:
            secret_name (str): The name of the AWS secret.
        """
        self.secret_name = secret_name
        self.secret_string = None
        self.connection_string = None
        self.alchemy_engine = None
        self._session = None
        self._is_connected:bool = False

        # Initialize secrets and session
        self.set_secret_string(secret_name)
        self.initialize_session()

    def set_secret_string(self, secret_name: str):
        """
        Retrieves and sets the secret string from AWS Secrets Manager.
        """
        try:
            self.secret_string = get_secret(secret_name)
        except Exception as e:
            logger.error(f"Error retrieving secret: {e}", exc_info=True)
            raise

    def set_sqlalchemy_engine(self, connection_string: Optional[str] = None):
        """
        Sets the SQLAlchemy engine using the provided or default connection string.

        Args:
            connection_string (Optional[str]): The database connection string.
        """
        if connection_string is None:
            connection_string = self.get_connection_string()

        try:
            self.alchemy_engine = sqlalchemy.create_engine(connection_string,     
                                                            pool_size=POOL_SIZE,
                                                            max_overflow=MAX_OVERFLOW,
                                                            pool_recycle=POOL_RECYCLE
                                                            )
        except Exception as e:
            logger.error(f"Error creating SQLAlchemy engine: {e}", exc_info=True)
            raise

    @abstractmethod
    def get_connection_string(self) -> str:
        """
        Abstract method to get the connection string for the database.
        Returns:
            str: The database connection string.
        """
        pass

    @abstractmethod
    def initialize_session(self):
        """
        Abstract method to initialize a session for the database connection.
        """
        pass
    
    @abstractmethod
    def renew_session(self):
        """
        Abstract method to new a session for the database connection.
        """
        pass

    @abstractmethod
    def execute_query(self):
        """
        Abstract method to execute a query on the database.
        """
        pass
    
    @abstractmethod
    def close_session(self):
        """
        Abstract method to close session.
        """
        pass
    
    @abstractmethod
    def check_connection()->bool:
        """
        Abstract method to check connection.
        """
        pass

    @property
    def session(self):
        """
        session property that initializes the session if not already set.
        Returns:
            Any: The session object.
        """
        self.initialize_session()
        return self._session
    
    @property
    def is_connected(self)->bool:
        self._is_connected = self.check_connection()
        if not self._is_connected:
            self._session = None
        return self._is_connected


class AppDbPostgresConnector(AppDbConnector):
    def __init__(self, secret_name: str):
        """
        Initializes the AppDbPostgresConnector with AWS secret name.
        Args:
            secret_name (str): The name of the AWS secret.
        """
        super().__init__(secret_name)  # Call the parent constructor
        self.print_statement = os.environ.get("PRINT_SQL", "OFF") == "ON"

    def get_connection_string(self) -> str:
        """
        Constructs the PostgreSQL connection string using secrets.
        Returns:
            str: The PostgreSQL connection string.
        """
        try:
            user = self.secret_string["username"]
            password = self.secret_string["password"]
            host = self.secret_string["host"]
            port = self.secret_string["port"]
            database = self.secret_string["vcs_app_db"]
            return f'postgresql+psycopg2://{user}:{password}@{host}:{port}/{database}'
        except KeyError as ex:
            logger.error(f"Missing key in secret string: {ex}", exc_info=True)
            raise
        except Exception as ex:
            logger.error(f"Error constructing connection string: {ex}", exc_info=True)
            raise
    
    @timing_decorator 
    def initialize_session(self):
        """
        Initializes the SQLAlchemy session for PostgreSQL.
        """
        if self.alchemy_engine is None:
            self.set_sqlalchemy_engine()  # Initialize engine if not already set

        try:
            Session = scoped_session(sessionmaker(bind=self.alchemy_engine))
            self._session = Session()  # Set the session instance
            logger.debug("Postgres session initialized using sqlalchemy.orm.sessionmaker")
        except Exception as ex:
            logger.error(f"Error initializing Postgres session: {ex}", exc_info=True)
            raise
        
    def renew_session(self):
        """
        Initializes the SQLAlchemy session for PostgreSQL.
        """
        if self.alchemy_engine is None:
            self.set_sqlalchemy_engine()  # Initialize engine if not already set

        try:
            Session = scoped_session(sessionmaker(bind=self.alchemy_engine))
            logger.debug("Postgres session initialized using sqlalchemy.orm.sessionmaker")
            return Session()  # Set the session instance
        except Exception as ex:
            logger.error(f"Error initializing Postgres session: {ex}", exc_info=True)
            raise
        
    @timing_decorator  # Ensure timing_decorator is correctly imported or defined
    def execute_query(self, aSql: str, params: Optional[Union[Dict[str, Any], List]] = None) -> Optional[pandas.DataFrame]:
        """
        Executes a SQL query on the PostgreSQL database and returns a pandas DataFrame.
        """
        try:
            if self.alchemy_engine is None:
                self.set_sqlalchemy_engine()  # Initialize engine if not already set

            result = pandas.read_sql(aSql, self.alchemy_engine, params=params)

            if self.print_statement:
                logger.debug(f"pandas.read_sql executed SQL: {aSql}, params: {params}")

            return result
        except Exception as ex:
            logger.error(f"Error executing query: {aSql} with params: {params}", exc_info=True)
            raise QueryExecutionError(f"Error executing query: {aSql}") from ex
        
    def check_connection(self)->bool:
        try:
            ping = pandas.read_sql("SELECT 1", self.alchemy_engine)
            return not ping.empty
        except Exception as ex:
            logger.error(f"Error checking connection: {ex}", exc_info=True)
            return False

    def close_session(self):
        """
        Explicit method to close the session, particularly useful in web applications
        where you need to manually close the session at the end of a request.
        """
        if self._session is not None:
            self._session.remove()  # Scoped_session.remove() disposes of the current session


class AppDbDatabricksConnector(AppDbConnector):
    def __init__(self, secret_name: str):
        """
        Initializes the AppDbDatabricksConnector with AWS secret and region names.
        Args:
            secret_name (str): The name of the AWS secret.
            region_name (str): The AWS region where the secret is stored.
        """
        self.databricks_connection = DatabricksConnection(secret_arn=secret_name, region_name=settings.app_db_aws_secret_region_name)
        self.databricks_connection.PrintStatment = os.environ.get("PRINT_SQL", default = "OFF") == "ON"
        
        print("🔐 Databricks connection info:", self.databricks_connection)
        
        super().__init__(secret_name)


    def initialize_session(self):
        """
        Initializes the session for Databricks using DatabricksConnection.
        """
        try:
            self._session = self.databricks_connection.session
            logger.debug("Databricks session initialized using DatabricksConnection class")
        except Exception as ex:  # Replace with specific exception if applicable
            logger.error(f"Error initializing Databricks session: {ex}", exc_info=True)
            raise
        
    def renew_session(self):
        self.databricks_connection.close()
        self.initialize_session()
        return self._session

    def get_connection_string(self):
        """
        Raises NotImplementedError as Databricks doesn't use a traditional connection string.
        """
        raise NotImplementedError("Databricks doesn't use a traditional connection string.")

    def execute_query(
        self, 
        sql: str, 
        args: Optional[Union[Dict[str, Any], List]] = None, 
        return_pandas: bool = True
    ) -> Union[pandas.DataFrame, DataFrame]:
        """
        Execute an SQL query on Databricks using the existing DatabricksConnection instance.
        
        Args:
            sql (str): The SQL query to execute.
            args (Optional[Union[Dict[str, Any], List]]): Optional arguments for the SQL query.
            return_pandas (bool): Whether to return the result as a pandas DataFrame.
        
        Returns:
            Union[pandas.DataFrame, DataFrame]: The result of the query, either as a pandas DataFrame or a Spark DataFrame.
        """
        try:
            result = self.databricks_connection.execute_query(sql, args=args, returnPandas=return_pandas)
            return result
        except Exception as ex:  # Replace with more specific exceptions if possible
            logger.error(f"Error executing query on Databricks: {ex}", exc_info=True)
            raise

    def close_session(self):
        """
        Close the Databricks session.
        """
        try:
            self.databricks_connection.close()
            logger.debug("Databricks session closed successfully.")
        except Exception as ex:  # Replace with specific exception if applicable
            logger.error(f"Error closing Databricks session: {ex}", exc_info=True)
    
        
    def check_connection(self) -> bool:
        try:
            # Attempt to perform a minimal action to verify if the session is active
            ping = self.databricks_connection.session.sql('select 1 as ping')  # Creates a tiny DataFrame
            ping.collect()  # Collect the result to ensure the action is performed
            # If the above line succeeds, the session is active
            return True
        except Exception as ex:
            logger.error(f"Error checking connection: {ex}", exc_info=True)
            return False


class appPostgresConnector:
    _instance:AppDbPostgresConnector = None

    @staticmethod
    def get_instance():
        if appPostgresConnector._instance is None:
            appPostgresConnector._instance = AppDbPostgresConnector(
                secret_name= settings.app_db_aws_secret_arn
            )
        else:
            if not appPostgresConnector._instance.is_connected:
                appPostgresConnector._instance = AppDbPostgresConnector(
                    secret_name= settings.app_db_aws_secret_arn
                )
        return appPostgresConnector._instance
    
    
class appDatabricksConnector:
    _instance:AppDbDatabricksConnector = None

    @staticmethod
    def get_instance():
        if appDatabricksConnector._instance is None:
            appDatabricksConnector._instance = AppDbDatabricksConnector(settings.databricks_secret_arn)
        else:
            if not appDatabricksConnector._instance.is_connected:
                appDatabricksConnector._instance.renew_session()
            
        return appDatabricksConnector._instance
