__copyright__ = (
    "Copyright Rio Tinto Exploration Pty Ltd (a Rio Tinto Group company), 2023"
)


import os
import logging


#  https://docs.python.org/3/howto/logging-cookbook.html#logging-cookbook
# 
# set up logging to file - see previous section for more details
def get_logging_with_file(strFullFileName:str, LoggerName:str):
    os.makedirs(os.path.dirname(strFullFileName), exist_ok=True)

    logging.basicConfig(level=logging.DEBUG,
                    format='%(asctime)s %(name)-12s %(levelname)-8s %(message)s',
                    datefmt='%d-%m %H:%M',
                    filename= strFullFileName,
                    filemode='a')
    # define a Handler which writes INFO messages or higher to the sys.stderr
    _logger_console = logging.StreamHandler()
    _logger_console.setLevel(logging.INFO)
    # set a format which is simpler for console use
    _logger_formatter = logging.Formatter('%(name)-12s: %(levelname)-8s %(message)s')
    # tell the handler to use this format
    _logger_console.setFormatter(_logger_formatter)
    # add the handler to the root logger
    logging.getLogger('').addHandler(_logger_console)
    
    _logger = logging.getLogger(LoggerName)
    _logger.info(f' init {LoggerName}')
    
    return _logger

def logExceptionMessage(logger, ex:Exception, modulename:str):
    if logger is not None:
        logger.exeption(ex)
        #logger.error((f"Unexpected {ex=}, {type(ex)=}"))
    

def logInfo(logger, strInfor:str, modulename:str):
    if logger is not None:
        logger.info(f'From {modulename} - {strInfor}' )
