#  Copyright 2023 Adobe. All rights reserved.
#  This file is licensed to you under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License. You may obtain a copy
#  of the License at http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software distributed under
#  the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR REPRESENTATIONS
#  OF ANY KIND, either express or implied. See the License for the specific language
#  governing permissions and limitations under the License.

# Internal Library
import aepp
from aepp import connector
from typing import Union
import logging
from .configs import ConnectObject
import json
from copy import deepcopy

class DestinationInstanceService:
    loggingEnabled = False
    logger = None
    """
    This class is referring to Destination Instance Service capability for AEP.
    """
    def __init__(self,
        config: Union[dict,ConnectObject] = aepp.config.config_object,
        header: dict = aepp.config.header,
        loggingObject: dict = None,
        **kwargs,):
        """
        Instantiating the class for destination instance service

        Arguments:
            loggingObject : OPTIONAL : logging object to log messages.
            config : OPTIONAL : config object in the config module.
            header : OPTIONAL : header object  in the config module.
        possible kwargs:
        """
        if loggingObject is not None and sorted(
            ["level", "stream", "format", "filename", "file"]
        ) == sorted(list(loggingObject.keys())):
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
            logger=self.logger,
        )
        self.header = self.connector.header
        # self.header.update({"Accept": "application/json"})
        self.header.update(**kwargs)
        if kwargs.get('sandbox',None) is not None: ## supporting sandbox setup on class instantiation
            self.sandbox = kwargs.get('sandbox')
            self.connector.config["sandbox"] = kwargs.get('sandbox')
            self.header.update({"x-sandbox-name":kwargs.get('sandbox')})
            self.connector.header.update({"x-sandbox-name":kwargs.get('sandbox')})
        else:
            self.sandbox = self.connector.config["sandbox"]
        self.endpoint = aepp.config.endpoints["global"] + aepp.config.endpoints["destinationInstance"]

    def __str__(self):
        return json.dumps({'class':'DestinationInstanceService','sandbox':self.sandbox,'clientId':self.connector.config.get("client_id"),'orgId':self.connector.config.get("org_id")},indent=2)
    
    def __repr__(self):
        return json.dumps({'class':'DestinationInstanceService','sandbox':self.sandbox,'clientId':self.connector.config.get("client_id"),'orgId':self.connector.config.get("org_id")},indent=2)
        
    def createAdHocDatasetExport(self, flowIdToDatasetIds: dict = None,**kwargs)->dict:
        """
        Request an ad-hoc dataset export on existing destination flows.
        Return the connector response without waiting for export completion.
        Arguments:
            flowIdToDatasetIds : REQUIRED : Mapping of flow IDs to lists of dataset IDs.
                Example: {"flowId1": ["datasetId1", "datasetId2"], "flowId2": ["datasetId3"]}
        Possible kwargs
            activationInfo : OPTIONAL : Complete request body, replacing the generated body.
                Include the outer activationInfo key. flowIdToDatasetIds is still required.
        Uses a request-local Accept header for dataset activation (version=1),
        without modifying the instance headers.
        """
        if self.loggingEnabled:
            self.logger.debug(f"Starting creating adhoc dataset export")
        if flowIdToDatasetIds is None or type(flowIdToDatasetIds) != dict:
            raise Exception("Require a dict for defining the flowId to datasetIds mapping")
        if kwargs.get('activationInfo',None) is not None:
            activationInfo = kwargs.get('activationInfo')
        else:
            activationInfo = {'activationInfo': {'destinations': []}}
            for flowId, datasetIds in flowIdToDatasetIds.items():
                destination = {'flowId': flowId, 'datasets': []}
                for datasetId in datasetIds:
                    dataset = {'id': datasetId}
                    destination['datasets'].append(dataset)
                activationInfo['activationInfo']['destinations'].append(destination)
        privateHeader = deepcopy(self.header)
        privateHeader["Accept"] = "application/vnd.adobe.adhoc.dataset.activation+json; version=1"
        path = "/adhocrun"
        res = self.connector.postData(self.endpoint + path, data=activationInfo, headers=privateHeader)
        return res


    def createAdhocAudienceExport(self,activationInfo:dict,streaming:bool=False)->dict: 
        """
        Request an ad-hoc audience export on existing destination flows.
        Return the connector response without waiting for delivery completion.
        Arguments:
            activationInfo : REQUIRED :  dict containing the flowId and audiences mapping
                The dict should have the flowId as the key and the list of audience IDs as the value.
                Example:
                    {
                        "flowId1": ["audienceId1", "audienceId2"],
                        "flowId2": ["audienceId3"]
                    }
                Do not include an outer activationInfo key; the method adds it.
            streaming : OPTIONAL : Use streaming activation when True.
                Default False uses batch audience activation.
        Uses a request-local Accept header for audience or streaming activation
        (version=1), without modifying the instance headers.
        """
        if self.loggingEnabled:
            self.logger.debug(f"Starting creating adhoc audience export")
        if not activationInfo or type(activationInfo) != dict:
            raise Exception("Require a dict for creating adhoc audience export")
        path = "/adhocrun"
        privateHeader = deepcopy(self.header)
        if streaming:
            privateHeader["Accept"] = "application/vnd.adobe.adhoc.streaming.activation+json; version=1"
        else:
            privateHeader["Accept"] = "application/vnd.adobe.adhoc.audience.activation+json; version=1"
        activationInfo = {'activationInfo': activationInfo}
        res = self.connector.postData(self.endpoint + path, data=activationInfo, headers=privateHeader)
        return res
