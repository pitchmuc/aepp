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
from aepp import connector
from .configs import ConnectObject
from copy import deepcopy
from typing import Any, Union
import json
from urllib.parse import urlparse, parse_qs
from aepp import catalog

class Edge:
    """
    Server Side Edge data collection and rendering.
    This implementation is using the Edge Server Side API: https://experienceleague.adobe.com/en/docs/experience-platform/edge-network-server-api/overview
    It allows you to send data via the Edge using python applications 
    """
    ## logging capability
    loggingEnabled = False
    logger = None

    def __init__(self,
                 dataStreamId : str = None,
                 server: str="server.adobedc.net",
                 config: Union[dict,ConnectObject] = None,
                 version: int = 2,
                 )->None:
        """
            This will instantiate the Edge class
            Arguments:
                dataStreamId : OPTIONAL : The datastream ID to be used.
                server : OPTIONAL : If you have setup a CNAME
                config : OPTIONAL : For Authenticated calls. ConnectObject or a dictionary with key similar to the aepp.config.config_object
                version : OPTIONAL : If you want to change the version from v2 to v1 (client side)
        """
        self.versionEdge = version
        self.server = server
        self.endpoint = f"https://{server}/ee/v{self.versionEdge}/interact"
        paramName = "dataStreamId"
        if self.versionEdge == 1:
            paramName = "configId"
        self.params = {paramName:dataStreamId}
        origin = 'edge'
        if config is None:
            self.authenticated = False
        else:
            self.authenticated = True
        if type(config) == dict: ## Supporting either default setup or passing a ConnectObject
            header = deepcopy(aepp.config.header)
        elif type(config) == ConnectObject:
            header = config.getConfigHeader()
            config = config.getConfigObject()
        else:
            header = {
                "Content-Type": "application/json"
            }
            origin ="edge-no-auth"

        self.connector = connector.AdobeRequest(
            config=config,
            header=header,
            loggingEnabled=self.loggingEnabled,
            logger=self.logger,
            origin=origin
        )
        self.headers = self.connector.header
        self.config = self.connector.config
        if self.authenticated:
            self.token = self.connector.token


    def __str__(self):
        data = {
            "server":self.server,
            "endpoint":self.endpoint,
            "dataStreamId" : self.params['dataStreamId'],
            "authenticated" : self.authenticated,
            "version": self.versionEdge
        }
        if self.authenticated:
            data['token'] = self.token
        return json.dumps(data,indent=2)

    def __repr__(self):
        data = {
            "server":self.server,
            "endpoint":self.endpoint,
            "dataStreamId" : self.params['dataStreamId'],
            "authenticated" : self.authenticated,
            "version": self.versionEdge
        }
        if self.authenticated:
            data['token'] = self.token
        return json.dumps(data,indent=2)

    def interact(self,payload:dict=None,xdm:dict=None,data:dict=None,scopes:list=None,surfaces:list=None,params:dict=None,assuranceToken:str=None)->dict:
        """
        Send an interact calls. It usually return a response that can be used on the application.
        Arguments:
            payload : OPTIONAL : In case you want to pass the whole payload yourself
            xdm : OPTIONAL : In case you want to pass only XDM data
            data : OPTIONAL : In case you want to pass the data object (can be passed with xdm)
            scopes : OPTIONAL : In case you want to pass Target scopes/mbox in the request. List of strings.
            surfaces : OPTIONAL : In case you want to pass AJO surfaces in the request. List of strings.
            params: OPTIONAL : If you want to pass additional query parameter. It takes a dictionary.
            assuranceToken : OPTIONAL : If you want to pass an assurance token value for debugging via a session. Usually one value, additional ones are separated by a pip such as: "dc9d59df-9b15-44d3-82d6-2f718ad5ec4a|7ddf4cc5-e304-4d95-991c-01359fe9a7de"
        """
        if payload is None and xdm is None and data is None:
            raise ValueError("an argument should be used to send data")
        privateParams = {**self.params}
        if params is not None:
            for key, value in params.items():
                privateParams[key] = value
        if assuranceToken is not None:
            privateParams['adobeAepValidationToken'] = assuranceToken
        if payload is not None:
            dataPayload = payload
        else:
            dataPayload = {'event':{}}
            if self.versionEdge == 1:
               dataPayload = {'events':[]} 
        if xdm is not None:
            if "event" in dataPayload.keys():
                dataPayload['event']['xdm'] = xdm
            elif "events" in dataPayload.keys():
                dataPayload['events'].append({"xdm":xdm})
            if data is not None:
                if "event" in dataPayload.keys():
                    dataPayload['event']['data'] = data
                elif "events" in dataPayload.keys():
                    dataPayload['events'][0]['data'] = data
            if scopes is not None:
                if type(scopes) == str:
                    scopes = [scopes]
                if "event" in dataPayload.keys():
                    dataPayload['query'] = {
                        "personalization" : {
                            "decisionScopes":scopes,
                            "schemas":[
                                "https://ns.adobe.com/personalization/html-content-item",
                                "https://ns.adobe.com/personalization/json-content-item",
                                "https://ns.adobe.com/personalization/redirect-item",
                                "https://ns.adobe.com/personalization/dom-action"
                            ]
                        },
                    }
                elif "events" in dataPayload.keys():
                    dataPayload['events'][0]['query'] = {
                        "personalization" : {
                            "decisionScopes":scopes,
                            "schemas":[
                                "https://ns.adobe.com/personalization/html-content-item",
                                "https://ns.adobe.com/personalization/json-content-item",
                                "https://ns.adobe.com/personalization/redirect-item",
                                "https://ns.adobe.com/personalization/dom-action"
                            ]
                        },
                    }
            if surfaces is not None:
                if type(surfaces) == str:
                    surfaces = [surfaces]
                if 'query' in dataPayload.get('event').keys():
                    dataPayload['query']['personalization']['surfaces'] = surfaces
                elif 'query' in dataPayload.get('events',[{}])[0].keys():
                    dataPayload['events'][0]['query']['personalization']['surfaces'] = surfaces
                else:
                    if "event" in dataPayload.keys():
                        dataPayload['query'] = {
                            "personalization" : {
                                "surfaces":surfaces
                            }
                        }
                    elif "events" in dataPayload.keys():
                        dataPayload['events'][0]['query'] = {
                            "personalization" : {
                                "surfaces":surfaces
                            }
                        }
        elif data is not None:
            if "event" in dataPayload.keys():
                dataPayload['event']['data'] = data
            elif "events" in dataPayload.keys():
                dataPayload['events'][0]['data'] = data
        res = self.connector.postData(self.endpoint,params=privateParams,data=dataPayload)
        return res
    
    def collect(self,payloads:list=None,xdms:list=None,data:list=None,assuranceToken:str=None)->dict:
        """
        In case you want to send multiple requests in one go. These are not returning response that can be used by the application.
        They are just sending data to AEP.
        You can send requests from different users. 
        Arguments:
            payloads : OPTIONAL : A list of payload to be send via Edge.
            xdms : OPTIONAL : A list of xdm to be sent via Edge
            data : OPTIONAL : A list of data to attach to the xdms calls (note that the list of xdms and data should be in the same order)
            assuranceToken : OPTIONAL : If you want to pass an assurance token value for debugging via a session. Usually one value, additional ones are separated by a pip such as: "dc9d59df-9b15-44d3-82d6-2f718ad5ec4a|7ddf4cc5-e304-4d95-991c-01359fe9a7de"
        """
        if payloads is None and xdms is None and data is None:
            raise ValueError("an argument should be used to send data")
        params = {**self.params}
        if assuranceToken is not None:
            params['adobeAepValidationToken'] = assuranceToken
        if payloads is not None:
            res = self.connector.postData(self.endpoint,params=params,data=payloads)
            return res
        elif xdms is not None:
            dataPayloads = [
                {
                    "event":{
                        "xdm" : deepcopy(xdm)
                }
                }
                for xdm in xdms
            ]
            if data is not None:
                for index,d in enumerate(data):
                    if d is not None:
                        dataPayloads[index]['event']['data'] = data
            res = self.connector.postData(self.endpoint,params=params,data=dataPayloads)
            return res
        elif data is not None:
            dataPayloads = [
                {
                    "event":{
                        "xdm" : deepcopy(xdm)
                }
                }
                for d in data
            ]
            res = self.connector.postData(self.endpoint,params=params,data=dataPayloads)
            return res

    def getDatastreams(self)->list:
        """
        Get the list of datastreams for that particular sandbox. 
        Required to have loaded the Edge class with a valid configuration. 
        Returns:
            list: A list of datastreams available for the sandbox.
        """
        endpoint = "https://edge.adobe.io/metadata/namespaces/edge/datasets/datastreams/records/"
        privateHeader = deepcopy(self.headers)
        privateHeader['x-api-key'] = "Activation-DTM"
        privateHeader['Accept'] = 'application/vnd.adobe.edge-datastreams-collection+json;version=v1'
        params = {'limit':50,'orderby':'-updatedAt'}
        res = self.connector.getData(endpoint, headers=privateHeader, params=params)
        if '_embedded' not in res:
            raise Exception("No datastreams found")
        datastreams = []
        for ds in res['_embedded']['records']:
            if '_system' in ds:
                ds_data = {'id': ds['_system'].get('id'), **ds.get('data', {})}
            else:
                ds_data = ds.get('data', {})
            datastreams.append(ds_data)
        linkNext = res['_links'].get('next') if '_links' in res else None
        while linkNext is not None:
            href = linkNext['href']
            parsed_url = urlparse(href)
            query_params = parse_qs(parsed_url.query)
            params['start'] = query_params.get('start', [None])[0]
            res = self.connector.getData(endpoint, headers=privateHeader, params=params)
            if '_embedded' not in res:
                break
            for ds in res['_embedded']['records']:
                if '_system' in ds:
                    ds_data = {'id': ds['_system'].get('id'), **ds.get('data', {})}
                else:
                    ds_data = ds.get('data', {})
                datastreams.append(ds_data)
            linkNext = res['_links'].get('next') if '_links' in res else None
        return datastreams

    def getDatastream(self, datastreamId:str)->dict:
        """
        Get the details of a specific datastream by its ID.
        Arguments:
            datastreamId : REQUIRED : The ID of the datastream.
        Returns:
            dict: The details of the datastream.
        """
        endpoint = f"https://edge.adobe.io/metadata/namespaces/edge/datasets/datastreams/records/{datastreamId}"
        privateHeader = deepcopy(self.headers)
        privateHeader['x-api-key'] = "Activation-DTM"
        privateHeader['Accept'] = 'application/json'
        res = self.connector.getData(endpoint, headers=privateHeader)
        if 'data' in res:
            if '_system' in res.keys():
                response = {'id':res['_system'].get('id'),**res['data']}
                return response
            return res['data']
        return res

    def createDatastream(self,name:str,
                         description:str=None,
                         schemaId:str=None,
                         geoLookup:bool=True,
                         deviceLookup:bool=False,
                         ipObfuscation:str="partial",
                         agentCollection:bool=False,
                         authType:str='mixed',
                         firstPartyCookie:str=None,
                         mediaAnalytics:bool=False,
                         idSync:bool=False,
                         containerId:str=None,
                         containerId_additional:list[str]=None,
                         platform_event_datasets:list[str]=None,
                         platform_profile_datasets:list[str]=None,
                         platform_edge_segmentation:bool=False,
                         platform_edge_destination:bool=False,
                         platform_offer_decisionning:bool=False,
                         platform_brand_concierge:bool=False,
                         platform_ajo:bool=False,
                         analytics_rsid:list|str=None,
                         analytics_rsid_override:list|str=None,
                         analytics_visitorId:str=None,
                         target_envId:str|int=None,
                         target_token_additional:list[str]=None,
                         target_token:str=None,
                         target_third_party_ns:str=None,
                         ssf_id:str=None,
                         ssf_env:str=None,
                         aam_store_destination:bool=None,
                         aam_url_destination:bool=None,
                         aam_xdm:bool=None,
                         advertising:bool=False,
                         **kwargs
                         )->dict:
        """
        Generate a new Datastream for the sandbox with the specified attributes. 
        Arguments:
            name : REQUIRED : The name of the datastream.
            description : OPTIONAL : A description for the datastream.
            schemaId : OPTIONAL : The schema ID associated with the datastream.
                When omitted, the input settings remain empty.
            geoLookup : OPTIONAL : Enable or disable geo lookup (default: True).
            agentCollection : OPTIONAL : Enable or disable agent collection (default: False). If agentCollection is set to True, device lookup will be turned off automatically.
            deviceLookup : OPTIONAL : Enable or disable device lookup (default: False).
            ipObfuscation : OPTIONAL : The IP obfuscation setting (default: "partial"). Possible values: 'none', 'partial', 'full'
            firstPartyCookie : OPTIONAL : The first party cookie setting (default: None).
                If a first party cookie is setup, provide its name here.
                Cookie settings are stored under state.first_party_id.cookie.
            mediaAnalytics : OPTIONAL : Enable or disable media analytics (default: False).
            authType : OPTIONAL : The authentication type for the datastream (default: 'mixed'). Possible values: 'mixed', 'authenticated'
            idSync : OPTIONAL : Enable or disable ID sync (default: False).
            containerId : OPTIONAL : The container ID associated with the IdSync configuration (default: None).
            containerId_additional : OPTIONAL : List of IDs. Additional settings for the ID sync container ID.
            platform_event_datasets : OPTIONAL : List of event datasets ids associated with the datastream.
            platform_profile_datasets : OPTIONAL : List of profile datasets ids associated with the datastream.
            platform_edge_segmentation : OPTIONAL : Enable or disable edge segmentation (default: False).
            platform_edge_destination : OPTIONAL : Enable or disable edge destination (default: False).
            platform_offer_decisionning : OPTIONAL : Enable or disable offer decisioning (default: False).
            platform_brand_concierge : OPTIONAL : Enable or disable brand concierge (default: False).
            platform_ajo : OPTIONAL : Enable or disable AJO (default: False).
            analytics_rsid : OPTIONAL : List of Analytics report suite IDs associated with the datastream.
            analytics_rsid_override : OPTIONAL : List of Analytics report suite IDs override associated with the datastream.
            analytics_visitorId : OPTIONAL : The visitor ID namespace for Analytics (default: None).
            platform_offer_decisionning : OPTIONAL : Enable or disable offer decisioning (default: False).
            platform_brand_concierge : OPTIONAL : Enable or disable brand concierge (default: False).
            platform_ajo : OPTIONAL : Enable or disable AJO (default: False).
            analytics_rsid : OPTIONAL : List of Analytics report suite IDs associated with the datastream.
            analytics_rsid_override : OPTIONAL : List of Analytics report suite IDs override associated with the datastream.
            analytics_visitorId : OPTIONAL : The visitor ID namespace for Analytics (default: None).
            target_envId : OPTIONAL : The target environment for the datastream (default: None).
            target_token : OPTIONAL : The target token for the datastream (default: None).
            target_token_additional : OPTIONAL : Additional target token settings for the datastream.
            target_third_party_ns : OPTIONAL : The target third-party ID namespace for the datastream (default: None).
            ssf_id : OPTIONAL : The Property Server Side Forwarding ID for the datastream (default: None).
            ssf_env : OPTIONAL : The Property Server Side Forwarding environment ID for the datastream (default: None).
            aam_store_destination : OPTIONAL : Enable or disable Audience Manager stored destinations (default: None).
            aam_url_destination : OPTIONAL : Enable or disable Audience Manager URL destinations (default: None).
            aam_xdm : OPTIONAL : Enable or disable Audience Manager flattened XDM fields (default: None).
                Audience Manager is added only when a stored or URL destination is enabled.
            advertising : OPTIONAL : Enable or disable Adobe Advertising (default: False).
        possible kwargs : OPTIONAL : Additional in detail settings for the datastream.
            country : Country Geo lookup setting (True/False).
            state_province : State/Province Geo lookup setting (True/False).
            city : City Geo lookup setting (True/False).
            local_timezone_offset : Local timezone offset Geo lookup setting (True/False).
            postal_code : Postal code Geo lookup setting (True/False).
            dma : DMA Geo lookup setting (True/False).
            timezone : Timezone Geo lookup setting (True/False).
            latitude : Latitude Geo lookup setting (True/False).
            longitude : Longitude Geo lookup setting (True/False).
            local_time : Local time Geo lookup setting (True/False).
            carrier : Carrier Geo lookup setting (True/False).
            domain : Domain Geo lookup setting (True/False).
            isp : ISP Geo lookup setting (True/False).
            connection_type : Connection type Geo lookup setting (True/False).
            proxy_type : Proxy type Geo lookup setting (True/False).
            device : Device lookup setting (True/False).
            hardware : Hardware lookup setting (True/False).
            browser : Browser lookup setting (True/False).
            operating_system : Operating system lookup setting (True/False).
            rtml : OPTIONAL : Enable or disable Real-Time Machine Learning (default: False).
        """
        endpoint = "https://edge.adobe.io/metadata/namespaces/edge/datasets/datastreams/records/"
        privateHeader = deepcopy(self.headers)
        privateHeader['x-api-key'] = "Activation-DTM"
        privateHeader['Accept'] = 'application/json'
        if geoLookup:
            geo_lookup = {
                "fields": {
                    "country": True,
                    "state_province": True,
                    "city": True,
                    "local_timezone_offset": True,
                    "postal_code": True,
                    "dma": True,
                    "timezone": True,
                    "latitude": True,
                    "longitude": True,
                    "local_time": True,
                    "carrier": True,
                    "domain": True,
                    "isp": True,
                    "connection_type": True,
                    "proxy_type": True
                }
            }
        else:
            geo_lookup = {
                "fields": {
                    "country": False,
                    "state_province": False,
                    "city": False,
                    "local_timezone_offset": False,
                    "postal_code": False,
                    "dma": False,
                    "timezone": False,
                    "latitude": False,
                    "longitude": False,
                    "local_time": False,
                    "carrier": False,
                    "domain": False,
                    "isp": False,
                    "connection_type": False,
                    "proxy_type": False
                }
            }
        if deviceLookup and agentCollection==False:
            device_lookup = {
                "info": {
                    "device": True,
                    "hardware": True,
                    "browser": True,
                    "operating_system": True
                },
                "enabled": True
            }
        else:
            device_lookup = {
                "info": {
                    "device": False,
                    "hardware": False,
                    "browser": False,
                    "operating_system": False
                },
                "enabled": False
            }
        payload = {
            "data": {
                "title": name,
                "enabled": True,
                "description": description if description else "Generated by aepp",
                "settings": {
                    "input": {"schemaId": schemaId} if schemaId is not None else {},
                    "geo_lookup": geo_lookup,
                    "device_lookup": device_lookup,
                    "ip_obfuscation": ipObfuscation,
                    "com_adobe_identity": {
                        "idSyncEnabled": False
                    },
                    "com_adobe_media_analytics": {
                        "enabled": False
                    },
                    "access_type": authType,
                    "user_agent_collection": {
                        "enabled": agentCollection
                    },
                    "state": {
                        "first_party_id": {
                            "cookie": {
                                "enabled": False,
                            }
                        }
                    }
                }
            }
        }
        if firstPartyCookie is not None and type(firstPartyCookie) == str and firstPartyCookie != "":
            payload['data']["settings"]["state"]["first_party_id"]['cookie'] = {
                "enabled": True,
                "name": firstPartyCookie
            }
        if mediaAnalytics:
            payload['data']["settings"]["com_adobe_media_analytics"]["enabled"] = True
        if idSync:
            payload['data']["settings"]["com_adobe_identity"]["idSyncEnabled"] = True
            if containerId is not None and type(containerId) == str and containerId != "":
                payload['data']["settings"]["com_adobe_identity"]["idSyncContainerId"] = containerId
                if containerId_additional is not None and type(containerId_additional) == list and len(containerId_additional) > 0:
                    payload['data']["settings"]["com_adobe_identity"]["idSyncContainerId__additional"] = containerId_additional
        if kwargs.get('country',False):
            payload['data']["settings"]["geo_lookup"]["fields"]["country"] = True
        if kwargs.get('region',False):
            payload['data']["settings"]["geo_lookup"]["fields"]["region"] = True
        if kwargs.get('city',False):
            payload['data']["settings"]["geo_lookup"]["fields"]["city"] = True
        if kwargs.get('postal_code',False):
            payload['data']["settings"]["geo_lookup"]["fields"]["postal_code"] = True
        if kwargs.get('latitude',False):
            payload['data']["settings"]["geo_lookup"]["fields"]["latitude"] = True
        if kwargs.get('longitude',False):
            payload['data']["settings"]["geo_lookup"]["fields"]["longitude"] = True
        if kwargs.get('local_time',False):
            payload['data']["settings"]["geo_lookup"]["fields"]["local_time"] = True
        if kwargs.get("carrier",False):
            payload['data']["settings"]["geo_lookup"]["fields"]["carrier"] = True
        if kwargs.get("domain",False):
            payload['data']["settings"]["geo_lookup"]["fields"]["domain"] = True
        if kwargs.get("isp",False):
            payload['data']["settings"]["geo_lookup"]["fields"]["isp"] = True
        if kwargs.get("connection_type",False):
            payload['data']["settings"]["geo_lookup"]["fields"]["connection_type"] = True
        if kwargs.get("proxy_type",False):
            payload['data']["settings"]["geo_lookup"]["fields"]["proxy_type"] = True
        if agentCollection == False:
            if kwargs.get('device'):
                payload['data']['settings']['device_lookup']['info']['device'] = True
                payload['data']['settings']['device_lookup']['enabled'] = True
            if kwargs.get('hardware'):
                payload['data']['settings']['device_lookup']['info']['hardware'] = True
                payload['data']['settings']['device_lookup']['enabled'] = True
            if kwargs.get('browser'):
                payload['data']['settings']['device_lookup']['info']['browser'] = True
                payload['data']['settings']['device_lookup']['enabled'] = True
            if kwargs.get('operating_system'):
                payload['data']['settings']['device_lookup']['info']['operating_system'] = True
                payload['data']['settings']['device_lookup']['enabled'] = True
        if platform_event_datasets or platform_profile_datasets:
            payload['data']['settings']['com_adobe_experience_platform'] = {
                "enabled":True,
                "datasets":{'event':[],'profile':[]}
            }
            mycat = catalog.Catalog(config=self.config)
            datasets = mycat.getDataSets()           
            if platform_event_datasets:
                if type(platform_event_datasets) == str:
                    platform_event_datasets = [platform_event_datasets]
                for idx, dataset in enumerate(platform_event_datasets):
                    myds_info = datasets.get(dataset)
                    schemaId = myds_info.get('schemaRef',{}).get('id') if myds_info else None
                    if schemaId is None:
                        raise ValueError(f"Schema ID not found for dataset: {dataset}")
                    dataSetDict = {
                        "id": dataset,
                        "xdmSchema": schemaId,
                        "primary": True if idx == 0 else False
                    }
                    payload['data']['settings']['com_adobe_experience_platform']['datasets']['event'].append(dataSetDict) 
            if platform_profile_datasets:
                if type(platform_profile_datasets) == str:
                    platform_profile_datasets = [platform_profile_datasets]
                for idx, dataset in enumerate(platform_profile_datasets):
                    myds_info = datasets.get(dataset)
                    schemaId = myds_info.get('schemaRef',{}).get('id') if myds_info else None
                    if schemaId is None:
                        raise ValueError(f"Schema ID not found for dataset: {dataset}")
                    dataSetDict = {
                        "id": dataset,
                        "xdmSchema": schemaId,
                        "primary": True if idx == 0 else False
                    }
                    payload['data']['settings']['com_adobe_experience_platform']['datasets']['profile'].append(dataSetDict)
            if platform_edge_segmentation:
                payload['data']['settings']['com_adobe_experience_platform_edge_segmentation']['enabled'] = True
            else:
                payload['data']['settings']['com_adobe_experience_platform_edge_segmentation']['enabled'] = False
            if platform_edge_destination:
                payload['data']['settings']['com_adobe_experience_platform_edge_destinations']['enabled'] = True
            else:
                payload['data']['settings']['com_adobe_experience_platform_edge_destinations']['enabled'] = False
            if platform_brand_concierge:
                payload['data']['settings']['com_adobe_experience_platform_brand_concierge']['enabled'] = True
            else:
                payload['data']['settings']['com_adobe_experience_platform_brand_concierge']['enabled'] = False
            if platform_ajo:
                payload['data']['settings']['com_adobe_experience_platform_ajo']['enabled'] = True
                payload['data']['settings']['com_adobe_experience_platform_ode']['containerId'] = "not-used"
            else:
                payload['data']['settings']['com_adobe_experience_platform_ajo']['enabled'] = False
            if platform_offer_decisionning:
                payload['data']['settings']['com_adobe_experience_platform_ode']['enabled'] = True
                payload['data']['settings']['com_adobe_experience_platform_ode']['containerId'] = "not-used"
            else:
                payload['data']['settings']['com_adobe_experience_platform_ode']['enabled'] = False
        if analytics_rsid is not None:
            payload['data']['settings']['com_adobe_analytics'] = {
                "enabled": True
            }
            if type(analytics_rsid) == str:
                analytics_rsid = [analytics_rsid]
            payload['data']['settings']['com_adobe_analytics']['reportSuites'] = analytics_rsid
            if type(analytics_rsid_override) == str:
                analytics_rsid_override = [analytics_rsid_override]
            payload['data']['settings']['com_adobe_analytics']['reportSuites__additional'] = analytics_rsid_override
            if analytics_visitorId is not None:
                payload['data']['settings']['com_adobe_analytics']['visitorIdNamespace'] = analytics_visitorId
        if kwargs.get('rtml') is not None:
            payload['data']['settings']['com_adobe_experience_platform_rtml'] = {
                "enabled": kwargs.get('rtml')
            }
        if target_envId is not None:
            payload['data']['settings']['com_adobe_target'] = {
                "enabled": True,
                "environmentId": target_envId
            }
            if target_token is not None:
                payload['data']['settings']['com_adobe_experience_platform_target']['propertyToken'] = target_token
            if target_token_additional is not None:
                payload['data']['settings']['com_adobe_experience_platform_target']['propertyToken__additional'] = target_token_additional
            if target_third_party_ns is not None:
                payload['data']['settings']['com_adobe_experience_platform_target']['thirdPartyIdNamespace'] = target_third_party_ns
        if ssf_env is not None and ssf_id is not None:
            payload['data']['settings']['com_adobe_launch_ssf'] = {
                "enabled": True,
                "environmentId": ssf_env,
                "propertyId": ssf_id
            }
        if aam_store_destination or aam_url_destination:
            payload['data']['settings']['com_adobe_audiencemanager'] = {
                "enabled": True,
                "storedDestinationsEnabled": aam_store_destination,
                "urlDestinationsEnabled": aam_url_destination,
                "xdmFlattenedFieldsEnabled": aam_xdm
            }
        if advertising:
            payload['data']['settings']['com_adobe_advertising'] = {
                "enabled": True
            }
        res = self.connector.postData(endpoint, data=payload, headers=privateHeader)
        if 'data' in res:
            if '_system' in res.keys():
                response = {'id':res['_system'].get('id'),**res['data']}
                return response
            return res['data']
        return res

    def updateDatastream(
        self,
        datastreamId: str,
        name: str | None = None,
        description: str | None = None,
        schemaId: str | None = None,
        geoLookup: bool | None = None,
        deviceLookup: bool | None = None,
        ipObfuscation: str | None = None,
        agentCollection: bool | None = None,
        authType: str | None = None,
        firstPartyCookie: str | None = None,
        mediaAnalytics: bool | None = None,
        idSync: bool | None = None,
        containerId: str | None = None,
        containerId_additional: list[str] | None = None,
        platform_event_datasets: list[str] | str | None = None,
        platform_profile_datasets: list[str] | str | None = None,
        platform_edge_segmentation: bool | None = None,
        platform_edge_destination: bool | None = None,
        platform_offer_decisionning: bool | None = None,
        platform_brand_concierge: bool | None = None,
        platform_ajo: bool | None = None,
        analytics_rsid: list[str] | str | None = None,
        analytics_rsid_override: list[str] | str | None = None,
        analytics_visitorId: str | None = None,
        target_envId: str | int | None = None,
        target_token_additional: list[str] | None = None,
        target_token: str | None = None,
        target_third_party_ns: str | None = None,
        ssf_id: str | None = None,
        ssf_env: str | None = None,
        aam_store_destination: bool | None = None,
        aam_url_destination: bool | None = None,
        aam_xdm: bool | None = None,
        advertising: bool | None = None,
        **kwargs,
    ) -> dict:
        """
        Fetch an existing datastream, modify the supplied settings and save via PUT.
        All optional arguments default to None, which preserves the current value.
        Boolean settings accept True to enable or False to disable.
        Arguments:
            datastreamId : REQUIRED : The ID of the datastream to update.
            name : OPTIONAL : The name of the datastream.
            description : OPTIONAL : A description for the datastream.
            schemaId : OPTIONAL : The schema ID associated with the datastream.
            geoLookup : OPTIONAL : Enable or disable all geo lookup fields.
            deviceLookup : OPTIONAL : Enable or disable all device lookup fields.
            ipObfuscation : OPTIONAL : One of 'none', 'partial', 'full'.
            agentCollection : OPTIONAL : Enable or disable agent collection.
                Device lookup is disabled whenever the resulting agent collection is enabled.
            authType : OPTIONAL : One of 'mixed', 'authenticated'.
            firstPartyCookie : OPTIONAL : Cookie name; an empty string disables the cookie.
            mediaAnalytics : OPTIONAL : Enable or disable media analytics.
            idSync : OPTIONAL : Enable or disable ID sync.
            containerId : OPTIONAL : The ID sync container ID.
            containerId_additional : OPTIONAL : Replacement list of additional container IDs.
            platform_event_datasets : OPTIONAL : Replacement event dataset IDs (list or string).
            platform_profile_datasets : OPTIONAL : Replacement profile dataset IDs (list or string).
                An empty list clears only the supplied dataset type.
            platform_edge_segmentation : OPTIONAL : Enable or disable edge segmentation.
            platform_edge_destination : OPTIONAL : Enable or disable edge destinations.
            platform_offer_decisionning : OPTIONAL : Enable or disable offer decisioning.
            platform_brand_concierge : OPTIONAL : Enable or disable brand concierge.
            platform_ajo : OPTIONAL : Enable or disable AJO.
            analytics_rsid : OPTIONAL : Replacement Analytics report suite IDs (list or string).
            analytics_rsid_override : OPTIONAL : Replacement report suite overrides (list or string).
            analytics_visitorId : OPTIONAL : Analytics visitor ID namespace.
            target_envId : OPTIONAL : Target environment ID.
            target_token_additional : OPTIONAL : Replacement additional Target tokens.
            target_token : OPTIONAL : Target property token.
            target_third_party_ns : OPTIONAL : Target third-party ID namespace.
            ssf_id : OPTIONAL : Server-side forwarding property ID.
            ssf_env : OPTIONAL : Server-side forwarding environment ID.
            aam_store_destination : OPTIONAL : Enable or disable Audience Manager stored destinations.
            aam_url_destination : OPTIONAL : Enable or disable Audience Manager URL destinations.
                Audience Manager is enabled when either resulting destination flag is True.
            aam_xdm : OPTIONAL : Enable or disable Audience Manager flattened XDM fields.
                Updating this flag alone preserves the Audience Manager enabled state.
            advertising : OPTIONAL : Enable or disable Adobe Advertising.
        Possible kwargs (True, False or None):
            country, state_province, region, city, local_timezone_offset, postal_code,
            dma, timezone, latitude, longitude, local_time, carrier, domain, isp,
            connection_type, proxy_type : Individual geo lookup fields.
            device, hardware, browser, operating_system : Individual device lookup fields.
                Individual fields override geoLookup/deviceLookup, except when agent
                collection is enabled.
            rtml : Enable or disable Real-Time Machine Learning.
        Returns:
            dict: The updated datastream, or the connector response if it has no data key.
        """
        geo_fields = (
            "country", "state_province", "city", "local_timezone_offset", "postal_code",
            "dma", "timezone", "latitude", "longitude", "local_time", "carrier",
            "domain", "isp", "connection_type", "proxy_type",
        )
        device_fields = ("device", "hardware", "browser", "operating_system")
        feature_flags = {
            "com_adobe_media_analytics": mediaAnalytics,
            "com_adobe_experience_platform_edge_segmentation": platform_edge_segmentation,
            "com_adobe_experience_platform_edge_destinations": platform_edge_destination,
            "com_adobe_experience_platform_ode": platform_offer_decisionning,
            "com_adobe_experience_platform_brand_concierge": platform_brand_concierge,
            "com_adobe_experience_platform_ajo": platform_ajo,
            "com_adobe_experience_platform_rtml": kwargs.get("rtml"),
            "com_adobe_advertising": advertising,
        }
        aam_updates = {
            "storedDestinationsEnabled": aam_store_destination,
            "urlDestinationsEnabled": aam_url_destination,
            "xdmFlattenedFieldsEnabled": aam_xdm,
        }
        boolean_values = (
            geoLookup, deviceLookup, agentCollection, idSync, *feature_flags.values(),
            *aam_updates.values(),
            *(kwargs.get(field) for field in geo_fields + ("region",) + device_fields),
        )
        if any(value is not None and not isinstance(value, bool) for value in boolean_values):
            raise TypeError("Boolean datastream arguments must be True, False or None.")

        endpoint = f"https://edge.adobe.io/metadata/namespaces/edge/datasets/datastreams/records/{datastreamId}"
        privateHeader = deepcopy(self.headers)
        privateHeader['x-api-key'] = "Activation-DTM"
        privateHeader['Accept'] = 'application/json'
        datastream_data = self.getDatastream(datastreamId)
        del datastream_data['id'] ## delete the additional ID to avoid conflicts during update
        if not isinstance(datastream_data, dict) or not isinstance(datastream_data.get("settings"), dict):
            raise ValueError(f"Cannot update datastream {datastreamId}: invalid definition {datastream_data!r}")
        payload = {"data": deepcopy(datastream_data)}
        data = payload["data"]
        settings = data["settings"]

        if name is not None:
            data["title"] = name
        if description is not None:
            data["description"] = description
        if schemaId is not None:
            settings.setdefault("input", {})["schemaId"] = schemaId
        if ipObfuscation is not None:
            settings["ip_obfuscation"] = ipObfuscation
        if authType is not None:
            settings["access_type"] = authType

        geo_overrides = {
            field: kwargs[field] for field in geo_fields + ("region",)
            if kwargs.get(field) is not None
        }
        if geoLookup is not None or geo_overrides:
            fields = settings.setdefault("geo_lookup", {}).setdefault("fields", {})
            if geoLookup is not None:
                fields.update(dict.fromkeys(fields, geoLookup))
                fields.update(dict.fromkeys(geo_fields, geoLookup))
            fields.update(geo_overrides)

        if agentCollection is not None:
            settings.setdefault("user_agent_collection", {})["enabled"] = agentCollection
        agent_enabled = settings.get("user_agent_collection", {}).get("enabled", False)
        device_overrides = {
            field: kwargs[field] for field in device_fields if kwargs.get(field) is not None
        }
        if deviceLookup is not None or device_overrides or agentCollection is True:
            lookup = settings.setdefault("device_lookup", {})
            info = lookup.setdefault("info", {})
            if deviceLookup is not None:
                info.update(dict.fromkeys(device_fields, deviceLookup))
            info.update(device_overrides)
            if agent_enabled:
                info.update(dict.fromkeys(info, False))
                info.update(dict.fromkeys(device_fields, False))
            lookup["enabled"] = any(info.values())

        if firstPartyCookie is not None:
            cookie = settings.setdefault("state", {}).setdefault("first_party_id", {}).setdefault("cookie", {})
            cookie["enabled"] = bool(firstPartyCookie)
            if firstPartyCookie:
                cookie["name"] = firstPartyCookie
            else:
                cookie.pop("name", None)
        if idSync is not None:
            settings.setdefault("com_adobe_identity", {})["idSyncEnabled"] = idSync
        for key, value in (
            ("idSyncContainerId", containerId),
            ("idSyncContainerId__additional", containerId_additional),
        ):
            if value is not None:
                settings.setdefault("com_adobe_identity", {})[key] = deepcopy(value)

        for key, enabled in feature_flags.items():
            if enabled is not None:
                settings.setdefault(key, {})["enabled"] = enabled
        if platform_ajo is True or platform_offer_decisionning is True:
            settings.setdefault("com_adobe_experience_platform_ode", {}).setdefault("containerId", "not-used")

        if platform_event_datasets is not None or platform_profile_datasets is not None:
            platform = settings.setdefault("com_adobe_experience_platform", {})
            platform.setdefault("enabled", True)
            datasets = platform.setdefault("datasets", {"event": [], "profile": []})
            catalog_datasets = {}
            if platform_event_datasets or platform_profile_datasets:
                mycat = catalog.Catalog(config=self.config, header=deepcopy(self.headers))
                catalog_datasets = mycat.getDataSets()
            for kind, dataset_ids in (
                ("event", platform_event_datasets), ("profile", platform_profile_datasets),
            ):
                if dataset_ids is None:
                    continue
                if isinstance(dataset_ids, str):
                    dataset_ids = [dataset_ids]
                replacements = []
                for index, dataset_id in enumerate(dataset_ids):
                    dataset_info = catalog_datasets.get(dataset_id, {})
                    dataset_schema = dataset_info.get("schemaRef", {}).get("id")
                    if not dataset_schema:
                        raise ValueError(f"Schema ID not found for dataset: {dataset_id}")
                    replacements.append({
                        "id": dataset_id, "xdmSchema": dataset_schema, "primary": index == 0,
                    })
                datasets[kind] = replacements

        if any(value is not None for value in (analytics_rsid, analytics_rsid_override, analytics_visitorId)):
            analytics = settings.setdefault("com_adobe_analytics", {})
            analytics.setdefault("enabled", True)
            for key, value in (
                ("reportSuites", analytics_rsid), ("reportSuites__additional", analytics_rsid_override),
            ):
                if value is not None:
                    analytics[key] = [value] if isinstance(value, str) else list(value)
            if analytics_visitorId is not None:
                analytics["visitorIdNamespace"] = analytics_visitorId

        target_updates = {
            "environmentId": target_envId,
            "propertyToken": target_token,
            "propertyToken__additional": target_token_additional,
            "thirdPartyIdNamespace": target_third_party_ns,
        }
        if any(value is not None for value in target_updates.values()):
            target = settings.setdefault("com_adobe_target", {})
            target.setdefault("enabled", True)
            target.update({key: deepcopy(value) for key, value in target_updates.items() if value is not None})
        if ssf_id is not None or ssf_env is not None:
            ssf = settings.setdefault("com_adobe_launch_ssf", {})
            ssf.setdefault("enabled", True)
            if ssf_id is not None:
                ssf["propertyId"] = ssf_id
            if ssf_env is not None:
                ssf["environmentId"] = ssf_env
        if any(value is not None for value in aam_updates.values()):
            aam = settings.setdefault("com_adobe_audiencemanager", {})
            aam.setdefault("enabled", False)
            aam.update({key: value for key, value in aam_updates.items() if value is not None})
            if aam_store_destination is not None or aam_url_destination is not None:
                aam["enabled"] = (
                    aam.get("storedDestinationsEnabled") is True
                    or aam.get("urlDestinationsEnabled") is True
                )
        res = self.connector.putData(endpoint, data=payload, headers=privateHeader)
        if 'data' in res:
            if '_system' in res.keys():
                response = {'id':res['_system'].get('id'),**res['data']}
                return response
            return res['data']
        return res

    def setAnalytics(
        self,
        datastreamId: str,
        analytics_rsid: list[str] | str | None = None,
        analytics_rsid_override: list[str] | str | None = None,
        analytics_visitorId: str | None = None,
    ) -> dict:
        """
        Fetch a datastream and update only the supplied Adobe Analytics settings.
        Optional arguments default to None, preserving their current values.
        Arguments:
            datastreamId : REQUIRED : The ID of the datastream to update.
            analytics_rsid : OPTIONAL : Replacement report suite IDs (list or string).
            analytics_rsid_override : OPTIONAL : Replacement report suite overrides (list or string).
                An empty list clears the corresponding report suite list.
            analytics_visitorId : OPTIONAL : Analytics visitor ID namespace.
        Returns:
            dict: The updated datastream, or the connector response if it has no data key.
        """
        return self.updateDatastream(
            datastreamId=datastreamId,
            analytics_rsid=analytics_rsid,
            analytics_rsid_override=analytics_rsid_override,
            analytics_visitorId=analytics_visitorId,
        )

    def setPlatform(
        self,
        datastreamId: str,
        platform_event_datasets: list[str] | str | None = None,
        platform_profile_datasets: list[str] | str | None = None,
        platform_edge_segmentation: bool | None = None,
        platform_edge_destination: bool | None = None,
        platform_offer_decisionning: bool | None = None,
        platform_brand_concierge: bool | None = None,
        platform_ajo: bool | None = None,
        rtml: bool | None = None,
    ) -> dict:
        """
        Fetch a datastream and update only the supplied Experience Platform settings.
        Optional arguments default to None, preserving their current values.
        Arguments:
            datastreamId : REQUIRED : The ID of the datastream to update.
            platform_event_datasets : OPTIONAL : Replacement event dataset IDs (list or string).
            platform_profile_datasets : OPTIONAL : Replacement profile dataset IDs (list or string).
                An empty list clears only the supplied dataset type.
            platform_edge_segmentation : OPTIONAL : Enable or disable edge segmentation.
            platform_edge_destination : OPTIONAL : Enable or disable edge destinations.
            platform_offer_decisionning : OPTIONAL : Enable or disable offer decisioning.
            platform_brand_concierge : OPTIONAL : Enable or disable brand concierge.
            platform_ajo : OPTIONAL : Enable or disable Adobe Journey Optimizer.
            rtml : OPTIONAL : Enable or disable Real-Time Machine Learning.
        Returns:
            dict: The updated datastream, or the connector response if it has no data key.
        """
        return self.updateDatastream(
            datastreamId=datastreamId,
            platform_event_datasets=platform_event_datasets,
            platform_profile_datasets=platform_profile_datasets,
            platform_edge_segmentation=platform_edge_segmentation,
            platform_edge_destination=platform_edge_destination,
            platform_offer_decisionning=platform_offer_decisionning,
            platform_brand_concierge=platform_brand_concierge,
            platform_ajo=platform_ajo,
            rtml=rtml,
        )

    def setTarget(
        self,
        datastreamId: str,
        target_envId: str | int | None = None,
        target_token_additional: list[str] | None = None,
        target_token: str | None = None,
        target_third_party_ns: str | None = None,
    ) -> dict:
        """
        Fetch a datastream and update only the supplied Adobe Target settings.
        Optional arguments default to None, preserving their current values.
        Arguments:
            datastreamId : REQUIRED : The ID of the datastream to update.
            target_envId : OPTIONAL : Target environment ID.
            target_token_additional : OPTIONAL : Replacement additional property tokens.
                An empty list clears the additional tokens.
            target_token : OPTIONAL : Target property token.
            target_third_party_ns : OPTIONAL : Target third-party ID namespace.
        Returns:
            dict: The updated datastream, or the connector response if it has no data key.
        """
        return self.updateDatastream(
            datastreamId=datastreamId,
            target_envId=target_envId,
            target_token_additional=target_token_additional,
            target_token=target_token,
            target_third_party_ns=target_third_party_ns,
        )

    def setSSF(
        self,
        datastreamId: str,
        ssf_id: str | None = None,
        ssf_env: str | None = None,
    ) -> dict:
        """
        Fetch a datastream and update only the supplied server-side forwarding settings.
        Optional arguments default to None, preserving their current values.
        Arguments:
            datastreamId : REQUIRED : The ID of the datastream to update.
            ssf_id : OPTIONAL : Server-side forwarding property ID.
            ssf_env : OPTIONAL : Server-side forwarding environment ID.
        Returns:
            dict: The updated datastream, or the connector response if it has no data key.
        """
        return self.updateDatastream(
            datastreamId=datastreamId,
            ssf_id=ssf_id,
            ssf_env=ssf_env,
        )

    def setAdvertising(
        self,
        datastreamId: str,
        advertising: bool | None = None,
    ) -> dict:
        """
        Fetch a datastream and update only the Adobe Advertising enabled flag.
        Omitting advertising or passing None preserves its current value.
        Arguments:
            datastreamId : REQUIRED : The ID of the datastream to update.
            advertising : OPTIONAL : True to enable or False to disable Adobe Advertising.
        Returns:
            dict: The updated datastream, or the connector response if it has no data key.
        """
        return self.updateDatastream(datastreamId=datastreamId, advertising=advertising)

    def setAudienceManager(
        self,
        datastreamId: str,
        aam_store_destination: bool | None = None,
        aam_url_destination: bool | None = None,
        aam_xdm: bool | None = None,
    ) -> dict:
        """
        Fetch a datastream and update only the supplied Adobe Audience Manager settings.
        Optional arguments default to None, preserving their current values.
        Arguments:
            datastreamId : REQUIRED : The ID of the datastream to update.
            aam_store_destination : OPTIONAL : Enable or disable stored destinations.
            aam_url_destination : OPTIONAL : Enable or disable URL destinations.
                Audience Manager is enabled when either resulting destination flag is True.
            aam_xdm : OPTIONAL : Enable or disable flattened XDM fields.
                Updating this flag alone preserves an existing service's enabled state.
        Returns:
            dict: The updated datastream, or the connector response if it has no data key.
        """
        return self.updateDatastream(
            datastreamId=datastreamId,
            aam_store_destination=aam_store_destination,
            aam_url_destination=aam_url_destination,
            aam_xdm=aam_xdm,
        )

    def deleteDatastream(self, datastream_id: str) -> Any:
        """
        Delete a datastream by ID.
        Arguments:
            datastream_id : REQUIRED : ID of the datastream to delete
        """
        if not datastream_id.strip():
            raise ValueError("Datastream ID must not be empty.")
        
        endpoint = f"https://edge.adobe.io/metadata/namespaces/edge/datasets/datastreams/records/{datastream_id}"
        res = self.connector.deleteData(endpoint)
        return res

