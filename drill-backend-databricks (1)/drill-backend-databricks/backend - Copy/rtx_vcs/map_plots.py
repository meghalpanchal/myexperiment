__copyright__ = (
    "Copyright Rio Tinto Exploration Pty Ltd (a Rio Tinto Group company), 2023"
)

import plotly.graph_objects as go
import logging
from typing import Optional
import dash
import pandas
import numpy as np

import rtx_vcs.style
from rtx_vcs.settings import data_sources as vcs_data_sources
from rtx_vcs.settings import (SAMPLE_FIELD, BATCH_FIELD, FRACTION_SIZE_FIELD, FRACTION_TYPE_FIELD, UNIQUE_ID_FIELD, FILENAME_FIELD, X_FIELD, Y_FIELD)
import rtx_vcs.data
import numpy as np
import pandas as pd


def get_map_center_zoom(df: pandas.DataFrame, lat_col: str = "LatitudeWGS84", lon_col: str = "LongitudeWGS84", 
                 map_width: int = 800, map_height: int = 600) -> tuple:
    """
    Determines the appropriate Mapbox zoom level and center based on the span of latitude and longitude values,
    considering the dimensions of the map control.

    Args:
        df (pandas.DataFrame): DataFrame containing latitude and longitude columns.
        lat_col (str): Name of the latitude column.
        lon_col (str): Name of the longitude column.
        map_width (int): Width of the map in pixels.
        map_height (int): Height of the map in pixels.

    Returns:
        tuple: (zoom_level: float, center: dict)
    """
    required_columns = {lat_col, lon_col}
    
    if not required_columns.issubset(df.columns):
        raise KeyError(f"DataFrame must contain the specified columns: {lat_col}, {lon_col}")
    
    latitudes = df[lat_col].dropna()
    longitudes = df[lon_col].dropna()
    
    if latitudes.empty or longitudes.empty:
        raise ValueError("Latitude and longitude columns must contain valid values.")

    # Calculate min/max for bounding box
    min_lat, max_lat = latitudes.min(), latitudes.max()
    min_lon, max_lon = longitudes.min(), longitudes.max()

    # Calculate center of selected area
    center = {
        "lat": (min_lat + max_lat) / 2,
        "lon": (min_lon + max_lon) / 2
    }

    # Compute the zoom level based on the span
    lat_range = max_lat - min_lat
    lon_range = max_lon - min_lon

    if lat_range == 0 and lon_range == 0:
        return 12, center  # Default zoom for single point

    # Mapbox zoom formula (longitude-driven)
    #zoom_lon = np.log2((map_width * 360) / (lon_range * 512)) if lon_range > 0 else float("inf")
    
    # Leaflet zoom level calculation
    zoom_lon = np.log2((map_width * 360) / (lon_range * 256)) if lon_range > 0 else float("inf")
    
    # Latitude zoom level (more complex because lat degrees shrink with latitude)
    lat_rad = np.deg2rad(center["lat"])
    zoom_lat = np.log2((map_height * 170.1022) / (lat_range * 512 * np.cos(lat_rad))) if lat_range > 0 else float("inf")

    # Take the minimum zoom to ensure the whole area fits
    zoom_level = min(zoom_lon, zoom_lat, 16)  # Cap at zoom 16 for practical limits

    return round(zoom_level, 2), center

