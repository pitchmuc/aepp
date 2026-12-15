#  Copyright 2023 Adobe. All rights reserved.
#  This file is licensed to you under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License. You may obtain a copy
#  of the License at http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software distributed under
#  the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR REPRESENTATIONS
#  OF ANY KIND, either express or implied. See the License for the specific language
#  governing permissions and limitations under the License.

from aepp import config
from aepp import connector
from .configs import *
from .__version__ import __version__
from typing import Any, Callable, Union
import re
from threading import Lock

## other libraries
from copy import deepcopy
from pathlib import Path
import json
from concurrent.futures import ThreadPoolExecutor

connection = None


def home(product: str = None, limit: int = 50):
    """
    Return the IMS Organization setup and the container existing for the organization
    Arguments:
        product : OPTIONAL : specify one or more product contexts for which to return containers. If absent, containers for all contexts that you have rights to will be returned. The product parameter can be repeated for multiple contexts. An example of this parameter is product=acp
        limit : OPTIONAL : Optional limit on number of results returned (default = 50).
    """
    global connection
    if connection is None:
        connection = connector.AdobeRequest(
            config_object=config.config_object, header=config.header
        )
    endpoint = config.endpoints["global"] + "/data/core/xcore/"
    params = {"product": product, "limit": limit}
    myHeader = deepcopy(connection.header)
    myHeader["Accept"] = "application/vnd.adobe.platform.xcore.home.hal+json"
    res = connection.getData(endpoint, params=params, headers=myHeader)
    return res

def setRetry(rety:int)->None:
    """
    Set the number of retry for the connection and the modules.
    Arguments:
        retry : REQUIRED : int to set the number of retry in case of connection error for the connection and the modules.
    """
    config.config_object["retry"] = rety
    if connection is not None:
        connection.retry = rety

def getPlatformEvents(
    limit: int = 50, n_results: Union[int, str] = "inf", prop: str = None, **kwargs
) -> dict:
    """
    Timestamped records of observed activities in Platform. The API allows you to query events over the last 90 days and create export requests.
    Arguments:
        limit : OPTIONAL : Number of events to retrieve per request (50 by default)
        n_results : OPTIONAL : Number of total event to retrieve per request.
        prop : OPTIONAL : An array that contains one or more of a comma-separated list of properties (prop="action==create,assetType==Sandbox")
            If you want to filter results using multiple values for a single filter, pass in a comma-separated list of values. (prop="action==create,update")
    """
    global connection
    if connection is None:
        connection = connector.AdobeRequest(
            config_object=config.config_object, header=config.header
        )
    endpoint = "https://platform.adobe.io/data/foundation/audit/events"
    params = {"limit": limit}
    if prop is not None:
        params["property"] = prop
    # myHeader = deepcopy(connection.header)
    lastPage = False
    data = list()
    while lastPage != True:
        res = connection.getData(endpoint, params=params)
        data += res.get("_embedded", {}).get("events", [])
        nextPage = res.get("_links", {}).get("next", {}).get('href','')
        if float(len(data)) >= float(n_results):
            lastPage = True
        if nextPage == "" and lastPage != True:
            lastPage = True
        else:
            start = nextPage.split("start=")[1].split("&")[0]
            queryId = nextPage.split("queryId=")[1].split("&")[0]
            params["queryId"] = queryId
            params["start"] = start
    return data


def __make_filename_safe__(filename, replacement="_"):
    # 1. Remove characters that are illegal in Windows or Linux
    # Windows: < > : " / \ | ? * # Linux: / (and NULL)
    filename = re.sub(r'[<>:"/\\|?*]', replacement, filename)
    # 2. Remove control characters (ASCII 0-31)
    filename = re.sub(r'[\x00-\x1f]', replacement, filename)
    # 3. Trim whitespace and trailing dots (Windows doesn't like trailing dots)
    filename = filename.strip().strip('.')
    # 4. Handle Windows Reserved Names (CON, PRN, AUX, NUL, COM1, LPT1, etc.)
    reserved_names = {
        "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5",
        "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2", "LPT3", "LPT4", "LPT5",
        "LPT6", "LPT7", "LPT8", "LPT9"
    }
    # Check the base name without extension
    base_name = os.path.splitext(filename)[0].upper()
    if base_name in reserved_names:
        filename = f"{replacement}{filename}"
    # 5. Length limit (standard for most file systems is 255 chars)
    if len(filename) > 255:
        filename = filename[:255]
    # 6. Default to a placeholder if the string is empty after cleaning
    return filename if filename else "unnamed_file"


