__copyright__ = (
    "Copyright Rio Tinto Exploration Pty Ltd (a Rio Tinto Group company), 2023"
)

# This file contains all the functions to get data from the backend VCS in the format required for the front end of VCS

import pandas
import pandas as pd
from sqlalchemy import text
import logging
import shapely
import geopandas
from typing import Optional

import rtx_config.rtx_aws as rtx_aws
import rtx_dx.dx_databricks

import rtx_vcs.settings
import rtx_vcs.data
import rtx_vcs.desurvey
from rtx_vcs.settings import data_sources as vcs_data_sources
import rtx_vcs.databricks_data

from rtx_vcs.app_db_connectors import appPostgresConnector, appDatabricksConnector
import rtx_vcs.app_db_cached_data




def get_rtx_vcs_app_data_session():
    """
    initialise data base session for rtx-vcs-app-data database
    """
    try:
        appDbPostgresConnector = appPostgresConnector.get_instance()
        return appDbPostgresConnector.session
    except Exception as ex:
        logging.exception(ex)
        raise

def _convert_df_to_gdf(df):
    """
    Convert a pandas dataframe into a geodataframe. Converts WKT strings into geometry objects. Handles missing data.
    """
    # we cant use 'apply' to modify the dataframe in one go, because some geometries are not filled, ie the holes have no collar.
    # so we do it row by row instead.
    if 'geometry' not in df.columns:
        df['geometry'] = None

    for ridx, row in df.iterrows():
        try:
            df.at[ridx, 'geometry'] = shapely.wkt.loads(row['geometry'])
        except TypeError as te:
            try:
                df.at[ridx, 'geometry'] = shapely.geometry.Point(row['WGS84_WORLD_LL_Calc_X'], row['WGS84_WORLD_LL_Calc_Y'])
            except:
                logging.warning(f"There are empty collar geometries.")
                df.at[ridx, 'geometry'] = None

    # see more details on missing and empty geometries in geopandas
    # https://geopandas.org/en/stable/docs/user_guide/missing_empty.html

    return geopandas.GeoDataFrame(data=df, geometry='geometry')


def get_project_page_projects() -> pandas.DataFrame:
    """
    Used by the Project page.
    Gets the list of projects - project_code and name - from the join of collar and project location GOMS data
    """
    _aSql = text('SELECT project, projectcode FROM vcs_app.v_projects_drillhole_collar ORDER BY projectcode')
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql)


def get_all_projectcodes(data_source=vcs_data_sources.goms) -> pandas.DataFrame:
    """
    Used across pages. Get the full list of projects.

    :param data_source: defines which data source to get the list of projects from (goms, gpgd, hylogger/nvcl - see rtx_vcs/settings.py for options)
    """
    postgres_connector = appPostgresConnector.get_instance()
    
    if data_source == vcs_data_sources.goms:
        _aSql = text('SELECT projectcode as "PROJECTCODE" FROM vcs_app.v_project_v2 ORDER BY projectcode')

    elif data_source == vcs_data_sources.gpgd:
        _aSql = text('''SELECT gpg_projectid as "PROJECTCODE"
                        FROM hylogger.v_hylogger_data_inventory 
                        WHERE gpg_assays_count > 0
                        ORDER BY gpg_projectid''')

    elif data_source == vcs_data_sources.nvcl:
        _aSql = text('''SELECT hl_project as "PROJECTCODE"
                        FROM hylogger.v_hylogger_data_inventory 
                        WHERE hl_vcs_count > 0 
                        ORDER BY hl_project''')

    return postgres_connector.execute_query(_aSql)


# hole id collars for the search page
def get_holeID_collars(holeids_list) -> geopandas.GeoDataFrame:
    """
    Fetch collar data for specified hole IDs and return as a GeoDataFrame.
    """
    postgres_connector = appPostgresConnector.get_instance()

    # Return an empty GeoDataFrame if holeids_list is empty or None
    if not holeids_list:
        return geopandas.GeoDataFrame()

    # Query the database
    _aSql = text('''
        SELECT 
            coalesce(wgs84_world_ll_calc_x, 0) AS "WGS84_WORLD_LL_Calc_X", 
            coalesce(wgs84_world_ll_calc_y, 0) AS "WGS84_WORLD_LL_Calc_Y", 
            holeid AS "HOLEID", 
            projectcode AS "PROJECTCODE", 
            startdate, 
            enddate,
            ST_SetSRID(ST_MakePoint(wgs84_world_ll_calc_x, wgs84_world_ll_calc_y), 4326) AS geometry 
        FROM 
            global_goms_rtx_data.drillhole_collar 
        WHERE 
            wgs84_world_ll_calc_x IS NOT NULL 
            AND wgs84_world_ll_calc_y IS NOT NULL                         
            AND holeid IN :holeids
       
    ''')

    gdf = geopandas.read_postgis( _aSql, postgres_connector.alchemy_engine, params={'holeids': holeids_list}, geom_col='geometry' )
    
    gdf = gdf.set_index('HOLEID').reindex(holeids_list).reset_index()
    
    return gdf