def get_map_view(df: pandas.DataFrame, lat_col: str = "LatitudeWGS84", lon_col: str = "LongitudeWGS84") -> tuple:
    """
    Determines the appropriate Mapbox zoom level and center based on the span of latitude and longitude values.

    Args:
        df (pandas.DataFrame): DataFrame containing latitude and longitude columns.
        lat_col (str): Name of the latitude column.
        lon_col (str): Name of the longitude column.

    Returns:
        tuple: (zoom_level: float, center: dict)
    """
    required_columns = {lat_col, lon_col}
    
    if not required_columns.issubset(df.columns):
        raise KeyError(f"DataFrame must contain the specified columns: {lat_col}, {lon_col}")
    
    latitudes = df[lat_col].dropna()
    longitudes = df[lon_col].dropna()
    
    if latitudes.empty or longitudes.empty:
        raise ValueError("Latitude and longitude columns must contain valid values.")

    # Calculate min/max for bounding box
    min_lat, max_lat = latitudes.min(), latitudes.max()
    min_lon, max_lon = longitudes.min(), longitudes.max()

    # Calculate center of selected area
    center = {
        "lat": (min_lat + max_lat) / 2,
        "lon": (min_lon + max_lon) / 2
    }

    # Compute the zoom level based on the span
    lat_range = max_lat - min_lat
    lon_range = max_lon - min_lon
    max_range = max(lat_range, lon_range)

    # Avoid division by zero
    if max_range == 0:
        return 8, center  # Default zoom for single point

    # Adjust the zoom level to fit the entire bounding box
    zoom_level = max(1.1, 10 - 1.2 * np.log2(max_range + 1)) 

    return round(zoom_level, 2), center

def _add_page_link_project(df, page):
    """
    Add a link to a page with the projectid inserted. Adds into df passed in
    """
    # Define a function to modify the string that can be used by the .apply()
    def _modify_string_projectid(s):
        """ Project code needs to be the same case as raw from acquire"""
        return dash.get_relative_path(f'/{page}?projectid={s}')

    # Apply the function to create the new column
    try:
        df['link'] = df['projectcode'].apply(_modify_string_projectid)
    except KeyError:
        try:
            df['link'] = df['PROJECTCODE'].apply(_modify_string_projectid)
        except KeyError:
            pass


def _add_page_link_drillhole(df, page):
    """
    Add a link to a page with the projectid inserted. Adds into df passed in
    """
    def _modify_string_holeid(project_code, hole_id):
        """ HOle ID needs to be the same case as raw from
        Must be run after adding project ID first"""
        return dash.get_relative_path(f'/{page}?selected_source=goms&project_code={project_code}&hole_id={hole_id}')

    # Apply the function to create the new column
    try:
        df['link'] = df.apply(lambda x: _modify_string_holeid(x.PROJECTCODE, x.HOLEID), axis=1)
    except KeyError:
        pass
    
    
def _add_page_link_m4(df, page):
    """
    Add a link to a page with the projectid inserted. Adds into df passed in
    """
    def _modify_string(uniqueid):
        """ HOle ID needs to be the same case as raw from
        Must be run after adding project ID first"""
        return dash.get_relative_path(f'/{page}?uniqueid={uniqueid}')

    # Apply the function to create the new column
    try:
       df.loc[:, 'link'] = df.apply(lambda x: _modify_string(x[UNIQUE_ID_FIELD]), axis=1)
    except KeyError:
        pass
    except Exception as e:
        logging.error(f"Error adding link to m4 samples: {e}")
        pass

def _create_hover_text(df, hovertext_col, hover_content='project'):
    """
    Local function to create hover text labels for the  points on the  map.
    Modifies df passed in.

    :param hover_content : 'project' or 'drillhole', defines which text to use
    :return: Hover text labels as a list
    """
    if hover_content == 'project':
        df[hovertext_col] = df.apply(
            lambda row: f"<b>{row['project']}</b><br>"
                        f"Project Code: {row['projectcode']}<br>"
                        f"Country: {row['countryname']}<br>"
                        f"# Drillholes (Assays): {row['count_drillholes']} ({row['count_drillhole_assays']})",
            axis=1,
        )
    elif hover_content == 'drillhole':
        df[hovertext_col] = df.apply(
            lambda row: f"Project Code: {row['PROJECTCODE']}<br>"
                        f"Drill Hole ID: {row['HOLEID']}",
            axis=1,
        )
    
        if 'HOLEID' in df.columns:
            df['textlabel'] = df.apply(
                lambda row: f"{row['HOLEID']}",
                axis=1
            )
        else: # suspect issue on deployed server...
            df['textlabel'] = df.apply(
                lambda row: f"{row['holeid']}",
                axis=1
            )
            
    elif hover_content == 'm4':
        df[hovertext_col] = df.apply(
        lambda row: f"<b>Bruker M4 Sample</b><br><br>"
                    f"Lab work order: {row[BATCH_FIELD]}<br>"
                    f"Parent sample ID: {row[SAMPLE_FIELD]}<br>"
                    f"Fraction size: {row[FRACTION_SIZE_FIELD]}<br>"
                    f"Fraction type: {row[FRACTION_TYPE_FIELD]}<br>"
                    f"Sample type: {row['ParentSampleType']}<br>"
                    f"Unique ID: {row[UNIQUE_ID_FIELD]}<br>",
        axis=1,
    )


        
