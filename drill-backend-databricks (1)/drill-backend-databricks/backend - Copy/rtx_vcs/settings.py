__copyright__ = "Copyright Rio Tinto Exploration Pty Ltd (a Rio Tinto Group company), 2023"

"""
Load AWS Credentials and s3 Bucket details from .env file
"""

import os
from dotenv import load_dotenv
import logging

dotenv_path = os.path.join(os.path.dirname(__file__), ".env")
load_dotenv(dotenv_path)

sdlc = os.environ.get("SDLC", 'no-sdlc')
git_tag = os.environ.get("GIT_TAG", 'no-git-tag')

access_key_id = os.environ.get("AWS_ACCESS_KEY_ID")
secret_access_key = os.environ.get("AWS_SECRET_ACCESS_KEY")
session_token = os.environ.get("AWS_SESSION_TOKEN")
bucket_name = os.environ.get("BUCKET_NAME")
labeling_jobs_bucket_name = os.environ.get("LABELING_JOBS_BUCKET_NAME", default='rtx-eds-drill-core-image-library')
mineral_bucket_name = os.environ.get("MINERAL_BUCKET_NAME")
imago_bucket_name = os.environ.get("IMAGO_BUCKET_NAME", default='rtx-dx-aar-pre')
prefix_tile_images = os.environ.get("PREFIX_TILE_IMAGES")
row_masked_images_prefix = os.environ.get("PREFIX_ROW_MASKED_IMAGES")
row_images_prefix = os.environ.get("PREFIX_ROW_IMAGES")
# we dont actually have any good box photos yet. These probably need to be the 'cropped' versions that we may not have exported yet.
box_images_prefix = os.environ.get("PREFIX_BOX_IMAGES")
prefix_feature_vec = os.environ.get("PREFIX_NAME_FV")
prefix_metadata = os.environ.get("PREFIX_NAME_METADATA")
prefix_umap_vec = os.environ.get("PREFIX_UMAP")
prefix_demo_data = os.environ.get("PREFIX_DEMO_DATA")
metadata_filename = os.environ.get("METADATA_FILENAME")
umap_vec_filename = os.environ.get("UMAP_FILENAME")
region_name = os.environ.get("REGION_NAME", default='ap-southeast-2')

aws_region = os.environ.get("AWS_REGION", default='ap-southeast-2')
aws_sts_endpoint_url = os.environ.get("AWS_STS_ENDPOINT", default='https://sts.ap-southeast-2.amazonaws.com')

# this is used for the 'single hole' page hole/project list - move to live GOMS at some stage
goms_filename = os.environ.get("DEMO_DATA_GOMS")
# this is used for the 'project' page map - move to live GOMS at some stage
goms_collars_filename = os.environ.get("DEMO_DATA_GOMS_COLLARS")
token = os.environ.get("MAPBOXACCESS") # Token used for Mapbox Satellite map - Stored on Posit Connect

suppress_callback_exceptions =  os.environ.get("SUPPRESS_CALLBACK_EXCEPTIONS", default = "ON") == "ON"


# Environment variables
image_thumbnail_eds_alias = os.environ.get("IMAGE_THUMBNAIL_EDS_ALIAS", default='loap-rtx-eds-image-t-9xc8mko6mbdni8nwzgo496jbaps2a--ol-s3')
image_thumbnail_dx_alias = os.environ.get("IMAGE_THUMBNAIL_DX_ALIAS", default='dx-loap-rtx-eds-imag-rxhdqig3ygjaknum38th94jbaps2a--ol-s3')


labeling_jobs_prefix = os.environ.get("LABELING_JOBS_PREFIX", default='for-labelling/sam-points')
segmentation_bucket_name = os.environ.get("SEGMENTATION_BUCKET_NAME", default=bucket_name)
segmentation_jobs_prefix = os.environ.get("SEGMENTATION_JOBS_PREFIX", default='for-labelling/sam-points/sam-lambda')
segmentation_processing_prefix = os.environ.get("SEGMENTATION_PROCESSING_PREFIX", default='for-processing/rtx-unprocessed-rows')

