__copyright__ = (
    "Copyright Rio Tinto Exploration Pty Ltd (a Rio Tinto Group company), 2023"
)

import pandas
import boto3
import logging
import re

import numpy
import geopandas
import rtx_data.locations
import shapely.geometry
from rtx_data.extent import Extent
import io
from typing import List, Optional, Union, Dict
from pyspark.sql import DataFrame, Column
from pyspark.sql import functions as F

import rtx_data.s3_functions
import rtx_config.rtx_aws as rtx_aws

import rtx_vcs.settings
import rtx_vcs.Qdrant_functions as rtx_qdrant
from rtx_vcs.settings import IMAGE_MAX_DEPTH, MAX_TILES
from rtx_vcs.settings import data_sources as vcs_data_sources
import rtx_vcs.app_db_data
import rtx_vcs.coresights_db_data_dx
from  rtx_vcs.app_db_connectors import appDatabricksConnector
from rtx_vcs.databricks_data import appImagoSchema

import rtx_data.m4
import rtx_data.locations as rtx_locations
import rtx_data.s3_functions
import rtx_config.rtx_aws as rtx_aws
import rtx_data.aws as aws
import rtx_data.minerals

import rtx_vcs.settings
from rtx_vcs.settings import (SAMPLE_FIELD, BATCH_FIELD, FRACTION_SIZE_FIELD, FRACTION_TYPE_FIELD, UNIQUE_ID_FIELD, FILENAME_FIELD, X_FIELD, Y_FIELD)
from rtx_vcs.settings import MINERALOGY
import rtx_vcs.map_plots

import time

SESSION = boto3.Session()
S3 = SESSION.resource('s3')

def get_s3_session():
    return SESSION

def get_s3():
    return S3

def get_location_extents():
    """
    Get the location extents for the various regions of interest.

    :return: Dictionary of location extents
    """
    result = {
            'Australia': rtx_locations.AUSTRALIA_WGS84,
            'Western Australia': rtx_locations.AUS_WA_WGS84,
            'South Australia': rtx_locations.AUS_SA_WGS84,
            'Queensland': rtx_locations.AUS_QLD_WGS84,
            'Tasmania': rtx_locations.AUS_TAS_WGS84,
            'Northern Territory': rtx_locations.AUS_NT_WGS84,
            'Victoria': rtx_locations.AUS_VIC_WGS84,
            'New South Wales': rtx_locations.AUS_NSW_WGS84,
            'Finland': rtx_locations.FINLAND_WGS84
        }    
    
    return result

def get_location_extents() -> Dict[str, Extent]:
    """
    Retrieves the geographical extents for various regions of interest.

    Returns:
        Dict[str, rtx_locations.Extent]: A dictionary mapping region names to their geographical extents.
    """
    return {
        'Australia': rtx_locations.AUSTRALIA_WGS84,
        'Western Australia': rtx_locations.AUS_WA_WGS84,
        'South Australia': rtx_locations.AUS_SA_WGS84,
        'Queensland': rtx_locations.AUS_QLD_WGS84,
        'Tasmania': rtx_locations.AUS_TAS_WGS84,
        'Northern Territory': rtx_locations.AUS_NT_WGS84,
        'Victoria': rtx_locations.AUS_VIC_WGS84,
        'New South Wales': rtx_locations.AUS_NSW_WGS84,
        'Finland': rtx_locations.FINLAND_WGS84
    }

def spark_filter_by_location(
    df: DataFrame,
    locations: List[str],
    latitude_col: str = 'LatitudeWGS84',
    longitude_col: str = 'LongitudeWGS84'
) -> DataFrame:
    """
    Filters the DataFrame to include only rows within the specified regions' geographical extents.

    Args:
        df (DataFrame): The input Spark DataFrame containing geographical data.
        locations (List[str]): A list of region names to filter by.
        latitude_col (str, optional): The name of the latitude column in the DataFrame. Defaults to 'LatitudeWGS84'.
        longitude_col (str, optional): The name of the longitude column in the DataFrame. Defaults to 'LongitudeWGS84'.

    Returns:
        DataFrame: A filtered DataFrame containing only rows within the specified regions.
    """
    extents = get_location_extents()
    filters: List[Column] = []

    for region in locations:
        extent = extents.get(region)
        if extent:
            region_filter = (
                F.col(latitude_col).between(extent.ymin, extent.ymax) &
                F.col(longitude_col).between(extent.xmin, extent.xmax)
            )
            filters.append(region_filter)
        else:
            logging.info(f"Warning: Geographical extent for '{region}' is not defined.")

    if filters:
        combined_filter = filters[0]
        for region_filter in filters[1:]:
            combined_filter |= region_filter
        df = df.filter(combined_filter)
    else:
        logging.info("No valid region filters applied.")

    return df

def query_csv_from_s3(bucket_name:str, file_key:str, sql_expression:str) -> pandas.DataFrame:
    """
    Queries a CSV file stored in an S3 bucket using S3 Select and returns the results as a Pandas DataFrame.

    :param bucket_name: Name of the S3 bucket
    :param file_key: Key of the CSV file in the S3 bucket
    :param sql_expression: SQL expression to query the CSV data
    :return: Pandas DataFrame with the query results
    """
    s3_client = boto3.client('s3')

    response = s3_client.select_object_content(
        Bucket=bucket_name,
        Key=file_key,
        ExpressionType='SQL',
        Expression=sql_expression,
        InputSerialization={'CSV': {'FileHeaderInfo': 'NONE'}},
        OutputSerialization={'CSV': {}},
        
    )

    records = []
    for event in response['Payload']:
        if 'Records' in event:
            records.append(event['Records']['Payload'].decode('utf-8'))

    # Combine all records into a single string
    csv_string = ''.join(records)

    # Read the CSV string into a Pandas DataFrame
    csv_buffer = io.StringIO(csv_string)
    result_df = pandas.read_csv(csv_buffer, header=0)  # Explicitly set the first row as header


    return result_df

def load_mineral_colors():
    df = query_csv_from_s3(bucket_name = rtx_aws.MINERAL_REF_BUCKET, file_key='rtx_mineral_colors.csv', sql_expression= 'SELECT * FROM s3object')
    colors = {}
    for _, row in df.iterrows():
        colors[row['mineral']] = row['hex']
    
    return colors

def  load_mineral_match():
    return query_csv_from_s3(bucket_name = rtx_aws.MINERAL_REF_BUCKET, file_key='rtx_m4_mla_mineral_match.csv', sql_expression= 'SELECT * FROM s3object')


def get_s3_bucket(bucket_name):
    s3 = SESSION.resource('s3')   
    bucket = s3.Bucket(bucket_name)
    return bucket

# TODO move this function to rtx_data.m4
def load_m4_data_summary()->pandas.DataFrame:
    m4_conn = appDatabricksConnector.get_instance()
    spark_df = m4_conn.session.table(rtx_vcs.settings.DX_M4_SUMMARY_TABLE)
    df = spark_df.toPandas()

    # this is the link between the summary data and the pixel count tables
    df['counts_checkid'] = df[FILENAME_FIELD] + '_' + df[BATCH_FIELD]
    df['geometry'] = df.apply(lambda row: shapely.geometry.Point(row[X_FIELD], row[Y_FIELD]), axis=1)
    gdf = geopandas.GeoDataFrame(df, geometry='geometry')
    return gdf

# m4 global data:
# a geopandas dataframe

m4_df = load_m4_data_summary()
# do once for all map pages
if m4_df.shape[0] > 0:
    rtx_vcs.map_plots._add_page_link_m4(m4_df, page='m4-sample')
    rtx_vcs.map_plots._create_hover_text(m4_df, "hoverlabel_text", hover_content='m4')

# TODO move these to DX as well
#mineral_colors_global = rtx_data.minerals.load_mineral_colors()
mineral_colors_global = load_mineral_colors()
mineral_match = load_mineral_match()