def create_scatter_map_only(mapbox_token: Optional[str] = None, center_lat: Optional[float] = 30.5, center_lon: Optional[float] = 25, style:Optional[str] = "satellite-streets") -> go.Figure:
    """
    Creates a base scatter map using Plotly and Mapbox.
    
    Args:
        mapbox_token (str): Mapbox access token for rendering the map.
        center_lat (float): Latitude for the map's center.
        center_lon (float): Longitude for the map's center.
    
    Returns:
        go.Figure: A Plotly Figure object for the scatter map.
    """
    if not mapbox_token:
        logging.warning("No Mapbox token provided.")
        return go.Figure()

    layout = go.Layout(
        autosize=True,
        hovermode="closest",
        margin=dict(l=0, r=0, t=0, b=0),
        mapbox=dict(
            accesstoken=mapbox_token,
            bearing=0,
            center=dict(lat=center_lat, lon=center_lon),
            pitch=0,
            zoom=1,
            style=style,
        ),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        legend=dict(
            x=1, y=0
        )
    )

    fig = go.Figure(layout=layout)
    return fig


def create_scatter_map_only_v2(mapbox_token: Optional[str] = None, center_lat: Optional[float] = 30.5, center_lon: Optional[float] = 25, style:Optional[str] = "satellite-streets") -> go.Figure:
    """
    Creates a base scatter map using Plotly and Mapbox.
    
    Args:
        mapbox_token (str): Mapbox access token for rendering the map.
        center_lat (float): Latitude for the map's center.
        center_lon (float): Longitude for the map's center.
    
    Returns:
        go.Figure: A Plotly Figure object for the scatter map.
    """
    # if not mapbox_token:
    #     logging.warning("No Mapbox token provided.")
    #     return go.Figure()

    layout = go.Layout(
        autosize=True,
        hovermode="closest",
        margin=dict(l=0, r=0, t=0, b=0),
        map=dict(
            bearing=0,
            center=dict(lat=center_lat, lon=center_lon),
            pitch=0,
            zoom=1,
            style=style,
        ),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        legend=dict(
            x=1, y=0
        )
    )

    fig = go.Figure(layout=layout)
    return fig

def create_scatter_map_m4(mapbox_token: str = None, location: list = None, center_lat: float = 30.5, center_lon: float = 25, checkId: list = None) -> go.Figure:
    """
    Creates a scatter map using Plotly and Mapbox.
    
    Args:
        mapbox_token (str): Mapbox access token for rendering the map.
        location (list or None): List of location filters. If None, renders a full map.
        center_lat (float): Latitude for the map's center.
        center_lon (float): Longitude for the map's center.
        checkId (list or None): List of check IDs for filtering. If None, no filtering by checkId.
    
    Returns:
        go.Figure: A Plotly Figure object for the scatter map.
    """
    if not mapbox_token:
        logging.warning("No Mapbox token provided.")
        return go.Figure()

    # Prepare the data for the map
    data = []
    if location:
        if checkId:
            data.append(add_m4_samples_this_filter(filtered=location, checkId=checkId))
        else:
            data.append(add_m4_samples_this_filter(filtered=location))

    # Create the base scatter map
    fig = create_scatter_map_only(mapbox_token=mapbox_token, center_lat=center_lat, center_lon=center_lon)

    # Add data to the figure
    for trace in data:
        fig.add_trace(trace)

    return fig