def saveFile(
    module: str | None = None,
    file: object = None,
    filename: str = None,
    type_file: str = "json",
    encoding: str = "utf-8",
):
    """
    Save the file in the approriate folder depending on the module sending the information.
     Arguments:
          module: OPTIONAL: Module requesting the save file.
          file: REQUIRED: an object containing the file to save.
          filename: REQUIRED: the filename to be used.
          type_file: REQUIRED: the type of file to be saveed(default: json)
          encoding : OPTIONAL : encoding used to write the file.
    """
    if file is None or filename is None:
        raise ValueError("Require a object for file and a name for the file")
    here = Path(Path.cwd())
    if module is not None:
        folder = module.capitalize()
        new_location = Path.joinpath(here, folder)
    else:
        new_location = here
    if new_location.exists() == False:
        new_location.mkdir()
    filename = __make_filename_safe__(filename)
    if type_file == "json":
        filename = f"{filename}.json"
        complete_path = Path.joinpath(new_location, filename)
        with open(complete_path, "w", encoding=encoding) as f:
            f.write(json.dumps(file, indent=4))
    elif type_file == "txt":
        filename = f"{filename}.txt"
        complete_path = Path.joinpath(new_location, filename)
        with open(complete_path, "w", encoding=encoding) as f:
            f.write(file)
    else:
        filename = f"{filename}.{type_file}"
        complete_path = Path.joinpath(new_location, filename)
        with open(complete_path, "wb") as f:
            f.write(file)
    return complete_path

def __titleSafe__(text: str) -> str:
    """
    Create a safe title for a file name
    Arguments:
        text : REQUIRED : the text to be converted
    """
    valid_chars = "[^a-zA-Z0-9_\n\\.]"
    text = re.sub(valid_chars, "_", text)
    return text.lower()