def get_project_collars(project_code: str, data_source=vcs_data_sources.goms) -> geopandas.GeoDataFrame:
    """
    # TODO Update the data in vsc_app so we can use that db instead of direct to goms (?)
    Used by the Project page, and anywhere a map of all collars in the project is shown.
    Get the collars of all drill holes in the project, for plotting on the map.
    @param project_code: the project code of the project (as per GOMS)
    @param data_source: the data source to interrogate
    @return a geodataframe of the drillhole collars: project_code, hole_id, collar location (lat, lon and a point geometry type)
    """
    # monitor database calls via logging
    logging.debug(f"Requested project page collar information for {project_code} (app_db_data.get_project_page_collar)")
    gpgd_project_code = None
    postgres_connector = appPostgresConnector.get_instance()

    if project_code is not None:

        if data_source == vcs_data_sources.goms:
            _aSql = text('''
                         SELECT 
                            coalesce(wgs84_world_ll_calc_x, 0) AS "WGS84_WORLD_LL_Calc_X", 
                            coalesce(wgs84_world_ll_calc_y, 0) AS "WGS84_WORLD_LL_Calc_Y", 
                            holeid AS "HOLEID", 
                            projectcode AS "PROJECTCODE", 
                            startdate, 
                            enddate,
                            ST_SetSRID(ST_MakePoint(wgs84_world_ll_calc_x, wgs84_world_ll_calc_y), 4326) AS geometry 
                        FROM 
                            global_goms_rtx_data.drillhole_collar 
                        WHERE 
                            wgs84_world_ll_calc_x is not null 
                            and wgs84_world_ll_calc_y is not null                         
                            and projectcode =:projectcode
                            ''')

            gdf = geopandas.read_postgis(_aSql, postgres_connector.alchemy_engine, params={'projectcode': project_code}, geom_col='geometry')
            return gdf

        elif data_source == vcs_data_sources.nvcl:
            if data_source == vcs_data_sources.nvcl:
                link_df = get_hylogger_gpgd_link(nvcl_project_code=project_code)
                if link_df is not None and link_df.shape[0] > 0:
                    gpgd_project_code = link_df["PROJECTCODE"].values[0]

        elif data_source == vcs_data_sources.gpgd:
            gpgd_project_code = project_code

        if data_source == vcs_data_sources.gpgd or gpgd_project_code is not None:
            print(f"Getting collars for {gpgd_project_code}")
            _aSql = text('''
                         SELECT 
                            coalesce(wgs84_world_ll_calc_x,0) AS "WGS84_WORLD_LL_Calc_X", 
                            coalesce(wgs84_world_ll_calc_y,0) AS "WGS84_WORLD_LL_Calc_Y", 
                            holeid AS "HOLEID", 
                            projectcode AS "PROJECTCODE"
                            ST_SetSRID(ST_MakePoint(wgs84_world_ll_calc_x, wgs84_world_ll_calc_y), 4326) AS geometry 
                        FROM 
                            hylogger.gpd_collas 
                        WHERE
                            wgs84_world_ll_calc_x is not null 
                            and wgs84_world_ll_calc_y is not null
                            and projectcode =:projectcode
                            ''')
            gdf = geopandas.read_postgis(_aSql, postgres_connector.alchemy_engine, params={'projectcode': project_code}, geom_col='geometry')
            logging.debug(f"Converting df for project code {gpgd_project_code} to geodataframe...")
            return gdf
            # else cant get collars
    else:
        # dont support this if no project code is provided
        return None


def get_project_holeids(project_code: str = None, data_source=vcs_data_sources.goms) -> pandas.DataFrame:
    """
    Get all the holeids in the project (or all holeids available).
    :param project_code the project code. If None, return all holeIDs in the data_source.
    :param data_source the data source - ie goms, gpgd or hylogger
    :returns a dataframe of HOLEID and PROJECTCODE, ordered alphabetically by projectcode, then holeid
    """
    if data_source == vcs_data_sources.goms:
        if project_code is not None:
            _aSql = text('SELECT projectcode as "PROJECTCODE", holeid AS "HOLEID" FROM vcs_app.v_project_holeid WHERE projectcode =:projectcode ORDER BY holeid')
        else:
            _aSql = text('SELECT projectcode as "PROJECTCODE", holeid AS "HOLEID" FROM vcs_app.v_project_holeid ORDER BY holeid')

    elif data_source == vcs_data_sources.gpgd:
        if project_code is not None:
            _aSql = text('''SELECT 
                                gpg_projectid as "PROJECTCODE",
                                gpg_holeid as "HOLEID"
                            FROM hylogger.v_hylogger_data_inventory 
                            WHERE gpg_assays_count > 0 AND gpg_projectid =:projectcode
                            ORDER BY gpg_holeid''')
        else:
            _aSql = text('''SELECT 
                                gpg_projectid as "PROJECTCODE",
                                gpg_holeid as "HOLEID"
                            FROM hylogger.v_hylogger_data_inventory 
                            WHERE gpg_assays_count > 0
                            GROUP BY gpg_projectid, gpg_holeid
                            ORDER BY gpg_projectid, gpg_holeid''')

    elif data_source == vcs_data_sources.nvcl:
        if project_code is not None:
            # TODO - consider in future if we want to support both NVCL HOLEID and GPGD HOLE ID in the return dataframe as well (for display to user)
            _aSql = text('''SELECT 
                                hl_project AS "PROJECTCODE",
                                hl_hole_id AS "HOLEID"
                            FROM hylogger.v_hylogger_data_inventory
                            WHERE hl_vcs_count > 0 AND hl_project =:projectcode
                            ORDER BY hl_hole_id''')
        else:
            _aSql = text('''SELECT 
                                hl_project AS "PROJECTCODE",
                                hl_hole_id AS "HOLEID"
                            FROM hylogger.v_hylogger_data_inventory 
                            WHERE hl_vcs_count > 0 
                            GROUP BY hl_project, hl_hole_id
                            ORDER BY hl_project, hl_hole_id''')
            # we will assume this returns the same values as the old query below.
            # this is tested in notebooks/EDS-398-test-db-queries.ipynb against the dev db - TODO test against beta db
            # text('SELECT project, hole_id FROM hylogger.minerals_data_inventory where db_count > 0 GROUP BY project, hole_id')

    # they all use the same db connection
    postgres_connector = appPostgresConnector.get_instance()
    # trying to fix slow query on the firts select
    return postgres_connector.execute_query(_aSql, params={'projectcode': project_code})


