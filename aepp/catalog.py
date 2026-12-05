#  Copyright 2023 Adobe. All rights reserved.
#  This file is licensed to you under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License. You may obtain a copy
#  of the License at http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software distributed under
#  the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR REPRESENTATIONS
#  OF ANY KIND, either express or implied. See the License for the specific language
#  governing permissions and limitations under the License.

import aepp
from dataclasses import dataclass
from aepp import connector
from aepp.manager_utils import __searchAttrAlgo__,__cleanPath__,__transformationDict__,__simpleDeepMerge__, __accessorAlgo__,__searchAlgo__
import pandas as pd
from copy import deepcopy
from typing import Union
import time
import codecs
import json
import logging
from itertools import zip_longest
import re
from .configs import ConnectObject


@dataclass
class _Data:

    def __init__(self):
        self.table_names = {}
        self.schema_ref = {}
        self.ids = {}
        self.infos = pd.DataFrame()


class Catalog:
    """
    Catalog class from the AEP API. This class helps you to find where the data are coming from in AEP.
    More details here : https://www.adobe.io/apis/experienceplatform/home/api-reference.html#
    It possess a data attribute that is containing information about your datasets. 
    Arguments:
        config : OPTIONAL : ConnectObject or a dictionary with key similar to the aepp.config.config_object
        header : OPTIONAL : header object  in the config module (DO NOT MODIFY)
        loggingObject : OPTIONAL : If you want to set logging capability for your actions.
    kwargs:
        kwargs value will update the header
    """
    loggingEnabled = False
    logger = None

    def __init__(self,
                config : Union[dict,ConnectObject]=aepp.config.config_object,
                header : dict=aepp.config.header,
                loggingObject:dict=None,
                **kwargs):
        if loggingObject is not None and sorted(["level","stream","format","filename","file"]) == sorted(list(loggingObject.keys())):
            self.loggingEnabled = True
            self.logger = logging.getLogger(f"{__name__}")
            self.logger.setLevel(loggingObject["level"])
            if type(loggingObject["format"]) == str:
                formatter = logging.Formatter(loggingObject["format"])
            elif type(loggingObject["format"]) == logging.Formatter:
                formatter = loggingObject["format"]
            if loggingObject["file"]:
                fileHandler = logging.FileHandler(loggingObject["filename"])
                fileHandler.setFormatter(formatter)
                self.logger.addHandler(fileHandler)
            if loggingObject["stream"]:
                streamHandler = logging.StreamHandler()
                streamHandler.setFormatter(formatter)
                self.logger.addHandler(streamHandler)
        if type(config) == dict: ## Supporting either default setup or passing a ConnectObject
            config = config
        elif type(config) == ConnectObject:
            header = config.getConfigHeader()
            config = config.getConfigObject()
        self.connector = connector.AdobeRequest(
            config=config, 
            header=header,
            loggingEnabled=self.loggingEnabled,
            logger=self.logger)
        self.header = self.connector.header
        self.header.update(**kwargs)
        if kwargs.get('sandbox',None) is not None: ## supporting sandbox setup on class instanciation
            self.sandbox = kwargs.get('sandbox')
            self.connector.config["sandbox"] = kwargs.get('sandbox')
            self.header.update({"x-sandbox-name":kwargs.get('sandbox')})
            self.connector.header.update({"x-sandbox-name":kwargs.get('sandbox')})
        else:
            self.sandbox = self.connector.config["sandbox"]
        self.endpoint = aepp.config.endpoints['global']+aepp.config.endpoints["catalog"]
        self.data = _Data()

    def __str__(self):
        return json.dumps({'class':'Catalog','sandbox':self.sandbox,'clientId':self.connector.config.get("client_id"),'orgId':self.connector.config.get("org_id")},indent=2)
    
    def __repr__(self):
        return json.dumps({'class':'Catalog','sandbox':self.sandbox,'clientId':self.connector.config.get("client_id"),'orgId':self.connector.config.get("org_id")},indent=2)


    def getResource(self,endpoint:str=None,params:dict=None,format:str='json',save:bool=False,**kwargs)->dict:
        """
        Template for requesting data with a GET method.
        Arguments:
            endpoint : REQUIRED : The URL to GET
            params: OPTIONAL : dictionary of the params to fetch
            format : OPTIONAL : Type of response returned. Possible values:
                json : default
                txt : text file
                raw : a response object from the requests module
        """
        if endpoint is None:
            raise ValueError("Require an endpoint")
        if self.loggingEnabled:
            self.logger.debug(f"Using getResource with following format ({format}) to the following endpoint: {endpoint}")
        res = self.connector.getData(endpoint,params=params,format=format)
        if save:
            if format == 'json':
                aepp.saveFile(module="catalog",file=res,filename=f"resource_{int(time.time())}",type_file="json",encoding=kwargs.get("encoding",'utf-8'))
            elif format == 'txt':
                aepp.saveFile(module="catalog",file=res,filename=f"resource_{int(time.time())}",type_file="txt",encoding=kwargs.get("encoding",'utf-8'))
            else:
                print("element is an object. Output is unclear. No save made.\nPlease save this element manually")
        return res

    def getResourceToFile(self,endpoint:str=None,filename:str=None)->None:
        """
        Use subprocess and CURL request to get the resource and save it to a file.
        Arguments:
            endpoint : REQUIRED : The URL to GET
            file : REQUIRED : The file name to save the content to.
        """
        if endpoint is None:
            raise ValueError("Require an endpoint")
        if filename is None:
            raise ValueError("Require a filename")
        from subprocess import call
        call(["curl", endpoint, 
            '-H', 'Connection: keep-alive',
            '-H', 'User-Agent: Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/77.0.3865.90 Safari/537.36', 
            '-H', 'Accept: application/json', 
            '-H', f'x-api-key: {self.connector.config.get("client_id")}', 
            '-H', f'Authorization: Bearer {self.connector.token}',
            '-H', 'Accept-Encoding: gzip, deflate, br', 
            '-H', f'x-gw-ims-org-id: {self.connector.config.get("org_id")}', 
            '-H', f'x-sandbox-name: {self.sandbox}', 
            '--compressed', '--output', filename])
    
    def decodeStreamBatch(self,message:str)->dict:
        """
        Decode the full txt batch via the codecs module.
        Usually the full batch is returned by the getResource method with format == "txt".
        Arguments:
            message: REQUIRED : the text file return from the failed batch message.
        
        return None when issue is raised
        """
        if self.loggingEnabled:
            self.logger.debug(f"Starting decodeStreamBatch")
        try: 
            decodeMessage = codecs.escape_decode(message)[0].decode().replace('"body":"{','"body":{').replace('}","header":"{','},"header":{').replace('}","_errors":"{','},"_errors":{').replace('}"','}')
            return decodeMessage
        except:
            print("Issue decoding the message.")
            return None

    def jsonStreamMessages(self,message:str,verbose:bool = False)->list:
        """
        Try to create a list of dictionary messages from the decoded stream batch extracted from the decodeStreamBatch method.
        Arguments:
            message : REQUIRED : a decoded text file, usually returned from the decodeStreamBatch method
            verbose : OPTIONAL : print errors and information on the decoding.
        
        return None when issue is raised
        """
        if self.loggingEnabled:
            self.logger.debug(f"Starting jsonStreamMessages")
        try:
            myList = []
            myYield:iter = (line for line in message.split("\n"))
            countLine,countErrors = 0,0
            for element in myYield:
                countLine +=1
                try:
                    myList.append(json.loads(element))

                except Exception as e:
                    countErrors+=1
                    if verbose:
                        print(e)
            if verbose:
                print(f"error rate is {(countErrors/countLine)*100:.2f}%")
            return myList
        except:
            print("Issue creating a stream of messages.")
            if self.loggingEnabled:
                self.logger.info(f"Issue creating a stream of messages")
            return None

    def getLastBatches(self,dataSetId:str=None,limit:int=20,**kwargs)->list:
        """
        Returns the last batch from a specific datasetId.
        Arguments:
            dataSetId : OPTIONAL : the datasetId to be retrieved the batch about
            limit : OPTIONAL : number of batch per request
        Possible kwargs:
            created : Filter by the Unix timestamp (in milliseconds) when this object was persisted.
            lastBatchStatus : Filter by the status of the last related batch of the dataset [success, inactive, replay]
            properties : A comma separated allowlist of top-level object properties to be returned in the response. Used to cut down the number of properties and amount of data returned in the response bodies.
            orderBy : Sort parameter and direction for sorting the response. Ex. orderBy=asc:created,updated. This was previously called sort.
                Example: orderBy=orderBy=asc:created,updated
        """
        path = "/lastBatches"
        params = {"limit":limit}
        if dataSetId is not None:
            params['dataSetId'] = dataSetId
        if kwargs.get('created', None) is not None:
            params['created'] = kwargs.get('created')
        if kwargs.get('orderBy', None) is not None:
            params['orderBy'] = kwargs.get('orderBy')
        if kwargs.get('orderBy', None) is not None:
            params['orderBy'] = kwargs.get('orderBy')
        if kwargs.get('properties', None) is not None:
            params['properties'] = kwargs.get('properties')
        res = self.connector.getData(self.endpoint+path,params=params)
        return res
        

    def getBatches(self,limit:int=10, n_results:int|str|None=None,output:str='raw',**kwargs)->Union[pd.DataFrame,dict,list[dict]]:
        """
        Retrieve batches, optionally paging and converting the response.
        Arguments:
            limit : OPTIONAL : Number of objects per request. Default 10, capped at 100.
            n_results : OPTIONAL : Total result target; None requests one page.
                Use "inf" to continue until an empty page. Complete pages can exceed the target.
            output : OPTIONAL : "raw" returns a dictionary keyed by batch ID (default).
                "df" or "dataframe" returns a DataFrame indexed by batch ID.
                "list" returns batch dictionaries with an added id field.
        Possible kwargs:
            created : Filter by the Unix timestamp (in milliseconds) when this object was persisted.
            createdAfter : Exclusively filter records created after this timestamp. 
            createdBefore : Exclusively filter records created before this timestamp.
            start : Returns results from a specific offset of objects. This was previously called offset. (see next line)
                offset : Will offset to the next limit (sort of pagination)        
            updated : Filter by the Unix timestamp (in milliseconds) for the time of last modification.
            createdUser : Filter by the ID of the user who created this object.
            dataSet : Used to filter on the related object: &dataSet=dataSetId.
            version : Filter by Semantic version of the account. Updated when the object is modified.
            status : Filter by the current (mutable) status of the batch.
                    possible values:"processing","success","failure","queued","retrying","stalled","aborted","abandoned","inactive","failed","loading","loaded","staged","active","staging","deleted"
            orderBy : Sort parameter and direction for sorting the response. 
                Ex. orderBy=asc:created,updated. This was previously called sort.
            properties : A comma separated whitelist of top-level object properties to be returned in the response. 
                Used to cut down the number of properties and amount of data returned in the response bodies.
            size : The number of bytes processed in the batch.
        # /Batches/get_batch
        more details : https://www.adobe.io/apis/experienceplatform/home/api-reference.html
        """
        path = "/batches"
        limit = min([limit,100])
        params = {'limit':limit,**kwargs}
        if self.loggingEnabled:
            self.logger.debug(f"Starting getBatches with output format {output}")
        ## looping to retrieve pagination
        if n_results is not None:
            list_return = {}
            params['start'] = 0
            res = self.connector.getData(self.endpoint+path,
                            headers=self.header, params=params)
            list_return.update(**res)
            while float(len(list_return)) < float(n_results) and len(res) != 0:
                params['start'] += limit
                res = self.connector.getData(self.endpoint+path,
                            headers=self.header, params=params)
                list_return.update(**res)
            res = list_return
        else:
            res = self.connector.getData(self.endpoint+path,
                                headers=self.header, params=params)
        if output=="dataframe" or output=="df":
            return pd.DataFrame(res).T
        if output=="list":
            return [{**item, "id": key} for key, item in res.items()]
        return res

    def getFailedBatchesDF(self,limit:int=10,n_results: int|str|None=None,orderBy:str="desc:created",**kwargs)->pd.DataFrame:
        """
        Retrieve failed-batch summaries as a DataFrame indexed by batch ID.
        Error codes and messages remain lists; ingestion metrics and metadata are included.
        Arguments:
            limit : OPTIONAL : Number of objects per request. Default 10, capped at 100.
            n_results : OPTIONAL : Total result target; None requests one page.
                Use "inf" to continue until an empty page.
            orderBy : OPTIONAL : The order of the batch. Default "desc:created"
        Possible kwargs: Any additional parameter for filtering the requests
        """
        res = self.getBatches(status="failed",orderBy=orderBy,limit=limit,n_results=n_results,**kwargs)
        if self.loggingEnabled:
            self.logger.debug(f"Starting getFailedBatchesDF")
        dict_failed = {}
        for batch in res:
            if type(batch) == str:
                if res.get(batch,{}).get('relatedObjects',[{'type':'unknown'}])[0]['type'] == "dataSet":
                    datasetId = res[batch]['relatedObjects'][0]['id']
                dict_failed[batch] = {
                    "timestamp" : res[batch]['created'],
                    "recordsSize" : res[batch].get('metrics',{}).get('recordsSize',0),
                    "invalidRecordsProfile" : res[batch].get('metrics',{}).get('invalidRecordsProfile',0),
                    "invalidRecordsIdentity" : res[batch].get('metrics',{}).get('invalidRecordsIdentity',0),
                    "invalidRecordCount" : res[batch].get('metrics',{}).get('invalidRecordCount',0),
                    "invalidRecordsStreamingValidation" : res[batch].get('metrics',{}).get('invalidRecordsStreamingValidation',0),
                    "invalidRecordsMapper" : res[batch].get('metrics',{}).get('invalidRecordsMapper',0),
                    "invalidRecordsUnknown" : res[batch].get('metrics',{}).get('invalidRecordsUnknown',0),
                    "errorCode" : [er['code'] for er in res[batch]['errors']],
                    "errorMessage" : [er['description'] for er in res[batch]['errors']],
                    "flowId" : res[batch].get('tags',{}).get('flowId',[None])[0],
                    "dataSetId" : datasetId,
                    "sandbox" : res[batch]['sandboxId'],
                }
        df = pd.DataFrame(dict_failed).T
        return df
    
    def getFailedBatches(self,limit:int=10,n_results: int|str|None=None,orderBy:str="desc:created",**kwargs)->list:
        """
        Retrieve failed-batch summaries as a list containing batchId and error details.
        Error codes and messages remain lists; ingestion metrics and metadata are included.
        The summaries do not include status or id fields.
        Arguments:
            limit : OPTIONAL : Number of objects per request. Default 10, capped at 100.
            n_results : OPTIONAL : Total result target; None requests one page.
                Use "inf" to continue until an empty page.
            orderBy : OPTIONAL : The order of the batch. Default "desc:created"
        Possible kwargs: Any additional parameter for filtering the requests
        """
        res = self.getBatches(status="failed",orderBy=orderBy,limit=limit,n_results=n_results,**kwargs)
        if self.loggingEnabled:
            self.logger.debug(f"Starting getFailedBatchesDF")
        list_failed = []
        for batch in res:
            if type(batch) == str:
                if res.get(batch,{}).get('relatedObjects',[{'type':'unknown'}])[0]['type'] == "dataSet":
                    datasetId = res[batch]['relatedObjects'][0]['id']
                list_failed.append({
                    "batchId" : batch,
                    "timestamp" : res[batch]['created'],
                    "recordsSize" : res[batch].get('metrics',{}).get('recordsSize',0),
                    "invalidRecordsProfile" : res[batch].get('metrics',{}).get('invalidRecordsProfile',0),
                    "invalidRecordsIdentity" : res[batch].get('metrics',{}).get('invalidRecordsIdentity',0),
                    "invalidRecordCount" : res[batch].get('metrics',{}).get('invalidRecordCount',0),
                    "invalidRecordsStreamingValidation" : res[batch].get('metrics',{}).get('invalidRecordsStreamingValidation',0),
                    "invalidRecordsMapper" : res[batch].get('metrics',{}).get('invalidRecordsMapper',0),
                    "invalidRecordsUnknown" : res[batch].get('metrics',{}).get('invalidRecordsUnknown',0),
                    "errorCode" : [er['code'] for er in res[batch]['errors']],
                    "errorMessage" : [er['description'] for er in res[batch]['errors']],
                    "flowId" : res[batch].get('tags',{}).get('flowId',[None])[0],
                    "dataSetId" : datasetId,
                    "sandbox" : res[batch]['sandboxId'],
                })
        return list_failed

    def getBatch(self, batch_id: str = None)->dict:
        """
        Get a specific batch id.
        Arguments:
            batch_id : REQUIRED : batch ID to be retrieved.
        """
        if batch_id is None:
            raise Exception("batch_id parameter is required.")
        if self.loggingEnabled:
            self.logger.debug(f"Starting getBatch for the following batch : {batch_id}")
        path = f"/batches/{batch_id}"
        res = self.connector.getData(self.endpoint+path,
                            headers=self.header)
        return res
    
    def createBatch(self, object:dict=None,**kwargs) -> dict:
        """
        Create a new batch.
        Arguments:
            object : REQUIRED : Object that define the data to be onboarded.
                see reference here: https://www.adobe.io/apis/experienceplatform/home/api-reference.html#/Batches/postBatch
        """
        if object is None:
            raise Exception('expecting a definition of the data to be uploaded.')
        if self.loggingEnabled:
            self.logger.debug(f"Starting createBatch")
        path = "/batches"
        res = self.connector.postData(self.endpoint+path,data=object,
                            headers=self.header)
        return res

    def getResources(self, **kwargs)->list:
        """
        Retrieve a list of resource links for the Catalog Service.
        Possible kwargs:
            limit : Limit response to a specified positive number of objects. Ex. limit=10
            orderBy : Sort parameter and direction for sorting the response. 
                Ex. orderBy=asc:created,updated. This was previously called sort.
            property : A comma separated whitelist of top-level object properties to be returned in the response. 
                Used to cut down the number of properties and amount of data returned in the response bodies.
        """
        path = "/"
        params = {**kwargs}
        if self.loggingEnabled:
            self.logger.debug(f"Starting getResources")
        res = self.connector.getData(self.endpoint+path,
                            headers=self.header, params=params)
        return res


    def getDataSets(self,limit:int=100,output:str="raw",**kwargs)->dict:
        """
        Return a list of a datasets.
        Arguments:
            limit : REQUIRED : amount of dataset to be retrieved per call. 
            output : OPTIONAL : Default is "raw", other options are "df" (for dataframe) or "list"
        Possible kwargs:
            state : The state related to a dataset.
            created : Filter by the Unix timestamp (in milliseconds) when this object was persisted.
            updated : Filter by the Unix timestamp (in milliseconds) for the time of last modification.
            name : Filter by the a descriptive, human-readable name for this DataSet.
            namespace : One of the registered platform acronyms that identify the platform.
            version : Filter by Semantic version of the account. Updated when the object is modified.
            property : Regex used to filter objects in the response. Ex. property=name~^test.
            # /Datasets/get_data_sets
            more possibilities : https://www.adobe.io/apis/experienceplatform/home/api-reference.html
        """
        path = "/dataSets"
        params = {"limit":limit,**kwargs}
        if self.loggingEnabled:
            self.logger.debug(f"Starting getDataSets")
        res = self.connector.getData(self.endpoint+path, params=params)
        data = deepcopy(res)
        ## prepare pagination if needed
        start = 1
        while len(res) == limit:
            start +=limit
            params = {"limit":limit,"start":start,**kwargs}
            res = self.connector.getData(self.endpoint+path, params=params)
            data.update(res)
        try:
            if self.loggingEnabled:
                self.logger.debug(f"Starting caching results")
            self.data.table_names = {
                data[key]['name']: data[key]['tags']['adobe/pqs/table'] for key in data}
            self.data.schema_ref = {
                data[key]['name']: data[key]['schemaRef']
                for key in data if 'schemaRef' in data[key].keys()
            }
            self.data.ids = {
                data[key]['name']: key for key in data
            }
        except Exception as e:
            if self.loggingEnabled:
                self.logger.warning(f"Error caching results : {e}")
            print(e)
            print("Couldn't populate the data object from the instance.")
        myList = []
        for key,el in data.items():
            el['id'] = key
            myList.append(el)
        self.getDatasetsInfos(caching=myList) ## populating the infos dataframe
        if output == "df":
            df = pd.DataFrame(data).T
            return df
        elif output == "list":
            return myList
        return data
    
    def getDatasetsInfos(self,**kwargs)->pd.DataFrame:
        """
        Extract the datasets information from the data attribute and return a dataframe.
        """
        if kwargs.get('caching',None) is None:
            list_datasets = self.getDataSets(output="list")
        else:
            list_datasets = kwargs.get('caching')
        list_data = []
        for el in list_datasets:
            obj = {}
            obj['id'] = el['id']
            obj['name'] = el['name']
            obj['dataBehavior'] = el['classification'].get('dataBehavior')
            obj['profileEnabled'] = [True for ding in el['tags'].get('unifiedProfile',[]) if 'enabled:true' in ding] or False
            if type(obj['profileEnabled']) == list:
                obj['profileEnabled'] = obj['profileEnabled'][0]
            obj['identityEnabled'] = [True for ding in el['tags'].get('unifiedIdentity',[]) if 'enabled:true' in ding] or False
            if type(obj['identityEnabled']) == list:
                obj['identityEnabled'] = obj['identityEnabled'][0]
            obj['datalake_rows'] = el.get('extensions',{}).get('adobe_lakeHouse',{}).get('metrics',{}).get('rowCount',0)
            obj['datalake_storageSize'] = el.get('extensions',{}).get('adobe_lakeHouse',{}).get('metrics',{}).get('storageSize',0)
            obj['datalake_files'] = el.get('extensions',{}).get('adobe_lakeHouse',{}).get('tableHealthMetrics',{}).get('noOfFilesTotal',0)
            obj['datalake_partitions'] = el.get('extensions',{}).get('adobe_lakeHouse',{}).get('tableHealthMetrics',{}).get('noOfPartitionsTotal',0)
            obj['ups_rows'] = el.get('extensions',{}).get('adobe_unifiedProfile',{}).get('metrics',{}).get('rowCount',0)
            obj['ups_storageSize'] = el.get('extensions',{}).get('adobe_unifiedProfile',{}).get('metrics',{}).get('storageSize',0)
            obj['schemaId'] = el.get('schemaRef',{}).get('id')
            obj['tableFormat'] = el['tags'].get('adobe/siphon/table/format',[None])[0]
            obj['fileFormat'] = el.get('fileDescription',{}).get('format')
            obj['qs_table'] = el.get('tags',{}).get('adobe/pqs/table',[None])[0]
            list_data.append(obj)
        df = pd.DataFrame(list_data)
        self.data.infos = df
        return df
    
    def getProfileSnapshotDatasets(self,explicitMergePolicy:bool=False,flatten:bool=False,defaultOnly:bool=False)->dict|list:
        """
        Return a dictionary of Profile Snapshot datasetId, containing the information related to them.
        Arguments:
            explicitMergePolicy : OPTIONAL : Provide a mergePolicyName attribute for the dataset to explain.
            flatten : OPTIONAL : If True, return the data as a flattened list of dictionaries instead of a nested dictionary.
            defaultOnly : OPTIONAL : If True, return only the datasets with the default merge policy.
        """
        datasets = self.getDataSets()
        snapshotDatasets = [key for key in self.data.ids.keys() if 'Profile-Snapshot-Export' in key or 'Account-Snapshot' in key or 'Account-person-Snapshot' in key ]
        data = {}
        for snap in snapshotDatasets:
            snapshot = self.getDataSet(self.data.ids[snap])
            snapshotId = list(snapshot.keys())[0]
            data[snapshotId] = deepcopy(snapshot[snapshotId])
            if explicitMergePolicy==True or defaultOnly==True:
                unifiedProfileMergePolicy = snapshot[snapshotId].get('tags').get('unifiedProfile',None)
                if unifiedProfileMergePolicy is not None:
                    mergePolicy = [el for el in unifiedProfileMergePolicy if 'mergePolicyId' in el][0]
                    mergePolicyId = mergePolicy.split(':')[1]
                    from aepp import customerprofile
                    profile = customerprofile.Profile(self.connector.config)
                    mergePolicyList:list = profile.getMergePolicies()
                    mergePolicy = [el for el in mergePolicyList if el['id'] == mergePolicyId][0]
                    data[snapshotId]['mergePolicyName'] = mergePolicy['name']
                    data[snapshotId]['defaultPolicy'] = mergePolicy.get('default', False)
                else:
                    data[snapshotId]['defaultPolicy'] = "unknown"
                    data[snapshotId]['mergePolicyName'] = "unknown"
                if defaultOnly and not data[snapshotId].get('defaultPolicy', False):
                    del data[snapshotId]
        if flatten:
            flatten_data = [{**{"id": k}, **v} for k, v in data.items()]
            return flatten_data
        return data
    
    def createDataSet(self, 
                data: dict = None,
                name:str=None, 
                schemaId:str=None, 
                profileEnabled:bool=False,
                identityEnabled:bool=False,
                upsert:bool=False,
                tags:dict=None,
                unifiedTags:list[str]=None,
                systemLabels:list[str]=None,
                **kwargs)-> dict:
        """
        Create a new dataSet based either on preconfigured setup or by passing the full dictionary for creation.
        Arguments:
            data : REQUIRED : If you want to pass the dataset object directly (not require the name and schemaId then)
                more info: https://www.adobe.io/apis/experienceplatform/home/api-reference.html#/Datasets/postDataset
            name : REQUIRED : if you wish to create a dataset via autocompletion. Provide a name.
            schemaId : REQUIRED : The schema $id reference for creating your dataSet.
            profileEnabled : OPTIONAL : If the dataset to be created with profile enbaled
            identityEnabled : OPTIONAL : If the dataset should create new identities
            upsert : OPTIONAL : If the dataset to be created with profile enbaled and Upsert capability.
            tags : OPTIONAL : set of attribute to add as tags.
            systemLabels : OPTIONAL : A list of string to attribute system based label on creation.
            unifiedTags : OPTIONAL : a list of tags to be added to the dataset
        possible kwargs
            requestDataSource : Set to true if you want Catalog to create a dataSource on your behalf; otherwise, pass a dataSourceId in the body.
        """
        path = "/dataSets"
        params = {"requestDataSource": kwargs.get("requestDataSource", False)}
        if self.loggingEnabled:
            self.logger.debug(f"Starting createDataSets")
        if data is not None or isinstance(data, dict) == True:
            res = self.connector.postData(self.endpoint+path, params=params,
                             data=data)
        elif name is not None and schemaId is not None:
            data = {
                "name":name,
                "schemaRef": {
                    "id": schemaId,
                    "contentType": "application/vnd.adobe.xed+json;version=1"
                },
                "fileDescription": {
                    "persisted": True,
                    "containerFormat": "parquet",
                    "format": "parquet"
                },
                "tags" : {}
            }
            if profileEnabled:
                data['tags']["unifiedProfile"] = ["enabled:true"]
            if identityEnabled:
                data['tags']["unifiedIdentity"] = ["enabled:true"]
            if upsert:
                data['tags']['unifiedProfile'] = ["enabled: true","isUpsert: true"]
            if unifiedTags is not None and type(unifiedTags) == list:
                data["unifiedTags"] = unifiedTags
            if tags is not None and type(tags) == dict:
                for key in tags:
                    data['tags'][key] = tags[key]
            if systemLabels is not None and type(systemLabels) == list:
                data["systemLabels"] = systemLabels
            res = self.connector.postData(self.endpoint+path, params=params,
                             data=data)
        return res

    def getDataSet(self, datasetId: str = None) -> dict:
        """
        Return a single dataset.
        Arguments:
            datasetId : REQUIRED : Id of the dataset to be retrieved.
        """
        if datasetId is None:
            raise Exception("Expected a datasetId argument")
        if self.loggingEnabled:
            self.logger.debug(f"Starting getDataset for : {datasetId}")
        path = f"/dataSets/{datasetId}"
        res = self.connector.getData(self.endpoint+path, headers=self.header)
        return res

    def getDataSetObservableSchema(self, datasetId: str = None,appendDatasetInfo:bool=False) -> dict:
        """
        Return a single dataset observable schema.
        Which means that the fields that has been used in that dataset.
        Arguments:
            datasetId : REQUIRED : Id of the dataset for which the observable schema should be retrieved.
            appendDatasetInfo : OPTIONAL : If set to True, it will append the "datasetId" into the dictionary return
        """
        if datasetId is None:
            raise Exception("Expected a datasetId argument")
        if self.loggingEnabled:
            self.logger.debug(f"Starting getDataset for : {datasetId}")
        path = f"/dataSets/{datasetId}"
        params = {"properties" : "observableSchema"}
        res = self.connector.getData(self.endpoint+path,params=params, headers=self.header)
        data = res[list(res.keys())[0]] ## accessing the observableSchema
        if appendDatasetInfo:
            data['datasetId'] = datasetId
        return data

    def getDataSetExpiration(self,datasetId:str = None) -> dict:
        """
        Return the expiration information of a dataset.
        Arguments:
            datasetId : REQUIRED : Id of the dataset for which the expiration information should be retrieved.
        """
        if datasetId is None:
            raise Exception("Expected a datasetId argument")
        if self.loggingEnabled:
            self.logger.debug(f"Starting getDataSetExpiration for : {datasetId}")
        path = f"/ttl/{datasetId}"
        res = self.connector.getData(self.endpoint+path, headers=self.header)
        return res

    def deleteDataSet(self, datasetId: str = None) -> None:
        """
        Delete a dataset by its id.
        Arguments:
            datasetId : REQUIRED : Id of the dataset to be deleted.
        """
        if datasetId is None:
            raise Exception("Expected a datasetId argument")
        if self.loggingEnabled:
            self.logger.debug(f"Starting deleteDataset for : {datasetId}")
        path = f"/dataSets/{datasetId}"
        res = self.connector.deleteData(self.endpoint+path, headers=self.header)
        return res

    ## Apparently deprecated.
    def getDataSetViews(self, datasetId: str = None, **kwargs):
        """
        Get views of the datasets.
        Arguments:
            datasetId : REQUIRED : Id of the dataset to be looked down.
        Possible kwargs:
            limit : Limit response to a specified positive number of objects. Ex. limit=10
            orderBy : Sort parameter and direction for sorting the response. Ex. orderBy=asc:created,updated.
            start : Returns results from a specific offset of objects. This was previously called offset. Ex. start=3.
            property : Regex used to filter objects in the response. Ex. property=name~^test.
        """
        if datasetId is None:
            raise Exception("Expected a datasetId argument")
        path = f"/dataSets/{datasetId}/views"
        params = {**kwargs}
        res = self.connector.getData(self.endpoint+path, headers=self.header)
        return res

    def getDataSetView(self, datasetId: str = None, viewId: str = None):
        """
        Get a specific view on a specific dataset.
        Arguments:
            datasetId : REQUIRED : ID of the dataset to be looked down.
            viewId : REQUIRED : ID of the view to be look upon.
        """
        if datasetId is None or viewId is None:
            raise Exception("Expected a datasetId and an viewId argument")
        if self.loggingEnabled:
            self.logger.debug(f"Starting getDataSetView for datasetId: {datasetId} & viewId: {viewId}")
        path = f"/dataSets/{datasetId}/views/{viewId}"
        res = self.connector.getData(self.endpoint+path, headers=self.header)
        return res

    def getDataSetViewFiles(self, datasetId: str = None, viewId: str = None):
        """
        Returns the list of files attached to a view in a Dataset.
        Arguments:
            datasetId : REQUIRED : ID of the dataset to be looked down.
            viewId : REQUIRED : ID of the view to be look upon.
        """
        if datasetId is None or viewId is None:
            raise Exception("Expected a datasetId and an viewId argument")
        if self.loggingEnabled:
            self.logger.debug(f"Starting getDataSetViewFiles for datasetId: {datasetId} & viewId: {viewId}")
        path = f"/dataSets/{datasetId}/views/{viewId}/files"
        res = self.connector.getData(self.endpoint+path, headers=self.header)
        return res
    
    def enableDatasetProfile(self,datasetId:str=None,upsert:bool=False)->dict:
        """
        Enable a dataset for profile, optionally with upsert.
        Arguments:
            datasetId : REQUIRED : Dataset ID to be enabled for profile
            upsert : OPTIONAL : If you wish to enabled the dataset for upsert.
        """
        if datasetId is None:
            raise ValueError("Require a datasetId")
        if self.loggingEnabled:
            self.logger.debug(f"Starting enableDatasetProfile for datasetId: {datasetId}")
        path = f"/dataSets/{datasetId}"
        privateHeader = deepcopy(self.header)
        privateHeader['Content-Type'] = "application/json-patch+json"
        data = [
            { 
                "op": "add", 
                "path": "/tags/unifiedProfile",
                "value": ["enabled:true"] }
            ]
        if upsert:
            data[0]['value'] = ["enabled:true","isUpsert:true"]
        res = self.connector.patchData(self.endpoint+path, data=data,headers=privateHeader)
        return res
    
    def enableDatasetUpsert(self,datasetId:str=None)->dict:
        """
        Enable a dataset for upsert on profile.
        The dataset is automatically enabled for profile as well.
        Arguments:
            datasetId : REQUIRED : Dataset ID to be enabled for upsert
        """
        if datasetId is None:
            raise ValueError("Require a datasetId")
        if self.loggingEnabled:
            self.logger.debug(f"Starting enableDatasetUpsert for datasetId: {datasetId}")
        path = f"/dataSets/{datasetId}"
        privateHeader = deepcopy(self.header)
        privateHeader['Content-Type'] = "application/json-patch+json"
        data = [
            { 
                "op": "replace", 
                "path": "/tags/unifiedProfile",
                "value": ["enabled:true","isUpsert:true"] 
                }
            ]
        res = self.connector.patchData(self.endpoint+path, data=data,headers=privateHeader)
        return res

    def disableDatasetValidationContext(self,datasetId:str=None)->dict:
        """
        Disable the acp_validationContext
        Arguments:
            datasetId : REQUIRED : the datasetId that needs to be updated.
        """
        if datasetId is None:
            raise ValueError("Require a datasetId")
        if self.loggingEnabled:
            self.logger.debug(f"Starting disableValidationContext for datasetId: {datasetId}")
        path = f"/dataSets/{datasetId}"
        data = [
            { 
                "op": "add", 
                "path": "/tags/acp_validationContext",
                "value": ["disabled"] 
                }
            ]
        res = self.connector.patchData(self.endpoint+path, data=data,)
        return res
    
    def enableDatasetIdentity(self,datasetId:str=None)->dict:
        """
        Enable a dataset for profile for identity ingestion.
        Arguments:
            datasetId : REQUIRED : Dataset ID to be enabled for Identity
        """
        if datasetId is None:
            raise ValueError("Require a datasetId")
        path = f"/dataSets/{datasetId}"
        if self.loggingEnabled:
            self.logger.debug(f"Starting enableDatasetIdentity for datasetId: {datasetId}")
        data = [
            { 
                "op": "add", 
                "path": "/tags/unifiedIdentity",
                "value": ["enabled:true"] }
            ]
        privateHeader = deepcopy(self.header)
        privateHeader['Content-Type'] = "application/json-patch+json"
        res = self.connector.patchData(self.endpoint+path, data=data,headers=privateHeader)
        return res
    
    def patchDataset(self,datasetId:str=None,data:list=None)->dict:
        """
        Patch the dataset with the operation provided in the data argument.
        Arguments:
            datasetId : REQUIRED : Dataset ID to be patched
            data : REQUIRED : The patch operation to be performed on the dataset.
                see reference here: https://www.adobe.io/apis/experienceplatform/home/api-reference.html#/Datasets/patchDataset
        """
        if datasetId is None:
            raise ValueError("Require a datasetId")
        if data is None or isinstance(data,dict) == False:
            raise ValueError("Require a data argument with the patch operation to be performed.")
        path = f"/dataSets/{datasetId}"
        if self.loggingEnabled:
            self.logger.debug(f"Starting patchDataSet for datasetId: {datasetId}")
        res = self.connector.patchData(self.endpoint+path, data=data)
        return res
    
    def patchDatasetV2(self,datasetId:str=None,data:dict=None)->dict:
        """
        Patch the dataset with the operation provided in the data argument using the v2 endpoint.
        Arguments:
            datasetId : REQUIRED : Dataset ID to be patched
            data : REQUIRED : The patch operation to be performed on the dataset.
                see reference here: https://developer.adobe.com/experience-platform-apis/references/catalog/#operation/patchDataSetV2
            
                Example: 
                {
                "extensions": {
                    "adobe_lakeHouse": {
                        "rowExpiration": {
                            "ttlValue": "P3M"  // A 3 month retention period
                        }
                    }
                }
        """
        if datasetId is None:
            raise ValueError("Require a datasetId")
        if data is None or isinstance(data,dict) == False:
            raise ValueError("Require a data argument with the patch operation to be performed.")
        path = f"/v2/dataSets/{datasetId}"
        if self.loggingEnabled:
            self.logger.debug(f"Starting patchDataSetV2 for datasetId: {datasetId}")
        res = self.connector.patchData(self.endpoint+path, data=data)
        return res

    def setDatasetTTL(self,datasetId:str=None,ttlValue:str=None)->dict:
        """
        Set the TTL (Time To Live) for the dataset.
        Arguments:
            datasetId : REQUIRED : Dataset ID for which the TTL is to be set
            ttlValue : REQUIRED : The TTL value to be set (e.g., "P3M" for 3 months, "P1Y" for 1 year,  "P30D" for 30 days (minimum))
        """
        if datasetId is None:
            raise ValueError("Require a datasetId")
        if ttlValue is None:
            raise ValueError("Require a ttlValue")
        path = f"/v2/dataSets/{datasetId}"
        if self.loggingEnabled:
            self.logger.debug(f"Starting setDatasetTTL for datasetId: {datasetId}")
        data = {
                "extensions": {
                    "adobe_lakeHouse": {
                        "rowExpiration": {
                            "ttlValue": ttlValue
                        }
                    }
                }
            }
        res = self.patchDatasetV2(datasetId=datasetId, data=data)
        return res
    
    def putDataset(self,datasetId:str=None,data:dict=None)->dict:
        """
        Replace the dataset definition with the new value provided.
        Arguments:
            datasetId : REQUIRED : Dataset ID to be replaced
            data : REQUIRED : The new definition of the dataset.
                see reference here: https://developer.adobe.com/experience-platform-apis/references/catalog/#operation/putDataset
        """
        if datasetId is None:
            raise ValueError("Require a datasetId")
        if data is None or isinstance(data,dict) == False:
            raise ValueError("Require a data argument with the new definition of the dataset.")
        path = f"/dataSets/{datasetId}"
        if self.loggingEnabled:
            self.logger.debug(f"Starting putDataSet for datasetId: {datasetId}")
        res = self.connector.putData(self.endpoint+path, data=data)
        return res

    
    def disableDatasetProfile(self,datasetId: str = None)->dict:
        """
        Disable the dataset for Profile ingestion.
        Arguments:
            datasetId : REQUIRED : Dataset ID to be disabled for profile
        """
        path = f"/dataSets/{datasetId}"
        if self.loggingEnabled:
            self.logger.debug(f"Starting disableDatasetProfile for datasetId: {datasetId}")
        privateHeader = deepcopy(self.header)
        privateHeader["Content-Type"] = "application/json-patch+json"
        data = [
            { 
                "op": "replace", 
                "path": "/tags/unifiedProfile",
                "value": ["enabled:false"] }
            ]
        res = self.connector.patchData(self.endpoint+path, data=data,headers=privateHeader)
        return res
    
    def disableDatasetIdentity(self,datasetId:str=None)->dict:
        """
        Disable a dataset for identity ingestion
        Arguments:
            datasetId : REQUIRED : Dataset ID to be disabled for Identity
        """
        if datasetId is None:
            raise ValueError("Require a datasetId")
        path = f"/dataSets/{datasetId}"
        privateHeader = deepcopy(self.header)
        privateHeader["Content-Type"] = "application/json-patch+json"
        if self.loggingEnabled:
            self.logger.debug(f"Starting disableDatasetIdentity for datasetId: {datasetId}")
        data = [
            { 
                "op": "add", 
                "path": "/tags/unifiedIdentity",
                "value": ["enabled:false"] }
            ]
        res = self.connector.patchData(self.endpoint+path, data=data,headers=privateHeader)
        return res
    
    def createUnionProfileDataset(self)->dict:
        """
        Create a dataset with an union Profile schema.
        """
        if self.loggingEnabled:
            self.logger.debug(f"Starting createUnionProfileDataset")
        path = "/dataSets/"
        data = {
        "name": "Profile Data Export",
        "schemaRef": {
          "id": "https://ns.adobe.com/xdm/context/profile__union",
          "contentType": "application/vnd.adobe.xed+json;version=1"
            }
        }
        res = self.connector.postData(self.endpoint+path, data=data)
        return res
    
    def getMapperErrors(self,limit:int=100,n_results:str=None,**kwargs)->pd.DataFrame:
        """
        Get failed batches for Mapper errors, based on error code containing "MAPPER".
        Arguments:
            limit : OPTIONAL : Number of results per requests
            n_results : OPTIONAL : Total number of results wanted.
        Possible kwargs:
            created : Filter by the Unix timestamp (in milliseconds) when this object was persisted.
            createdAfter : Exclusively filter records created after this timestamp. 
            createdBefore : Exclusively filter records created before this timestamp.
            start : Returns results from a specific offset of objects. This was previously called offset. (see next line)
                offset : Will offset to the next limit (sort of pagination)        
            updated : Filter by the Unix timestamp (in milliseconds) for the time of last modification.
            createdUser : Filter by the ID of the user who created this object.
            dataSet : Used to filter on the related object: &dataSet=dataSetId.
            version : Filter by Semantic version of the account. Updated when the object is modified.
            status : Filter by the current (mutable) status of the batch.
            orderBy : Sort parameter and direction for sorting the response. 
                Ex. orderBy=asc:created,updated. This was previously called sort.
            properties : A comma separated whitelist of top-level object properties to be returned in the response. 
                Used to cut down the number of properties and amount of data returned in the response bodies.
            size : The number of bytes processed in the batch.
        """
        if self.loggingEnabled:
            self.logger.debug(f"Starting getMapperErrors")
        df = self.getFailedBatchesDF(limit=limit,n_results=n_results,**kwargs)
        df['errorCodeStr'] = df['errorCode'].astype(str)
        df_mapper = df[df['errorCodeStr'].str.contains('DPMAP')]
        del df_mapper["errorCodeStr"]
        dict_result = {}
        for index,row in df_mapper.iterrows():
            errorCodes = []
            errorMessages = []
            destinationPaths = []
            expectedTypes = []
            actualTypes = []
            sourceFields = []
            destinationFields = []
            for code,message in zip_longest(row['errorCode'],row['errorMessage']):
                if 'MAPPER' in code:
                    errorMessages.append(message)
                    errorCodes.append(code)
                    matchDestPath = re.search(r'destination path (.+?)\. ',message)
                    if matchDestPath:
                        destinationPaths.append(matchDestPath.group(1))
                    matchExpectedTypes = re.search('expected data type was: ([A-Z]+?), ',message)
                    if matchExpectedTypes:
                        expectedTypes.append(matchExpectedTypes.group(1))
                    matchActualTypes = re.search(r'actual data type was: ([A-Z]+?)\. ',message)
                    if matchActualTypes:
                        actualTypes.append(matchActualTypes.group(1))
                    matchSourceField = re.search('sourceField: (.+?) destinationField',message)
                    if matchSourceField:
                        sourceFields.append(matchSourceField.group(1))
                    matchDestinationField = re.search('destinationField: (.+?)$',message)
                    if matchDestinationField:
                        destinationFields.append(matchDestinationField.group(1))
            for message,code,destPath,expType,actType,source,dest in zip_longest(errorMessages,errorCodes,destinationPaths,expectedTypes,actualTypes,sourceFields,destinationFields):
                dict_result[f"{row.name}-{code}"] = {
                    "timestamp" : row['timestamp'],
                    "batchId" : row.name,
                    "datasetId": row['dataSetId'],
                    "flowId":row["flowId"],
                    "invalidRecordCount" : row["invalidRecordCount"],
                    "invalidRecordsMapper": row["invalidRecordsMapper"],
                    "errorCode" : code,
                    "errorMessage":message,
                    "destinationPath" : destPath,
                    "expectedType":expType,
                    "actualType":actType,
                    "sourceField":source,
                    "destinationField":dest
                }
        df_final = pd.DataFrame(dict_result).T
        return df_final

    def findActiveBatch(self,batchId:str=None,predecessor:str=None)->str:
        """
        Recursive function to find the active batch from any batch.
        In case the active batch is part of a consolidation job, it returns the batch before consolidation. 
        Argument:
            batchId : REQUIRED : The original batch you want to look.
            predecessor : OPTIONAL : The predecessor
        """
        if self.loggingEnabled:
            self.logger.debug(f"Starting findActiveBatch for {batchId}")
        res = self.getBatch(batchId)
        batchId = list(res.keys())[0]
        successor = res[list(res.keys())[0]]['tags'].get('acp_successor',[''])[0]
        reason = res[list(res.keys())[0]].get('replay',{}).get('reason','')
        if successor != "":
            res = self.findActiveBatch(successor,batchId)
            return res
        else:
            if reason == 'consolidation':
                return predecessor
            else:
                return batchId


