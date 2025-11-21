
import logging
import rtx_dx.dx_databricks
import rtx_config.rtx_dx
from typing import Optional
from rtx_vcs.app_db_connectors import appDatabricksConnector, AppDbDatabricksConnector


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class CoreSightsConnectionDX:
    def __init__(self, connection: AppDbDatabricksConnector,
             catalog: Optional[str] = rtx_config.rtx_dx.DX_CATALOG_DEFAULT,
             database: Optional[str] = 'spt_data_scientist'):
        
        self._catalog = catalog
        self._database = database
        self._connection = connection
        
    def _get_session(self):
        return self._connection.session
    
    @property
    def connection(self) -> AppDbDatabricksConnector:
        """
        Gets the connection object used to connect to Databricks.

        Returns:
            DatabricksConnection: The connection object.
        """
        return self._connection

    @property
    def catalog(self) -> str:
        """
        Gets the name of the catalog in Databricks.

        Returns:
            str: The name of the catalog.
        """
        return self._catalog
    
    @catalog.setter
    def catalog(self, value):
        """
        Sets the name of the catalog in Databricks.

        Args:
            value: The name of the catalog.
        Raises:
            ValueError: If the catalog name is empty.
        """
        if value:
            self._catalog = value
        else: 
            raise ValueError("Catalog name cannot be empty!")
    
    @property
    def database(self) -> str:
        """
        Gets the name of the database in Databricks.

        Returns:
            str: The name of the database.
        """
        return self._database
    
    @database.setter
    def database(self, value):
        """
        Sets the name of the database in Databricks.

        Args:
            value: The name of the database.
        Raises:
            ValueError: If the database name is empty.

        """
        if value:
            self._database = value             
        else: 
            raise ValueError("Imago database name cannot be empty!")
        

    def execute_query(self, query, params=None):
        """
        Execute a SQL query using the provided session and return the results as a DataFrame.
        
        :param query: The SQL query to execute.
        :param params: Optional dictionary of parameters to pass to the query.
        :return: A pandas DataFrame containing the query results.
        """
        
        try:
            return self.connection.execute_query(query.replace('\n', ' '), args=params)
        except Exception as e:
            logger.error(f"Error executing query: {e}")
            return None
    
    def getProjectCodes(self):
        """
        Retrieve the distinct project codes from the database.
        
        :return: A pandas DataFrame containing the project codes.
        """
        
        query = f"select ProjectCode from {self.catalog}.{self.database}.Hole group by ProjectCode"
        return self.execute_query(query)
    
    def getProjectHoles(self, projectCode):
        """
        Retrieve the holes associated with a given project code.
        
        :param projectCode: The project code to filter holes.
        :return: A pandas DataFrame containing the project holes.
        """
        params = {}
        query = f"select HoleUID, ProjectCode, HoleName  from {self.catalog}.{self.database}.v_vcs_lumo_hole where ProjectCode =:ProjectCode group by HoleUID, ProjectCode, HoleName"
        params["ProjectCode": projectCode]
        return self.execute_query(query, params)
    
    
    def get_hole_uid(self, project_code, hole_id):
        """
        Get the coresights "UID" of the hole, if it exists. This can be used to check if the hole has LIBS data, as well as get further data.

        project_code - the acquire project code
        hole_id - the hole id
        
        returns the hole UID, or None if not in the DB
        """
        query = f"select HoleUID from {self.catalog}.{self.database}.v_vcs_lumo_hole where ProjectCode =:ProjectCode and HoleName =:HoleName"
        params = {}
        params["ProjectCode"]=project_code
        params["HoleName"]=hole_id
        hole_uid = self.execute_query(query, params)       
        if hole_uid is not None:
            try:
                hole_uid = int(hole_uid.values[0][0]) # first row in the list (which should only have one value...)
                return hole_uid
            except IndexError:
                logging.info(f"No hole UID accessible for: {project_code} / {hole_id}")
                return None
        else:
            logging.info(f"No hole UID found for: {project_code} / {hole_id}")
            return None
        
    def get_intervals_downhole_df(self, hole_uid, interval):
        """
        gets the interval table data for a given hole uid (use get_hole_uid)
        the interval table has interval uids which will be needed for any other joins
        
        interval - a string of the interval (checked agains the 'interval label' field) eg '1' is the 1m composited data
                   allowable intervals = ?? (1...??)
        hole_uid - found earlier
        
        returns the interval table data as a dataframe
        """
        query = f"select * from {self.catalog}.{self.database}.v_vcs_lumo_interval where HoleID =:hole_uid and Interval =:interval"
        params = {}
        params["hole_uid"]=hole_uid
        params["interval"]=interval
        return self.execute_query(query, params)
        
        
    def get_hole_intervals(self, hole_uid):
        """
        Get the intervals for the given hole UID.
        """
        query = f"select Interval from {self.catalog}.{self.database}.v_vcs_lumo_interval where Interval in (0.1,0.2,0.5,1,2,5,10) and HoleID =:hole_uid group by Interval"
        params = {"hole_uid":hole_uid}
        return self.execute_query(query, params)
        
    def get_mineral_composites_downhole_df(self, interval, hole_uid,  hole_id, project_code, mineral_list=None):
        """ 
        get the mineral composites for the given interval and hole uid.
        """
        if len(interval) == 1:
            interval = f"({interval[0]})" # if only one interval, need to make it a fake tuple
        query = f'''
            select
                '{hole_id}' as hole_id,  
                '{project_code}' as project,
                sampfrom,
                sampto,
                mid_depth,
                Interval,
                sampleid,
                value, 
                variable
            from {self.catalog}.{self.database}.v_vcs_lumo_mineral_composites v
            where v.HoleUID= :hole_uid and v.Interval in {interval}
            '''
        if mineral_list:
            mineral_list_string = "'" + "', '".join([str(m) for m in mineral_list]) + "'"
            query += f" and v.Mineral in ({mineral_list_string})"

        params = {"hole_uid":hole_uid}
        return self.execute_query(query, params)

    def get_assay_composites_downhole_df(self, interval, hole_uid, hole_id, project_code, element_list=None):
        """ 
        get the assay composites for the given interval uids
        """
        if len(interval) == 1:
            interval = f"({interval[0]})" # if only one interval, need to make it a fake tuple
         
        query = f'''
            select
                '{hole_id}' as hole_id,  
                '{project_code}' as project,
                sampfrom,
                sampto,
                mid_depth,
                Interval,
                sampleid,
                value, 
                variable
            from {self.catalog}.{self.database}.v_vcs_lumo_assay_composites v
            where v.HoleUID= :hole_uid and v.Interval in {interval}
            '''
        if element_list:
            element_list_string = "'" + "', '".join([str(e) for e in element_list]) + "'"
            query += f" and v.AssayType in ({element_list_string})"

        params = {"hole_uid":hole_uid}
        return  self.execute_query(query, params)
    
    def get_column_list_for_hole_df(self, interval, hole_uid):
        """
        returns the list of minerals and assay values that exist in the database for the given hole interval uids
        
        used by the virtual core shed plotting to show the user what fields are available for the hole to view in downhole mode
        """

        query = f'''
            select 
                m.variable as variable, 1 as vartype 
            from {self.catalog}.{self.database}.v_vcs_lumo_mineral_composites m 
            where m.HoleUID =:hole_uid and m.Interval =:interval group by m.variable 
            union 
            select 
                a.variable as variable, 1 as vartype 
            from {self.catalog}.{self.database}.v_vcs_lumo_assay_composites a 
            where a.HoleUID =:hole_uid and a.Interval =:interval group by a.variable 
            '''
        params = {"interval":interval, "hole_uid":hole_uid}    
        return self.execute_query(query, params)
    
        