def get_project_assay_df(project_code, element):
    """
    Get the minimal data to display useful information on the project page. Will likely grow over time...

    @param project_code: The project code of interest
    @return a dataframe ...
    """
    # lets get all the maximum copper values for each drill hole in the project
    _aSql = text(f'''
    WITH MaxPerHole AS (
    SELECT 
        holeid,
        "{element}",
        ROW_NUMBER() OVER (PARTITION BY holeid ORDER BY "{element}" DESC) AS rn
    FROM 
        vcs_app.v_assay_app
    WHERE 
        projectcode =:projectcode and "{element}" is not NULL
)
SELECT 
    holeid, "{element}"
FROM 
    MaxPerHole
    where rn = 1''')
    postgres_connector = appPostgresConnector.get_instance()

    return postgres_connector.execute_query(_aSql, params={'projectcode': project_code})

def get_hole_assay_df(hole_id: str, project_code: str) -> pandas.DataFrame:
    # becouse emty dataset better than None
    if project_code is None:
        project_code = ''

    # becouse emty dataset better than None
    if hole_id is None:
        hole_id = ''

    _aSql = text(
        f"""select * from vcs_app.v_assay_app 
            where
            projectcode =:projectcode
            and holeid =:holeid 
            order by "MID_DEPTH" """
    )

    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector(_aSql, params={'projectcode': project_code, 'holeid': hole_id})

def get_hylogger_gpgd_link(nvcl_project_code=None, nvcl_hole_id=None, gpgd_project_code=None, gpgd_hole_id=None):
    params = None
    # preferentially look for gpgd hole id
    if nvcl_project_code is not None and nvcl_hole_id is not None:
        _aSql = text('''SELECT
                            hylogger_file_projectid as "NVCL_PROJECTCODE",
                            hylogger_file_holeid as "NVCL_HOLEID",
                            gpg_projectid as "PROJECTCODE",
                            gpg_holeid as "HOLEID"
                        FROM 
                            hylogger.hylogger_to_gpd_ids
                        WHERE
                            hylogger_file_projectid =:nvcl_projectcode
                            AND
                            hylogger_file_holeid =:nvcl_holeid''')
        params = {'nvcl_projectcode': nvcl_project_code, 'nvcl_holeid': nvcl_hole_id}
    elif nvcl_project_code is not None and nvcl_hole_id is None:
        _aSql = text('''SELECT
                            hylogger_file_projectid as "NVCL_PROJECTCODE",
                            gpg_projectid as "PROJECTCODE"
                        FROM 
                            hylogger.hylogger_to_gpd_ids
                        WHERE
                            hylogger_file_projectid =:nvcl_projectcode
                            ''')
        params = {'nvcl_projectcode': nvcl_project_code}
    elif nvcl_project_code is None and nvcl_hole_id is not None:
        _aSql = text('''SELECT
                            hylogger_file_projectid as "NVCL_PROJECTCODE",
                            hylogger_file_holeid as "NVCL_HOLEID",
                            gpg_projectid as "PROJECTCODE",
                            gpg_holeid as "HOLEID"
                        FROM 
                            hylogger.hylogger_to_gpd_ids
                        WHERE
                            hylogger_file_holeid =:nvcl_holeid
                            ''')
        params = {'nvcl_holeid': nvcl_hole_id}
    elif gpgd_project_code is not None and gpgd_hole_id is not None:
        _aSql = text('''SELECT
                            hylogger_file_projectid as "NVCL_PROJECTCODE",
                            hylogger_file_holeid as "NVCL_HOLEID",
                            gpg_projectid as "PROJECTCODE",
                            gpg_holeid as "HOLEID"
                        FROM 
                            hylogger.hylogger_to_gpd_ids
                        WHERE
                            gpg_projectid =:gpgd_projectcode
                            AND
                            gpg_holeid =:gpgd_holeid''')
        params = {'gpgd_projectcode': gpgd_project_code, 'gpgd_holeid': gpgd_hole_id}
    elif gpgd_project_code is None and gpgd_hole_id is not None:
        _aSql = text('''SELECT
                            hylogger_file_projectid as "NVCL_PROJECTCODE",
                            hylogger_file_holeid as "NVCL_HOLEID",
                            gpg_projectid as "PROJECTCODE",
                            gpg_holeid as "HOLEID"
                        FROM 
                            hylogger.hylogger_to_gpd_ids
                        WHERE
                            gpg_holeid =:gpgd_holeid''')
        params = {'gpgd_holeid': gpgd_hole_id}
    # dont support GPGD project code without hole id - not a need for this
    if params is not None:
        postgres_connector = appPostgresConnector.get_instance()
        # return the dataframe that links hylogger/nvclo and gpgd ids
        return postgres_connector.execute_query(_aSql, params=params)