def extractSandboxArtifacts(
    sandbox: 'ConnectObject' = None, 
    localFolder: Union[str, Path] = None,
    ootb: bool = True,
    filters: list = None,
    artifactTypes: str | list[str] = None,
    retry: int = 2,
    **kwargs
):
    """
    Extract the sandbox in the local folder.
    Arguments:
        sandbox: REQUIRED: the instance of a ConnectObject that contains the sandbox information and connection.
        localFolder: OPTIONAL: the local folder where to extract the sandbox. If not provided, it will use the current working directory and name the folder the name of the sandbox.
        ootb : OPTIONAL : If you want to also download the OOTB elements
        filters: OPTIONAL: a list of names to apply as filter when extracting the sandbox artifacts. It will filter Datasets, Schemas and based on the name passed (lower and partial match).
            Identities, Field Groups, Data Types, Classes will not be filtered.
        artifactTypes: OPTIONAL: the type of artifact to extract. Possible values are: 'class','schema','fieldgroup','datatype','descriptor','dataset','identity','mergepolicy','audience'. If not provided, it will extract all the artifacts.
        retry: OPTIONAL: the number of retry in case of connection error for the modules (default is 2)
    Possible kwargs:
        verbose : OPTIONAL : if set to True, will print verbose output during the extraction process
    """
    if sandbox is None:
        raise ValueError("You need to provide a ConnectObject instance with the sandbox information")
    if localFolder is None:
        mypath = Path('./') 
        completePath = mypath / f'{sandbox.sandbox}'
    else:
        completePath = Path(localFolder)
    if type(artifactTypes) == str:
        artifactTypes = [artifactTypes]
    elif artifactTypes is None:
        artifactTypes = []
    if filters is None:
        filters = []
    verbose = kwargs.get('verbose', False)
    if verbose:
        print(f"Extracting sandbox artifacts to {completePath}")
    from aepp import schema, catalog, identity,customerprofile, segmentation, tags
    sch = schema.Schema(config=sandbox,retry=retry)
    cat = catalog.Catalog(config=sandbox)
    ide = identity.Identity(config=sandbox)
    if verbose:
        print("Initialized schema, catalog, and identity managers")
    completePath.mkdir(exist_ok=True)
    globalConfig = {
        "imsOrgId":sandbox.org_id,
        "tenantId":f"_{sch.getTenantId()}",
        "sandbox":sandbox.sandbox
    }
    with open(f'{completePath}/config.json','w') as f:
        json.dump(globalConfig,f,indent=2)
    behavPath = completePath / 'behaviour'
    behavPath.mkdir(exist_ok=True)
    classPath = completePath / 'class'
    classPath.mkdir(exist_ok=True)
    schemaPath = completePath / 'schema'
    schemaPath.mkdir(exist_ok=True)
    fieldgroupPath = completePath / 'fieldgroup'
    fieldgroupPath.mkdir(exist_ok=True)
    fieldgroupPathGlobale = fieldgroupPath / 'global'
    fieldgroupPathGlobale.mkdir(exist_ok=True)
    datatypePath = completePath / 'datatype'
    datatypePath.mkdir(exist_ok=True)
    datatypePathGlobal = datatypePath / 'global'
    datatypePathGlobal.mkdir(exist_ok=True)
    descriptorPath = completePath / 'descriptor'
    descriptorPath.mkdir(exist_ok=True)
    identityPath = completePath / 'identity'
    identityPath.mkdir(exist_ok=True)
    datasetPath = completePath / 'dataset'
    datasetPath.mkdir(exist_ok=True)
    mergePolicyPath = completePath / 'mergePolicy'
    mergePolicyPath.mkdir(exist_ok=True)
    audiencePath = completePath / 'audience'
    audiencePath.mkdir(exist_ok=True)
    tagPath = completePath / 'tag'
    tagPath.mkdir(exist_ok=True)
    ## handling tags
    if verbose:
        print("Handling tags")
    tag_manager = tags.Tags(config=sandbox)
    all_tags = tag_manager.getTags()
    dict_id_name = {tag['id']:tag['name'] for tag in all_tags}
    with open(tagPath / "tags.json",'w') as f:
        json.dump(all_tags,f,indent=2)
    if verbose:
        print(f"Extracted {len(all_tags)} tags")
    myclasses = sch.getClasses()
    classesGlobal = sch.getClassesGlobal()
    behaviors = sch.getBehaviors()
    def writingFullFile(tuple_element):
        element,path,id_key,name,method = tuple_element
        try:
            if method is not None:
                definition = method(element[id_key],full=True,xtype='xed')
                file_name = __titleSafe__(definition.get(name,definition.get(id_key,'unknown')))
                with open(f"{path / file_name}.json",'w') as f:
                    json.dump(definition,f,indent=2)
            else:
                with open(f"{path / element[id_key]}.json",'w') as f:
                    json.dump(element,f,indent=2)
        except Exception as e: ### some geo data types are not available
            print(e)
    def writingFalseFile(tuple_element):
        element,path,id_key,name,method = tuple_element
        try:
            definition = method(element[id_key],full=False,xtype='xed')
            file_name = __titleSafe__(definition.get(name,definition.get(id_key,'unknown')))
            with open(f"{path / file_name}.json",'w') as f:
                json.dump(definition,f,indent=2)
        except Exception as e: ### some geo data types are not available
            pass
    if len(artifactTypes) == 0 or 'behavior' in artifactTypes:
        behavElements = [(element, behavPath, '$id', 'title', sch.getBehavior) for element in behaviors]
        with ThreadPoolExecutor(thread_name_prefix = 'behavior') as thread_pool:
            results = thread_pool.map(writingFullFile, behavElements)
    if len(artifactTypes) == 0 or 'class' in artifactTypes:
        ## writing classes
        if verbose:
            print(f"Extracted {len(myclasses) + len(classesGlobal)} classes")
        classesElements = [(element, classPath, '$id', 'title',sch.getClass) for element in myclasses]
        with ThreadPoolExecutor(thread_name_prefix = 'behavior') as thread_pool:
            results = thread_pool.map(writingFalseFile, classesElements)
        classGlobalElements = [(element, classPath, '$id', 'title',sch.getClass) for element in classesGlobal]
        with ThreadPoolExecutor(thread_name_prefix = 'classGlobal') as thread_pool:
            results = thread_pool.map(writingFullFile, classGlobalElements)
    myschemas = sch.getSchemas()
    if filters is not None and len(filters) > 0:
        myschemas = [schema for schema in myschemas if any(fil.lower() in schema.get('title','').lower() for fil in filters)]
    all_ids = [element['$id'] for element in myschemas]
    if verbose:
        print(f"Extracted {len(myschemas)} schemas")
    if len(artifactTypes) == 0 or 'schema' in artifactTypes:
        ## writing schemas
        schemaElement = [(element, schemaPath, '$id', 'title', sch.getSchema) for element in myschemas]
        with ThreadPoolExecutor(thread_name_prefix = 'schema') as thread_pool:
            results = thread_pool.map(writingFalseFile, schemaElement)
    myfgs = sch.getFieldGroups()
    all_ids += [element['$id'] for element in myfgs]
    if verbose:
        print(f"Extracted {len(myfgs)} field groups")
    if len(artifactTypes) == 0 or 'fieldgroup' in artifactTypes:
        ## writing field groups
        fgsElements = [(element, fieldgroupPath, '$id', 'title', sch.getFieldGroup) for element in myfgs]
        with ThreadPoolExecutor(thread_name_prefix = 'fieldgroup') as thread_pool:  
            results = thread_pool.map(writingFalseFile, fgsElements)
        if ootb:
            globalFgs = sch.getFieldGroupsGlobal()
            globalFgsElements = [(element, fieldgroupPathGlobale, '$id', 'title', sch.getFieldGroup) for element in globalFgs]
            with ThreadPoolExecutor(thread_name_prefix = 'globalFieldgroup') as thread_pool:
                results = thread_pool.map(writingFalseFile, globalFgsElements)
            ### exception for a fieldgroup not supported by default getFieldGroups endpoint
            myfg = sch.getFieldGroup('https://ns.adobe.com/experience/intelligentServices/event-journeyai-sendtimeoptimization-summary',full=True,xtype='xed')
            title_myfg = __titleSafe__(myfg.get('title',myfg.get('$id','unknown')))
            with open(f"{fieldgroupPathGlobale / title_myfg}.json",'w') as f:
                json.dump(myfg,f,indent=2)
    if len(artifactTypes) == 0 or "datatype" in artifactTypes:
        ## writing data types
        mydt = sch.getDataTypes()
        if verbose:
            print(f"Extracted {len(mydt)} data types")
        datatypeElements = [(element, datatypePath, 'meta:altId', 'title', sch.getDataType) for element in mydt]
        with ThreadPoolExecutor(thread_name_prefix = 'datatype') as thread_pool:
            results = thread_pool.map(writingFalseFile, datatypeElements)
        if ootb:
            globalDataTypes = sch.getDataTypesGlobal()
            globalDataTypesElements = [(element, datatypePathGlobal, 'meta:altId', 'title', sch.getDataType) for element in globalDataTypes]
            with ThreadPoolExecutor(thread_name_prefix = 'globalDatatype') as thread_pool:
                results = thread_pool.map(writingFalseFile, globalDataTypesElements)
    if len(artifactTypes) == 0 or "descriptor" in artifactTypes:
        ## writing descriptors
        descriptors = sch.getDescriptors()
        if verbose:
            print(f"Extracted {len(descriptors)} descriptors")
        descriptors = [desc for desc in descriptors if desc.get('xdm:sourceSchema','') in all_ids]
        descriptorsElements = [(element,descriptorPath,'@id',"@id",None) for element in descriptors]
        with ThreadPoolExecutor(thread_name_prefix = 'descriptors') as thread_pool:
            results = thread_pool.map(writingFullFile, descriptorsElements)
    if len(artifactTypes) == 0 or "dataset" in artifactTypes:
        datasets = cat.getDataSets(output='list')
        if filters is not None and len(filters) > 0:
            datasets = [dataset for dataset in datasets if any(fil.lower() in dataset.get('name','').lower() for fil in filters)]
        if verbose:
            print(f"Extracted {len(datasets)} datasets")
        for ds in datasets:
            if len(ds.get('unifiedTags',[])) > 0:
                tag_names = [dict_id_name.get(tag_id) for tag_id in ds.get('unifiedTags',[])]
                ds['unifiedTags'] = tag_names
            filename = __titleSafe__(ds.get('name',ds.get('tags',{}).get('adobe/pqs/table',[ds.get('id','unknown')])[0])).lower()
            with open(f"{datasetPath / filename}.json",'w') as f:
                json.dump(ds,f,indent=2)
    if len(artifactTypes) == 0 or "identity" in artifactTypes:
        ## writing identities
        identities = ide.getIdentities()
        if verbose:
            print(f"Extracted {len(identities)} identities")
        for el in identities:
            with open(f"{identityPath / el['code']}.json",'w') as f:
                json.dump(el,f,indent=2)
    if len(artifactTypes) == 0 or "mergepolicy" in artifactTypes:
        ## merge policies
        ups = customerprofile.Profile(config=sandbox)
        mymergePolicies = ups.getMergePolicies()
        if verbose:
            print(f"Extracted {len(mymergePolicies)} merge policies")
        for el in mymergePolicies:
            with open(f"{mergePolicyPath / el.get('id','unknown')}.json",'w') as f:
                json.dump(el,f,indent=2)
    ## audiences
    if len(artifactTypes) == 0 or "audience" in artifactTypes:
        mysegmentation = segmentation.Segmentation(config=sandbox)
        try:
            audiences = mysegmentation.getAudiences()
        except Exception as e:
            audiences = mysegmentation.getSegments()
        if filters is not None and len(filters) > 0:
            audiences = [audience for audience in audiences if any(fil.lower() in audience.get('name','').lower() for fil in filters)]
        if verbose:
            print(f"Extracted {len(audiences)} audiences")
        for el in audiences:
            safe_name = __titleSafe__(el.get('name','unknown'))
            if len(el.get('tags',[])) > 0:
                tag_names = [dict_id_name.get(tag_id) for tag_id in el.get('tags',[])]
                el['tags'] = tag_names
            with open(f"{audiencePath / safe_name}.json",'w') as f:
                json.dump(el,f,indent=2)

