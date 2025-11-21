FFFFFF__copyright__ = (
    "Copyright Rio Tinto Exploration Pty Ltd (a Rio Tinto Group company), 2023"
)

import random

import rtx_vcs.app_db_data

"""
Contains style information for the application.

Put in css where possible, but sometimes it isn't possible (eg where python accesses it).
"""
left_menubar_width = 2

# Colours for downhole line traces
trace_colors = ["#a7906d", "#5abb5b", "#7f90c9", "#cc6f12", "#5f0785", "#ab8900", "#bf7ca2", "#2f8277", "#540008"]

# Colours for plot styling
grid_color = '#444444' # grid line colour
background_color = "#161a1d"

# Colours for the map view, to match in with css:
# see https://www.quackit.com/html/codes/color/color-tester.cfm?colorname=coral
map_dot_rtx = '#F08080' # lightcoral
map_dot_public = '#DB7093' #pale violetred
map_dot_in_vcs = '#FF7F50' #coral
map_dot_not_in_vcs = '#FFB6C1' #lightpink
map_dot_gpgd = 'skyblue'

map_grade_colorscale = 'Plasma'


def get_color(color_dict=None, colorby=None):
    if color_dict is None:
        color_dict = rtx_vcs.app_db_data.get_value_to_color()

    # if colorby does not exist in the dictionary, use a random color
    rcolor = "%06x" % random.randint(0xAAAAAA, 0xFFFFFF)
    if colorby is not None:
        color = color_dict.get(colorby, f'#{rcolor}')
    else:
        # to do - is this the right behaviour if colorby = None ? (not 'None')
        color = trace_colors[random.randint(0, 8)]

    # we explicitly choose to color 'None' according to the style sheet rather than DB
    # this way we can , in future, change according to dark/light mode ("theme")
    if colorby == 'None':
        color = background_color

    return color

reference_colors = ['#4169E1', '#8B0000'] 
title_row_color = '#555555'



def random_color():
    """Generates a bright color for better visibility in dark mode."""
    r = random.randint(100, 255)  # Avoid very dark colors
    g = random.randint(100, 255)
    b = random.randint(100, 255)
    return f'rgb({r}, {g}, {b})'