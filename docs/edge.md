# Edge module in aepp

This documentation will provide you some explanation on how to use the Edge module and the different methods supported by this module.\
To have a full view on the different API endpoints specific to the schema API, please refer to this [API documentation](https://experienceleague.adobe.com/en/docs/experience-platform/edge-network-server-api/overview).\
Alternatively, you can use the docstring in the methods to have more information.

## Menu

- [Edge module in aepp](#edge-module-in-aepp)
  - [Menu](#menu)
  - [What is the edge module in aepp](#what-is-the-edge-module-in-aepp)
  - [Importing edge](#importing-edge)
  - [The Edge class](#the-edge-class)
    - [The Edge class attributes](#the-edge-class-attributes)
    - [The Edge methods](#the-edge-methods)
      - [interact](#interact)
      - [collect](#collect)
      - [getDatastreams](#getdatastreams)
      - [getDatastream](#getdatastream)
      - [createDatastream](#createdatastream)
      - [updateDatastream](#updatedatastream)
      - [Service-specific datastream updates](#service-specific-datastream-updates)
      - [setAnalytics](#setanalytics)
      - [setPlatform](#setplatform)
      - [setTarget](#settarget)
      - [setSSF](#setssf)
      - [setAdvertising](#setadvertising)
      - [setAudienceManager](#setaudiencemanager)
  - [IdentityMapHelper](#identitymaphelper)
    - [Instantiation](#instantiation)
    - [IdentityMapHelper methods](#identitymaphelper-methods)
      - [addIdentity](#addidentity)
      - [removePrimaryFlag](#removeprimaryflag)
      - [setPrimaryFlag](#setprimaryflag)
      - [to\_dict](#to_dict)
      - [to\_json](#to_json)

## What is the edge module in aepp

The edge module is not technically an AEP feature. It is part of the AEP Web SDK and App SDK data collection methods that are used for data ingestion on applications.\
The most famous library use is the AEP Web SDK, that helps tracking user behavior on the web.


## Importing edge

The `edge` module can be done directly via the normal `aepp` main module.

```python
import aepp
from aepp import edge

```

Note that the edge connection can work **with** or **without** authentication.\
It depends if your datastream has been setup to receive authenticated traffic or not.\
Most customers do not set authentication for Edge services.\

In case you need to use authenticated traffic you would need to import a config file to authenticate.\
For the sake of the example, we will use the authenticated calls in the example below.

```python
import aepp
from aepp import edge

prod = aepp.importConfigFile('myConfig_file.json',connectInstance=True,sandbox='prod')

```


## The Edge class

The `edge` module contains an `Edge` class that can be instantiated with or without a configuration. Contrary to most of the other module classes.\
However, there are other attributes that you need to specify or can specifiy to use the Edge capability.

The parameters available for instantiation of the class:
* dataStreamId : OPTIONAL : The datastream ID that to be used for collecting data
* server : OPTIONAL : If you use a CNAME to send data, you can pass that CNAME server here. Default is `server.adobedc.net`
* config : OPTIONAL : If you need / want to authenticate the call to the Edge network
* version : OPTIONAL : By default the version `2` is used for Edge Server Side data collection. However, you can set the version to `1` to use client side data collection.

A default implementation would be: 

```py
import aepp
from aepp import edge

prod = aepp.importConfigFile('myConfig_file.json',connectInstance=True,sandbox='prod')

myEdge = edge.Edge('mydatastreamId',config=prod)

```

### The Edge class attributes

Once you have instantiated the class, you can access several attributes:

* versionEdge : which version of edge you are using
* server : which server is being used
* endpoint : which endpoint is used to send the requests
* params : The parameters that are used on each request. It contains mostly the `dataStreamId`
* origin : Use to identify the origin of the call for the Edge requests.   
* token : Available only if you are authenticated. Token used for the requests.


### The Edge methods

You can find the different methods available in the `Edge` instance.

#### interact
Send an interact calls. It usually return a response that can be used on the application.\
Arguments:
* payload : OPTIONAL : In case you want to pass the whole payload yourself
* xdm : OPTIONAL : In case you want to pass only XDM data
* data : OPTIONAL : In case you want to pass the data object (can be passed with xdm)
* scopes : OPTIONAL : In case you want to pass Target scopes/mbox in the request or the Offer Decisioning scope. It should be a list of strings. `["scopeId","__view__"]`
* surfaces : OPTIONAL : In case you want to pass AJO surfaces in the request. List of strings.
* params: OPTIONAL : If you want to pass additional query parameter. It takes a dictionary.
* assuranceToken : OPTIONAL : If you want to pass an assurance token value for debugging via a session\
  Usually one value, additional ones are separated by a pip such as: "dc9d59df-9b15-44d3-82d6-2f718ad5ec4a|7ddf4cc5-e304-4d95-991c-01359fe9a7de"


#### collect
In case you want to send multiple requests in one go. These are not returning response that can be used by the application.\
They are just sending data to AEP.\
You can send requests from different users.\
Arguments:
* payloads : OPTIONAL : A list of payload to be send via Edge.
* xdms : OPTIONAL : A list of xdm to be sent via Edge
* data : OPTIONAL : A list of data to attach to the xdms calls (note that the list of xdms and data should be in the same order)
* assuranceToken : OPTIONAL : If you want to pass an assurance token value for debugging via a session.\
  Usually one value, additional ones are separated by a pip such as: "dc9d59df-9b15-44d3-82d6-2f718ad5ec4a|7ddf4cc5-e304-4d95-991c-01359fe9a7de"

#### getDatastreams
Arguments: none.

Retrieve datastream records for the configured sandbox. This requires an authenticated
`Edge` instance, even if the datastreams accept unauthenticated event collection.

```python
datastreams = myEdge.getDatastreams()
```

CLI equivalent: [get_datastreams](./cli.md#get_datastreams), which displays service
enabled flags and automatically exports the full records to JSON.

#### getDatastream
Arguments:
* `datastreamId` : REQUIRED : The ID of the datastream to retrieve.

Retrieve the definition of one datastream in the configured sandbox. This requires an
authenticated `Edge` instance.

```python
datastream = myEdge.getDatastream(datastreamId="mydatastreamId")
```

CLI equivalent: [get_datastream](./cli.md#get_datastream), which displays the full
definition and automatically exports it to JSON.

#### createDatastream

Create an enabled datastream in the configured sandbox using a POST request. This
requires an authenticated `Edge` instance. Only `name` is required; the remaining
arguments use the defaults below.

**General settings**

| Argument | Default | Description |
| --- | --- | --- |
| `name` | Required | Datastream name, stored as its `title`. |
| `description` | `None` | Description. `None` or an empty string produces `"Generated by aepp"`. |
| `schemaId` | `None` | Input XDM schema ID. When omitted, `settings.input` is `{}`. |
| `geoLookup` | `True` | Enable or disable all standard geo lookup fields. |
| `deviceLookup` | `False` | Enable device, hardware, browser and operating-system lookup. |
| `ipObfuscation` | `"partial"` | IP obfuscation setting: `"none"`, `"partial"` or `"full"`. |
| `agentCollection` | `False` | Enable user-agent collection. When enabled, device lookup is disabled, including individual device keyword settings. |
| `authType` | `"mixed"` | Authentication setting: `"mixed"` or `"authenticated"`. |
| `firstPartyCookie` | `None` | Non-empty cookie name to enable first-party ID cookies under `settings.state.first_party_id.cookie`. Otherwise, cookies remain disabled. |
| `mediaAnalytics` | `False` | Enable media analytics. |

The payload always includes the input, geo/device lookup, IP obfuscation, first-party
cookie state, identity sync, authentication, media analytics and user-agent collection
settings. No schema or service integration is required to create a datastream.
The defaults above remain unchanged. To match a minimal configuration with geo lookup
disabled, no IP obfuscation and user-agent collection enabled:

```python
myEdge.createDatastream(
    name="Example minimal datastream",
    description="Example description",
    geoLookup=False,
    ipObfuscation="none",
    agentCollection=True,
)
```

**Identity sync**

| Argument | Default | Description |
| --- | --- | --- |
| `idSync` | `False` | Enable ID sync. |
| `containerId` | `None` | Non-empty ID sync container ID. Applied only when `idSync=True`. |
| `containerId_additional` | `None` | Additional container IDs as a non-empty list. Applied only when ID sync is enabled and a non-empty `containerId` is supplied. |

**Experience Platform**

| Argument | Default | Description |
| --- | --- | --- |
| `platform_event_datasets` | `None` | Event dataset IDs as a list, or a single ID string. |
| `platform_profile_datasets` | `None` | Profile dataset IDs as a list, or a single ID string. |
| `platform_edge_segmentation` | `False` | Enable edge segmentation. |
| `platform_edge_destination` | `False` | Enable edge destinations. |
| `platform_offer_decisionning` | `False` | Enable offer decisioning. The argument spelling is `decisionning`. |
| `platform_brand_concierge` | `False` | Enable brand concierge. |
| `platform_ajo` | `False` | Enable Adobe Journey Optimizer. |

Platform dataset and feature settings are processed only when at least one non-empty
event or profile dataset collection is supplied. The method looks up dataset schema
metadata through Catalog and marks the first dataset in each collection as primary.
See the current creation limitations below before using this path.

**Adobe Analytics**

| Argument | Default | Description |
| --- | --- | --- |
| `analytics_rsid` | `None` | Report suite IDs as a list or a single string. Supplying this argument enables Analytics. |
| `analytics_rsid_override` | `None` | Additional report suite overrides as a list or a single string. |
| `analytics_visitorId` | `None` | Visitor ID namespace. |

Overrides and the visitor ID namespace are applied only when `analytics_rsid` is not
`None`. Single report suite strings are converted to lists.

**Adobe Target and server-side forwarding**

| Argument | Default | Description |
| --- | --- | --- |
| `target_envId` | `None` | Target environment ID as a string or integer. Supplying it enables Target. |
| `target_token_additional` | `None` | Additional Target property tokens as a list. |
| `target_token` | `None` | Target property token. |
| `target_third_party_ns` | `None` | Target third-party ID namespace. |
| `ssf_id` | `None` | Server-side forwarding property ID. |
| `ssf_env` | `None` | Server-side forwarding environment ID. |

Target token and namespace arguments are processed only when `target_envId` is supplied.
Server-side forwarding is enabled only when both `ssf_id` and `ssf_env` are supplied.

**Adobe Audience Manager and Adobe Advertising**

| Argument | Default | Description |
| --- | --- | --- |
| `aam_store_destination` | `None` | Enable or disable Audience Manager stored destinations (`storedDestinationsEnabled`). |
| `aam_url_destination` | `None` | Enable or disable Audience Manager URL destinations (`urlDestinationsEnabled`). |
| `aam_xdm` | `None` | Enable or disable flattened XDM fields for Audience Manager (`xdmFlattenedFieldsEnabled`). |
| `advertising` | `False` | Enable Adobe Advertising (`com_adobe_advertising.enabled`). |

During creation, `com_adobe_audiencemanager` is added and enabled only when
`aam_store_destination=True` or `aam_url_destination=True`. Its three field flags use
the supplied values, including `None` for omitted arguments. `aam_xdm=True` alone does
not add Audience Manager. Adobe Advertising is added only when `advertising=True`.

**Additional keyword arguments**

* Individual geo fields: `country`, `region`, `city`, `postal_code`, `latitude`,
  `longitude`, `local_time`, `carrier`, `domain`, `isp`, `connection_type`, `proxy_type`.
* Individual device fields: `device`, `hardware`, `browser`, `operating_system`.
* `rtml`: Boolean to enable or disable Real-Time Machine Learning. If omitted, no RTML
  setting is added to the payload.

During creation, individual geo/device keyword fields only enable fields when their
values are truthy; `False` does not override a field already enabled by
`geoLookup=True` or `deviceLookup=True`. To enable selected fields, set the corresponding
lookup argument to `False` and pass the desired individual fields as `True`.
The geo fields `state_province`, `local_timezone_offset`, `dma` and `timezone` follow
`geoLookup`; their individual keyword overrides are not currently applied.
These creation defaults differ from [updateDatastream](#updatedatastream), where `None`
preserves the current value and individual `False` values explicitly disable fields.

**Current creation limitations**

* Target token and namespace setters use `com_adobe_experience_platform_target`, while
  the environment configuration creates `com_adobe_target`. Supplying these additional
  Target settings can therefore raise `KeyError`.

```python
created = myEdge.createDatastream(
    name="Web datastream",
    description="Web data collection",
    schemaId="https://ns.adobe.com/mytenant/schemas/my-schema-id",
    geoLookup=False,
    country=True,
    analytics_rsid=["my-report-suite"],
)
```

#### updateDatastream

Update an existing datastream in the configured sandbox. This requires an authenticated
`Edge` instance. The method fetches the current definition with `getDatastream`, changes
the supplied values, then saves the complete definition with `putData`.

* `datastreamId` is required. All other arguments, including `name`, default to `None`.
* The settings arguments match [createDatastream](#createdatastream): general settings, identity sync,
  Platform datasets and features, Analytics, Target, server-side forwarding, Audience
  Manager and Adobe Advertising.
* Omitted arguments and explicit `None` preserve the current values. Boolean settings
  accept `True` or `False`; `False` explicitly disables the setting.
* Individual geo/device keyword arguments accept both `True` and `False` and override
  `geoLookup`/`deviceLookup`. Device lookup remains disabled when agent collection is enabled.
* Supplied lists replace their corresponding lists, rather than appending. An empty list
  clears that list. Updating event datasets leaves profile datasets unchanged, and vice versa.
  Dataset schemas are resolved through Catalog, and the first dataset in each list is primary.
* An empty `firstPartyCookie` string disables the first-party cookie under
  `settings.state.first_party_id.cookie`.
* Unspecified settings and metadata are retained, and the fetched definition is not mutated.
  The updated response's `data` is returned when present; otherwise the connector response
  is returned unchanged. Read failures or missing dataset schemas prevent the PUT request.

**Audience Manager and Adobe Advertising updates**

| Argument | Default | Update behavior |
| --- | --- | --- |
| `aam_store_destination` | `None` | Set the stored destinations flag; `False` explicitly disables it. |
| `aam_url_destination` | `None` | Set the URL destinations flag; `False` explicitly disables it. |
| `aam_xdm` | `None` | Set the flattened XDM fields flag independently of the destination flags. |
| `advertising` | `None` | Enable (`True`) or disable (`False`) Adobe Advertising. |

Omitted arguments and explicit `None` preserve existing flags and service metadata.
When either Audience Manager destination argument is supplied, its service `enabled`
flag is recalculated from both resulting destination flags: either `True` enables the
service, and both disabled (or absent) disable it. Updating only `aam_xdm` preserves an
existing service's enabled state; if the service is absent, it is initialized disabled.
These arguments accept only `True`, `False` or `None`.

```python
myEdge.updateDatastream(
    datastreamId="mydatastreamId",
    name="Updated datastream",
    mediaAnalytics=False,
    platform_edge_segmentation=True,
    analytics_rsid_override=[],
    aam_store_destination=True,
    aam_xdm=True,
    advertising=False,
)
```


#### Service-specific datastream updates

The following methods are focused versions of [updateDatastream](#updatedatastream).
Each requires an authenticated `Edge` instance and a `datastreamId`. Every call fetches
the latest datastream definition, modifies or adds only the supplied service settings,
and saves the complete definition via PUT. Other services, unspecified fields and
metadata are preserved.

All optional arguments default to `None`; omitted arguments and explicit `None` keep
the current values. Boolean `False` explicitly disables a flag. Supplied lists replace
the corresponding lists, and empty lists clear them. The updated datastream is returned
from the response's `data` when present; otherwise the connector response is returned.
Errors propagate through the existing update path.

These methods accept only the parameters for their own service, using the same names
as `updateDatastream`. To update multiple services in a single GET/PUT cycle, use
`updateDatastream` instead.

#### setAnalytics

Update Adobe Analytics settings.

| Argument | Default | Description |
| --- | --- | --- |
| `datastreamId` | Required | Datastream ID. |
| `analytics_rsid` | `None` | Replacement report suite IDs as a list or a single string. |
| `analytics_rsid_override` | `None` | Replacement additional report suite overrides as a list or a single string. |
| `analytics_visitorId` | `None` | Visitor ID namespace. |

```python
myEdge.setAnalytics(
    datastreamId="mydatastreamId",
    analytics_rsid=["my-report-suite"],
    analytics_rsid_override=[],
)
```

#### setPlatform

Update Experience Platform datasets and feature flags. Dataset schemas are resolved
through Catalog. Replacing event datasets preserves profile datasets, and vice versa.
The first dataset in each supplied list is marked primary.

| Argument | Default | Description |
| --- | --- | --- |
| `datastreamId` | Required | Datastream ID. |
| `platform_event_datasets` | `None` | Replacement event dataset IDs as a list or a single string. |
| `platform_profile_datasets` | `None` | Replacement profile dataset IDs as a list or a single string. |
| `platform_edge_segmentation` | `None` | Enable or disable edge segmentation. |
| `platform_edge_destination` | `None` | Enable or disable edge destinations. |
| `platform_offer_decisionning` | `None` | Enable or disable offer decisioning; the argument spelling is `decisionning`. |
| `platform_brand_concierge` | `None` | Enable or disable brand concierge. |
| `platform_ajo` | `None` | Enable or disable Adobe Journey Optimizer. |
| `rtml` | `None` | Enable or disable Real-Time Machine Learning. |

```python
myEdge.setPlatform(
    datastreamId="mydatastreamId",
    platform_event_datasets=["my-event-dataset"],
    platform_edge_segmentation=True,
)
```

#### setTarget

Update Adobe Target settings. Property tokens and namespaces can be changed without
resupplying the environment ID.

| Argument | Default | Description |
| --- | --- | --- |
| `datastreamId` | Required | Datastream ID. |
| `target_envId` | `None` | Environment ID as a string or integer. |
| `target_token_additional` | `None` | Replacement list of additional property tokens. |
| `target_token` | `None` | Property token. |
| `target_third_party_ns` | `None` | Third-party ID namespace. |

```python
myEdge.setTarget(
    datastreamId="mydatastreamId",
    target_token="my-property-token",
    target_token_additional=[],
)
```

#### setSSF

Update server-side forwarding settings. Either ID can be updated independently while
preserving the other.

| Argument | Default | Description |
| --- | --- | --- |
| `datastreamId` | Required | Datastream ID. |
| `ssf_id` | `None` | Server-side forwarding property ID. |
| `ssf_env` | `None` | Server-side forwarding environment ID. |

```python
myEdge.setSSF(datastreamId="mydatastreamId", ssf_env="my-environment-id")
```

#### setAdvertising

Update the Adobe Advertising enabled flag.

| Argument | Default | Description |
| --- | --- | --- |
| `datastreamId` | Required | Datastream ID. |
| `advertising` | `None` | `True` enables Adobe Advertising; `False` disables it. |

```python
myEdge.setAdvertising(datastreamId="mydatastreamId", advertising=False)
```

#### setAudienceManager

Update Adobe Audience Manager settings. When a destination argument is supplied, the
service is enabled if either resulting destination flag is `True`; both disabled or
absent disable the service. Updating only `aam_xdm` preserves an existing service's
enabled state; an absent service is initialized disabled.

| Argument | Default | Description |
| --- | --- | --- |
| `datastreamId` | Required | Datastream ID. |
| `aam_store_destination` | `None` | Enable or disable stored destinations. |
| `aam_url_destination` | `None` | Enable or disable URL destinations. |
| `aam_xdm` | `None` | Enable or disable flattened XDM fields. |

```python
myEdge.setAudienceManager(
    datastreamId="mydatastreamId",
    aam_store_destination=True,
    aam_xdm=True,
)
```


## IdentityMapHelper

One element that is always hard to conceptualize in the XDM body is the IdentityMap.\
In order to help the creation of such `identityMap` object, a class is offered to help : `IdentityMapHelper`

### Instantiation

The instantiation of the `IdentityMapHelper` can be realized with or without any parameter.\
Possible arguments:
* namespace : OPTIONAL : User namespace
* identity : OPTIONAL : User Value for that namespace
* primary : OPTIONAL : Default True.
* state : OPTIONAL : Default ambiguous. possible options: 'authenticated'

```python
import aepp
from aepp import edge

myIdMap = edge.IdentityMapHelper()

## or

myIdMap = edge.IdentityMap('CRMID','myCRMID1',True,'authenticated')

```

### IdentityMapHelper methods

Here are the different methods available for `IdentityMapHelper` class.

#### addIdentity
Add an identity to the identityMap.\
Arguments:
* namespace : REQUIRED : User namespace
* identity : REQUIRED : User Value for that namespace
* primary : OPTIONAL : Default False.
* state : OPTIONAL : Default "ambigous", possible state: "authenticated"


#### removePrimaryFlag
remove the primary flag from the identity map.\
Arguments:
* namespace : OPTIONAL : The namespace to remove the identity primary flag
* identity : OPTIONAL : The identity to remove the identity flag.

If nothing is provided, it will loop through all identities and remove the primary flag

#### setPrimaryFlag
Set an identity as primary identity.\
Arguments:
* namespace : OPTIONAL : If you want to specify the namespace to set the primary identity.\
  If no identity are provided and multiple identities are available, the first one is picked up to be primary.
* identity : OPTIONAL : the identity to be used as primary.

#### to_dict
Returns the identityMap as a dictionary (python compatible)

#### to_json
Returns the identityMap as a JSON string (JS compatible)