def get_assays(project_code: str, hole_id: str):
    """
    Get the a list of columns names for a dataset (hylogger or gpd)
    This excludes columns that are all NaNs.
    the GPGD projectcode/holeid must be provided
    """
    _gpgd_sql = text(f'''SELECT *,
                        "sampfrom" AS "{rtx_vcs.settings.FROM_DEPTH}", 
                        "sampto" AS "{rtx_vcs.settings.TO_DEPTH}", 
                        "projectcode" AS "PROJECTCODE", 
                        "holeid" AS "HOLEID"
                    FROM 
                        hylogger.get_project_hole_assay_plot_values(:projectcode, :holeid)
                    ORDER BY "holeid", "sampfrom"
    ''')

    # get the assays
    postgres_connector = appPostgresConnector.get_instance()
    df = postgres_connector.execute_query(_gpgd_sql, params={'projectcode': project_code, 'holeid': hole_id})

    df = rtx_vcs.data.middepth(df, depth_from=rtx_vcs.settings.FROM_DEPTH, depth_to=rtx_vcs.settings.TO_DEPTH, depth_mid=rtx_vcs.settings.MID_DEPTH)
    return df


def get_minerals(project_code: str, hole_id: str, data_source=vcs_data_sources.nvcl) -> pandas.DataFrame:
    """
    Get the mineral data (ie percentages of each mineral) from the database source.

    :param project_code the project code
    :param hole_id the hole id
    :param data_source the source of the data ie that matches the project_code/hole_id combo (eg hylogger/nvcl)
    :returns a dataframe that is still "normalised" and requires a pivot to be truly useful to the app
    TODO - pivot via SQL?
    TODO - params for the names possible?
    TODO - add support for getting minerals via the GPGD hole id
    TODO - add support for getting LIBS mineralogy for GOMS hole ids
    """
    if (data_source == vcs_data_sources.nvcl or data_source == vcs_data_sources.gpgd) and (project_code is not None and hole_id is not None):
        _aSql = text(f"""
                     SELECT 
                        "from" AS "{rtx_vcs.settings.FROM_DEPTH}", 
                        "to" AS "{rtx_vcs.settings.TO_DEPTH}", 
                        "mineral", 
                        "value", 
                        "project" AS "PROJECTCODE", 
                        "hole_id" AS "HOLEID"
                    FROM 
                        hylogger.get_project_hole_plot_values(:projectcode, :holeid)
                    ORDER BY
                        mineral
                     """)

        postgres_connector = appPostgresConnector.get_instance()
        df = postgres_connector.execute_query(_aSql, params={'projectcode': project_code, 'holeid': hole_id})
        df.set_index([rtx_vcs.settings.FROM_DEPTH, rtx_vcs.settings.TO_DEPTH, 'mineral', 'PROJECTCODE', 'HOLEID'], inplace=True)
        df = df.unstack('mineral').droplevel(None, axis=1).reset_index()
        df = rtx_vcs.data.middepth(df, depth_from=rtx_vcs.settings.FROM_DEPTH, depth_to=rtx_vcs.settings.TO_DEPTH, depth_mid=rtx_vcs.settings.MID_DEPTH)
        df.sort_values(by=rtx_vcs.settings.MID_DEPTH, inplace=True)
        return df
    else:
        raise ValueError(f"Received data source for get_minerals that is not supported: {data_source}, OR None for one of pc : {project_code} or h_id: {hole_id}")
    
def get_hole_assay_condition_df(project_codes,
                                project_condition,
                                assay,
                                assay_condition,
                                assay_value,
                                lithologies,
                                lith_condition,
                                alteration,
                                alt_condition,
                                limit,                               
                                ) -> pandas.DataFrame:
    """
    Get data table where conditions are met. Eventually merge into the above query, but for now do development separately to not break the above!
    """
    number_condition = {
        'gt': {'sql': '>'},
        'gte': {'sql': '>='},
        'lt': {'sql': '<'},
        'lte': {'sql': '<='},
        'equal': {'sql': '='}
    }
    # convert to sql string
    assay_condition = number_condition[assay_condition]['sql']

    # TODO - handle assay is None

    if lithologies is not None and lithologies !=[]:
        lith_q = f'AND {"NOT" if lith_condition == "notequal" else ""} (("Lith1" = ANY(:lithologies)) OR ("Lith2" = ANY(:lithologies)) OR ("Lith3" = ANY(:lithologies)))'
    else:
        lith_q = ''
    if alteration is not None and alteration !=[]:
        alt_q = f'AND {"NOT" if alt_condition == "notequal" else ""} (("AltType1" = ANY(:alteration)) or ("AltType2" = ANY(:alteration)) or ("AltType3" = ANY(:alteration)))'
    else:
        alt_q = ''

    if project_codes is not None and project_codes !=[]:
        project_q = f'{"NOT" if project_condition == "notequal" else ""} (projectcode = ANY(:project_codes)) AND'
    else:
        project_q = ''

    _aSql = text(
        f"""SELECT *
            FROM vcs_app.v_assay_search_app
            WHERE
            {project_q}
            "{assay}" {assay_condition} :assay_value
            {lith_q}
            {alt_q}        
            ORDER BY "{assay}" DESC LIMIT {limit};"""
    )

    _params = {'project_codes': project_codes,
               'assay_value': assay_value,
               'limit': limit,
               'lithologies': lithologies,
               'alteration': alteration}

    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, params=_params)