# TODO move this function to rtx_data.m4
def load_m4_counts_columns():
    m4_conn = appDatabricksConnector.get_instance()
    return m4_conn.session.table(rtx_vcs.settings.DX_M4_COUNTS_TABLE).columns

LABELS = load_m4_counts_columns()

M4_PLOT_DATA_COLS = None

# Create mid-depth value
def middepth(df, depth_from, depth_to, depth_mid):
    """
    Helper function to define the middle depth within an interval.

    :param df: Dataframe containing the data.
    :param depth_from: var name for Depth FROM - the shallower depth of the interval (m).
    :param depth_to: var name for Depth TO - the deeper depth of the interval (m).
    :param depth_mid: Name of the output middle depth variable.
    :return: The dataframe that now contains the new middle depth variable.
    """
    df[depth_mid] = df[depth_from] + (df[depth_to] - df[depth_from]) / 2.
    # todo - check dont actually need to return
    return df


def load_mineral_data():
    """
    Load the csv datafile that contains the mineral list, formulas etc.
    """
    df_key = f"s3://{rtx_vcs.settings.mineral_bucket_name}/IMA_mineral_list_2023-01.csv"
    df = rtx_data.s3_functions.read_csv_s3(df_key)
    return df


def load_mineral_spectra_list(measurement_type):
    s3 = get_s3()
    bucket_name = rtx_vcs.settings.mineral_bucket_name
    my_bucket = s3.Bucket(bucket_name)

    spectra_list = []
    if measurement_type == 'libs':
        for key in my_bucket.objects.filter(Prefix='libs_spectra/lumo/'):
            if key.key.split('.')[-1] == 'netcdf':
                spectra_list.append('.'.join(key.key.split('/')[-1].split('.')[:-1]))
    elif measurement_type == 'hyperspectral':
        for key in my_bucket.objects.filter(Prefix='spectra/'):
            if key.key.split('.')[-1] == 'csv':
                name = '.'.join(key.key.split('/')[-1].split('.')[:-1]).split('_')[0]
                name = name.capitalize()
                spectra_list.append(name)
        # take only the unique names
        spectra_list = list(set(spectra_list))
        spectra_list.sort()
    return spectra_list


def get_core_image_urls(type=None, project_code=None, hole_id=None, depth_range=None, max_tiles=MAX_TILES, data_source=vcs_data_sources.goms, imago_imagery = None, imago_type = None):
    """
    Return the url(s) of the relevant core photo (box, row or tile) for the given projectCode/holeId and depth range (optional)

    @param type: 'box', 'row', or 'tile'
    @param project_code: the project code
    @param hole_id: the hole id
    @param depth_range: the depth range that the photos should intersect. If none, no filtering.
    """
    # get img urls from the bucket with this hole id prefix
    # todo - should this session be established once earlier somewhere else in the app, rather than each time?

    bucket_name = rtx_vcs.settings.bucket_name
    my_bucket = get_s3_bucket(bucket_name)
    imago_bucket_name = rtx_vcs.settings.imago_bucket_name

    match data_source:
        case vcs_data_sources.goms:
            s3_project_name = f'rtx-{project_code}'
        case vcs_data_sources.nvcl:
            s3_project_name = f'nvcl-{project_code}'
        case _:
            s3_project_name = f'rtx-{project_code}'

    image_urls = []
    image_df = None

    def _filter_depth(key, type, image_urls, depth_range):
        if depth_range is not None:
            image_depth, box_num, row_num, tile_num = get_core_image_depth_range(key, type)
            if image_depth[0] is not None: # if something went wrong and couldn't figure out image depth, skip it
                if is_overlap(depth_range, image_depth):
                    url = rtx_data.s3_functions.generate_url(bucket_name, key)
                    image_urls.append([url, image_depth[0], image_depth[1], box_num, row_num, tile_num, key])
            else:
                logging.warning(f"No image depth range for {key}")

    def _empty_image(image):
        return [rtx_data.s3_functions.generate_url(bucket_name, image), 0, IMAGE_MAX_DEPTH, None, None, None, image]

    # allowed types: 'box', 'row', 'row-masked', 'tile'
    if type == 'tile':
        for object_summary in my_bucket.objects.filter(Prefix=f'{rtx_vcs.settings.prefix_tile_images}/{s3_project_name}/{hole_id}'):
            _filter_depth(object_summary.key, type, image_urls, depth_range)
            # todo - be smarter or let user know why it is cropped. otherwise its just too slow / not performant.
            if max_tiles != 0 and len(image_urls) > max_tiles:
                break

        if len(image_urls) == 0:
            image_urls.append(_empty_image(rtx_vcs.settings.tiles_images_na))

    elif type == 'row':
        for object_summary in my_bucket.objects.filter(Prefix=f'{rtx_vcs.settings.row_images_prefix}/{s3_project_name}/{hole_id}'):
            _filter_depth(object_summary.key, type, image_urls, depth_range)
            if max_tiles != 0 and len(image_urls) > max_tiles:
                break

        if len(image_urls) == 0:
            image_urls.append(_empty_image(rtx_vcs.settings.row_images_na))

    elif type == 'row-masked':
        for object_summary in my_bucket.objects.filter(Prefix=f'{rtx_vcs.settings.row_masked_images_prefix}/{s3_project_name}/{hole_id}'):
            _filter_depth(object_summary.key, type, image_urls, depth_range)
            if max_tiles !=0 and len(image_urls) > max_tiles:
                break

        # row masked falls back to full rows
        if len(image_urls) == 0:
            for object_summary in my_bucket.objects.filter(Prefix=f'{rtx_vcs.settings.row_images_prefix}/{s3_project_name}/{hole_id}'):
                _filter_depth(object_summary.key, type, image_urls, depth_range)
                if max_tiles != 0 and len(image_urls) > max_tiles:
                    break

        if len(image_urls) == 0:
            image_urls.append(_empty_image(rtx_vcs.settings.row_images_na))
            
    elif type == 'imago':
        databricks_conn = appDatabricksConnector.get_instance()
        imago_shema = appImagoSchema.get_instance(databricks_conn)
        
        if not imago_shema.connection.is_connected: 
            imago_shema = appImagoSchema.get_instance(databricks_conn, True)
            
        image_df = imago_shema.getImagoCatalogData(
            project_code=project_code,
            hole_id=hole_id,
            depth_range=depth_range,
            limit=max_tiles,
            imagery_type=imago_imagery, 
            image_type=imago_type
        )
        #databricks_conn.close()
        if image_df.shape[0] == 0:
            image_urls.append(_empty_image(rtx_vcs.settings.box_images_na))
            image_df = None
        else:
            image_df['url'] = image_df['key'].apply(lambda x: rtx_data.s3_functions.generate_url(imago_bucket_name, x))        

    elif type == 'box':
        match data_source:
            case vcs_data_sources.goms:
                
                databricks_conn = appDatabricksConnector.get_instance()
                imago_shema = appImagoSchema.get_instance(databricks_conn)

                image_df = imago_shema.getImagoCatalogData(
                    project_code=project_code,
                    hole_id=hole_id,
                    depth_range=depth_range,
                    limit=max_tiles,
                )
                #databricks_conn.close()
                if image_df.shape[0] == 0:
                    image_urls.append(_empty_image(rtx_vcs.settings.box_images_na))
                    image_df = None
                else:
                    image_df['url'] = image_df['key'].apply(lambda x: rtx_data.s3_functions.generate_url(imago_bucket_name, x))
            case _:
                logging.info(f"Searching in {rtx_vcs.settings.box_images_prefix}/{s3_project_name}/{hole_id}... ")
                for object_summary in my_bucket.objects.filter(Prefix=f'{rtx_vcs.settings.box_images_prefix}/{s3_project_name}/{hole_id}'):
                    if "Downhole" not in object_summary.key:
                        _filter_depth(object_summary.key, type, image_urls, depth_range)
                
                if len(image_urls) == 0:
                    image_urls.append(_empty_image(rtx_vcs.settings.box_images_na))

    else:
        logging.error(f"Data request for core image url of unsupported type ({type})")

    if image_df is None:
        image_df = pandas.DataFrame(image_urls, columns=['url', 'start_depth', 'end_depth', 'box_num', 'row_num', 'tile_num','key'])
    else:
        # box type
        image_df['box_num'] = None # can we get this from Imago now?
        image_df['row_num'] = None
        image_df['tile_num'] = None
    try:
        image_df['box_num'] = image_df['box_num'].astype(int)
        image_df['row_num'] = image_df['row_num'].astype(int)
        image_df['tile_num'] = image_df['tile_num'].astype(int)
        image_df['start_depth'] = image_df['start_depth'].astype(float)
    except TypeError as te:
        # occurs for Nans
        pass

    image_df.sort_values(by=['start_depth', 'box_num', 'row_num', 'tile_num'], ascending=[True, True, True, True], inplace=True)

    return image_df