annotation_tool_prefix = os.environ.get("ANNOTATION_TOOL_PREFIX", default='vcs_metadata/annotation-tool')
gt_lg_user_email = os.getenv('GT_LG_USER_EMAIL', default="ankita.singh2@riotinto.com")
# Sagemaker Execution Role for Groundtruth with Lambda Permissions
smgt_role_arn = os.environ.get("SMGT_ROLE_ARN", default="arn:aws:iam::875692031918:role/AmazonSageMaker-ExecutionRole-GT")
# Virtual Core Shed Worker Team
smgt_workteam_arn = os.environ.get("SMGT_WORKTEAM_ARN", default="arn:aws:sagemaker:ap-southeast-2:875692031918:workteam/private-crowd/rtx-virtual-core-shed")
# PRE and POST Lambda for Groudtruth Labels
lambda_pre_task_arn = os.environ.get("LAMBDA_PRE_TASK_ARN",default= "arn:aws:lambda:ap-southeast-2:875692031918:function:groundtruth-PRE-KeypointAdjustment")
lambda_post_task_arn = os.environ.get("LAMBDA_POST_TASK_ARN", default="arn:aws:lambda:ap-southeast-2:875692031918:function:groundtruth-POST-KeypointAdjustment")


# where to find data for the about/help pages (pre-db)
about_folder = 'vcs_metadata/about-and-help/'
about = 'about.csv'
help = 'help.csv'
requests = 'requests.csv'

# these are default images to display for data not yet available
# todo - decide exactly what we want these photos to look like and say
tiles_images_na = 'default-images/NO_BOX_AVAILABLE.jpg'
row_images_na = 'default-images/NO_ROW_NOT_AVAILABLE.jpg'
box_images_na = 'default-images/NO_BOX_NOT_AVAILABLE.jpg'

# QDRANT Vector Database
qdrant_host = 'rtx-eds-qdrant.359655236732.aws.riotinto.org'
qdrant_snapshots_s3_name = 'qdrant/snapshots'
is_collection_alias = os.environ.get("QDRANT_ALIAS", default='rtx-eds-image-similarity') 

is_cosine_vector_name = 'cosine'

# secret name with db connection information
# to read secret we have to set the AWS region
app_db_aws_secret_region_name = aws_region
app_db_aws_secret_arn =  os.environ.get('APP_DB_SECRET_ARN')
coresights_db_secret_arn = os.environ.get('CORESIGHTS_DB_SECRET_ARN')
databricks_secret_arn = os.environ.get('DATABRICKS_SECRET_ARN')



# label verification paths
auto_sam_s3_prefix = 'for-labelling/sam-points/sam-lambda/'

# AKH put this back to make sure we covered in cace of issues with database connection
project_geolocations = os.environ.get("PROJECT_GEOLOC_PARQUET")

EXCLUDE_CONTINUOUS = ['MID_DEPTH', 'SAMPTO', 'NORTH', "EAST", "WGS84_WORLD_LL_Calc_X", "WGS84_WORLD_LL_Calc_Y"] # LEAVE SAMPFROM for now as the default
EXCLUDE_CATEGORICAL = ['HOLEID', 'PROJECTCODE', 'ProjectName', 'geometry']

# Data / page limits
IMAGE_MAX_DEPTH = 1000
MAX_TILES = 20
MAX_PLOTS = 8
SV_MAX_PLOTS = 4
DEFAULT_IMAGE_START_DEPTH = 150
DEFAULT_IMAGE_END_DEPTH = 200
DEFAULT_IMAGE_MAX_DEPTH = 800
DEFAULT_IMAGE_MIN_DEPTH = 0
MAX_STATS_PLOTS = 4


class DataSource():
    """ Define the expected set of data sources"""
    def __init__(self, data_sources=None, database_type_options=None):
        if data_sources is None:
            self.data_sources = ['goms', 'gpgd', 'nvcl']
        else:
            self.data_sources = data_sources
        self.goms = 'goms'
        self.gpgd = 'gpgd'
        self.nvcl = 'nvcl' # aka hylogger
        
        self.goms_name = 'RTX GOMS'
        self.gpgd_name = "RTX GPGD (partial)"
        self.nvcl_name = "NVCL Hylogger"
        
        if database_type_options is None:
            self.database_type_options = [
                [self.goms_name, self.goms],
                [self.gpgd_name, self.gpgd],
                [self.nvcl_name, self.nvcl]
            ]
        else:
            self.database_type_options = database_type_options
        
    def get_data_source(self, source_name):
        if source_name in self.data_sources:
            return getattr(self, source_name)
        else:
            raise ValueError(f"Data source '{source_name}' is not valid. Valid sources are: {self.data_sources}")
   