def get_hole_assay_condition_df_v1(project_codes,
                                project_condition,
                                assay,
                                assay_condition,
                                assay_value,
                                lithologies,
                                lith_condition,
                                alteration,
                                alt_condition,
                                limit,                               
                                ) -> pandas.DataFrame:
    """
    Get data table where conditions are met. Eventually merge into the above query, but for now do development separately to not break the above!
    """
    number_condition = {
        'gt': {'sql': '>'},
        'gte': {'sql': '>='},
        'lt': {'sql': '<'},
        'lte': {'sql': '<='},
        'equal': {'sql': '='}
    }
    # convert to sql string
    assay_condition = number_condition[assay_condition]['sql']

    # TODO - handle assay is None

    if lithologies is not None and lithologies !=[]:
        lith_q = f'AND {"NOT" if lith_condition == "notequal" else ""} (("Lith1" = ANY(:lithologies)) OR ("Lith2" = ANY(:lithologies)) OR ("Lith3" = ANY(:lithologies)))'
    else:
        lith_q = ''
    if alteration is not None and alteration !=[]:
        alt_q = f'AND {"NOT" if alt_condition == "notequal" else ""} (("AltType1" = ANY(:alteration)) or ("AltType2" = ANY(:alteration)) or ("AltType3" = ANY(:alteration)))'
    else:
        alt_q = ''

    if project_codes is not None and project_codes !=[]:
        project_q = f'{"NOT" if project_condition == "notequal" else ""} (projectcode = ANY(:project_codes)) AND'
    else:
        project_q = ''
        
    
  
    _aSql = text(
        f"""  WITH filtered_drillholes AS (
                SELECT * 
                FROM global_goms_rtx_data.drillhole_collar 
                WHERE wgs84_world_ll_calc_x IS NOT NULL 
                AND wgs84_world_ll_calc_y IS NOT NULL
            )
            SELECT 
                v.*,
                v.projectcode AS "PROJECTCODE",
                d.holeid AS "HOLEID",
                COALESCE(d.wgs84_world_ll_calc_x, 0) AS "LongitudeWGS84",
                COALESCE(d.wgs84_world_ll_calc_y, 0) AS "LatitudeWGS84",
                d.startdate,
                d.enddate,
                ST_SetSRID(ST_MakePoint(d.wgs84_world_ll_calc_x, d.wgs84_world_ll_calc_y), 4326) AS geometry
            FROM 
                vcs_app.v_assay_search_app v
            LEFT JOIN 
                filtered_drillholes d
            ON 
                v.holeid = d.holeid
            WHERE
            {project_q}
            "{assay}" {assay_condition} :assay_value
            {lith_q}
            {alt_q}        
            ORDER BY "{assay}" DESC LIMIT {limit};"""
    )

    _params = {'project_codes': project_codes,
               'assay_value': assay_value,
               'limit': limit,
               'lithologies': lithologies,
               'alteration': alteration}
    
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, params=_params)


def get_lithologies():
    """
    Get the unique list of all strings used to describe alteration. Used for the drop down menu in search.py.
    """
    _aSql = text("""SELECT lith1 FROM vcs_app.v_drillhole_lithology GROUP BY lith1
                    UNION 
                    SELECT lith2 FROM vcs_app.v_drillhole_lithology GROUP BY lith2
                    UNION
                    SELECT lith3 FROM vcs_app.v_drillhole_lithology GROUP BY lith3
                    ORDER BY lith1""")

    postgres_connector = appPostgresConnector.get_instance()
    df = postgres_connector.execute_query(_aSql)
    df = df['lith1'].to_list()
    return df


def get_alterations():
    """
    Get the unique list of all strings used to describe alteration. Used for the drop down menu in search.py.
    """
    _aSql = text("""SELECT alttype1 FROM vcs_app.v_drillhole_alterationtype GROUP BY alttype1
                    UNION
                    SELECT alttype2 FROM vcs_app.v_drillhole_alterationtype GROUP BY alttype2
                    UNION
                    SELECT alttype3 FROM vcs_app.v_drillhole_alterationtype GROUP BY alttype3
                    ORDER BY alttype1
                    """)
    postgres_connector = appPostgresConnector.get_instance()
    df = postgres_connector.execute_query(_aSql)
    df = df['alttype1'].to_list()
    return df


def get_downhole_points(project_code):
    """
    Get the de-surveyed positions down the hole string
    """
    postgres_connector = appPostgresConnector.get_instance()
    _aSql = text('''SELECT
                        projectcode,
                        holeid,
                        depth,
                        minimumcurvature_x as "x",
                        minimumcurvature_y as "y",
                        minimumcurvature_z as "z",
                        dip,
                        azimuth
                    FROM
                        global_goms_rtx_data.drillhole_surveydeviation sd 
                    WHERE
                        sd.projectcode =:projectcode
                    AND
                        sd.azimuthgridname<>\'WGS84_WORLD_LL\' 
                    ''')

    df = postgres_connector.execute_query(_aSql,params={'projectcode': project_code})

    _aSql = text('''SELECT
                        projectcode, holeid, depth, rl, east, north
                    FROM 
                        global_goms_rtx_data.drillhole_collar
                    WHERE projectcode =:projectcode
                    ''')

    df_collar = postgres_connector.execute_query(_aSql, params={'projectcode': project_code})

    # add any missing desuvey points (collar or toe)
    df = rtx_vcs.desurvey.add_missing_desurvey_points(df, df_collar)

    return df