def get_rtx_libsdb_data_object():
    """
    initialise data base session for rtx-vcs-app-data database, or get the initialised session
    """
    return CoreSightsConnectionDX(appDatabricksConnector.get_instance())


def is_there_libs_for_this_hole(project_code, hole_id):
    """ 
    return True/False as to whether there is LIBS data for this hole
    """
    libsdb_data = get_rtx_libsdb_data_object()
    return libsdb_data.get_hole_uid(project_code, hole_id) is not None
    
def get_mineral_composites(project_code, hole_id, interval, mineral_list=None):
    """ 
    Function used by the VCS to get the data for a hole, at a composited interval, for the specified minerals
    """
    df = None
    libsdb_data = get_rtx_libsdb_data_object()

    # first get the UIDs of the hole 
    hole_uid = libsdb_data.get_hole_uid(project_code, hole_id)

    # if there are intervals to retreive, get the data
    if hole_uid:
        df = libsdb_data.get_mineral_composites_downhole_df(interval, hole_uid, hole_id, project_code, mineral_list)
        print(f'get_mineral_composites: {df.shape}')
    
    return df

def get_assay_composites(project_code, hole_id, interval, element_list=None):
    """ 
    Function used by the VCS to get the data for a hole, at a composited interval, for the specified elements
    """
    df = None
    libsdb_data = get_rtx_libsdb_data_object()
    # first get the UIDs of the hole 
    hole_uid = libsdb_data.get_hole_uid(project_code, hole_id)

    # if there are intervals to retreive, get the data
    if hole_uid:
        df = libsdb_data.get_assay_composites_downhole_df(interval, hole_uid, hole_id, project_code, element_list)
        print(f'get_assay_composites: {df.shape}')
    
    return df

def get_columns_for_hole(project_code, hole_id, interval):
    libsdb_data = get_rtx_libsdb_data_object()
    hole_uid = libsdb_data.get_hole_uid(project_code, hole_id)
    if hole_uid is not None:
        return libsdb_data.get_column_list_for_hole_df(interval, hole_uid)