data_sources = DataSource()

log_level_mapping = {
    'CRITICAL': logging.CRITICAL,
    'ERROR': logging.ERROR,
    'WARNING': logging.WARNING,
    'INFO': logging.INFO,
    'DEBUG': logging.DEBUG,
    'NOTSET': logging.NOTSET,
}
log_level = os.getenv('LOG_LEVEL', 'INFO').upper()

# Page display
# All new pages must be listed here to appear in the menus
home_items = {
    '/': ' Home '
    # todo - about/help
}


search_items = {
    'map-view': 'Map View',
    'project': 'Project View',
    'geo-m4-search?search_type=geo&project_condition=equal&assay_condition=gte&lith_condition=equal&alt_condition=equal&search_limit=50': 'Geochem & Lithology',    
    'search-similar-tiles-qdrant': 'Image Similarity Search',
    'geo-m4-search?search_type=M4': 'M4 Search'
}

drillhole_items = {    
    'downhole': 'Drillhole Downhole',
    'stats-view': 'Drillhole Stats',
    'imagesearch': 'Drillhole Core Images',
    'downhole-tabular': 'Drillhole Vein Logs', 
    # 'm4-sample': 'M4 Sample',  
    # 'm4-stats': 'M4 Stats'
}

# TODO - do we want separate dropdowns? Possibly.
sample_items = {    
    # 'm4-sample': 'M4 Sample',
    # 'm4-stats': 'M4 Stats View', 
    'm4-sample': 'M4 Sample',  
    'm4-stats': 'M4 Stats'
}
tooling_items = {    
    'label-core-boxes': 'Create labeling job',  
    'verify-masks': 'Verify Masks'
}

reference_menu = {
    'about?section=vcs': "About VCS",
    'about?section=help': "Help",
    'about?section=feedback': "Feedback",
    'minerals': "Mineral Library"
}

logging_menu_items = {
    # 'logging-lithology': 'Lithology Demo',
    'logging-veins': 'Vein Model Inspection',
    'logging-minerals': 'LIBS Mineral Logging',
}


# downhole defaults and such

DEFAULT_CONTINUOUS_VAR = 'Cu_ppm'
DEFAULT_CATEGORICAL_VAR = 'Lith1'
DEFAULT_PETROPHYSICS_VAR = 'geophysmagsus_si'
MID_DEPTH = 'mid_depth'
FROM_DEPTH = "sampfrom"
TO_DEPTH = "sampto"

## M4 settings
# These are the field mappings to the BrukerM4_Combined.csv NOT the counts table!!
SAMPLE_FIELD = 'ParentSampleID'
BATCH_FIELD = 'LabWorkOrder'
FRACTION_SIZE_FIELD = 'FractionSize'
FRACTION_TYPE_FIELD = 'FractionType'
UNIQUE_ID_FIELD = 'CHECKID'
FILENAME_FIELD = 'LabSampleID'
X_FIELD = 'LongitudeWGS84'
Y_FIELD = 'LatitudeWGS84'

# Specific column names in the M4 data for the Counts table. 
M4_COUNTS_CHECKID_FIELD = 'checkid' # if set to CHECKID will probably fail due to clashes, DX is now all lowercase

MINERALOGY = 'mineralogy' # switch back to lower case m for Athena
DEFAULT_M4_ELEMENT = 'fe_counts' #'Fe_counts'

DEFAULT_CATEGORICAL_VAR_M4 = MINERALOGY
DEFAULT_CONTINUOUS_VAR_M4 = DEFAULT_M4_ELEMENT

DX_M4_COUNTS_TABLE = 'rtx.app_vcs_pilot.mv_m4_counts'
DX_M4_SUMMARY_TABLE = 'rtx.app_vcs_pilot.mv_m4_bruker_combined_raw'
DX_M4_COUNTS_SEARCH_TABLE =  'rtx.app_vcs_pilot.mv_m4_vcs_counts_search'


LOCATIONS = ['Australia', 'Finland']