def get_assay_searchable_column_list() -> pandas.DataFrame:
    _aSql = text("""
                    select c.column_name
                    from information_schema.columns c
                    where  
	                    c.table_name = 'v_assay_app'
	                    and c.data_type = 'double precision'
	                    and lower(c.column_name) not in ('sampfrom','samto','priority')
                        order by 
                        c.column_name;
                     """)
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql)


def get_assay_continuous_plots_column_list() -> pandas.DataFrame:
    _aSql = text("""
                    select c.column_name
                    from information_schema.columns c
                    where  
	                    c.table_name = 'v_assay_app'
	                    and c.data_type = 'double precision'
	                    and lower(c.column_name) not in ('sampfrom','sampto','priority', 'mid_depth')
                        order by 
                        c.column_name;
                     """)
    postgres_connector = appPostgresConnector.get_instance()

    return postgres_connector.execute_query(_aSql)


def get_assay_categorical_plots_column_list() -> pandas.DataFrame:
    _aSql = text("""
                    select c.column_name, c.data_type
                    from information_schema.columns c
                    where  
	                    c.table_name = 'v_assay_app'
	                    and c.data_type != 'double precision'
	                    and lower(c.column_name) not in ('holeid','projectcode','sampleid')
                        order by 
                        c.column_name;
                     """)
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql)


def get_petrophys_plots_column_list() -> pandas.DataFrame:
    _aSql = text("""SELECT
                        c.column_name
                    FROM
                        information_schema.columns c
                    WHERE  
	                    c.table_name = 'v_petrophysics'
	                AND
	                    lower(c.column_name) not in ('holeid', 'projectcode','mid_depth','partition_schema_name', 'partition_name')
                    ORDER BY 
                        c.column_name;
                     """)
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql)


def get_value_to_color(do_refresh:Optional[bool] = False ) -> pandas.DataFrame:
    return rtx_vcs.app_db_cached_data.ValueToColorCache.get_data(refresh = do_refresh)


def get_color_dict(do_refresh:Optional[bool] = False ) -> pandas.DataFrame:
    try:
        color_dict_raw = get_value_to_color(do_refresh)
        color_dict = dict(zip(color_dict_raw['value'], color_dict_raw['hexcolor']))
        color_dict = {k.lower(): v for k, v in color_dict.items()}
        return color_dict
    except Exception as ex:
        logging.exception(ex)
        return None

def get_hole_petrophys_df(project_code:str, hole_id:str)-> pandas.DataFrame:
    _aSql = text(
        f"""SELECT
                projectcode AS "PROJECTCODE",
                holeid AS "HOLEID", 
                * 
            FROM vcs_app.v_petrophysics 
            WHERE
                projectcode =:projectcode 
            AND
                holeid =:holeid 
            ORDER BY "MID_DEPTH" """
                )

    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, {'projectcode': project_code, 'holeid': hole_id})


def get_vein_data(project_code, hole_id):
    """
    Get the vein data for the given hole from the global goms database veins table
    """
    _aSql = text("""SELECT * FROM global_goms_rtx_data.drillhole_veins
                    WHERE projectcode =:projectcode AND holeid =:holeid
                 """)

    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, params={'projectcode': project_code, 'holeid': hole_id})


def get_box_image_urls(project_code, hole_id, depth_range, max_tiles):
    _params = {
        'projectcode': project_code,
        'holeid': hole_id,
        'depth_from': depth_range[0],
        'depth_to': depth_range[1],
        'max_tiles': max_tiles
    }

    if max_tiles == 0:
        limit = ''
    else:
        limit = 'LIMIT :max_tiles'
    _aSql = text(f"""SELECT
                         image_s3_obj_key as key,
                         depth_from as start_depth,
                         depth_to as end_depth 
                     FROM
                         "vcs_app"."imago_catalouge_mapped_core_boxes" 
                     WHERE
                         acquire_projectcode =:projectcode
                     AND 
                         holeid =:holeid
                     AND 
                         depth_to >:depth_from
                     AND 
                         depth_from <:depth_to
                     {limit}
                  """)

    postgres_connector = appPostgresConnector.get_instance()

    return postgres_connector.execute_query(_aSql, params=_params)

def get_plot_data_columns_GOMS(project_code, hole_id):
    _aSql = text("""
        SELECT variable, vartype
        FROM vcs_app.statpage_plot_values(:project, :holeid)
                 """)
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, {'project': project_code, 'holeid': hole_id})

def get_plot_data_GOMS(project_code, hole_id, variables):
    """
    Get the data for the given hole and project.
    Example call: rtx_vcs.app_db_data.get_plot_data_GOMS('project', 'hole', ('var1', 'var2', 'var3'))
    
    :param project_code: The project code of the project.
    :param hole_id: The hole id of the hole.
    :param variables: A tuple of variables to grab.
    """
    _aSql = text(""" SELECT * 
                     FROM vcs_app.statpage_plot_values(:project, :holeid)
                     WHERE variable in :variables
                     ORDER BY mid_depth;
                 """)
    
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, {'project': project_code, 'holeid': hole_id, 'variables': variables})


def get_plot_data_columns_NVCL(project_code, hole_id):
    _aSql = text(""" SELECT DISTINCT(ht.variable), 1 AS vartype
                     FROM (SELECT t.hole_id, t.project, t.mid_depth, t.from AS sampfrom, t.to AS sampto, t.value, null::text AS c_value, t.mineral AS variable
                           FROM hylogger.get_project_hole_plot_values(:project, :holeid) t
                     ) ht;
                 """)
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, {'project': project_code, 'holeid': hole_id})


