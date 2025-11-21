__copyright__ = (
    "Copyright Rio Tinto Exploration Pty Ltd (a Rio Tinto Group company), 2023"
)

from qdrant_client import QdrantClient
from qdrant_client.qdrant_remote import QdrantRemote
from qdrant_client.conversions import common_types as qtypes
from qdrant_client.http import models
from qdrant_client.http.models import Distance, VectorParams, CollectionStatus, PointStruct

from enum import Enum
import pathlib
import requests
import os
from datetime import datetime

try:
    import rtx_vcs.logging_functions as logging_functions
except Exception as ex:
    try:
        import logging_functions as logging_functions
    except Exception as ex:
        raise ex

# few clases to stop using strings
class QdrantOptimizeOption (str, Enum):
     low_mem_hi_speed = 'low_mem_hi_speed'
     low_mem_hi_precision = 'low_mem_hi_precision'
     hi_precision_hi_speed = 'hi_precision_hi_speed'

class QdrantHostType (str, Enum):
    web = 'web'
    local = 'local'
    memory = 'memory'


# set a gloval variables
_date_time = datetime.now().strftime("%d-%m-%Y")
# log all what happaning into the file with name:
_qdrant_log_filename = str(pathlib.Path(str(pathlib.Path(__file__).resolve().parent) +f'/logs/Qdrant_functions {_date_time}.log').resolve())
# defult folder to savve snapshots
_qdrant_snoapshots_dir = str(pathlib.Path(str(pathlib.Path(__file__).resolve().parent) +'/snapshots/').resolve())
# start log everything
_qdrant_logger = logging_functions.logging.getLogger(__name__)
# depends on the what option was selected for collection seach function will have a diferent configuration
_qdrant_optimize_option: QdrantOptimizeOption
# just saving it for the future
_qdrant_host_type:QdrantHostType


def getSnapShotsPath():
    return _qdrant_snoapshots_dir


# if something needs to be loged, here is the logger
def getLogger():
    return _qdrant_logger


# create Qdrant cliend object base on selected host_type:QdrantHostType 
def _getClient(host_type:QdrantHostType, host_adress:str = None, host_port:int = 6333, timeout:int = 10) -> QdrantClient:
    
    global _qdrant_host_type
    
    _result = None

    _host_adress_type = lambda host_type : 'link' if host_type == 'web' else 'path'

    if host_type in (QdrantHostType.web, QdrantHostType.local) and (host_adress is None):
        strError = f'Please provide {_host_adress_type(host_type)} for {host_type} client'
        raise ValueError(strError)
    else:
        try:
            if (host_type ==  QdrantHostType.web) and (host_adress is not None):
                _result = QdrantClient(host_adress, port = host_port, timeout= timeout)
            elif (host_type == QdrantHostType.local) and (host_adress is not None):
                _result = QdrantClient(path = host_adress) 
            elif (host_type == QdrantHostType.memory):
                _result = QdrantClient(":memory:")
            
            _qdrant_host_type = host_type
        except Exception as ex:
            _result = None
            logging_functions.logExceptionMessage(getLogger(), ex, 'getQdrantClient')
            raise ex
        finally:
            return _result


# helper to create web client
def getWebClient(host_adress = None, host_port:int = 6333) -> QdrantClient:
    return _getClient(QdrantHostType.web, host_adress, host_port)


# helper to create local client
def getLocalClient(host_adress = None) -> QdrantClient:
    return _getClient(QdrantHostType.local, host_adress)


# helper to create in memory instance
def getMemoryClient() -> QdrantClient:
    return _getClient(QdrantHostType.memory)


def getCollectionExists(client: QdrantClient, collection_name: str)-> qtypes.CollectionInfo:
    _collection_info = None

    try:
        _list_CollectionsResponse = client.get_collections()
        for _collection in _list_CollectionsResponse.collections:
                if _collection.name.lower() == collection_name.lower():
                    _collection_info = client.get_collection(collection_name = collection_name)
                    _logger = getLogger()
                    logging_functions.logInfo(_logger, f'{collection_name} exists, host {client.http.collections_api.api_client.host}, collection info: ', getCollectionExists)
                    logging_functions.logInfo(_logger, list(_collection_info), 'getCollectionExists')
                    break
    except Exception as ex:
            _collection_info = None
            logging_functions.logExceptionMessage(getLogger(), ex, 'getCollectionExists')
            raise ex   
    finally:
        return _collection_info