def is_overlap(range1, range2):
    return max(range1[0], range2[0]) <= min(range1[1], range2[1])


def get_core_image_depth_range(filename, type):
    """
    Regex for the supported file name types are in the function below.
    This function takes accepted regex and tokenises and then converts to depths.
    Not fully accurate for tiles yet, since their filename depths are for the row.
    """
    pattern, file_params = detect_image_file_pattern(filename, type)

    if pattern == 'unknown':
        logging.warning(f"Cannot detect pattern of filename: {filename}")
        return [None, None], None, None, None

    if type == 'box':
        return [file_params['depth_from'], file_params['depth_to']], file_params['box_num'], None, None

    try:
        tokens = re.split(r'[/_-]', filename)
        depth_from = None
        depth_to = None
        box_num = None
        row_num = None
        tile_num = None

        if pattern == 'nvcl':
            tile_num = None
            # we could change the format so its more consistent with the others.. but this will still work
            depth_to = float(tokens.pop().replace('.jpg', ''))
            depth_from = float(tokens.pop())
            row_num = tokens.pop()
            _ = tokens.pop() # 'row'
            box_num = tokens.pop()
            hole_id = tokens.pop()
        else:
            def _get_box_row(tokens, type):
                # use pop to take the tokens from the end of the filename (ignoring the prefixes)
                if type == 'tile':
                    tile_num = tokens.pop().split('.')[0]  # remove jpg
                    row_num = tokens.pop()
                else:
                    tile_num = None
                    row_num = tokens.pop().split('.')[0]  # remove jpg
                _ = tokens.pop()  # 'row'
                box_num = tokens.pop()
                _ = tokens.pop()  # 'box
                return box_num, row_num, tile_num

            if pattern == 'dr':
                box_num, row_num, tile_num = _get_box_row(tokens, type)
                depth_to = float(tokens.pop())

            if pattern == 'dr_wet':
                box_num, row_num, tile_num = _get_box_row(tokens, type)
                _ = tokens.pop()  # "Wet"
                depth_to = float(tokens.pop())

            if pattern == 'noboxrow':
                box_num, row_num, tile_num = None, None, None
                depth_to = float(tokens.pop().replace('.jpg', ''))

            depth_from = float(tokens.pop())
            unknown = tokens.pop()
            hole_id = tokens.pop()

        return [depth_from, depth_to], box_num, row_num, tile_num
    except ValueError as ve:
        # when filenames aren't proper format eg
        logging.warning(f"Issue tokenising {filename}: {ve}")
        return [None, None], None, None, None


def detect_image_file_pattern(filename, type):
    """
    Detect the image file pattern
    """
    if type == 'box':
        pattern_1 = r"(?:^|\/).*[A-Z0-9]+_(\d+(\.\d+)?)_(\d+(\.\d+)?)_Wet\.jpg$" # HOLEID_depthfrom_depthto_Wet.jpg eg raw-export/rtx-COMITA/COD-001/Core Boxes/Wet/COD-001_100.46_103.41_Wet.jpg

        pattern_2 = re.compile(
           r"(?:^|/).*(?P<hole_id>[^_]+)_(?P<tray>[^_]+)?_(?P<depth_from>\d+\.\d+)-(?P<depth_to>\d+\.\d+)_.*\.(?P<extension>jpg|JPG)"
        )
        
        match = re.match(pattern_1, filename)
        if match:
            file_params = {
                'holeid': None, #TBD
                'box_num': None,
                'row_num': None,
                'tile_num': None,
                'depth_from': float(match.group(1)), # group 2 is the optional decimal inside group 1
                'depth_to': float(match.group(3))
            }
            return 'box_depth_wet', file_params
        else:
            match = re.match(pattern_2, filename)
            if match:
                file_params = {
                    'holeid': match.group("hole_id"),
                    'box_num': None,
                    'row_num': None,
                    'tile_num': None,
                    'depth_from': float(match.group("depth_from")),
                    'depth_to': float(match.group("depth_to"))
                }
                return 'box', file_params
            else:
                return 'unknown', None

    else:
        pattern_dr = r"(?:^|\/).*[A-Z0-9]+_\d+(?:\+\d+)?_\d+\.\d+\_\d+\.\d+\-box-\d+-row-\d+\.jpg$"
        pattern_dr_tile = r"(?:^|\/).*[A-Z0-9]+_\d+(?:\+\d+)?_\d+\.\d+\_\d+\.\d+\-box-\d+-row-\d+\_\d+\.jpg$"
        pattern_dr_wet = r"(?:^|\/).*[A-Z0-9]+_\d+(?:\+\d+)?_\d+\.\d+\_\d+\.\d+\_Wet-box-\d+-row-\d+\.jpg$"
        pattern_dr_wet_tile = r"(?:^|\/).*[A-Z0-9]+_\d+(?:\+\d+)?_\d+\.\d+\_\d+\.\d+\_Wet-box-\d+-row-\d+\_\d+\.jpg$"
        pattern_noboxrow = r"(?:^|\/).*[A-Z0-9]+_\d+_\d+_\d+\.\d+_\d+\.\d+\.jpg$"
        pattern_nvcl = r"(?:^|\/).*[A-Z0-9]+_\d+_row_\d+_\d+(\.\d+)?_\d+(\.\d+)?\.jpg$"

        if re.match(pattern_dr, filename) or re.match(pattern_dr_tile, filename):
            p = 'dr'

        if re.match(pattern_dr_wet, filename) or re.match(pattern_dr_wet_tile, filename):
            p = 'dr_wet'

        if re.match(pattern_noboxrow, filename):
            p = 'noboxrow'

        if re.match(pattern_nvcl, filename):
            p = 'nvcl'

        return p, None

    return 'unknown', None


