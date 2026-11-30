# Destination Instance module in aepp

This documentation will provide you some explanation on how to use the `destinationinstanceservice` module and different methods supported by this module.\
It will include some examples but be aware that not all methods will be documented here.\
To have a full view on the different API endpoints specific to the destination instance API, please refer to this [API documentation](https://experienceleague.adobe.com/docs/experience-platform/destinations/api/ad-hoc-activation-api.html?lang=en).\
Alternatively, you can use the docstring in the methods to have more information.

## Importing the module

Before importing the module, you would need to import the configuration file, or alternatively provide the information required for the API connection through the configure method. [see getting starting](./getting-started.md)

To import the module you can use the import statement with the `destinationinstanceservice` keyword.

```python
import aepp
aepp.importConfigFile('myConfig_file.json')

from aepp import destinationinstanceservice
```

The destinationinstanceservice module provides a class that you can use to create adhoc export tasks.\
The following documentation will provide you with more information on its capabilities.

## The DestinationInstanceService class

The `DestinationInstanceService` class uses the standard aepp API connector and the configured sandbox.

Following the previous method described above, you can realize this:

```python
mySDK = destinationinstanceservice.DestinationInstanceService()
```

3 parameters are possible for the instantiation of the class:

* config : OPTIONAL : config object in the config module. (example : aepp.config.config_object)
* header : OPTIONAL : header object  in the config module. (example: aepp.config.header)
* loggingObject : OPTIONAL : logging object to provide log of the application.

## Destination Instance Service module use-cases
Request on-demand exports of audiences or datasets through existing destination activation flows. Configure the destination and its audiences or datasets before requesting an export. These methods submit requests; they do not create flows, evaluate audience membership, or wait for delivery completion.

## Destination Instance Service methods
This part is describing the different methods available from that module, once you have generated your instance.

Both methods POST to `/data/core/activation/disflowprovider/adhocrun` and return the connector response unchanged, including API error responses. Each uses a deep-copied request-local `Accept` header, leaving the instance headers unchanged.

### createAdHocDatasetExport

Request an ad-hoc dataset export.\
Arguments:
* `flowIdToDatasetIds` : REQUIRED : Dictionary mapping destination flow IDs to lists of dataset IDs.
* `activationInfo` : OPTIONAL keyword argument : Complete request body to use instead of the generated body. It is not merged with the default payload, and must include the outer `activationInfo` key. A dictionary must still be supplied for `flowIdToDatasetIds`.

```python
response = mySDK.createAdHocDatasetExport(
    flowIdToDatasetIds={
        "flow-id-1": ["dataset-id-1", "dataset-id-2"],
        "flow-id-2": ["dataset-id-3"],
    }
)
```

The generated body is:

```json
{
  "activationInfo": {
    "destinations": [
      {"flowId": "flow-id-1", "datasets": [{"id": "dataset-id-1"}, {"id": "dataset-id-2"}]},
      {"flowId": "flow-id-2", "datasets": [{"id": "dataset-id-3"}]}
    ]
  }
}
```

The request uses `Accept: application/vnd.adobe.adhoc.dataset.activation+json; version=1`.
See also the [`activate_datasets` CLI command](./cli.md#activate_datasets).

### createAdhocAudienceExport

Request an ad-hoc batch or streaming audience export. Note the method's exact spelling: `Adhoc` for audiences, versus `AdHoc` for datasets.\
Arguments:
* `activationInfo` : REQUIRED : Non-empty dictionary mapping destination flow IDs to lists of audience IDs. Do not include an outer `activationInfo` key; the method adds it.
* `streaming` : OPTIONAL : `False` (default) for batch audience activation; `True` for streaming activation.

```python
response = mySDK.createAdhocAudienceExport(
    activationInfo={"flow-id": ["audience-id-1", "audience-id-2"]}
)

streaming_response = mySDK.createAdhocAudienceExport(
    activationInfo={"streaming-flow-id": ["audience-id-1"]},
    streaming=True,
)
```

For the first call, the body is:

```json
{
  "activationInfo": {
    "flow-id": ["audience-id-1", "audience-id-2"]
  }
}
```

Batch requests use `Accept: application/vnd.adobe.adhoc.audience.activation+json; version=1`; streaming requests use `Accept: application/vnd.adobe.adhoc.streaming.activation+json; version=1`.
The method returns the activation response, not a completed export. Streaming activation is subject to Adobe's feature availability and service-side guardrails. See the [Adobe activation guide](https://experienceleague.adobe.com/en/docs/experience-platform/destinations/api/ad-hoc-activation-api) for prerequisites and limits, and the [`activate_audiences` CLI command](./cli.md#activate_audiences) for shell examples.