def create_scatter_map(mapbox_token=None, df_projects=None, df_collars=None, include_m4_samples=True):
    """
    Create a scatter map that shows the locations of all RTX drill hole projects

    :param mapbox_token: mapbox access token required for non-open source maps, defaults to None
    :return: plotly scattermapbox figure with map and location of RTX projects
    """

    if mapbox_token is not None:
        data = []


        # Create hovertext for each geolocation or project location
        _add_page_link_project(df_projects, page='project')
        _create_hover_text(df_projects, "hoverlabel_text", 'project')

        # Collecting traces in data
        data = []

        # Color hover label to show data availability status
        markercolor = rtx_vcs.style.map_dot_not_in_vcs

        def add_trace(data, group_df, markercolor, cluster):
            name = f'Projects: {"clustered" if cluster else "not clustered"}'
            trace = go.Scattermapbox(
                lat=group_df["latitude"].to_list(),
                lon=group_df["longitude"].to_list(),
                mode="markers+text",
                marker=go.scattermapbox.Marker(
                    size=20 if cluster else 14,
                    symbol="circle", color=markercolor, allowoverlap=True
                ),
                textfont=dict(
                    family="Open Sans, History Sans Pro",
                    size=18,
                    color="White",
                ),
                textposition="bottom right",
                customdata=group_df["link"], # this enables the link to the hole view page in hovertemplate below.
                cluster=dict(enabled=cluster),
                hoverinfo="text",
                hovertemplate="%{hovertext}<br><a href='%{customdata}'>Click Here for Project Overview</a><extra></extra>",
                hovertext=group_df['hoverlabel_text'], # this is the text that goes into the template above in %{text}
                hoverlabel=dict(
                    font=dict(family="History Sans Pro Light, sans-serif", color="black", size=12),
                ),
                #showlegend=False,
                # name=name
                name='RTX Project'
            )
            # Append each trace to the list
            data.append(trace)
            
        
        # dont add clusters
        #add_trace(data, group_df, markercolor, True, vcs_value=vcs_value)
        add_trace(data, df_projects, markercolor, False)

        if include_m4_samples:
            data.append(add_m4_samples())
            
            
        # this way of doing collars is too slow, consider it for future
        # df_collars = rtx_vcs.app_db_data.get_project_page_collar() <-- will need update for all collars
        # _add_page_link_drillhole(df_collars, page='downhole')
        # _create_hover_text(df_collars, "hoverlabel_text", 'drillhole')
        # markercolor = 'skyblue'
        # collars_trace = make_project_trace(df_collars,
        #                                    False,
        #                                    markercolor,
        #                                    markersize=5,
        #                                    name='Drillholes')
        # data.append(collars_trace)

        layout = go.Layout(
            autosize=True,
            hovermode="closest",
            margin=dict(l=0, r=0, t=0, b=0),
            mapbox=dict(
                accesstoken=mapbox_token,
                bearing=0,
                center=dict(lat=30.5, lon=25),
                pitch=0,
                zoom=1,
                style="satellite-streets",
            ),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            legend=dict(
                x=1, y=1,
                xanchor="left",
                yanchor="top",
                bgcolor="rgba(255, 255, 255, 0.8)",  
                borderwidth=1  
                
            ),
        )

        fig = go.Figure(data=data, layout=layout)
       
        return fig
    else:
        logging.warning("No mapbox token")
        return go.Figure()