def get_image_tile_data_and_urls(project_code, hole_id, depth_range, max_tiles = 0):
    """
    Get the tile payloads for the given hole and depth range. 
    Returns all rows based on the filter if the limit is set to 0. 
    If the alias's collection does not have an index set up for the payload fields used in the filter conditions, 
    create the filter first using Lambda. 
    Read more here: https://github.com/rio-tinto/RTX-EDS-Virtual-Core-Shed-Cloud/blob/develop/Image%20Similarity%20AWS%20configuration%20and%20data%20flow.md. 
    
    """
    
    collection = rtx_vcs.settings.is_collection_alias
    _qClient = rtx_qdrant.getWebClient(host_adress=rtx_vcs.settings.qdrant_host)
    _collection_info = _qClient.get_collection(collection_name=collection)

    assert _collection_info.status == rtx_qdrant.models.CollectionStatus.GREEN

    project_hole = rtx_qdrant.models.Filter(
        must=[
            rtx_qdrant.models.FieldCondition(key="project_code", match=rtx_qdrant.models.MatchValue(value=project_code)),
            rtx_qdrant.models.FieldCondition(key="hole_id", match=rtx_qdrant.models.MatchValue(value=hole_id)),
            rtx_qdrant.models.FieldCondition(key="square_from", range=rtx_qdrant.models.Range(gte=depth_range[0])), # to >= lowest depth in range
            rtx_qdrant.models.FieldCondition(key="square_to", range=rtx_qdrant.models.Range(lte=depth_range[1])) # from <= highest depth in range
        ]
    )
    
    # Set the order by the order_by object to apply in scroll.
    # Please note, it seems there is a bug in the current version of the Qdrant API; order by does not work.
    # I'm going to leave it here and implement a different logic to sort by square_from
    # it is fixed in Qdrant v1.8 https://github.com/qdrant/qdrant-client/issues/490, we use Qdrant v1.3.1
    # order_by=rtx_qdrant.models.OrderBy(
    #     key="square_from",
    #     direction="asc",  # default is "asc"
    #     start_from=depth_range[0],  # start from this value
    # )
    
    if max_tiles == 0:
        max_tiles = _qClient.count(
            collection_name = collection,
            count_filter = project_hole
            ).count
    
    
    results = _qClient.scroll(collection_name = collection,
                                      scroll_filter = project_hole,
                                      with_vectors = False,
                                      #order_by = order_by,
                                      # number of filtered rows still can be 0, Qdrant does not like limit = 0  
                                      limit = 1 if max_tiles == 0 else max_tiles )

    tile_info = []
    if max_tiles != 0:
        records = results[0] 
        for record in records:
            tile_info.append(record.payload)
    
    # We need to remember to notify the user that for more accurate sorting, they should use the largest number in max_tiles.
    sorted_tile_info = sorted(tile_info, key=lambda x: x['square_from'])

    return sorted_tile_info


def get_project_image_tile_holes(project_code, hole_id, max_records = 0):
    """
    Get the tile payloads for the given hole and depth range. 
    Returns all rows based on the filter if the limit is set to 0. 
    If the alias's collection does not have an index set up for the payload fields used in the filter conditions, 
    create the filter first using Lambda. 
    Read more here: https://github.com/rio-tinto/RTX-EDS-Virtual-Core-Shed-Cloud/blob/develop/Image%20Similarity%20AWS%20configuration%20and%20data%20flow.md. 
    
    """
    
    collection = rtx_vcs.settings.is_collection_alias
    _qClient = rtx_qdrant.getWebClient(host_adress=rtx_vcs.settings.qdrant_host)
    _collection_info = _qClient.get_collection(collection_name=collection)

    assert _collection_info.status == rtx_qdrant.models.CollectionStatus.GREEN
    
    if project_code and hole_id:
        qdrant_filter = rtx_qdrant.models.Filter(
            must=[
                rtx_qdrant.models.FieldCondition(key="project_code", match=rtx_qdrant.models.MatchValue(value=project_code)),
                rtx_qdrant.models.FieldCondition(key="hole_id", match=rtx_qdrant.models.MatchValue(value=hole_id))
            ]
        )
    elif project_code:
        qdrant_filter = rtx_qdrant.models.Filter(
            must=[
                rtx_qdrant.models.FieldCondition(key="project_code", match=rtx_qdrant.models.MatchValue(value=project_code))
            ]
        )
    
    
    if max_records == 0:
        max_records = _qClient.count(
            collection_name = collection,
            count_filter = qdrant_filter
            ).count
    
    results = _qClient.scroll(collection_name = collection,
                                      scroll_filter = qdrant_filter,
                                      with_vectors = False,
                                      # number of filtered rows still can be 0, Qdrant does not like limit = 0  
                                      limit = 1 if max_records == 0 else max_records )

    payload_info = []
    if max_records != 0:
        records = results[0] 
        for record in records:
            payload_info.append(record.payload)

    return payload_info

# AKH put this functions, map_view_data_summary() load_geolocations()
# back to cover for the issues with connection to the database.
def map_view_data_summary():
    """
    Function to compute summary stats for Search the shed: Data in a Map view
    :return: dictionary of summary stats i.e. number of unique projects, no. of unique commodities, total number of drillholes and total number of downhole assays
    """

    df = load_geolocations()

    count_proj = df["projectcode"].nunique()
    count_commodities = df["commodity"].str.split(".").explode().nunique()
    count_drillholes = df["count_drillholes"].sum()  # Note: this include both RC and Diamon Drillholes
    count_downhole_assays = df["count_drillhole_assays"].sum()

    return [
        {"info": "Projects", "num": count_proj},
        {"info": "Commodities", "num": count_commodities},
        {"info": "Drillholes", "num": count_drillholes},
        {"info": "Downhole Assays", "num": count_downhole_assays},
    ]


def load_geolocations():
    """
    Function to load sample data from S3 for Search the Shed: Data in a Map view
    It contains Projects and thier centroid locations (extracted from RTX_GIS library and is based on acQuire or Global RTX  GOMS)
    Some manual rows and columns were also added for visualisation puposes.

    :return: project geolocations dataframe
    """
    df_key = f"s3://{rtx_vcs.settings.bucket_name}/{rtx_vcs.settings.prefix_demo_data}/{rtx_vcs.settings.project_geolocations}"
    df = rtx_data.s3_functions.read_csv_s3(df_key)
    df = df.rename(columns=str.lower)

    return df