class ObservableSchemaManager:

    def __init__(self,observableSchema:dict=None)->None:
        """
        Arguments:
            observableSchema : : dictionary of the data stored in the "observableSchema" key
        """
        if 'observableSchema' in observableSchema.keys():
            self.observableSchema = observableSchema['observableSchema']
        else:
            self.observableSchema = observableSchema
        self.schemaId = self.observableSchema.get('$id')
        self.title = self.observableSchema.get('title')
        if 'datasetId' in observableSchema.keys():
            self.datasetId = observableSchema['datasetId']
        else:
            self.datasetId = None
    
    def __str__(self)->str:
        return json.dumps(self.observableSchema,indent=2)
    
    def __repr__(self)->dict:
        return json.dumps(self.observableSchema,indent=2)
    
    def __simpleDeepMerge__(self,base:dict,append:dict)->dict:
        """
        Loop through the keys of 2 dictionary and append the new found key of append to the base.
        Arguments:
            base : The base you want to extend
            append : the new dictionary to append
        """
        if type(append) == list:
            append = append[0]
        for key in append:
            if type(base)==dict:
                if key in base.keys():
                    __simpleDeepMerge__(base[key],append[key])
                else:
                    base[key] = append[key]
            elif type(base)==list:
                base = base[0]
                if type(base) == dict:
                    if key in base.keys():
                        __simpleDeepMerge__(base[key],append[key])
                    else:
                        base[key] = append[key]
        return base

    def __transformationDF__(self,mydict:dict=None,dictionary:dict=None,path:str=None,queryPath:bool=False,description:bool=False)->dict:
        """
        Transform the current XDM schema to a dictionary.
        Arguments:
            mydict : the fieldgroup
            dictionary : the dictionary that gather the paths
            path : path that is currently being developed
            queryPath: boolean to tell if we want to add the query path
            description : boolean to tell if you want to retrieve the description
        """
        if dictionary is None:
            dictionary = {'path':[],'type':[],'title':[],'xdmType':[],'mapType':[]}
            if queryPath:
                dictionary['querypath'] = []
            if description:
                dictionary['description'] = []
        else:
            dictionary = dictionary
        for key in mydict:
            if type(mydict[key]) == dict:
                if mydict[key].get('type') == 'object' or 'properties' in mydict[key].keys():
                    if path is None:
                        if key != "property" and key != "customFields":
                            tmp_path = key
                        else:
                            tmp_path = None
                    else:
                        tmp_path = f"{path}.{key}"
                    if tmp_path is not None:
                        dictionary["path"].append(tmp_path)
                        dictionary["type"].append(f"{mydict[key].get('type')}")
                        dictionary["title"].append(f"{mydict[key].get('title')}")
                        dictionary["xdmType"].append(f"{mydict[key].get('meta:xdmType')}")
                        if mydict[key].get('meta:xdmType') == 'map':
                            dictionary["mapType"].append(f"{mydict[key].get('additionalProperties',{}).get('type','string')}")
                        else:
                            dictionary["mapType"].append(pd.NA)
                        if queryPath:
                            dictionary["querypath"].append(__cleanPath__(tmp_path))
                        if description:
                            dictionary["description"].append(f"{mydict[key].get('description','')}")
                    properties = mydict[key].get('properties',None)
                    if properties is not None:
                        self.__transformationDF__(properties,dictionary,tmp_path,queryPath,description)
                elif mydict[key].get('type') == 'array':
                    levelProperties = mydict[key]['items'].get('properties',None)
                    if levelProperties is not None: ## array of objects
                        if path is None:
                            tmp_path = key
                        else :
                            tmp_path = f"{path}.{key}[]{{}}"
                        dictionary["path"].append(tmp_path)
                        dictionary["type"].append(f"{mydict[key].get('type')}")
                        dictionary["title"].append(f"{mydict[key].get('title')}")
                        dictionary["xdmType"].append(f"{mydict[key].get('meta:xdmType')}")
                        if mydict[key].get('meta:xdmType') == 'map':
                            dictionary["mapType"].append(f"{mydict[key].get('additionalProperties',{}).get('type','string')}")
                        else:
                            dictionary["mapType"].append(pd.NA)
                        if queryPath and tmp_path is not None:
                            dictionary["querypath"].append(__cleanPath__(tmp_path))
                        if description and tmp_path is not None:
                            dictionary["description"].append(mydict[key].get('description',''))
                        self.__transformationDF__(levelProperties,dictionary,tmp_path,queryPath,description)
                    else: ## simple arrays
                        finalpath = f"{path}.{key}[]"
                        dictionary["path"].append(finalpath)
                        dictionary["type"].append(f"{mydict[key]['items'].get('type')}[]")
                        dictionary["title"].append(f"{mydict[key].get('title')}")
                        dictionary["xdmType"].append(mydict[key]['items'].get('meta:xdmType',''))
                        if mydict[key]['items'].get('meta:xdmType') == 'map':
                            dictionary["mapType"].append(f"{mydict[key]['items'].get('additionalProperties',{}).get('type','string')}")
                        else:
                            dictionary["mapType"].append(pd.NA)
                        if queryPath and finalpath is not None:
                            dictionary["querypath"].append(__cleanPath__(finalpath))
                        if description and finalpath is not None:
                            dictionary["description"].append(mydict[key].get('description',''))
                else:
                    if path is not None:
                        finalpath = f"{path}.{key}"
                    else:
                        finalpath = f"{key}"
                    dictionary["path"].append(finalpath)
                    dictionary["type"].append(mydict[key].get('type','object'))
                    dictionary["title"].append(mydict[key].get('title',''))
                    dictionary["xdmType"].append(mydict[key].get('meta:xdmType',''))
                    if mydict[key].get('meta:xdmType') == 'map':
                        dictionary["mapType"].append(f"{mydict[key].get('additionalProperties',{}).get('type','string')}")
                    else:
                        dictionary["mapType"].append(pd.NA)
                    if queryPath and finalpath is not None:
                        dictionary["querypath"].append(__cleanPath__(finalpath))
                    if description :
                        dictionary["description"].append(mydict[key].get('description',''))

        return dictionary
    
    def searchField(self,string:str=None,partialMatch:bool=True,caseSensitive:bool=False)-> dict:
        """
        Search a field in the observable schema.
        Arguments:
            string : REQUIRED : the string to look for for one of the field
            partialMatch : OPTIONAL : if you want to look for complete string or not. (default True)
            caseSensitive : OPTIONAL : if you want to compare with case sensitivity or not. (default False)
        """
        definition = self.observableSchema.get('properties',{})
        data = __searchAlgo__(self.observableSchema.get('allOf',[]),definition,string,partialMatch,caseSensitive)
        return data
    
    def searchAttribute(self,attr:dict=None,regex:bool=False,extendedResults:bool=False,joinType:str='outer', **kwargs)->list:
        """
        Search for an attribute on the field of the field groups.
        Returns either the list of fields that match this search or their full definitions.
        Arguments:
            attr : REQUIRED : a dictionary of key value pair(s).  Example : {"type" : "string"} 
                NOTE : If you wish to have the array type on top of the array results, use the key "arrayType". Example : {"type" : "array","arrayType":"string"}
                        This will automatically set the joinType to "inner". Use type for normal search. 
            regex : OPTIONAL : if you want your value of your key to be matched via regex.
                Note that regex will turn every comparison value to string for a "match" comparison.
            extendedResults : OPTIONAL : If you want to have the result to contain all details of these fields. (default False)
            joinType : OPTIONAL : If you pass multiple key value pairs, how do you want to get the match.
                outer : provide the fields if any of the key value pair is matched.
                inner : provide the fields if all the key value pair matched.
        """
        resultsDict = {f"{key}":[] for key in attr.keys()}
        if 'arrayType' in attr.keys(): ## forcing inner join
            joinType = 'inner'
        definition = self.observableSchema.get('definitions',self.observableSchema.get('properties',{}))
        for key in attr:
            if key == "arrayType":
                resultsDict[key] += __searchAttrAlgo__(definition,"type",attr[key],regex)
            else:
                resultsDict[key] += __searchAttrAlgo__(definition,key,attr[key],regex)
        result_combi = []
        if joinType == 'outer':
            for key in resultsDict:
                result_combi += resultsDict[key]
            result_combi = set(result_combi)
        elif joinType == 'inner':
            result_combi = set()
            for key in resultsDict:
                resultsDict[key] = set(resultsDict[key])
                if len(result_combi) == 0:
                    result_combi = resultsDict[key]
                else:
                    result_combi = result_combi.intersection(resultsDict[key]) 
        if extendedResults:
            result_extended = []
            for field in result_combi:
                result_extended += self.searchField(field,partialMatch=False,caseSensitive=True)
            return result_extended
        return list(result_combi)
    
    def to_dataframe(self,save:bool=False,queryPath:bool=False,description:bool=False)->pd.DataFrame:
        """
        Generate a dataframe with the row representing each possible path.
        Arguments:
            save : OPTIONAL : If you wish to save it with the title used by the field group.
                save as csv with the title used. Not title, used "unknown_fieldGroup_" + timestamp.
            queryPath : OPTIONAL : If you want to have the query path to be used.
            description : OPTIONAL : If you want to have the description used.
                The dataframe always includes xdmType and mapType columns.
        """
        definition = self.observableSchema.get('properties',self.observableSchema.get('definitions',{}))
        data = self.__transformationDF__(definition,queryPath=queryPath,description=description)
        df = pd.DataFrame(data)
        if save:
            title = self.observableSchema.get('title',f'unknown_fieldGroup_{str(int(time.time()))}')
            df.to_csv(f"{title}.csv",index=False)
        return df
    
    def to_dict(self,typed:bool=True,save:bool=False)->dict:
        """
        Generate a dictionary representing the field group constitution
        Arguments:
            typed : OPTIONAL : If you want the type associated with the field group to be given.
            save : OPTIONAL : If you wish to save the dictionary in a JSON file
        """
        definition = self.observableSchema.get('properties',self.observableSchema.get('definitions',{}))
        data = __transformationDict__(definition,typed)
        if save:
            filename = self.observableSchema.get('title',f'unknown_fieldGroup_{str(int(time.time()))}')
            aepp.saveFile(module='catalog',file=data,filename=f"{filename}.json",type_file='json')
        return data

    def compareSchemaAvailability(self,schemaManager:'SchemaManager'=None)->dict:
        """
        A method to compare the existing schema with the observable schema and find out the difference in them.
        It output a dataframe with all of the path, the field group, the type (if provided) and the part availability (in that dataset)
        Arguments:
            SchemaManager : REQUIRED : the SchemaManager class instance for that schema.
        """
        if schemaManager is None:
            raise ValueError("Require a SchemaManager class instance")
        df_schema = schemaManager.to_dataframe()
        df_obs = self.to_dataframe()
        df_merge = df_schema.merge(df_obs,left_on='path',right_on='path',how='left',indicator=True)
        df_merge = df_merge.rename(columns={"_merge": "availability",'type_x':'type'})
        df_merge = df_merge.drop("type_y",axis=1)
        df_merge['availability'] = df_merge['availability'].str.replace('left_only','schema_only')
        df_merge['availability'] = df_merge['availability'].str.replace('both','schema_dataset')
        return df_merge