def make_project_trace(df, cluster, markercolor=rtx_vcs.style.map_dot_not_in_vcs, markersize=12, name='RTX Drillhole', colorby=None):
    if colorby is None:
        marker = go.scattermapbox.Marker(
            size=markersize,
            color=markercolor,
            allowoverlap=True,
        )
        hoverlabel=dict(
            font=dict(
                family="History Sans Pro Light, sans-serif",
                color="black",
                size=12)
        )
    else:
        marker = go.scattermapbox.Marker(
            size=markersize,
            color=df[colorby],  # Color by the variable
            colorscale=rtx_vcs.style.map_grade_colorscale,
            allowoverlap=True,
            cmin=df[colorby].min(),
            cmax=df[colorby].max(),
            colorbar=dict(
                title=colorby
            )
        )
        hoverlabel = dict(
            font=dict(
                family="History Sans Pro Light, sans-serif",
                color="black",
                size=12),
            bgcolor=markercolor # otherwise the hover matches the dot, but some colors are hard to read the text on
        )

    smb = go.Scattermapbox(
        lat=df['WGS84_WORLD_LL_Calc_Y'].to_list(),
        lon=df['WGS84_WORLD_LL_Calc_X'].to_list(),
        mode='markers',
        marker=marker,
        customdata=df["link"],  # this enables the link to the hole view page in hovertemplate below.
        cluster=dict(enabled=cluster, maxzoom=18),
        hoverinfo="text",
        hovertemplate="%{hovertext}<br><a href='%{customdata}' style={'color: #ffffff'}>Click here for drillhole data</a>",
        hovertext=df['hoverlabel_text'],
        hoverlabel=hoverlabel,
        name='RTX Drillhole',  # '' prevents the weird little side part of the hover tab from appearing, but then you cant use the legend
        showlegend=True
    )
    return smb


def make_project_map(mapbox_token=None, df_map=None, add_links=True, height=None, colorby=None, data_source=vcs_data_sources.goms, include_m4_samples=True, search_map=False):
    """
    Make a scatter map for a single project, showing the location of all drill hole collars
    """
    if data_source == vcs_data_sources.goms:
        color = rtx_vcs.style.map_dot_not_in_vcs
    else:
        color = rtx_vcs.style.map_dot_gpgd

    if mapbox_token is not None and df_map is not None and df_map.shape[0] > 0:
        df = df_map.copy()
        
        # Get the first row values for the center of the map
        first_row_values = df.loc[0, ['WGS84_WORLD_LL_Calc_X', 'WGS84_WORLD_LL_Calc_Y']]

        first_row_values_list = first_row_values.tolist()

        if add_links:
            _add_page_link_drillhole(df, page='downhole')
        else:
            df['link'] = ''
        _create_hover_text(df, "hoverlabel_text", 'drillhole')
        
        traces = []
        if include_m4_samples:
            traces.append(add_m4_samples())
            traces.append(add_m4_sample_labels())
        # dont add clustered trace anymore - it wasnt a great visual
        # traces.append(make_project_trace(df, True, name=f'Cluster: True'))
        if colorby is None:
            traces.append(make_project_trace(df, False, markercolor=color)) # dont add name: # f'Cluster: False'))
        else:
            traces.append(make_project_trace(df, False, colorby=colorby, markercolor=color))

        # add just the labels separately (as clustering of markers above, while good, stops any labels showing)
        label_trace = go.Scattermapbox(
            lat=df['WGS84_WORLD_LL_Calc_Y'].to_list(),
            lon=df['WGS84_WORLD_LL_Calc_X'].to_list(),
            mode='markers+text',
            marker=go.scattermapbox.Marker(
                size=4,
                color=rtx_vcs.style.map_dot_in_vcs,
                allowoverlap=True
            ),
            textfont=dict(
                size=12,
                color="white"
            ),
            textposition="bottom right",
            text=df['textlabel'],  # this is the text that goes below the drill hole collar on the map
            hoverinfo='skip',  # this prevents hover popups for the label marks
            showlegend=True,
            name='Drillhole Labels' 
        )

        # from https://stackoverflow.com/questions/70088232/calculate-centroid-of-entire-geodataframe-of-points
        try:
            centroid = df.dissolve().centroid # Geometry is in a geographic CRS. Results from 'centroid' are likely incorrect. Use 'GeoSeries.to_crs()' to re-project geometries to a projected CRS before this operation.
            lat = centroid.y[0]
            lon = centroid.x[0]
            
            if search_map:
                lat = first_row_values_list[1]
                lon = first_row_values_list[0]
                
                
            
        except IndexError:
            lat = 0
            lon = 0
        layout = go.Layout(
            hovermode="closest",
            margin=dict(l=0, r=0, t=0, b=0),
            mapbox=dict(
                accesstoken=mapbox_token,
                bearing=0,
                center=dict(lat=lat, lon=lon),
                pitch=0,
                zoom=4,
                style="satellite-streets",
            ),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            legend=dict(
                x=0,
                y=0.1,
                font=dict(color='white')
            ),
            modebar={
            'orientation': 'h'}
        )

        fig = go.Figure(data=traces, layout=layout)
        fig.add_trace(label_trace)

        if height is None:
            fig.update_layout(autosize=True)
        else:
            fig.update_layout(height=height)
        
        #fig.write_image("map.png") 
        
        return fig
    elif mapbox_token is not None: # but no collars are passed in (eg when no drillhole selected on downhole page). Center map at 0,0.
        label_trace = go.Scattermapbox(
            lat=[0],
            lon=[0],
            mode='markers',
            marker=go.scattermapbox.Marker(
                size=4,
                color=rtx_vcs.style.map_dot_in_vcs,
                allowoverlap=True
            ),
            name='Drillhole Labels'
        )
        layout = go.Layout(
            autosize=True,
            hovermode="closest",
            margin=dict(l=0, r=0, t=0, b=0),
            mapbox=dict(
                accesstoken=mapbox_token,
                bearing=0,
                center=dict(lat=0, lon=0),
                pitch=0,
                zoom=4,
                style="satellite-streets",
            ),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            legend=dict(
                x=1, y=0
            )
        )
        fig = go.Figure(data=label_trace, layout=layout)
        return fig
    else:
        logging.warning("No mapbox token or no data")
        return go.Figure()


