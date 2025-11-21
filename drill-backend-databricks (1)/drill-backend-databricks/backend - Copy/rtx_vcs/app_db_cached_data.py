__copyright__ = (
    "Copyright Rio Tinto Exploration Pty Ltd (a Rio Tinto Group company), 2024"
)

from rtx_vcs.app_db_connectors import appPostgresConnector
from sqlalchemy import text
import pandas as pd

class BaseCache:
    _cached_df = None  # Class variable to store cached DataFrame
    
    @classmethod
    def get_instance(cls):
        """
        Method to get an instance of the derived class.
        This needs to be implemented in the derived class.
        """
        raise NotImplementedError("Subclasses should implement this method.")
    
    @classmethod
    def get_query(cls) -> str:
        """
        Method to return the SQL query.
        This needs to be implemented in the derived class.
        """
        raise NotImplementedError("Subclasses should implement this method.")
    
    @classmethod
    def get_data(cls, refresh: bool = False) -> pd.DataFrame:
        """
        Returns a DataFrame from the cached data or queries the database if needed.
        
        Parameters:
            refresh (bool): If True, re-run the query and refresh the cache.
        
        Returns:
            pd.DataFrame: The DataFrame containing the data from the query.
        """
        if cls._cached_df is None or refresh:
            # Fetch the SQL query from the derived class
            query = cls.get_query()
            # Fetch the database connector instance from the derived class
            db_connector = cls.get_instance()
            # Run the query and update the cache
            cls._cached_df = db_connector.execute_query(text(query))

        return cls._cached_df


# Assuming appPostgresConnector is defined elsewhere in your codebase
class ValueToColorCache(BaseCache):
    @classmethod
    def get_instance(cls):
        """
        Returns the instance of the database connector.
        """
        return appPostgresConnector.get_instance()
    
    @classmethod
    def get_query(cls) -> str:
        """
        Returns the SQL query for fetching value-to-color mappings.
        """
        return """
               SELECT value, red, green, blue, value_type, rgb, hexcolor
               FROM vcs_app.v_app_value_to_colour
               """