def get_downhole_gpgd_data_columns(project_code, hole_id, data_source):
    plot_data = None
    mineral_data = None
    assay_data = None

    if data_source == vcs_data_sources.nvcl:
        nvcl_project_code = project_code
        nvcl_hole_id = hole_id
        gpgd_project_code = None
        gpgd_hole_id = None
    elif data_source == vcs_data_sources.gpgd:
        gpgd_project_code = project_code
        gpgd_hole_id = hole_id
        nvcl_project_code = None
        nvcl_hole_id = None
    else:
        raise KeyError(f"Data source not supported passed to get_downhole_gpgd_data: {data_source}")

    if project_code is not None and hole_id is not None:

        if data_source == vcs_data_sources.nvcl:
            link_df = rtx_vcs.app_db_data.get_hylogger_gpgd_link(nvcl_project_code=project_code, nvcl_hole_id=hole_id)
            if link_df.shape[0] > 0:
                gpgd_project_code = link_df["PROJECTCODE"].values[0]
                gpgd_hole_id = link_df["HOLEID"].values[0]
                logging.info(f'Linked NVCL: ({nvcl_project_code}, {nvcl_hole_id}) to GPGD: ({gpgd_project_code}, {gpgd_hole_id})')
            else:
                logging.info(f'Could NOT link NVCL: ({nvcl_project_code}, {nvcl_hole_id}) to GPGD')

        elif data_source == vcs_data_sources.gpgd:
            link_df = rtx_vcs.app_db_data.get_hylogger_gpgd_link(gpgd_project_code=project_code, gpgd_hole_id=hole_id)
            if link_df.shape[0] > 0:
                nvcl_project_code = link_df["NVCL_PROJECTCODE"].values[0]
                nvcl_hole_id = link_df["NVCL_HOLEID"].values[0]
                logging.info(f'Linked GPGD: ({gpgd_project_code}, {gpgd_hole_id}) to NVCL: ({nvcl_project_code}, {nvcl_hole_id})')
            else:
                logging.info(f'Could NOT link GPGD: ({gpgd_project_code}, {gpgd_hole_id}) to NVCL')

    else:
        # if only hole ID was selected:
        if data_source == vcs_data_sources.nvcl:
            # need to get the nvcl project code, then the gpgd pc/hi
            link_df = rtx_vcs.app_db_data.get_hylogger_gpgd_link(nvcl_hole_id=hole_id)

            if link_df.shape[0] > 0:
                nvcl_project_code = link_df["NVCL_PROJECTCODE"].values[0]
                # nvcl_hole_id = link_df["NVCL_HOLEID"].values[0]
                gpgd_project_code = link_df["PROJECTCODE"].values[0]
                gpgd_hole_id = link_df["HOLEID"].values[0]
                logging.info(f'Linked NVCL: ({nvcl_project_code}, {nvcl_hole_id}) to GPGD: ({gpgd_project_code}, {gpgd_hole_id})')
            else:
                logging.info(f'Could NOT link NVCL: (hole_id = {nvcl_hole_id}) to GPGD') # TODO - how can we then go and get the NVCL project id?

        elif data_source == vcs_data_sources.gpgd:
            # get the GPGD project code then send back to standadrd load data
            link_df = rtx_vcs.app_db_data.get_hylogger_gpgd_link(gpgd_hole_id=hole_id)

            if link_df.shape[0] > 0:
                nvcl_project_code = link_df["NVCL_PROJECTCODE"].values[0]
                nvcl_hole_id = link_df["NVCL_HOLEID"].values[0]
                gpgd_project_code = link_df["PROJECTCODE"].values[0]
                # gpgd_hole_id = link_df["HOLEID"].values[0]
                logging.info(f'Linked GPGD: ({gpgd_project_code}, {gpgd_hole_id}) to NVCL: ({nvcl_project_code}, {nvcl_hole_id})')
            else:
                logging.info(f'Could NOT link GPGD: (hole_id = {gpgd_hole_id}) to NVCL') # TODO - how can we then go and get the GPGD project id?

    # now get the mineral and assay data COLUMNS using the nvcl code for minerals, gpgd code for assays
    if nvcl_project_code is not None:
        mineral_data = rtx_vcs.app_db_data.get_plot_data_columns_NVCL(nvcl_project_code, nvcl_hole_id)
        # Quick fix while we wait
        try:
            assay_data = rtx_vcs.app_db_data.get_plot_data_columns_GPGD(nvcl_project_code, nvcl_hole_id)
        except:
            logging.warning(f'HBLOGGING: QUICK FIX UNTIL WE GET LINK UP AND RUNNING FOR GREENBUSHES::::Could not find GPGD match for ({nvcl_project_code}, {nvcl_hole_id}) from {data_source}. No assays can be returned.')
    else:
        logging.warning(f'Could not find NVCL match for ({project_code}, {hole_id}) from {data_source}. No minerals can be returned.')

    if gpgd_project_code is not None:
        assay_data = rtx_vcs.app_db_data.get_plot_data_columns_GPGD(gpgd_project_code, gpgd_hole_id)
    else:
        logging.warning(f'Could not find GPGD match for ({project_code}, {hole_id}) from {data_source}. No assays can be returned.')

    if nvcl_project_code is not None:# Quick fix while we wait
        try:
            assay_data = rtx_vcs.app_db_data.get_plot_data_columns_GPGD(nvcl_project_code, nvcl_hole_id)
        except:
            logging.warning(f'HBLOGGING: QUICK FIX UNTIL WE GET LINK UP AND RUNNING FOR GREENBUSHES::::Could not find GPGD match for ({nvcl_project_code}, {nvcl_hole_id}) from {data_source}. No assays can be returned.')

    if mineral_data is not None and assay_data is not None:
        plot_data = pandas.concat([mineral_data, assay_data])
    elif mineral_data is None and assay_data is not None:
        plot_data = assay_data
    elif assay_data is None and mineral_data is not None:
        plot_data = mineral_data
    # else nothing

    return plot_data, nvcl_project_code, nvcl_hole_id, gpgd_project_code, gpgd_hole_id



def get_variable_lists(data_columns_df):
    """ 
    Get the list of variables within a dataframe, and split into continuous or categorical types.
    
    The dataframe coming IN has to have form:    columns: 'vartype', 'variable'
    
    eg : 'vartype', 'variable'
         'Ag_ppb', 1
         'Cu_ppm', 1
         'Lith1', 0
    """
    default_continuous = rtx_vcs.settings.DEFAULT_CONTINUOUS_VAR
    types_cont = []
    if data_columns_df is not None:
        # best we can do is pick the first
        types_cont = numpy.unique(data_columns_df.loc[data_columns_df['vartype'] == 1, 'variable'].tolist())
        if default_continuous not in types_cont:
            if len(types_cont) > 0:
                default_continuous = types_cont[0]
            else:
                default_continuous = None

    default_categorical = rtx_vcs.settings.DEFAULT_CATEGORICAL_VAR
    types_cat = []
    if data_columns_df is not None:
        types_cat = numpy.unique(data_columns_df.loc[data_columns_df['vartype'] == 0, 'variable'].tolist())
        if default_categorical not in types_cat:
            if len(types_cat) > 0:
                default_categorical = types_cat[0]
            else:
                default_categorical = None

    return default_continuous, default_categorical, types_cont, types_cat


def get_plot_data_columns(project_code, hole_id, saved_hole=None, saved_data=None, data_source=vcs_data_sources.goms):
    """
    Used by various pages such as downhole and stats, to get the data associated with a hole in terms of which variables are available.
    
    1. Determine which hole data to load
    2. Load from memory if possible (if memory not empty and matches hole requested)
    3. Load columns from database if memory is empty
    4. Return project code if not already loaded (SPECIAL CASE FOR GPD/NVCL)
    5. Return the data columns and the matching project code (GPD/NVCL)
    
    Load data columns from the database, not the actual data. This is to populate the dropdowns with the available variables.
    Actual data loading will occur just before the plot is made.
    
    :param project_code - the project code (string)
    :param hole_id - the hole id (string)
    :param saved_hole - the hole_id that comes from the memory in dash
    :param saved_data - the dataframe as saved to dcc.store memory in dash
    :param data_source - the source of the data (GOMS, NVCL, GPGD) (enum from rtx_vcs.settings)
    
    # TODO this is returning more than just columns but also values and depths and such. Can reduce to save data/improve speed.
    """
    data = None
    
    if hole_id is not None:
        
        # # TODO reinstate when checking that data is saved correctly
        # if saved_hole == hole_id:
        #     # if the hole id matches the data stored in memory, then load it
        #     if saved_data is not None:
        #         try:
        #             data = pandas.DataFrame.from_dict(saved_data, orient='columns')
        #         # TODO try to understand what exceptions could be thrown and catch those specifically
        #         except Exception as e:
        #             logging.warning(f"Error loading from saved data: {e}")
        # # else continue - data remains None
        
        if data is None or data.shape[0] == 0:
            
            if data_source == vcs_data_sources.goms:
                goms_columns_df = rtx_vcs.app_db_data.get_plot_data_columns_GOMS(project_code, hole_id)
                # check if any libs exists, and if so return those columns also
                if rtx_vcs.coresights_db_data_dx.is_there_libs_for_this_hole(project_code, hole_id):
                    libs_cols_df = rtx_vcs.coresights_db_data_dx.get_columns_for_hole(project_code, hole_id, interval=10) 
                    # note that interval doesn't matter here - all the lumo.assay values we're using are derived products, just need to grab the available columns!
                    data = pandas.concat([goms_columns_df, libs_cols_df], ignore_index=True)
                else:
                    data = goms_columns_df
                
            elif data_source == vcs_data_sources.nvcl or data_source == vcs_data_sources.gpgd:
                data, nvcl_project_code, nvcl_hole_id, gpgd_project_code, gpgd_hole_id = rtx_vcs.data.get_downhole_gpgd_data_columns(project_code, hole_id, data_source)
                
                # we allow hole id to be selected without project code for GPGD/NVCL - if thats the case, be sure to return it since it was gathered above
                # this assumes if the data was loaded from memory that the project code is already set 
                if project_code is None:
                    if data_source == vcs_data_sources.gpgd:
                        project_code = gpgd_project_code
                    else:
                        project_code = nvcl_project_code

        # now that it is loaded (but check here in case something went wrong or there was no data to load)
        if data is not None and data.shape[0] > 0:
            data.reset_index(drop=True, inplace=True)
            # drop any columns that are all empty #TODO is this right if we are just after columns?
            data = data.dropna(axis='columns', thresh=1)
            data.reset_index(drop=True, inplace=True)
        
        return data, project_code
    
    else:
        # if hole ID is None, there is no data to load so return None for the columns.
        return None, project_code
    
    
    
