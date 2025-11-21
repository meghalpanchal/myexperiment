__copyright__ = "Copyright Rio Tinto Exploration Pty Ltd (a Rio Tinto Group company), 2024"

# Simple desurvey calculations
import logging
import math
import pandas


def desurvey_straight(start_position, dip, azimuth, distance):
    """
    Desurvey from the start_position [x, y, z] by 'distance' down the hole, using a straight line aligned to the dip and azimuth.

    start_position: an array [x, y, z] of the position to calculate the straight line desurvey from
    dip: degrees above horizontal (eg -90 for vertically down)
    azimuth: degrees east of north
    distance: the distance down the hole to go (positive)

    return: the position down the hole 'depth' below the start_position in [x1, y1, z1]
    """
    assert 0 <= azimuth <= 360, 'Azimuth must be in range [0 to 360]' # CHATTISGAR has azimuth=360

    # https://gis.stackexchange.com/questions/13484/how-to-convert-distance-azimuth-dip-to-xyz
    # where dip is degrees above horizontal
    # where azimuth is degrees east of north

    dz = math.sin(math.radians(dip)) * distance

    horizontal_change = math.cos(math.radians(dip)) * distance

    dx = math.sin(math.radians(azimuth)) * horizontal_change
    dy = math.cos(math.radians(azimuth)) * horizontal_change

    end_position = [start_position[0] + dx,
                    start_position[1] + dy,
                    start_position[2] + dz]

    logging.debug(f'Projecting using a straight line from {start_position} by {distance} down the hole, with dip {dip} and azimuth {azimuth}. Desurveyed to: {end_position}')

    return end_position


def add_missing_desurvey_points(survey_df, collar_df):
    """
    Look for specific issues in the desurvey table, and add the missing data.

    Issue 1: Desurvey missing toe: Max depth in desurvey table does not match depth of hole according to collar table max_hole_depth.
    Fix: Add a straight line segment from the deepest survey point to the toe of the hole.

    Issue 2: Desurvey missing collar: Min depth in desurvey table is not 0 (collar)
    Fix: Add a straight line segmenet from the shallowest survey point to the collar of the hole.
    Use the dip/azimuth of the shallowest position, even if this may not be correct.
    Alternate to consider: project straight up.
    Alternate to consider: just add collar location (but sometimes it is missing elevation).
    """
    # check every hole in the (de)surveyed table
    new_entries = []
    for hole in survey_df['holeid'].unique():

        hole_df = survey_df.loc[survey_df['holeid'] == hole]
        projectcode = hole_df['projectcode'].values[0]

        # determine the deepest and shallowest survey points
        max_depth_survey = hole_df['depth'].max()
        min_depth_survey = hole_df['depth'].min()

        # find the corresponding hole entry in the collar table
        collar_row = collar_df.loc[collar_df['holeid'] == hole]
        depth_collar_table = collar_row['depth'].values[0]

        # Issue 1: (usually when there is only an entry for the collar and not the toe)
        if max_depth_survey < depth_collar_table:
            logging.info(f"Hole ID: {hole} is missing toe from de-survey (hole depth {depth_collar_table} vs max survey depth {max_depth_survey}). Adding in...")

            max_depth_row = hole_df.loc[hole_df['depth'] == max_depth_survey]
            start_position = max_depth_row[['x', 'y', 'z']].values.flatten().tolist()
            dip = max_depth_row['dip'].values[0]
            azimuth = max_depth_row['azimuth'].values[0]
            distance = depth_collar_table - max_depth_survey

            end_position = desurvey_straight(start_position, dip, azimuth, distance)

            new_entry = [projectcode,
                         hole,
                         depth_collar_table,
                         end_position[0],
                         end_position[1],
                         end_position[2],
                         dip,
                         azimuth]
            new_entries.append(new_entry)

        # Issue 2: (no entry for the collar in the survey table)
        if min_depth_survey > 0:
            logging.info(f"Hole ID: {hole} is missing collar from de-survey (min survey depth {min_depth_survey}). Adding in...")

            min_depth_row = hole_df.loc[hole_df['depth'] == min_depth_survey]
            dip = min_depth_row['dip'].values[0]
            azimuth = min_depth_row['azimuth'].values[0]

            if pandas.notna(collar_row['rl'].values[0]):
                end_position = collar_row[['east', 'north', 'rl']].values.flatten().tolist()
            else:
                start_position = min_depth_row[['x', 'y', 'z']].values.flatten().tolist()
                # negative distance ie "travel up the hole"
                distance = 0 - min_depth_survey
                end_position = desurvey_straight(start_position, dip, azimuth, distance)

            new_entry = [projectcode,
                         hole,
                         0,
                         end_position[0],
                         end_position[1],
                         end_position[2],
                         dip,
                         azimuth]
            new_entries.append(new_entry)

    new_surveys = pandas.DataFrame(new_entries, columns=['projectcode', 'holeid', 'depth', 'x', 'y', 'z', 'dip', 'azimuth'])
    # ignore index is important so that the concat reindexes with all the new entries
    survey_df = pandas.concat([survey_df, new_surveys], ignore_index=True)
    return survey_df