def setCustomCollection(
                        client: QdrantClient, 
                        collection_name: str,
                        vectors_config: models.VectorsConfig, 
                        optimizers_config: models.OptimizersConfigDiff,
                        quantization_config: models.ScalarQuantization
                        ) -> bool:

    _result = True
    try:
        if not client: 
            raise ValueError(f'QdrantClient cannot be null')
    
        _result = client.recreate_collection(
                                collection_name = collection_name,
                                vectors_config = vectors_config,
                                optimizers_config = optimizers_config,
                                quantization_config = quantization_config
                                )
    
    except Exception as ex:
            _result = False
            logging_functions.logExceptionMessage(getLogger(), ex, 'getQdrantClient')
            raise ex
    finally:
        return _result    


# inspared by https://qdrant.tech/dclient: QdrantClient,umentation/tutorials/optimize/
def setCollection(client: QdrantClient, collection_name: str, vector_size: int, vector_distance: Distance, qdrant_optimize_option: QdrantOptimizeOption) -> bool:
    
    _result = True
    global _qdrant_optimize_option

    try:
        if qdrant_optimize_option == QdrantOptimizeOption.hi_precision_hi_speed:

            _result = setCustomCollection(
                                client = client, 
                                collection_name = collection_name,
                                vectors_config = models.VectorParams(size = vector_size, distance = vector_distance), 
                                optimizers_config = models.OptimizersConfigDiff(memmap_threshold = 20000),
                                quantization_config = models.ScalarQuantization(
                                                                        scalar = models.ScalarQuantizationConfig(
                                                                                                            type = models.ScalarType.INT8,
                                                                                                            always_ram = True,
                                                                                                            ),
                                                                            )
                        )  
            
        elif qdrant_optimize_option == QdrantOptimizeOption.low_mem_hi_precision:
            _result =  setCustomCollection( 
                                client = client,
                                collection_name = collection_name,
                                vectors_config = models.VectorParams(size = vector_size, distance = vector_distance),
                                optimizers_config = models.OptimizersConfigDiff(memmap_threshold = 20000),
                                hnsw_config =   models.HnswConfigDiff(on_disk=True)
                                )
            
        elif qdrant_optimize_option == QdrantOptimizeOption.low_mem_hi_speed:
            _result = setCustomCollection( 
                                client = client,
                                collection_name = collection_name,
                                vectors_config = models.VectorParams(size = vector_size, distance = vector_distance),
                                optimizers_config = models.OptimizersConfigDiff(memmap_threshold = 20000),
                                quantization_config = models.ScalarQuantization(
                                                                    scalar = models.ScalarQuantizationConfig(
                                                                                                    type = models.ScalarType.INT8,
                                                                                                    always_ram = True,
                                                                                                ),
                                                            ),
                                )

        else:
            _result = client.recreate_collection(
                                collection_name = collection_name,
                                vectors_config = models.VectorParams(size = vector_size, distance = vector_distance),
                                )
              
        _qdrant_optimize_option = qdrant_optimize_option
    except Exception as ex:
            _result = False
            logging_functions.logExceptionMessage(getLogger(), ex, 'getQdrantClient')
            raise ex
    finally:
        return _result


def doBatchUpsert(client: QdrantClient, collection_name:str, ids, vectors, payloads):
    pass


def doCollectionSnapshot(client: QdrantClient, collection_name:str)-> tuple[bool, qtypes.SnapshotDescription]:
    _result = True
    try:
       _snapshot_description = client.create_snapshot(collection_name = collection_name)
    except Exception as ex:
            _result = False
            logging_functions.logExceptionMessage(getLogger(), ex, 'doCollectionSnapshot')
            raise ex
    finally:
        return [_result, _snapshot_description] 


def doRestoreCollectionFromSnapshot(client: QdrantClient, collection_name:str) -> bool:
    _result = True
    try:
        client.recover_snapshot(collection_name = collection_name, priority = qtypes.SnapshotPriority.SNAPSHOT)
    except Exception as ex:
            _result = False
            logging_functions.logExceptionMessage(getLogger(), ex, 'doRestoreCollectionFromSnapshot')
            raise ex
    finally:
        return _result
    

def doDeleteCollectionSnapShot(client: QdrantClient, collection_name:str, snapshot_name:str) -> bool:
    _result = True
    try:
        client.delete_snapshot(collection_name = collection_name,snapshot_name = snapshot_name)
    except Exception as ex:
            _result = False
            logging_functions.logExceptionMessage(getLogger(), ex, 'doDeleteCollectionSnapShot')
            raise ex
    finally:
        return _result


def doDeleteCollectionAllSnapShot(client: QdrantClient, collection_name:str) -> bool:
    _result = True
    try:
        if getCollectionExists(client, collection_name):
            _list_snapshots =  client.list_snapshots(collection_name=collection_name)
            for _snapshot in _list_snapshots:
                doDeleteCollectionSnapShot(client, collection_name, _snapshot.name)
    except Exception as ex:
            _result = False
            logging_functions.logExceptionMessage(getLogger(), ex, 'doDeleteCollectionSnapShot')
            raise ex
    finally:
        return _result


