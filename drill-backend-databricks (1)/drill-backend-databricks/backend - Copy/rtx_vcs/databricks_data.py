__copyright__ = "Copyright Rio Tinto Exploration Pty Ltd (a Rio Tinto Group company), 2024"

import pandas
from enum import Enum
import json
from typing import List, Dict, Tuple, Any, Iterator, Union, Callable, Optional, AsyncGenerator

import rtx_dx.dx_databricks
import rtx_config.rtx_dx
import rtx_vcs.data
from  rtx_vcs.app_db_connectors import AppDbDatabricksConnector

IMAGO_DATABASE = 'con_imago'
KEY_POINTS_DATABASE = 'dlt_vcs'
DEFAULT_IMAGE_TYPE = 'Wet'
DEFAULT_IMAGERY_TYPE = 'Core Boxes'

class ViewModeType(Enum):
    table = 0 
    vcs = 1 


class ImagoSchema:
    """A class representing the schema for accessing data from the Imago Images catalog in Databricks.
    Attributes:
        connection (DatabricksConnection): The connection object used to connect to Databricks.
        catalog (str): The name of the catalog in Databricks.
        database (str): The name of the database in Databricks.
    """
    def __init__(self, connection: AppDbDatabricksConnector,
                 catalog: Optional[str] = rtx_config.rtx_dx.DX_CATALOG_DEFAULT,
                 database: Optional[str] = IMAGO_DATABASE):
        """
        Initializes a new instance of the ImagoSchema class.
            connection (DatabricksConnection): The connection object used to connect to Databricks.
        """
        self._catalog = catalog
        self._database = database
        self._connection = connection
        self._Imagery_ref_data:pandas.DataFrame = None
        self.DEFAULT_IMAGE_TYPE = DEFAULT_IMAGE_TYPE
        self.DEFAULT_IMAGERY_TYPE = DEFAULT_IMAGERY_TYPE
        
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
        return self.database
    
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
            self._imago_database = value             
        else: 
            raise ValueError("Imago database name cannot be empty!")
        

        
    @property    
    def Imagery_ref_data(self) -> pandas.DataFrame:
        base_query = f"""
        select
            icv.acquire_projectcode as projectcode,
            icv.holeid,
            icv.image_type,
            icv.imagery_type,
            min(icv.depth_from) hole_depth_from,
            max(icv.depth_to) hole_depth_to,
            count(icv.image_s3_obj_key) count_images
        from
            {self._catalog}.{self._database}.vcs_catalog_view icv
        where
            icv.acquire_projectcode is not null
        group by
            icv.acquire_projectcode,
            icv.holeid,
            icv.image_type,
            icv.imagery_type
        having
            count(icv.image_s3_obj_key) > 0
        order by
            icv.acquire_projectcode,
            icv.holeid
        """
        if self._Imagery_ref_data is None:
            self._Imagery_ref_data  = self.connection.execute_query(base_query.replace('\n', ' '))
        return self._Imagery_ref_data
    
    @property
    def imagery_type_list(self) -> List:

        # Get unique values from the 'imagery_type' column
        distinct_list = self.Imagery_ref_data['imagery_type'].drop_duplicates().tolist()
        
        # Sort the list before returning it
        return sorted(distinct_list)
    
    @property
    def image_type_list(self) -> List:
        distinct_list = self.Imagery_ref_data['image_type'].drop_duplicates().tolist()
        # Return the filtered and deduplicated DataFrame
        return sorted(distinct_list)
    
    def get_imagery_type_list(self, projectcode:Optional[str] = None, holeid:Optional[str] = None) -> List:
        # Apply the condition based on projectcode and holeid if provided
        # Start with the entire DataFrame
        filter_df = self.Imagery_ref_data
        
        if projectcode is not None:
            filter_df = filter_df[filter_df['projectcode'] == projectcode]
        if holeid is not None:
            filter_df = filter_df[filter_df['holeid'] == holeid]

        distinct_list = filter_df['imagery_type'].drop_duplicates().tolist()
        # Return the filtered and deduplicated DataFrame
        return sorted(distinct_list)
        
    
    def get_image_type_list(self, imagery_type:Optional[str] = None, projectcode:Optional[str] = None, holeid:Optional[str] = None) -> List:
        # Start with the entire DataFrame
        filter_df = self.Imagery_ref_data
        
        # Apply the condition based on image_type and imagery_type if provided
        if imagery_type is not None:
            filter_df = filter_df[filter_df['imagery_type'] == imagery_type]
            
        # Apply the condition based on image_type and imagery_type if provided
        if projectcode is not None:
            filter_df = filter_df[filter_df['projectcode'] == projectcode]
        if holeid is not None:
            filter_df = filter_df[filter_df['holeid'] == holeid]
        
        # Drop duplicates based on 'image_type' and 'imagery_type'
        distinct_list = filter_df['image_type'].drop_duplicates().tolist()
        
        # Return the filtered and deduplicated DataFrame
        return sorted(distinct_list)

    def get_projectcodes(self, image_type:Optional[str] = None, imagery_type:Optional[str]= None) -> List:
        # Start with the entire DataFrame
        filter_df = self.Imagery_ref_data
        
        # Apply the condition based on image_type and imagery_type if provided
        if image_type is not None:
            filter_df = filter_df[filter_df['image_type'] == image_type]
        if imagery_type is not None:
            filter_df = filter_df[filter_df['imagery_type'] == imagery_type]
        
        # Drop duplicates based on 'image_type' and 'imagery_type'
        distinct_list = filter_df['projectcode'].drop_duplicates().tolist()
        
        # Return the filtered and deduplicated DataFrame
        return sorted(distinct_list)

    def get_project_holes(self, projectcode:str, image_type:Optional[str] = None, imagery_type:Optional[str]= None)-> List:
        # Start with the entire DataFrame
        filter_df = self.Imagery_ref_data[self.Imagery_ref_data['projectcode'] == projectcode]
        
        # Apply the condition based on image_type and imagery_type if provided
        if image_type is not None:
            filter_df = filter_df[filter_df['image_type'] == image_type]
        if imagery_type is not None:
            filter_df = filter_df[filter_df['imagery_type'] == imagery_type]
        
        # Drop duplicates based on 'image_type' and 'imagery_type'
        distinct_rows = filter_df['holeid'].drop_duplicates().tolist()
        
        # Return the filtered and deduplicated DataFrame
        return sorted(distinct_rows)
    
    def get_depth_range(self, projectcode:str, holeid:str, image_type:Optional[str] = None, imagery_type:Optional[str]= None)-> Tuple:
        # Start with the entire DataFrame
        filter_df = self.Imagery_ref_data[(self.Imagery_ref_data['projectcode'] == projectcode) & (self.Imagery_ref_data['holeid'] == holeid)]
        
        # Apply the condition based on image_type and imagery_type if provided
        if image_type is not None:
            filter_df = filter_df[filter_df['image_type'] == image_type]
        if imagery_type is not None:
            filter_df = filter_df[filter_df['imagery_type'] == imagery_type]
        
        # Drop duplicates based on 'image_type' and 'imagery_type'
        min_depth = filter_df['hole_depth_from'].min()
        max_depth = filter_df['hole_depth_to'].max()
        
        # Return the filtered and deduplicated DataFrame
        return min_depth, max_depth
    
    def get_depth_range_list(self, projectcode:str, holeid:str, image_type:Optional[str] = None, imagery_type:Optional[str]= None)-> pandas.DataFrame:
        
        base_query = f"""
        select
            icv.depth_from,
            icv.depth_to, 
            icv.depth_from || ' - ' || icv.depth_to as depth_range
        from
            {self._catalog}.{self._database}.vcs_catalog_view icv
        where
            icv.acquire_projectcode is not null
        and icv.acquire_projectcode = :projectcode
        and icv.holeid = :holeid
        and icv.image_type = :image_type
        and icv.imagery_type = :imagery_type
        order by icv.depth_from
        """
        params= {'projectcode': projectcode, 'holeid': holeid, 'image_type': image_type, 'imagery_type': imagery_type}
        
        return self._connection.execute_query(base_query.replace('\n', ' '), params)

    def refresh(self):
        self._Imagery_ref_data = None

            
    def getImagoCatalogData(self, 
                            project_code: Optional[str] = None, 
                            hole_id: Optional[str] = None, 
                            depth_range:Optional[Dict] = None, 
                            limit:Optional[int] = None,
                            viewmode: Optional[ViewModeType] = ViewModeType.vcs,
                            imagery_type: Optional[str] = 'Core Boxes',
                            image_type: Optional[str] = 'Wet'
                            )->pandas.DataFrame:
        """
        Retrieve data from the Imago Images catalog.

        Args:
            project_code (str, optional): The project code to filter the data by. Defaults to None.
            hole_id (str, optional): The hole ID to filter the data by. Defaults to None.
            depth_range (Dict, optional): The depth range to filter the data by. Defaults to None.
            limit (int, optional): The maximum number of records to retrieve. Defaults to None.
            viewmode (viewmodetype, optional): The view mode to use for the query. Defaults to viewmodetype.vcs.

        Returns:
            pandas.DataFrame: The Imago Images catalog data.
        """
        match viewmode:
            case ViewModeType.table:
                base_query = f"""
                    select 
                        icv.image_s3_obj_key,
                        icv.imago_projectcode,
                        icv.acquire_projectcode,
                        icv.holeid,
                        icv.depth_from,
                        icv.depth_to,
                        icv.s3_hyperlink,
                        icv.image_type,
                        icv.imagery_type,
                        icv.image_s3_obj_key as key,
                        icv.depth_from as start_depth,
                        icv.depth_to as end_depth                 
                    from 
                        {self._catalog}.{self._database}.vcs_catalog_view icv
                    """
            case ViewModeType.vcs:
                base_query = f"""
                    select 
                        icv.image_s3_obj_key as key,
                        icv.depth_from as start_depth,
                        icv.depth_to as end_depth                 
                    from 
                        {self._catalog}.{self._database}.vcs_catalog_view icv
                    """
            case _:
                base_query = f"""
                    select 
                        icv.image_s3_obj_key,
                        icv.imago_projectcode,
                        icv.acquire_projectcode,
                        icv.holeid,
                        icv.depth_from,
                        icv.depth_to,
                        icv.s3_hyperlink,
                        icv.image_type,
                        icv.imagery_type,
                        icv.image_s3_obj_key as key,
                        icv.depth_from as start_depth,
                        icv.depth_to as end_depth                 
                    from 
                        {self._catalog}.{self._database}.vcs_catalog_view icv
                    """
        conditions = []
        args = {}
        
        if image_type:
            args['image_type']= image_type
            conditions.append(f"icv.image_type = :image_type")
            
        if imagery_type:
            args['imagery_type']= imagery_type
            conditions.append(f"imagery_type = :imagery_type")

        if project_code:
            args['project_code']= project_code
            conditions.append(f"icv.acquire_projectcode = :project_code")
            
        if hole_id:
            args['hole_id']= hole_id
            conditions.append(f"icv.holeid = :hole_id")
        
        if depth_range:
            args['depth_range_0']= depth_range[0]
            args['depth_range_1']= depth_range[1]
            conditions.append(f"icv.depth_from >= :depth_range_0 and icv.depth_to <= :depth_range_1")
        
        if conditions:
            where_clause = " where " + " and ".join(conditions)
            sql = base_query + where_clause
        else:
            sql = base_query
        
        if limit and limit > 0:
            args['limit']= limit
            sql += f" limit :limit"
        
        return self._connection.execute_query(sql.replace('\n', ' '), args)