def load_plot_data_from_db(project_code, hole_id, data_source, plot_variables, plot_intervals):
    """ 
    Load the actual data for `plot_variables` from the appropraite database for the project_code/hole_id.
    
    This data loading is very specific, as loading all possible plot_variables results in too large a dataframe.
    
    return: a dataframe for the project_code/hole_id/data_source with data columns for each of the requested plot_varibles
    """
    plotting_data = None
    
    # split based on data_source
    if data_source==vcs_data_sources.goms:
        plotting_data = rtx_vcs.app_db_data.get_plot_data_GOMS(project_code, hole_id, plot_variables)
        plotting_data['Interval'] = None
        
        libs_var = False
        for p in plot_variables:
            if 'LIBS' in p:
                libs_var = True
        if libs_var and rtx_vcs.coresights_db_data_dx.is_there_libs_for_this_hole(project_code, hole_id):
            logging.info(f"Found LIBS data for {project_code} {hole_id}")
            # split into mineral and assay variables
            libs_min = [p[5:] for p in plot_variables if 'LIBS' in p and not ('_ppm' in p or '_pct' in p or '_ppb' in p or '_1' in p)]
            libs_assay = [p[5:] for p in plot_variables if 'LIBS' in p and ('_ppm' in p or '_pct' in p or '_ppb' in p or '_1' in p)]
                # note we p[5:] to remove the 'LIBS_' prefix
                # note that only the _1 variables will be in the assay data
                # as the stoichiometric and regression derived values have restrictions on who can access.
                # leaving these in here so that we only have to change the query once restrictions are lifted. 

            if len(libs_min)>0:
                libs_df_min = rtx_vcs.coresights_db_data_dx.get_mineral_composites(project_code=project_code, hole_id=hole_id, interval=plot_intervals, mineral_list=libs_min) 
            else:
                libs_df_min = pandas.DataFrame().reindex(columns=plotting_data.columns)
            
            if len(libs_assay) > 0:
                libs_df_assay = rtx_vcs.coresights_db_data_dx.get_assay_composites(project_code=project_code, hole_id=hole_id, interval=plot_intervals, element_list=libs_assay)
            else:
                libs_df_assay = pandas.DataFrame().reindex(columns=plotting_data.columns)

            libs_df = pandas.concat([libs_df_min, libs_df_assay], ignore_index=True)

            plotting_data = pandas.concat([plotting_data, libs_df], ignore_index=True)

            plotting_data.sort_values(rtx_vcs.settings.MID_DEPTH, inplace=True)   
        
    elif data_source==vcs_data_sources.nvcl:
        plotting_data = rtx_vcs.app_db_data.get_plot_data_NVCL(project_code, hole_id, plot_variables)
        try:
            plotting_data_gpgd = rtx_vcs.app_db_data.get_plot_data_GPGD(project_code, hole_id, plot_variables)
            plotting_data = pandas.concat([plotting_data_gpgd, plotting_data], axis=0)
        except:
            print(f"HBLOGGING quick fix for public petrophysics")
            
    elif data_source==vcs_data_sources.gpgd:
        # Keep this for as long as we want to view hylogger and GPGD at the same time
        # Otherwise switch to the below:
        # plotting_data = rtx_vcs.app_db_data.get_plot_data_GPGD(project_code, hole_id, plot_variables)
        _, nvcl_project_code, nvcl_hole_id, _, _ = rtx_vcs.data.get_downhole_gpgd_data_columns(project_code, hole_id, data_source)
        plotting_data_gpgd = rtx_vcs.app_db_data.get_plot_data_GPGD(project_code, hole_id, plot_variables)
        plotting_data_nvcl = rtx_vcs.app_db_data.get_plot_data_NVCL(nvcl_project_code, nvcl_hole_id, plot_variables)
        plotting_data = pandas.concat([plotting_data_gpgd, plotting_data_nvcl], axis=0)

    if plotting_data is not None:
        # sort in order so that line plot can draw between points down the hole correctly
        plotting_data.sort_values(by=rtx_vcs.settings.MID_DEPTH, inplace=True)
    
    return plotting_data


def set_plot_colors(plot_data):
    _result = [{'label': 'None', 'value': 'None'}]
    if plot_data is not None:
        _, _, _, cat_list = rtx_vcs.data.get_variable_lists(plot_data)
        _result = _result + [{'label': i, 'value': i} for i in cat_list] # keep 'None' option
    return _result


def flatten(xs):
    """ 
    Flatten a list containing arbitrarily nested lists.
    Source: https://stackoverflow.com/a/4590652
    """
    res = []
    def loop(ys):
        for i in ys:
            if isinstance(i, list):
                loop(i)
            else:
                res.append(i)
    loop(xs)
    return res


# M4 DATA FUNCTIONS
def get_location(location_name):
    locations = [
        {'value': rtx_data.Extent.polygon_from_extent(rtx_locations.AUSTRALIA_WGS84), 'label': 'Australia'},
        {'value': rtx_data.Extent.polygon_from_extent(rtx_locations.FINLAND_WGS84), 'label': 'Finland'}
    ]
    for loc in locations:
        if loc['label'] == location_name:
            return loc['value']
    return rtx_data.Extent.polygon_from_extent(rtx_locations.WORLD_WGS84)


def location_filter(m4_df, location):
    """
    Filter the df based on location selected
    """
    if location is not None:
        poly = rtx_vcs.data.get_location(location)
        df = m4_df[m4_df['geometry'].within(poly)]
    else:
        df = m4_df
   
    return df


def search_oneliners(location_names:list):
    df = m4_df

    if location_names is None or location_names == []:
        # no filter for location
        df2 = df
    else:
        dfs = []
        for location in location_names:
            d = location_filter(df, location)
            dfs.append(d)
        df2 = pandas.concat(dfs)

    return df2

#m4 map view summary
def m4_map_view_summary(location):
    poly = rtx_vcs.data.get_location(location)
    df = m4_df[m4_df['geometry'].within(poly)]
    return len(df)

# TODO move this function to rtx_data.m4
def search_pixels(element, element_min, element_max, minerals, limit=None, locations=None, raw_sql=None, athena=False):
       
    if athena:
        m4_conn = rtx_data.m4.get_m4_athena_connection()
        table = f'"{rtx_aws.m4_data_catalogue}".bruker.rtx_brukercounts'
    else:
        m4_conn = appDatabricksConnector.get_instance()
        table = rtx_vcs.settings.DX_M4_COUNTS_TABLE
    
    if raw_sql is not None:
        query = f'SELECT * FROM {table} {raw_sql}'
    
    else:
        if limit is None:
            limit_query = ''
        else:
            limit_query = f'LIMIT {limit}'
            
        if minerals is not None and len(minerals) > 0:
            minerals_list = ','.join([f"'{m}'" for m in minerals])
            minerals_query = f"(mineralogy IN ({minerals_list}))"
        else:
            minerals_query = ''

        e_query = ''
        if element_max is not None:
            if element_min is not None:
                e_query = f'{element} >= {element_min} AND {element} <= {element_max}'
            else:
                e_query = f'{element} <= {element_max}'
        else:
            if element_min is not None:
                e_query = f'{element} >= {element_min}'
            # else pass
                              
        order_by = f' ORDER BY {element} ' if element is not None else ''

        if e_query == '' and minerals_query == '':
            logging.warning('No search criteria specified for pixels')
            return None

        query = f'SELECT * FROM {table} ' \
                f'WHERE {e_query} ' \
                f'{"AND" if (e_query != "" and minerals_query != "") else ""} ' \
                f'{minerals_query} '\
                f'{order_by} '\
                f'{limit_query}'
                
    # logging user queries may be useful to see what is of interest or diagnose errors.
    logging.info(query)
    
    # TODO parameters eg ":minerals" are not working giving error "mismatched input :"
    params = {
        'minerals': minerals,
        'element': element,
        'emin': element_min,
        'emax': element_max,
        'limit': limit
    }
    
    if athena:
        df = pandas.read_sql(query, m4_conn, params=params)
    else:
        df = m4_conn.execute_query(query, args=params)
    
    logging.info(f'Returned {df.shape[0]} rows')


    df.rename(columns={rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD: 'counts_checkid'}, inplace=True)
    
    # TODO - this is not being used and should be done differently via a join in SQL
    # if locations is not None and len(locations) > 0:
    #     logging.info(f"Filtering for {locations}")
    #     df_in_location = search_oneliners(locations)
    #     ids_in_location = df_in_location['counts_checkid'].unique().tolist()
    #     df = df[df['counts_checkid'].isin(ids_in_location)]
    
    df3 = pandas.merge(df, m4_df, on='counts_checkid', how='inner')
   
    return df3