def add_m4_samples():
    """
    Add M4 sample locations to a map
    """
    df = rtx_vcs.data.m4_df

    trace = go.Scattermapbox(
        lat=df[Y_FIELD].to_list(),
        lon=df[X_FIELD].to_list(),
        mode='markers',
        marker=go.scattermapbox.Marker(
            size=8,
            color='#770029', #common.style....
            allowoverlap=True,
        ),
        textfont=dict(
            family="Open Sans, History Sans Pro",
            size=12,
            color="white",
        ),
        customdata=df["link"],  # this enables the link to the m4 view page in hovertemplate below.
        cluster=dict(enabled=False), # there is a bug - if cluster = True the dots show up sporaicalyl and never cluster. works in spectral app but not in VCS!
        hoverinfo="text",
        hovertemplate="%{hovertext}<a href='%{customdata}'>Click here for sample inspection</a><extra></extra>",
        hovertext=df['hoverlabel_text'],
        hoverlabel=dict(
            font=dict(family="Open Sans, History Sans Pro Light", color="white", size=12),
        ),
        name='M4'  # this prevents the weird little side part of the hover tab from appearing
    )
    
    return trace

# for search map filtered data

def add_m4_samples_this_filter(filtered, checkId=None):
       
    """
    Add M4 sample locations to a map
    """
    # df = rtx_vcs.data.m4_df
    df = rtx_vcs.data.search_oneliners(filtered)
    # Filter GeoDataFrame
    if checkId:       
        df = df[df["CHECKID"].isin(checkId)]

    trace = go.Scattermapbox(
        lat=df[Y_FIELD].to_list(), ################################
        lon=df[X_FIELD].to_list(), ################################
        mode='markers',
        marker=go.scattermapbox.Marker(
            size=8,
            color='#770029', #common.style....
            allowoverlap=True,
        ),
        textfont=dict(
            family="Open Sans, History Sans Pro",
            size=12,
            color="white",
        ),
        customdata=df["link"],  # this enables the link to the m4 view page in hovertemplate below.
        cluster=dict(enabled=False), # there is a bug - if cluster = True the dots show up sporaicalyl and never cluster. works in spectral app but not in VCS!
        hoverinfo="text",
        hovertemplate="%{hovertext}<a href='%{customdata}'>Click here for sample inspection</a>",
        hovertext=df['hoverlabel_text'],
        hoverlabel=dict(
            font=dict(family="Open Sans, History Sans Pro Light", color="white", size=12),
        ),
        name='M4'  # this prevents the weird little side part of the hover tab from appearing
    )
    
    return trace

    