def get_plot_data_NVCL(project_code, hole_id, variables):
    """
    Get the data for the given hole and project.
    Example call: rtx_vcs.app_db_data.get_plot_data_NVCL('project', 'hole', ('var1', 'var2', 'var3'))
    
    :param project_code: The project code of the project.
    :param hole_id: The hole id of the hole.
    :param variables: A tuple of variables to grab.
    """
    _aSql = text(""" SELECT * 
                     FROM (SELECT t.hole_id, t.project, t.mid_depth, t.from AS sampfrom, t.to AS sampto, t.value, null::text AS c_value, t.mineral AS variable, 1 AS vartype
                           FROM hylogger.get_project_hole_plot_values(:project, :holeid) t
                     ) ht
                     where ht.variable in :variables;
                 """)
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, {'project': project_code, 'holeid': hole_id, 'variables': variables})

def get_plot_data_columns_GPGD(project_code, hole_id):
    _aSql = text(""" SELECT DISTINCT(ht.variable), ht.vartype 
                     FROM (SELECT t.hole_id, t.project, t.mid_depth, t.sampfrom, t.sampto, t.value, t.c_value, t.variable, t.vartype	
	                       from hylogger.gpd_assay_plot_values(:project, :holeid) t
                     ) ht;
                 """)
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, {'project': project_code, 'holeid': hole_id})


def get_plot_data_GPGD(project_code, hole_id, variables):
    """
    Get the data for the given hole and project.
    Example call: rtx_vcs.app_db_data.get_plot_data_GPGD('project', 'hole', ('var1', 'var2', 'var3'))
    
    :param project_code: The project code of the project.
    :param hole_id: The hole id of the hole.
    :param variables: A tuple of variables to grab.
    """
    _aSql = text(""" SELECT *
                     FROM (SELECT t.hole_id, t.project, t.sampleid, t.mid_depth, t.sampfrom, t.sampto, t.value, t.c_value, t.variable, t.vartype	
	                       from hylogger.gpd_assay_plot_values(:project, :holeid) t
                     ) ht
                     where ht.variable in :variables;
                 """)
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, {'project': project_code, 'holeid': hole_id, 'variables': variables})


def get_hover_tile_card_data(project_code, hole_id, depth, project_datasource):
    _aSql = text("""
        select *
        from vcs_app.get_hover_tile_card(:project, :holeid, :depth, :source)
                 """)
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, {'project': project_code, 'holeid': hole_id, 'depth':depth, 'source': project_datasource})


def get_processed_tiles_projects():
    _aSql = text("""
        select gg_projectcode, gg_projectname, vcs_settings_datasource_code, s3_tiles_project_prefix
        from vcs_app.projects where hasimagevectors <> 0
                 """)
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql)


def get_dx_kp_reader():
    dx_connection = rtx_dx.dx_databricks.DatabricksConnection(region_name=rtx_aws.EDS_POC_REGION_NAME,
                                                            secret_arn=rtx_vcs.settings.databricks_secret_arn)
    kp_reader = rtx_vcs.databricks_data.KeypointsReader(connection=dx_connection)
    return kp_reader


def get_image_uris(manifest, method='dx', kp_reader=None):
    """
    Get the URIs of all the images used in the keypoint labelling job
    """
    if method != 'lambda' and method != 'dx':
        raise ValueError('Method must be either lambda or dx')
    
    if method == 'lambda':
        # eg manfiest = s3 uri
        # "s3://rtx-eds-drill-core-image-library/for-labelling/sam-points/EDS-587-keypoint-label-pilgangoora-10-06-2024-103816/manifests/output/output.manifest"
        logging.info(f' loading {manifest}')
        if kp_reader is None:
            kp_reader = rtx_vcs.databricks_data.KeypointsManifestReader()
        kp_reader.manifest_s3_uri = manifest

        all_files_df = kp_reader.get_all_files()
        #files_without_error_df = keypointsManifestReader.get_files_without_error()
        #files_with_error_df = keypointsManifestReader.get_files_with_error()

        # TODO - what happens to ones that fail?
        return all_files_df
    
    elif method == 'dx':
        # TODO - add kp_reader if none
        df = kp_reader.get_images_uris(filename=manifest)    
        df.sort_values(by='image_uri', inplace=True)  
        
        # TODO - are failed images included and what to do about them?
        
        # TODO - get the status of each from Athena as well, so we arent verifying ones that are already verified
        return df
    
    
def get_image_verification_status(image_uri, manifest):
    
    # ensure the job name excludes manifest extension
    manifest = manifest.replace('.manifest', '')
    postgres_connector = appPostgresConnector.get_instance()
    
    query = text(f'SELECT * FROM box_tracker.box_tracker WHERE kp_label_job_image_uri =:image_uri AND kp_label_job =:kp_label_job')

    df = postgres_connector.execute_query(query, params={'image_uri': image_uri, "kp_label_job": manifest})
    
    if df.shape[0] == 1:
        return df['mask_accepted'].values[0], df['mask_rejected_comments'].values[0], df['rows_accepted'].values[0], df['rows_rejected_comments'].values[0]
    else:
        logging.warning(f"{df.shape[0]} entries found for image URI: {image_uri}")
        return None, None, None, None
    
def get_projects_for_map_view():
    _aSql = text("""
                select
                    project,
                    projectcode,
                    description,
                    countryname,
                    commodity,
                    count_drillholes,
                    count_drillholes_assays as "count_drillhole_assays",
                    longitude,
                    latitude,
                    datasource,
                    active,
                    data_in_vcs as "data availability in vcs"
                from
                    vcs_app.map_view;
                 """) 
    
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql)