def search_pixels_v4(
    element: str,
    element_min: Optional[Union[int, float]] = None,
    element_max: Optional[Union[int, float]] = None,
    minerals: Optional[List[str]] = None,
    limit: Optional[int] = None,
    locations: Optional[List[str]] = None,
    raw_sql: Optional[str] = None,
    athena: bool = False
) -> Optional[pandas.DataFrame]:
    """
    Search for pixels based on element concentration and mineralogy.
    """
    # Establish the connection and table name
    if athena:
        m4_conn = rtx_data.m4.get_m4_athena_connection()
        table = f'"{rtx_aws.m4_data_catalogue}".bruker.rtx_brukercounts'
    else:
        m4_conn = appDatabricksConnector.get_instance()
        table = rtx_vcs.settings.DX_M4_COUNTS_TABLE

    if raw_sql:
        query = f'SELECT * FROM {table} {raw_sql}'
        params = []
    else:
        conditions = []
        params = []

        # Validate element to prevent injection
        allowed_columns = {"fe_counts", "al_counts", "si_counts", "mn_counts"}  # example
        if element.lower() not in allowed_columns:
            raise ValueError("Invalid element name")

        # Element concentration
        if element_min is not None and element_max is not None:
            conditions.append(f"{element} BETWEEN ? AND ?")
            params.extend([element_min, element_max])
        elif element_min is not None:
            conditions.append(f"{element} >= ?")
            params.append(element_min)
        elif element_max is not None:
            conditions.append(f"{element} <= ?")
            params.append(element_max)

        # Minerals
        if minerals:
            placeholders = ', '.join(['?'] * len(minerals))
            conditions.append(f"mineralogy IN ({placeholders})")
            params.extend(minerals)

        if not conditions:
            logging.warning("No search criteria specified for pixels")
            return pandas.DataFrame()

        where_clause = " AND ".join(conditions)
        order_by_clause = f"ORDER BY {element}" if element else ""

        limit_clause = ""
        if limit is not None:
            try:
                limit = int(limit)
                limit_clause = "LIMIT ?"
                params.append(limit)
            except ValueError:
                raise ValueError("limit must be an integer")

        query = f"SELECT * FROM {table} WHERE {where_clause} {order_by_clause} {limit_clause}"

    # Log the constructed query
    logging.info(query)

    # Execute
    if athena:
        df = pandas.read_sql(query, m4_conn, params=params)
    else:
        df = m4_conn.execute_query(query, args=params)

    logging.info(f"Returned {df.shape[0]} rows")

    df.rename(columns={rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD: 'counts_checkid'}, inplace=True)
    df3 = pandas.merge(df, m4_df, on='counts_checkid', how='inner')

    return df3

def search_pixels_v3(
    element: str,
    element_min: Optional[Union[int, float]] = None,
    element_max: Optional[Union[int, float]] = None,
    minerals: Optional[List[str]] = None,
    limit: Optional[int] = None,
    locations: Optional[List[str]] = None,
    raw_sql: Optional[str] = None,
    athena: bool = False
) -> Optional[pandas.DataFrame]:
    """
    Search for pixels based on element concentration and mineralogy.

    Parameters:
    - element: The element to search for.
    - element_min: Minimum concentration of the element.
    - element_max: Maximum concentration of the element.
    - minerals: List of minerals to filter by.
    - limit: Maximum number of records to return.
    - locations: List of locations to filter by.
    - raw_sql: Raw SQL query to execute.
    - athena: Flag to determine the connection type.

    Returns:
    - A pandas DataFrame containing the search results or None if no criteria are specified.
    """
    # Establish the connection and table name based on the 'athena' flag
    if athena:
        m4_conn = rtx_data.m4.get_m4_athena_connection()
        table = f'"{rtx_aws.m4_data_catalogue}".bruker.rtx_brukercounts'
    else:
        m4_conn = appDatabricksConnector.get_instance()
        table = rtx_vcs.settings.DX_M4_COUNTS_TABLE

    # Construct the query
    params = {}
    if raw_sql:
        query = f'SELECT * FROM {table} {raw_sql}'
    else:
        conditions = []

        # Element concentration conditions
        if element_min is not None and element_max is not None:
            conditions.append(f'{element} BETWEEN :element_min AND :element_max')
            params['element_min'] = element_min
            params['element_max'] = element_max
        elif element_min is not None:
            conditions.append(f'{element} >= :element_min')
            params['element_min'] = element_min
        elif element_max is not None:
            conditions.append(f'{element} <= :element_max')
            params['element_max'] = element_max

        # Mineralogy conditions
        if minerals:
            minerals_placeholders = ', '.join(f':mineral_{i}' for i in range(len(minerals)))
            conditions.append(f'mineralogy IN ({minerals_placeholders})')
            for i, mineral in enumerate(minerals):
                params[f'mineral_{i}'] = mineral

        # Combine conditions
        if not conditions:
            logging.warning('No search criteria specified for pixels')
            return pandas.DataFrame()

        where_clause = ' AND '.join(conditions)
        order_by_clause = f'ORDER BY {element}' if element else ''
        
        if limit is not None:
            try:
                limit = int(limit)
            except ValueError:
                raise ValueError("limit must be an integer")

        
        limit_clause = 'LIMIT :limit' if limit else ''
    
        if limit:
            params['limit'] = limit

        query = f'SELECT * FROM {table} WHERE {where_clause} {order_by_clause} {limit_clause}'

    # Log the constructed query
    logging.info(query)

    # Execute the query
    if athena:
        df = pandas.read_sql(query, m4_conn, params=params)
    else:
        df = m4_conn.execute_query(query, args=params)

    logging.info(f'Returned {df.shape[0]} rows')

    # Rename the 'counts_checkid' column
    df.rename(columns={rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD: 'counts_checkid'}, inplace=True)

    # Merge with m4_df on 'counts_checkid'
    df3 = pandas.merge(df, m4_df, on='counts_checkid', how='inner')

    return df3

def search_pixels_v2(
    element: str,
    element_min: Optional[Union[int, float]] = None,
    element_max: Optional[Union[int, float]] = None,
    minerals: Optional[List[str]] = None,
    limit: Optional[int] = None,
    locations: Optional[List[str]] = None,
    raw_sql: Optional[str] = None,
    athena: bool = False
) -> Optional[pandas.DataFrame]:
    """
    Search for pixels based on element concentration and mineralogy.
    """
    error_message = None
    
    if athena:
        return search_pixels(element, element_min, element_max, minerals, limit, locations, raw_sql, athena), error_message
    else:
        # Databricks: use Spark DataFrame filtering
        m4_conn = appDatabricksConnector.get_instance()
        spark = m4_conn.session

        df = spark.table(rtx_vcs.settings.DX_M4_COUNTS_SEARCH_TABLE)

        # Apply filters
        if element:
            if element_min:
                df = df.filter(df[element] >= float(element_min))
            if element_max:
                df = df.filter(df[element] <= float(element_max))
        
        if minerals:
            df = df.filter(df["mineralogy"].isin(minerals))
            
        if locations:
            df = spark_filter_by_location(df, locations)
            
        if raw_sql:
            df = df.filter(raw_sql)
        
        if element:
            df = df.orderBy(element)
        
        if limit:
            df = df.limit(int(limit))
            
        try:            
            pixel_df  = df.toPandas()
        except Exception as e:
            error_message = e
            logging.error(f"Error loading from M4 counts data from Databricks: {e}")
            
            
    return pixel_df, error_message