def add_m4_sample_labels():
    """
    Add M4 sample locations to a map
    """
    df = rtx_vcs.data.m4_df
    # add just the labels separately (as clustering of markers above, while good, stops any labels showing)
    label_trace = go.Scattermapbox(
        lat=df[Y_FIELD].to_list(),
        lon=df[X_FIELD].to_list(),
        mode='markers+text',
        marker=go.scattermapbox.Marker(
            size=4,
            color=rtx_vcs.style.map_dot_in_vcs,
            allowoverlap=True
        ),
        textfont=dict(
            size=12,
            color="white"
        ),
        textposition="bottom right",
        text=df[UNIQUE_ID_FIELD],  # this is the text that goes below the drill hole collar on the map
        hoverinfo='skip',  # this prevents hover popups for the label marks
        showlegend=True,
        name='M4 Labels' 
    )
    
    return label_trace


def create_basic_map(mapbox_token=None, locations=None, hover_text=None, map_style="open-street-map"):
    """
    Create a basic map showing locations with hover information.

    :param mapbox_token: Mapbox access token required for non-open source maps, defaults to None
    :param locations: List of dictionaries with 'lat' and 'lon' keys for coordinates
    :param hover_text: List of hover text strings corresponding to locations
    :param map_style: Style of the map (default is "open-street-map")
    :return: Plotly scattermapbox figure
    """

    if not locations:
        raise ValueError("Locations cannot be empty")

    if mapbox_token is None and map_style != "open-street-map":
        raise ValueError("Mapbox token is required for non-open-source map styles")

    # Extract latitude and longitude from locations
    latitudes = [loc['lat'] for loc in locations]
    longitudes = [loc['lon'] for loc in locations]

    # Create the scattermapbox trace
    trace = go.Scattermapbox(
        lat=latitudes,
        lon=longitudes,
        mode="markers",
        marker=go.scattermapbox.Marker(
            size=10,
            color="blue",
            symbol="circle"
        ),
        text=hover_text,
        hoverinfo="text",
        name="Locations"
    )

    # Define the layout
    layout = go.Layout(
        autosize=True,
        hovermode="closest",
        margin=dict(l=0, r=0, t=0, b=0),
        mapbox=dict(
            accesstoken=mapbox_token,
            bearing=0,
            center=dict(lat=latitudes[0], lon=longitudes[0]),
            pitch=0,
            zoom=5,
            style=map_style,
        ),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )

    # Create the figure
    fig = go.Figure(data=[trace], layout=layout)
    return fig





def create_scatter_map_m4_v2(mapbox_token=None, center_lat=30.5, center_lon=25):
    """
    Creates a scatter map using Plotly and Mapbox.
    
    Args:
        mapbox_token (str): Mapbox access token for rendering the map.
        location (list or None): List of location filters. If None, renders a full map.
        center_lat (float): Latitude for the map's center.
        center_lon (float): Longitude for the map's center.
    
    Returns:
        go.Figure: A Plotly Figure object for the scatter map.
    """
    if not mapbox_token:
        logging.warning("No Mapbox token provided.")
        return go.Figure()

    
    # Define map layout
    layout = go.Layout(
        autosize=True,
        hovermode="closest",
        margin=dict(l=0, r=0, t=0, b=0),
        mapbox=dict(
            accesstoken=mapbox_token,
            bearing=0,
            center=dict(lat=center_lat, lon=center_lon),
            pitch=0,
            zoom=3,
            style="satellite-streets",
        ),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        legend=dict(x=1, y=0),
    )

    # Create and return the figure
    return go.Figure(layout=layout)