def doRetrieveCollectionSnapShot(client: QdrantClient, 
                                 collection_name:str, 
                                 _snapshot_description:qtypes.SnapshotDescription, 
                                 doDelete:bool = False,
                                 destination_filename: str = None 
                                 ) -> bool:
    _result = True
    _snapshot_name = _snapshot_description.name
    _host = client.http.snapshots_api.api_client.host
    _url = f'{_host}/collections/{collection_name}/snapshots/{_snapshot_name}'
    try:

        _request = requests.get(_url)
        if destination_filename is None:
            _destination_file_name = f'{_qdrant_snoapshots_dir}/{collection_name}/{_snapshot_name}'
        else:
            _destination_file_name = destination_filename

        os.makedirs(os.path.dirname(_destination_file_name), exist_ok=True)
        open(_destination_file_name, 'wb').write(_request.content)
    
        if doDelete:
            doDeleteCollectionSnapShot(client, collection_name, _snapshot_name)
    except Exception as ex:
            _result = False
            logging_functions.logExceptionMessage(getLogger(), ex, 'doRetrieveCollectionSnapShot')
            raise ex
    finally:
        return _result


def doRecoverCollectionFromFile(client: QdrantClient, collection_name: str, snapshot_name:str, source_file: str = None)->bool:
    _result = False

    if not getCollectionExists(client, collection_name):
        raise Exception(f'Collection {collection_name} does not exists!')
  
    _host = client.http.snapshots_api.api_client.host
    _url = f'{_host}/collections/{collection_name}/snapshots/upload'
    
    if source_file is None:
        _source_file = str(pathlib.Path(f'{_qdrant_snoapshots_dir}/{collection_name}/{snapshot_name}').resolve())
    else: 
        _source_file = source_file

    _payload = {}
    _files = [('snapshot',(snapshot_name,open(_source_file,'rb'),'application/octet-stream'))]
    _headers = {}
    
    
    try:
        _response = requests.request("POST", _url, headers=_headers, data=_payload, files=_files)
        _result = (_response.status_code == requests.codes.ok) 
        if not _result: 
            _response.raise_for_status()
    except Exception as ex: 
        logging_functions.logExceptionMessage(getLogger(), ex, 'doRecoverCollectionFromFile')
        raise ex
    finally:
        return _result


def getAliasExists(client: QdrantClient, alias_name: str) -> bool:
    _result = False
    try:
        _list_CollectionsAliasesResponse = client.get_aliases()
        for _alias in _list_CollectionsAliasesResponse.aliases:
            if _alias.alias_name.lower() == alias_name.lower():
                _logger = getLogger()
                _logger.info(f'{alias_name} exists, host {client.http.collections_api.api_client.host}')
                _result = True
                break
    except Exception as ex: 
        _result = False
        logging_functions.logExceptionMessage(getLogger(), ex, 'getAliasExists')
        raise ex
    finally:
        return _result


def doSwitchAlias(client: QdrantClient, collection_name: str, alias_name: str) -> bool:
    _result = False
    _host = client.http.snapshots_api.api_client.host
    _url = f'{_host}/collections/aliases'
    _action = {
                "actions": [
                        {
                            "delete_alias": {
                            "alias_name": alias_name
                                }
                        },
                        {
                            "create_alias": {
                                "alias_name": alias_name,
                                "collection_name": collection_name
                                    }
                        }
                ]
            }
    
    try:

        _response = requests.request("POST", url =_url, json = _action)
        _result = (_response.status_code == requests.codes.ok) 
        if not _result: 
            _response.raise_for_status()

    except Exception as ex:
            _result = False
            logging_functions.logExceptionMessage(getLogger(), ex, 'doSwitchAlias')
            raise ex
    finally:
        return _result    


def doCreateConnectionAlias(client: QdrantClient, collection_name: str, alias_name: str) -> bool:
    _result = getAliasExists(client = client, alias_name = alias_name)
    try:
        if not _result:
           _result = client.update_collection_aliases(
                            change_aliases_operations=[
                                            models.CreateAliasOperation(
                                                create_alias = models.CreateAlias(
                                                                            collection_name = collection_name,
                                                                            alias_name = alias_name
                                                                                )
                                                                        )
                                                        ]
                                            )
        else:
           _result = doSwitchAlias(client = client, collection_name = collection_name, alias_name = alias_name)
        
    except Exception as ex: 
        _result = False
        logging_functions.logExceptionMessage(getLogger(), ex, 'doCreateAlias')
        raise ex
    finally:
        return _result
    

      
    
    