class Function(str, Enum):
    get_files_without_error = 'get_files_without_error'
    get_files_with_error = 'get_files_with_error'
    get_all_files = 'get_all_files'
    get_points = 'get_points'
    get_file_keypoints = 'get_file_keypoints'
    
    @classmethod
    def is_member(cls, value: str) -> bool:
        return value in cls._value2member_map_


files_with_errors = """
    SELECT s."source-ref" FROM S3Object s 
    WHERE s."post-metadata"."retry-count" IS NOT NULL 
    OR s."post-metadata"."failure-reason" IS NOT NULL
    """
    
files_without_errors = """
    SELECT s."source-ref" FROM S3Object s 
    WHERE s."post-metadata"."retry-count" IS NULL 
    OR s."post-metadata"."failure-reason" IS NULL
    """
    
all_files = """
    SELECT s."source-ref" FROM S3Object s 
    """
    
file_keypoints = """
SELECT s."source-ref", s."post"."keypoints" FROM S3Object[*] s where s."source-ref" = '{file_name}'
"""


class KeypointsManifestReader:
    def __init__(self,
                 region_name: Optional[str] = rtx_config.rtx_dx.DX_REGION_NAME,
                 manifest_s3_uri:Optional[str] = None):
        

        
        self.lambda_client = rtx_vcs.data.get_s3_session().client('lambda', region_name=region_name)
        self._manifest_s3_uri = manifest_s3_uri
        self._status_code = 0
        self._response_payload = None
        self._lambda_name = 'arn:aws:lambda:ap-southeast-2:875692031918:function:rtx-eds-read-keypoints-manifest'

    def _invoke_lambda(self, function_name: str, params: Optional[Dict[str, str]] = None) -> pandas.DataFrame:
        
        if not self._manifest_s3_uri:
            raise ValueError("manifest_s3_uri cannot be empty!")
        
        if not Function.is_member(function_name):  
            raise ValueError(f"Function {function_name} is not supported")
        
        payload = {
            "manifest_file": self._manifest_s3_uri,
            "function": function_name
        }
        
        if params:
            payload.update(params)
        
        response = self.lambda_client.invoke(
            FunctionName= self._lambda_name,
            InvocationType='RequestResponse',
            Payload=json.dumps(payload)
        )
        
        self._response_payload = json.loads(response['Payload'].read())
        self._status_code = self._response_payload.get('statusCode', None)
        
        if self._status_code == 200:
            response_body = json.loads(self._response_payload['body'])
            return pandas.DataFrame(response_body)
        else:
            return pandas.DataFrame()
        
    @property
    def manifest_s3_uri(self) -> str:
        return self._manifest_s3_uri
    
    @manifest_s3_uri.setter
    def manifest_s3_uri(self, value):
        self._manifest_s3_uri = value

    @property
    def lambda_name(self) -> str:
        return self._lambda_name
    
    @lambda_name.setter
    def lambda_name(self, value):
        self._lambda_name = value
    
    @property
    def status_code(self) -> int:
        return self._status_code
    
    @property
    def response_payload(self) -> Dict[str, Any]:
        return self._response_payload
    
    @property
    def last_error(self) -> str:
        if self._response_payload and self._status_code != 200:
            return self._response_payload.get('body')
        
        return None
            
    def get_all_files(self) -> pandas.DataFrame:
        return self._invoke_lambda(function_name=Function.get_all_files)
    
    def get_files_without_error(self) -> pandas.DataFrame:
        return self._invoke_lambda(function_name=Function.get_files_without_error)
    
    def get_files_with_error(self) -> pandas.DataFrame:
        return self._invoke_lambda(function_name=Function.get_files_with_error)
    
    def get_points(self, image_uri: str, label: Optional[str] = None) -> pandas.DataFrame:
        return self._invoke_lambda(function_name=Function.get_points, params={"image_uri": image_uri, "label": label})