# todo - auto-generate in future... #TODO check if still in use - there is now a function for this in data.py
MINERALS = ['AlCaSilicate', 'AlFeSilicate', 'AlFeSilicateZn', 'AlKSilicate', 'AlMnSilicate', 'AlOxide', 'AlSilicate', 'Amphibole', 'Ancylite', 'Apatite', 'AsOxide',
            'Barite', 'BiOxide', 'BiPhase', 'BrBearing',
            'Carbonate', 'Cassiterite', 'CeFeSilicate', 'Celestine', 'Chalcopyrite', 'Chloritoid', 'Chromite', 'Cinnabar', 'Clinopyroxene', 'Columbite', 'ColumbiteMn', 'CoOxide', 'CuOxide', 'CuPbSulphide',
            'Epidote', 'FeAlSilicate_Alm', 'FeOxide', 'FeSilicate', 'FeSulphide', 'FeSulphideAs', 'FeSulphideCoAs', 'FeSulphideCu', 'FeSulphideNi', 'FeSulphidePb', 'FeSulphideSb', 'FeSulphideZn',
            'Galena', 'Ilmenite', 'IlmeniteMn', 'Leucoxene', 'Marshite', 'MgAlOxide', 'MnOxide', 'Molybdenite', 'Monazite', 'NbBearing', 'PbOxide', 'Perovskite', 'Quartz',
            'REESilicate', 'Rutile', 'Sillimanite', 'Tapiolite', 'Thorite', 'Titanite', 'Tourmaline',
            'Unknown', 'Vanadite', 'VBearing', 'WOxide', 'Xenotime', 'YFeSilicate', 'Zircon', 'ZnOxide']



ELEMENTS = ['Ag_pct', 'Al2O3_pct', 'As_pct', 'Au_pct', 'BaO_pct', 'Bi_pct', 'Br_pct',
            'CaO_pct', 'Cd_pct', 'Ce2O3_pct', 'Cl_pct', 'Co_pct', 'Cr2O3_pct', 'Cs_pct', 'Cu_pct,'
            'Fe2O3_pct', 'Ga_pct', 'Ge_pct', 'HfO2_pct', 'Hg_pct', 'I_pct', 'K2O_pct',
            'La2O3_pct','MgO_pct','MnO_pct','Mo_pct','Na2O_pct','Nb_pct','NiO_pct',
            'P2O5_pct','Pb_pct','Pd_pct','Pt_pct,'
            'Rb_pct','Sb_pct','Se_pct','SiO2_pct','Sn_pct','SO3_pct','SrO_pct',
            'Ta_pct','Te_pct','ThO2_pct','TiO2_pct','Tl_pct','UO2_pct','V_pct','W_pct','Y2O3_pct','ZnO_pct','Zr_pct']

ELEMENT_COUNTS = ['ag_counts', 'au_counts'] # TBC


# locations available as dropdown filters
# is there a way to auto generate this from the python configuration file and list comprehension (eg label: i for i in ...)
all_location_list = [
    {'label': 'Australia', 'value': 'rtx_data.locations.AUSTRALIA_WGS84'},
    {'label': 'North America', 'value': 'rtx_data.locations.NORTH_AMERICA_WGS84'},
    {'label': 'South America', 'value': 'rtx_data.locations.SOUTH_AMERICA_WGS84'},
    {'label': 'Asia America', 'value': 'rtx_data.locations.ASIA_WGS84'},
    {'label': 'Africa', 'value': 'rtx_data.locations.AFRICA_WGS84'},
    {'label': 'Europe', 'value': 'rtx_data.locations.EUROPE_WGS84'},
]

plot_downhole_width = 1300

left_sidebar_css = 'sidebar-left-div'
# right_sidebar_css = 'right-content right_plot_tabs'
right_sidebar_css = 'right-content right_plot_tabs'
label_css = 'text-xs text-lightLinen font-robo'
input_css = 'input-menu-style'
main_container_css = 'col-sm-12 datapage-main'
main_div_css ='container-fluid'
# drop downs for the main page controls
data_dropdown_css = 'custom_dropdown'
data_default_dropdown_css = 'custom_dropdown_default'
data_dropdown_multi_css = 'custom-multi-dropdown'
# drop downs for the plot options
plot_dropdown_css = 'custom_dropdown'
plot_dropdown_multi_css = 'custom-multi-dropdown'
plotoptions_downhole_css = "plotoptions-controls-group"
plotoptions_downhole_group_col_css = "plotoptions-group-col"
plotoptions_downhole_group_row_css = "plotoptions-group-row"