class _ExtractionContext:
    """Share resource claims and API listings across one dependency extraction."""

    def __init__(self) -> None:
        self._claimed: set[tuple[str, str]] = set()
        self._cache: dict[str, Any] = {}
        self._lock = Lock()

    def claim(self, resource_type: str, resource_id: str) -> bool:
        with self._lock:
            key = (resource_type, resource_id)
            if key in self._claimed:
                return False
            self._claimed.add(key)
            return True

    def get_cached(self, key: str, load: Callable[[], Any]) -> Any:
        with self._lock:
            if key not in self._cache:
                self._cache[key] = load()
            return self._cache[key]

    def add_resource(self, key: str, resource: dict[str, Any]) -> None:
        """Add a resource to an existing cached listing, deduplicating by $id."""
        resource_id = resource['$id']
        with self._lock:
            resources = self._cache[key]
            if not any(element.get('$id') == resource_id for element in resources):
                resources.append(resource)


def extractSandboxArtifact(
    sandbox: 'ConnectObject' = None,
    localFolder: Union[str, Path] = None,
    artifact: str = None,
    artifactType: str = None,
    retry: int = 2,
    **kwargs
):
    """
    Export a single artifact and its dependencies from the sandbox.
    Shared dependencies are extracted once per call, including recursive references.
    Arguments:
        sandbox: REQUIRED: the instance of a ConnectObject that contains the sandbox information and connection.
        localFolder: OPTIONAL: the local folder where to extract the sandbox. If not provided, it will use the current working directory and name the folder the name of the sandbox.
        artifact: REQUIRED: the id or the name of the artifact to export.
        artifactType: REQUIRED: the type of artifact to export. Possible values are: 'class','schema','fieldgroup','datatype','descriptor','dataset','identity','mergepolicy',audience'
        retry: OPTIONAL: the number of retry in case of connection error for the modules (default is 2)
    possible kwargs:
        verbose: OPTIONAL: whether to print verbose output (default is False)
    """
    verbose = kwargs.get('verbose', False)
    if sandbox is None:
        raise ValueError("You need to provide a ConnectObject instance with the sandbox information")
    if localFolder is None:
        mypath = Path('./') 
        completePath = mypath / f'{sandbox.sandbox}'
    else:
        completePath = Path(localFolder)
    completePath.mkdir(exist_ok=True)
    if verbose:
        print(f"Extracting sandbox artifacts to {completePath}")
    from aepp import schema,catalog, tags
    context = _ExtractionContext()
    sch = schema.Schema(config=sandbox,retry=retry)
    cat = catalog.Catalog(config=sandbox)
    globalConfig = {
        "imsOrgId":sandbox.org_id,
        "tenantId":f"_{context.get_cached('tenant_id', sch.getTenantId)}",
        "sandbox":sandbox.sandbox
    }
    with open(f'{completePath}/config.json','w') as f:
        json.dump(globalConfig,f,indent=2)
    ### taking care of tas
    tagPath = completePath / 'tag'
    tagPath.mkdir(exist_ok=True)
    tag_manager = tags.Tags(config=sandbox)
    all_tags = tag_manager.getTags()
    dict_tag_id_name = {tag['id']:tag['name'] for tag in all_tags}
    with open(f'{tagPath}/tags.json','w') as f:
        json.dump(all_tags,f,indent=2)
    if artifactType == 'class':
        __extractClass__(artifact,completePath,sandbox,retry,verbose,_context=context)
    elif artifactType == 'schema':
        __extractSchema__(artifact,completePath,sandbox,retry,verbose=verbose,_context=context)
    elif artifactType == 'fieldgroup':
        __extractFieldGroup__(artifact,completePath,sandbox,retry,verbose,_context=context)
    elif artifactType == 'datatype':
        __extractDataType__(artifact,completePath,sandbox,retry,verbose,_context=context)
    elif artifactType == 'dataset':
        __extractDataset__(artifact,completePath,sandbox,dict_tag_id_name=dict_tag_id_name,retry=retry,verbose=verbose,_context=context)
    elif artifactType == 'identity':
        __extractIdentity__(artifact,completePath,sandbox,retry=retry,verbose=verbose,_context=context)
    elif artifactType == 'mergepolicy':
        __extractMergePolicy__(artifact,completePath,sandbox,dict_tag_id_name=dict_tag_id_name,verbose=verbose,retry=retry,_context=context)
    elif artifactType == 'audience':
        __extractAudience__(artifact,completePath,sandbox,dict_tag_id_name=dict_tag_id_name,verbose=verbose,_context=context)
    else:
        raise ValueError("artifactType not recognized")