class IncludeErrors(Enum):
    """
    Enum to specify the type of errors to include in the query results.
    
    Attributes:
        all: Include all records.
        with_errors: Include only records with errors.
        without_errors: Include only records without errors.
    """
    all = 0
    with_errors = 1
    without_errors = 2

class KeypointsReader:
    """
    A class to read keypoints data from Databricks.

    Attributes:
        _catalog (str): The catalog to use.
        _database (str): The database to use.
        _connection (DatabricksConnection): The connection to Databricks.
        _table_prefix (str): The table prefix derived from catalog and database.
    """

    def __init__(self, connection: rtx_dx.dx_databricks.DatabricksConnection,
                 catalog: Optional[str] = rtx_config.rtx_dx.DX_CATALOG_DEFAULT,
                 database: Optional[str] = KEY_POINTS_DATABASE):
        """
        Initializes the KeypointsReader with a connection, catalog, and database.

        Args:
            connection (DatabricksConnection): The connection to Databricks.
            catalog (Optional[str]): The catalog to use. Default is rtx_config.rtx_dx.DX_CATALOG_DEFAULT.
            database (Optional[str]): The database to use. Default is KEY_POINTS_DATABASE.
        """
        self._catalog = catalog
        self._database = database
        self._connection = connection
        self._table_prefix = f'{self._catalog}.{self._database}'

    def _add_where_conditions(self, base_query: str, conditions: List[str], includeErrors: IncludeErrors = IncludeErrors.all, limit: Optional[int] = None) -> str:
        """
        Adds WHERE conditions to a base query.

        Args:
            base_query (str): The base SQL query.
            conditions (List[str]): A list of conditions to add to the WHERE clause.
            includeErrors (IncludeErrors): The type of errors to include. Default is IncludeErrors.all.
            limit (Optional[int]): The limit for the number of records to return. Default is None.

        Returns:
            str: The SQL query with added WHERE conditions.
        """
        match includeErrors:
            case IncludeErrors.with_errors:
                conditions.append("post:keypoints is null")
            case IncludeErrors.without_errors:
                conditions.append("post:keypoints is not null")

        if conditions:
            base_query += " where " + " and ".join(conditions)
        if limit:
            base_query += f" limit {limit}"
        return base_query

    def get_manifest_files(self, includeErrors: IncludeErrors = IncludeErrors.all, limit: Optional[int] = None, distinct=False) -> pandas.DataFrame:
        """
        Retrieves manifest files from the database.

        Args:
            includeErrors (IncludeErrors): The type of errors to include. Default is IncludeErrors.all.
            limit (Optional[int]): The limit for the number of records to return. Default is None.

        Returns:
            pandas.DataFrame: A DataFrame containing the manifest files.
        """
        if not distinct:
            query = f"select `_filename` as filename , `post-metadata`:`job-name` as jobname from {self._table_prefix}.raw_lumo_image_labels"
        else:
            # it wont always find the jobname, eg if there are errors it can come back as None. Keep it here to be consisent in return columns.
            query = f"select distinct(`_filename`) as filename, `post-metadata`:`job-name` as jobname from {self._table_prefix}.raw_lumo_image_labels"
        conditions = []
        query = self._add_where_conditions(query, conditions, includeErrors, limit)
        return self._connection.ExecuteQuery(query, returnPandas=True)

    def get_images_uris(self, 
                        includeErrors: IncludeErrors = IncludeErrors.all, 
                        filename: Optional[str] = None, 
                        jobname: Optional[str] = None,
                        limit: Optional[int] = None) -> pandas.DataFrame:
        """
        Retrieves image URIs from the database.

        Args:
            includeErrors (IncludeErrors): The type of errors to include. Default is IncludeErrors.all.
            filename (Optional[str]): The filename to filter by. Default is None.
            jobname (Optional[str]): The job name to filter by. Default is None.
            limit (Optional[int]): The limit for the number of records to return. Default is None.

        Returns:
            pandas.DataFrame: A DataFrame containing the image URIs.
        """
        query = f"""
        select distinct `source-ref` as image_uri, `_filename` as filename, `post-metadata`:`job-name` as jobname
        from {self._table_prefix}.raw_lumo_image_labels 
        """
        conditions = []
        if filename:
            conditions.append(f"`_filename` = '{filename}'")  
                 
        if jobname:
            conditions.append(f"`post-metadata`:`job-name` = '{jobname}'")
        
        query = self._add_where_conditions(query, conditions, includeErrors, limit)
        return self._connection.ExecuteQuery(query, returnPandas=True)

    def get_key_points(self, image_uri: Optional[str] = None, label: Optional[str] = None, jobname: Optional[str] = None, limit: Optional[int] = None) -> pandas.DataFrame:
        """
        Retrieves key points from the database.

        Args:
            image_uri (Optional[str]): The image URI to filter by. Default is None.
            label (Optional[str]): The label to filter by. Default is None.
            jobname (Optional[str]): The job name to filter by. Default is None.
            limit (Optional[int]): The limit for the number of records to return. Default is None.

        Returns:
            pandas.DataFrame: A DataFrame containing the key points.
        """
        query = f"""
        select
            `_filename` as filename,
            `post-metadata`:`job-name` as jobname,
            `source-ref` as image_uri,
            keypoint.label, 
            keypoint.x, 
            keypoint.y 
        from {self._table_prefix}.raw_lumo_image_labels
        lateral view explode(from_json(get_json_object(post, '$.keypoints'), 'array<struct<label:string,x:double,y:double>>')) as keypoint
        """

        conditions = []
        # for now, we are only interested in Wet Core Boxes
        conditions.append("post:keypoints is not null")
        
        if image_uri:
            conditions.append(f"`source-ref` = '{image_uri}'")
            
        if label:
            conditions.append(f"keypoint.label = '{label}'")
                
        if jobname:
            conditions.append(f"`post-metadata`:`job-name` = '{jobname}'")
        
        query = self._add_where_conditions(base_query=query, conditions=conditions, includeErrors=IncludeErrors.all, limit=limit)
                
        return self._connection.ExecuteQuery(query, returnPandas=True)

class appImagoSchema:
    _instance:ImagoSchema = None

    @staticmethod
    def get_instance(connection: AppDbDatabricksConnector, refresh: bool = False) -> 'ImagoSchema':
        if appImagoSchema._instance is None or refresh:
            del appImagoSchema._instance
            appImagoSchema._instance = ImagoSchema(connection)
            
        return  appImagoSchema._instance