class IdentityMapHelper:
    """
    This class will help you create an Identity Map object
    """

    def __init__(self,namespace:str=None,identity:str=None,primary:bool=True,state:str='ambiguous')->None:
        """
        Instantiate the Identity Map Helper
        Arguments:
            namespace : OPTIONAL : User namespace
            identity : OPTIONAL : User Value for that namespace
            primary : OPTIONAL : Default True.
            state : OPTIONAL : Default ambiguous. possible options: 'authenticated'
        """
        self.data = {}
        if namespace is not None and identity is not None:
            self.data[namespace] = [
                {
                    "id":identity,
                    "primary":primary,
                    "authenticatedState":state
                }
            ]
    
    def __str__(self):
        return json.dumps(self.data,indent=2)
    
    def __repr__(self):
        return json.dumps(self.data,indent=2)
        
    def addIdentity(self,namespace:str=None,identity:str=None,primary:bool=False,state:str="ambiguous")->None:
        """
        Add an identity to the identityMap.
        Arguments:
            namespace : REQUIRED : User namespace
            identity : REQUIRED : User Value for that namespace
            primary : OPTIONAL : Default False.
            state : OPTIONAL : Default "ambiguous", possible state: "authenticated"
        """
        if namespace is None:
            raise ValueError("No namespace specified")
        if identity is None:
            raise ValueError("No identity specified")
        if namespace not in self.data.keys():
            self.data[namespace]=[
                {
                    "id":identity,
                    "primary":primary,
                    "authenticatedState":state
                }
            ]
        else:
            self.data[namespace].append({
                    "id":identity,
                    "primary":primary,
                    "authenticatedState":"ambiguous"
                })
    
    def removePrimaryFlag(self,namespace:str=None,identity:str=None)->None:
        """
        remove the primary flag from the identity map.
        Arguments:
            namespace : OPTIONAL : The namespace to remove the identity primary flag
            identity : OPTIONAL : The identity to remove the identity flag.
        If nothing is provided, it will loop through all identities and remove the flag
        """
        if namespace is not None:
            identities = self.data[namespace]
            if identity is not None:
                for myId in identities:
                    if myId['id'] == identity:
                        myId['primary'] = False
            else:
                for myId in identities:
                    if myId['primary']:
                            myId['primary'] = False
        elif identity is not None:
            for namespace in self.data.keys():
                for myId in self.data[namespace]:
                    if myId['id'] == identity:
                        myId['primary'] = False
        else:
            for myId in self.data[namespace]:
                if myId['primary']:
                    myId['primary'] = False
    
    def setPrimaryFlag(self,namespace:str=None,identity:str=None)->None:
        """
        Set an identity as primary identity.
        Arguments:
            namespace : OPTIONAL : If you want to specify the namespace to set the primary identity.
                        If no identity are provided and multiple identities are available, the first one is picked up to be primary.
            identity : OPTIONAL : the identity to be used as primary.
        """
        if namespace is None and identity is None:
            raise ValueError("You must specify a namespace or/and an identity")
        if namespace is not None:
            identities = self.data[namespace]
            if identity is not None:
                for myId in identities:
                    if myId['id'] == identity:
                        myId['primary'] = True
            else:
                identities[0]['primary'] = True
        elif identity is not None:
            for namespace in self.data.keys():
                for myId in self.data[namespace]:
                    if myId['id'] == identity:
                        myId['primary'] = True

    def to_dict(self)->dict:
        """
        Return the identity map constructed in dictionary format.
        """
        return self.data


    def to_json(self,indent:int=2)->json.dumps:
        """
        Return the identity map constructed in JSON format
        """
        return json.dumps(self.data,indent=indent)






             