def __extractClass__(classEl: str,folder: Union[str, Path] = None,sandbox: 'ConnectObject' = None,retry: int = 2,verbose: bool = False, _context: _ExtractionContext = None):
    if _context is None:
        _context = _ExtractionContext()
    classPath = Path(folder) / 'class'
    classPath.mkdir(exist_ok=True)
    from aepp import schema
    sch = schema.Schema(config=sandbox,retry=retry)
    tenantId = _context.get_cached('tenant_id', sch.getTenantId)
    myclasses = _context.get_cached('classes', sch.getClasses)
    myclassesGlobal = _context.get_cached('global_classes', sch.getClassesGlobal)
    all_classes = myclasses + myclassesGlobal
    try:
        myclass = [el for el in all_classes if el.get('$id','') == classEl or el.get('title','') == classEl or el.get('meta:altId') == classEl][0]
    except IndexError:
        raise IndexError(f"The class '{classEl}' you want to extract is not present in the sandbox or the id/name provided is not correct")
    if not _context.claim('class', myclass['$id']):
        return
    if verbose:
        print(f"Extracting class {classEl}")
    if tenantId in myclass.get('$id',''):
        definition = sch.getClass(myclass['$id'],full=False,xtype='xed')
    else:
        definition = sch.getClass(myclass['$id'],full=True,xtype='xed')
    file_name = __titleSafe__(definition.get('title',definition.get('$id','unknown')))
    with open(f"{classPath / file_name}.json",'w') as f:
        json.dump(definition,f,indent=2)
    behaviors = definition.get("meta:extends",[""])
    mybeahav = [el for el in behaviors if el == 'https://ns.adobe.com/xdm/data/record' or el == 'https://ns.adobe.com/xdm/data/time-series' or el == 'https://ns.adobe.com/xdm/data/adhoc'][0]
    if not _context.claim('behaviour', mybeahav):
        return
    behavDef = sch.getBehavior(mybeahav,full=True,xtype='xed')
    behavPath = Path(folder) / 'behaviour'
    behavPath.mkdir(exist_ok=True)
    behav_file_name = __titleSafe__(behavDef.get('title',behavDef.get('$id','unknown')))
    with open(f"{behavPath / behav_file_name}.json",'w') as f:
        json.dump(behavDef,f,indent=2)