def search_pixels_v2_0(
    element: str,
    element_min: Optional[Union[int, float]] = None,
    element_max: Optional[Union[int, float]] = None,
    minerals: Optional[List[str]] = None,
    limit: Optional[int] = None,
    locations: Optional[List[str]] = None,
    raw_sql: Optional[str] = None,
    athena: bool = False
) -> Optional[pandas.DataFrame]:
    """
    Search for pixels based on element concentration and mineralogy.
    """
    error_message = None
    
    if athena:
        return search_pixels(element, element_min, element_max, minerals, limit, locations, raw_sql, athena), error_message
    else:
        # Databricks: use Spark DataFrame filtering
        m4_conn = appDatabricksConnector.get_instance()
        spark = m4_conn.session

        df = spark.table(rtx_vcs.settings.DX_M4_COUNTS_SEARCH_TABLE)

        # Apply filters
        if element:
            if element_min:
                df = df.filter(df[element] >= float(element_min))
            if element_max:
                df = df.filter(df[element] <= float(element_max))
        
        if minerals:
            df = df.filter(df["mineralogy"].isin(minerals))
            
        if locations:
            df = spark_filter_by_location(df, locations)
            
        if raw_sql:
            df = df.filter(raw_sql)
        
        if element:
            df = df.orderBy(element)
        
        if limit:
            df = df.limit(int(limit))
            
        pixel_df  = df.toPandas()
        pixel_df.rename(columns={rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD: 'counts_checkid'}, inplace=True)    
        
        merged_df = pandas.DataFrame()
        try:            
            pixel_df  = df.toPandas()
            pixel_df.rename(columns={rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD: 'counts_checkid'}, inplace=True)
            
            
            
            if locations:
                dfs = [location_filter(m4_df, loc) for loc in locations]
                locations_df = pandas.concat(dfs, ignore_index=True)
                merged_df = pandas.merge(pixel_df, locations_df, on='counts_checkid', how='inner')
            else:
                merged_df = pandas.merge(pixel_df, m4_df, on='counts_checkid', how='inner')
        except Exception as e:
            error_message = e
            logging.error(f"Error loading from M4 counts data from Databricks: {e}")
            
            
    return merged_df, error_message

    


# TODO move this function to rtx_data.m4
def get_m4_data(df, sample_filename=None, unique_id=None, variables=None, athena=False, *args, **kwargs):
    
    if sample_filename is None and unique_id is not None:
        sample_row = m4_df.loc[m4_df[UNIQUE_ID_FIELD] == unique_id]
        sample_filename = sample_row['counts_checkid'].values[0] # m4df['counts_checkid'] = counts_df['checkid'] != m4df['checkid']
    else:
        pass
        # hope that sample_filename is what you really want :D 
    
    variables = [rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD] if variables is None else variables 
    if rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD not in variables:
        variables.append(rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD)
    variables.append(MINERALOGY)
    
    refined_variables = [v for v in variables if v is not None and v != 'None']
    if df is not None:
        reduced_variables = [v for v in refined_variables if v not in df.columns]
        already_loaded = df.columns
    else:
        reduced_variables = refined_variables
        already_loaded = None
        
    # ['sb_counts', 'ta_counts', 'x', 'y', 'mineralogy', 'ta_counts', 'variable', 'value', 'mid_depth', 'sampleid']
        
    if len(reduced_variables) > 0: # this means we want at least one new variable loaded
        # load/reload, inlcuding all previously loaded data
        if already_loaded is not None:
            for a in already_loaded:
                refined_variables.append(a)
        refined_variables = [v for v in refined_variables if v not in ['variable', 'value', rtx_vcs.settings.MID_DEPTH, 'sampleid', 'x', 'y', 'hovertext']]
        refined_variables = list(set(refined_variables)) # remove dupes
        
        if athena:
        
            logging.info(f"Loading M4 Counts from Athena for checkid = {sample_filename}, variables = {refined_variables}")
            df = rtx_data.m4.load_m4_data_athena(sample_filename, refined_variables)
        else: #DX

            conn = appDatabricksConnector.get_instance()

            if len(variables) == 2: #ie nothing more than checkid and mineralogy, which are always added
                logging.info(f"Loading M4 Counts from DX for checkid = {sample_filename}, variables = *")
                query = f'SELECT * FROM {rtx_vcs.settings.DX_M4_COUNTS_TABLE} WHERE {rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD} = "{sample_filename}"'
            else:
                vars = refined_variables
                vars.append('x')
                vars.append('y')
                variables_sql = ', '.join(vars)
                
                logging.info(f"Loading M4 Counts from DX, for additional variables, for {rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD} = {sample_filename}, variables = {vars}")
                
                query = f"SELECT {variables_sql} FROM {rtx_vcs.settings.DX_M4_COUNTS_TABLE} WHERE {rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD} = '{sample_filename}'"

            logging.info(query)
            df = conn.execute_query(query) 
            # params = {rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD: sample_filename}
            # TODO add args=params
            
    # else nothing to load - just return df as is  
    
    return df, sample_filename


def pivot_m4_data_for_stats(df):
    
    def try_convert(value):
        try:
            value = float(value)
        except:
            value = None
        return value

    # pivot the data to support the format required for stats views
    # maybe later it can be diffrent depeer in the code but for now ths will work..
    melted_df = pandas.melt(df, var_name='variable', value_name='value', id_vars=['x', 'y', rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD])
    
    melted_df['c_value'] = melted_df['value'].where((melted_df['variable'] == MINERALOGY) | (melted_df['variable'] == 'mineralogy_raw'))
    
    melted_df['value'] = melted_df['value'].apply(lambda x: try_convert(x))
    
    melted_df[rtx_vcs.settings.MID_DEPTH] = melted_df['x'] + 10000*melted_df['y'] # this is a hack mixing x and y, dont think it matters since  the stats are non-spatial
    melted_df['sampleid'] = melted_df[rtx_vcs.settings.M4_COUNTS_CHECKID_FIELD]
    melted_df['Interval'] = 1 # for cross plots
    
    return melted_df


def get_plot_data_columns_m4(athena=False, *args, **kwargs):
    
    global M4_PLOT_DATA_COLS
    
    if M4_PLOT_DATA_COLS is None:
        if athena:
            query = f'SELECT * FROM "{rtx_aws.m4_data_catalogue}"."bruker"."rtx_brukercounts" LIMIT 1'
            con = rtx_data.m4.get_m4_athena_connection()
            df = pandas.read_sql(query, con)
            
        else: # DX
            query = f'SELECT * from {rtx_vcs.settings.DX_M4_COUNTS_TABLE} LIMIT 1'
            conn = appDatabricksConnector.get_instance()
            df = conn.execute_query(query)
            
        variable_array = []
        for column in df.columns:
            if 'counts' in column:
                variable_array.append([column, 1])
            if column in ['x', 'y']:
                variable_array.append([column, 1])
            if column in [MINERALOGY, 'mineralogy_raw']:
                variable_array.append([column, 0])
        M4_PLOT_DATA_COLS = pandas.DataFrame(variable_array, columns=['variable', 'vartype'])
        
        # return '' as well to conform to the function contract to use in plot_stats
        return M4_PLOT_DATA_COLS, ''
    else:
        return M4_PLOT_DATA_COLS, ''