def get_drillhole_data(projects=None, holeid_list=None, data_source=vcs_data_sources.goms):
    # Define the base SQL query
    _aSql = text(
        """
        SELECT 
            coalesce(dc.wgs84_world_ll_calc_x, 0) AS "WGS84_WORLD_LL_Calc_X", 
            coalesce(dc.wgs84_world_ll_calc_y, 0) AS "WGS84_WORLD_LL_Calc_Y", 
            dc.holeid AS "HOLEID"
        FROM 
            global_goms_rtx_data.drillhole_collar dc
        JOIN 
            vcs_app.v_assay_search_app va
        ON 
            dc.holeid = va.holeid
        """
    )

    conditions = []
    params = {}

    # Handle the holeid list conditionally
    if holeid_list:
        conditions.append("dc.holeid in :holeid_list")
        params["holeid_list"] = tuple(holeid_list)

    # Add conditions to the SQL query
    if conditions:
        # Append the WHERE clause dynamically
        _aSql = text(" ".join([_aSql.text, "WHERE", " and ".join(conditions)]))

    # Execute the query using your connector (e.g., Postgres connector)
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, params)

def get_projects_for_map_view_from_projects(projects=None, project_code=None):
    _aSql = text(
        """
        select
            project,
            projectcode,
            description,
            countryname,
            commodity,
            count_drillholes,
            count_drillholes_assays as "count_drillhole_assays",
            longitude,
            latitude,
            datasource,
            active,
            data_in_vcs as "data availability in vcs"
            
        from
            vcs_app.map_view
        """
    )
    
    conditions = []
    params = {}

    # Handle project codes conditionally, similar to the second query
    if projects:
        conditions.append("projectcode in :projects")
        params["projects"] = tuple(projects)
    
    if project_code:
        conditions.append("projectcode = :project_code")
        params["project_code"] = project_code
    
    # Add conditions to the SQL query
    if conditions:
        # Use concat() to concatenate the base query with the where conditions
        _aSql = text(" ".join([_aSql.text, "where", " and ".join(conditions)]))

    # Execute the query
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql, params)





def get_projects_summary_for_map_view():
    _aSql = text("""
                select
                    "_id",
                    count_downhole_assays,
                    count_drillholes,
                    count_proj,
                    count_commodities
                from
                    vcs_app.map_view_summary;
                 """) 
    postgres_connector = appPostgresConnector.get_instance()
    return postgres_connector.execute_query(_aSql)
    

def write_image_verification_status(image_url, manifest, mask_accepted, mask_comments, rows_accepted, rows_comments):
    """
    Write the verification status for the image "image_url" in the job "manifest"
    
    @param image_url : The image url of the original image used in the job
    @param manifest : the name of the job, with or without ".manifest" on the end
    @param mask_accepted : whether or not the mask was accepted. True or False - based on the presence of rejection comments (or not)
    @param mask_comments : if none or blank, mask_accepted must be True
    @param rows_accepted : True or False - based on the presence of rejection comments (or not)
    @param rows_comments : if None or blank, rows_accepted must be True
    """
    # ensure the job name excludes manifest extension
    manifest = manifest.replace('.manifest', '')
    
    if mask_comments is None or mask_comments == '':
        mask_accepted = True
        mask_comments = None
        
    if rows_comments is None or rows_comments == '':
        rows_accepted = True
        rows_comments = None
    
    logging.info(f"Writing verification status for {image_url} in manifest {manifest}: mask {mask_accepted}/{mask_comments}, rows {rows_accepted}/{rows_comments}")
    
    query = text('''UPDATE 
                    box_tracker.box_tracker 
                    SET
                    mask_accepted =:mask_accepted, mask_rejected_comments =:mask_comments,
                    rows_accepted =:rows_accepted, rows_rejected_comments =:rows_comments
                    WHERE 
                    kp_label_job_image_uri =:image_url
                    AND kp_label_job =:kp_label_job''')
    
    params = {
        'mask_accepted': mask_accepted,
        'mask_comments': mask_comments,
        'rows_accepted': rows_accepted,
        'rows_comments': rows_comments,
        'image_url': image_url,
        'kp_label_job': manifest
    }
    postgres_connector = appPostgresConnector.get_instance()
    _session = postgres_connector.session
    try:
        _session.execute(query, params=params)
        _session.commit()
    except Exception as e:
        logging.error(f'Error: {e}')
        _session.rollback()
        

def get_lumo_test_data(project_code, hole_id, min_depth, max_depth):
    _aSql = '''
            SELECT
                lmp.*,  
                CONCAT(round(lmp.intervalDepthFrom, 2), '-', round(lmp.intervalDepthTo, 2)) As depth_range
            FROM 
                rtx.spt_data_scientist.v_vcs_lumo_minerals_page lmp
            WHERE
                lmp.ProjectCode = :project_code 
                AND lmp.HoleName = :hole_id 
                AND lmp.intervalDepthFrom >= :min_depth 
                AND lmp.intervalDepthTo <= :max_depth           
            ORDER BY 
                lmp.intervalDepthFrom ASC;
            '''
    databricks_connector = appDatabricksConnector.get_instance()
    return databricks_connector.execute_query(_aSql, { 'project_code': project_code, 'hole_id': hole_id, 'min_depth': min_depth, 'max_depth': max_depth })