def __extractDataType__(dataType: str,folder: Union[str, Path] = None,sandbox: 'ConnectObject' = None,retry: int = 2,verbose:bool = False, _context: _ExtractionContext = None):
    if _context is None:
        _context = _ExtractionContext()
    dtPath = Path(folder) / 'datatype'
    dtPath.mkdir(exist_ok=True)
    dtPathGlobal = dtPath / 'global'
    dtPathGlobal.mkdir(exist_ok=True)
    from aepp import schema, datatypemanager
    sch = schema.Schema(config=sandbox,retry=retry)
    tenantId = _context.get_cached('tenant_id', sch.getTenantId)
    dts = _context.get_cached('datatypes', sch.getDataTypes)
    globalDts = _context.get_cached('global_datatypes', sch.getDataTypesGlobal)
    all_dts = dts + globalDts
    try:
        mydt = [el for el in all_dts if el.get('meta:altId','') == dataType or el.get('title','') == dataType or el.get('$id') == dataType][0]
    except IndexError:
        error_message = f"The data type '{dataType}' you want to extract is not present in the sandbox or the id/name provided is not correct"
        if not dataType.startswith('https://ns.adobe.com/'):
            raise IndexError(error_message)
        mydt = sch.getDataType(dataType,full=False,xtype='xed')
        if (
            not isinstance(mydt, dict)
            or not isinstance(mydt.get('$id'), str)
            or not mydt['$id']
            or mydt.get('definitions') is None
        ):
            raise IndexError(error_message)
        cache_key = 'datatypes' if tenantId in mydt['$id'] else 'global_datatypes'
        _context.add_resource(cache_key, mydt)
    if not _context.claim('datatype', mydt['$id']):
        return
    if verbose:
        print(f"Extracting data type {dataType}")
    if mydt.get('$id','') in ['http://schema.org/GeoShape', 'http://schema.org/GeoCoordinates', 'http://schema.org/GeoCircle']:
        mydt_manager = datatypemanager.DataTypeManager(mydt.get('meta:altId'),config=sandbox,retry=retry)
    else:
        mydt_manager = datatypemanager.DataTypeManager(mydt.get('$id'),config=sandbox,retry=retry)
    if tenantId in mydt.get('$id',''):
        definition = sch.getDataType(mydt.get('$id',''),full=False,xtype='xed')
        path_to_use = dtPath
    else:
        dt_id = mydt.get('$id','')
        if dt_id in ['http://schema.org/GeoShape', 'http://schema.org/GeoCoordinates', 'http://schema.org/GeoCircle']:
            dt_id = mydt.get('meta:altId')
        definition = sch.getDataType(dt_id,full=True,xtype='xed')
        path_to_use = dtPathGlobal
    file_name = __titleSafe__(definition.get('title',definition.get('meta:altId','unknown')))
    with open(f"{path_to_use / file_name}.json",'w') as f:
        json.dump(definition,f,indent=2)
    other_dts = list(mydt_manager.dataTypes.keys())
    if len(other_dts) > 0:
        for dt in other_dts:
            if dt == 'http://schema.org/GeoShape':
                dt = '_schema.org.GeoShape'
            elif dt == 'http://schema.org/GeoCoordinates':
                dt = '_schema.org.GeoCoordinates'
            elif dt == 'http://schema.org/GeoCircle':
                dt = '_schema.org.GeoCircle'
            __extractDataType__(dt,folder,sandbox,verbose=verbose,retry=retry,_context=_context)

def __extractFieldGroup__(fieldGroup: str,folder: Union[str, Path] = None,sandbox: 'ConnectObject' = None,retry: int = 2, verbose: bool = False, _context: _ExtractionContext = None):
    if _context is None:
        _context = _ExtractionContext()
    fgPath = Path(folder) / 'fieldgroup'
    fgPath.mkdir(exist_ok=True)
    fgPathGlobal = fgPath / 'global'
    fgPathGlobal.mkdir(exist_ok=True)
    from aepp import schema, fieldgroupmanager
    sch = schema.Schema(config=sandbox,retry=retry)
    tenantId = _context.get_cached('tenant_id', sch.getTenantId)
    fgs = _context.get_cached('fieldgroups', sch.getFieldGroups)
    globalFgs = _context.get_cached('global_fieldgroups', sch.getFieldGroupsGlobal)
    all_fgs = fgs + globalFgs
    try:
        myfg = [el for el in all_fgs if el.get('$id','') == fieldGroup or el.get('title','') == fieldGroup or el.get('meta:altId','') == fieldGroup][0]
    except IndexError:
        error_message = f"The field group '{fieldGroup}' you want to extract is not present in the sandbox or the id/name provided is not correct"
        if not fieldGroup.startswith('https://ns.adobe.com/'):
            raise IndexError(error_message)
        myfg = sch.getFieldGroup(fieldGroup,full=False,xtype='xed')
        if (
            not isinstance(myfg, dict)
            or not isinstance(myfg.get('$id'), str)
            or not myfg['$id']
            or myfg.get('definitions') is None
        ):
            raise IndexError(error_message)
        cache_key = 'fieldgroups' if tenantId in myfg['$id'] else 'global_fieldgroups'
        _context.add_resource(cache_key, myfg)
    if not _context.claim('fieldgroup', myfg['$id']):
        return
    if verbose:
        print(f"Extracting field group {fieldGroup}")
    myfg_manager = fieldgroupmanager.FieldGroupManager(myfg.get('$id'),config=sandbox,retry=retry)
    definition = sch.getFieldGroup(myfg['$id'],full=False,xtype='xed')
    if tenantId in myfg.get('$id',''):
        path_to_use = fgPath
    else:
        path_to_use = fgPathGlobal
    file_name = __titleSafe__(definition.get('title',definition.get('$id','unknown')))
    with open(f"{path_to_use / file_name}.json",'w') as f:
        json.dump(definition,f,indent=2)
    myfg_manager_dataTypes = list(myfg_manager.dataTypes.keys())
    if len(myfg_manager_dataTypes) > 0:
        def unpack_dt_call(dtElements):
            element,folder,sandbox,retry = dtElements
            __extractDataType__(element,folder,sandbox,retry,verbose=verbose,_context=_context)
        dtElements = [(element,folder,sandbox,retry) for element in myfg_manager_dataTypes]
        with ThreadPoolExecutor(thread_name_prefix = 'datatypes') as thread_pool:
            results = list(thread_pool.map(unpack_dt_call, dtElements))
    descriptors = myfg_manager.getDescriptors()
    if len(descriptors) > 0:
        descriptorPath = Path(folder) / 'descriptor'
        descriptorPath.mkdir(exist_ok=True)
        for descriptor in descriptors:
            if _context.claim('descriptor', descriptor['@id']):
                with open(f"{descriptorPath / descriptor['@id']}.json",'w') as f:
                    json.dump(descriptor,f,indent=2)
    classes = myfg_manager.classIds
    for cls in classes:
        __extractClass__(cls,folder,sandbox,retry,verbose=verbose,_context=_context)

def __extractSchema__(schemaEl: str,folder: Union[str, Path] = None,sandbox: 'ConnectObject' = None,retry: int = 2, _visited: set = None, verbose: bool = False, _context: _ExtractionContext = None):
    if _context is None:
        _context = _ExtractionContext()
    schemaPath = Path(folder) / 'schema'
    schemaPath.mkdir(exist_ok=True)
    from aepp import schema, schemamanager
    sch = schema.Schema(config=sandbox,retry=retry)
    myschemas = _context.get_cached('schemas', sch.getSchemas)
    try:
        myschema = [el for el in myschemas if el.get('$id','') == schemaEl or el.get('title','') == schemaEl or el.get('meta:altId') == schemaEl][0]
    except IndexError:
        raise IndexError(f"The schema '{schemaEl}' you want to extract is not present in the sandbox or the id/name provided is not correct")
    schema_id = myschema['$id']
    if _visited is not None and schema_id in _visited:
        return
    if not _context.claim('schema', schema_id):
        return
    if _visited is not None:
        _visited.add(schema_id)
    if verbose:
        print(f"Extracting schema {schemaEl}")
    definition = sch.getSchema(schema_id,full=False,xtype='xed')
    schema_manager = schemamanager.SchemaManager(schema_id,config=sandbox,retry=retry)
    file_name = __titleSafe__(definition.get('title',definition.get('$id','unknown')))
    with open(f"{schemaPath / file_name}.json",'w') as f:
        json.dump(definition,f,indent=2)
    # extract field groups
    fg_list = schema_manager.fieldGroupIds
    if len(fg_list) > 0:
        def unpack_fg_call(fgsElements):
            element,folder,sandbox,retry = fgsElements
            __extractFieldGroup__(element,folder,sandbox,retry,verbose=verbose,_context=_context)
        fgsElements = [(element,folder,sandbox,retry) for element in fg_list]
        with ThreadPoolExecutor(thread_name_prefix = 'fieldGroup') as thread_pool:
            results = list(thread_pool.map(unpack_fg_call, fgsElements))
    class_id = schema_manager.classId
    __extractClass__(class_id,folder,sandbox,retry,verbose=verbose,_context=_context)
    descriptors = schema_manager.getDescriptors()
    if len(descriptors) > 0:
        descriptorPath = Path(folder) / 'descriptor'
        descriptorPath.mkdir(exist_ok=True)
        for descriptor in descriptors:
            if _context.claim('descriptor', descriptor['@id']):
                with open(f"{descriptorPath / descriptor['@id']}.json",'w') as f:
                    json.dump(descriptor,f,indent=2)
            if descriptor.get('@type','') == 'xdm:descriptorIdentity':
                namespace = descriptor['xdm:namespace']
                __extractIdentity__(namespace,folder,sandbox,retry,verbose=verbose,_context=_context)
            if descriptor.get('xdm:destinationSchema') is not None:
                targetSchema = descriptor['xdm:destinationSchema']
                __extractSchema__(targetSchema,folder,sandbox,retry,_visited,verbose=verbose,_context=_context)
            


def __extractIdentity__(identityStr: str,folder: Union[str, Path] = None,sandbox: 'ConnectObject' = None,retry: int = 2, verbose: bool = False, _context: _ExtractionContext = None):
    if _context is None:
        _context = _ExtractionContext()
    from aepp import identity
    ide = identity.Identity(config=sandbox,retry=retry)
    identities = _context.get_cached('identities', ide.getIdentities)
    try:
        myIdentity = [el for el in identities if el.get('code','').lower() == identityStr.lower() or el.get('name','') == identityStr][0]
    except IndexError:
        raise IndexError(f"The identity {identityStr} you want to extract is not present in the sandbox or the code/name provided is not correct")
    if not _context.claim('identity', myIdentity['code'].lower()):
        return
    if verbose:
        print(f"Extracting identity {identityStr}")
    identityPath = Path(folder) / 'identity'
    identityPath.mkdir(exist_ok=True)
    file_name = __titleSafe__(myIdentity.get('code',myIdentity.get('name','unknown')))
    with open(f"{identityPath / file_name}.json",'w') as f:
        json.dump(myIdentity,f,indent=2)

def __extractDataset__(dataset: str,folder: Union[str, Path] = None,sandbox: 'ConnectObject' = None,dict_tag_id_name: dict = None, retry:int=2, _visited: set = None, verbose: bool = False, _context: _ExtractionContext = None, **kwargs):
    if _context is None:
        _context = _ExtractionContext()
    from aepp import catalog
    cat = catalog.Catalog(config=sandbox)
    datasets = _context.get_cached('datasets', cat.getDataSets)
    myDataset = None
    for key,value in datasets.items():
        if key == dataset or value.get('tags',{}).get('adobe/pqs/table',[''])[0] == dataset or value.get('name','') == dataset:
            if not _context.claim('dataset', key):
                return
            myDataset = deepcopy(value)
            myDataset['id'] = key
            if dict_tag_id_name is not None and len(myDataset.get('unifiedTags',[])) > 0:
                tag_names = [dict_tag_id_name.get(tag_id) for tag_id in myDataset.get('unifiedTags',[])]
                myDataset['unifiedTags'] = tag_names
            break
    if myDataset is None:
        raise IndexError(f"The dataset '{dataset}' you want to extract is not present in the sandbox or the id/name provided is not correct")
    datasetPath = Path(folder) / 'dataset'
    if verbose:
        print(f"Extracting dataset {dataset}")
    datasetPath.mkdir(exist_ok=True)
    file_name = __titleSafe__(myDataset.get('name',myDataset.get('tags',{}).get('adobe/pqs/table',[myDataset.get('id','unknown')])[0]))
    with open(f"{datasetPath / file_name}.json",'w') as f:
        json.dump(myDataset,f,indent=2)
    schema = myDataset.get('schemaRef',{}).get('id',None)
    if schema is not None:
        __extractSchema__(schema,folder,sandbox,retry,_visited,verbose=verbose,_context=_context)

def __extractMergePolicy__(mergePolicy: str = None,folder:Union[str, Path]=None, sandbox: 'ConnectObject' = None,dict_tag_id_name: dict = None,verbose:bool = False, retry: int = 2, _context: _ExtractionContext = None, **kwargs):
    if _context is None:
        _context = _ExtractionContext()
    from aepp import customerprofile
    ups = customerprofile.Profile(config=sandbox)
    mymergePolicies = _context.get_cached('mergepolicies', ups.getMergePolicies)
    mymergePolicy = [el for el in mymergePolicies if el.get('id','') == mergePolicy or el.get('name','') == mergePolicy][0]
    if not _context.claim('mergepolicy', mymergePolicy['id']):
        return
    if verbose:
        print(f"Extracting merge policy {mergePolicy}")
    if mymergePolicy['attributeMerge'].get('type','timestampOrdered') == 'dataSetPrecedence':
        list_ds = mymergePolicy['attributeMerge'].get('order',[])
        for ds in list_ds:
            __extractDataset__(ds,folder,sandbox,dict_tag_id_name=dict_tag_id_name,retry=retry,verbose=verbose,_context=_context)
    mergePolicyPath = Path(folder) / 'mergePolicy'
    mergePolicyPath.mkdir(exist_ok=True)
    with open(f"{mergePolicyPath / mymergePolicy.get('id','unknown')}.json",'w') as f:
        json.dump(mymergePolicy,f,indent=2)

def __extractAudience__(audienceName: str = None,folder:Union[str, Path]=None, sandbox: 'ConnectObject' = None,dict_tag_id_name: dict = None, verbose:bool = False, _context: _ExtractionContext = None, **kwargs):
    if _context is None:
        _context = _ExtractionContext()
    from aepp import segmentation
    mysegmentation = segmentation.Segmentation(config=sandbox) 
    audiences = _context.get_cached('audiences', mysegmentation.getAudiences)
    try:
        myaudience = [el for el in audiences if el.get('name','') == audienceName or el.get('id','') == audienceName][0]
    except IndexError:
        raise IndexError("The audience '{audienceName}' you want to extract is not present in the sandbox or the name/id provided is not correct")
    if not _context.claim('audience', myaudience['id']):
        return
    myaudience = deepcopy(myaudience)
    audiencePath = Path(folder) / 'audience'
    if verbose:
        print(f"Extracting audience {audienceName}")
    audiencePath.mkdir(exist_ok=True)
    safe_name = __titleSafe__(myaudience.get('name','unknown'))
    if len(myaudience.get('tags',[])) > 0 and dict_tag_id_name is not None:
        tag_names = [dict_tag_id_name.get(tag_id) for tag_id in myaudience.get('tags',[])]
        myaudience['tags'] = tag_names
    with open(f"{audiencePath / safe_name}.json",'w') as f:
        json.dump(myaudience,f,indent=2)