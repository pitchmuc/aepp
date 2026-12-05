from copy import deepcopy
from unittest.mock import Mock, patch

import pytest

from aepp.edge import Edge


ENDPOINT = "https://edge.adobe.io/metadata/namespaces/edge/datasets/datastreams/records/stream-id"
GEO_FIELDS = (
    "country", "state_province", "city", "local_timezone_offset", "postal_code",
    "dma", "timezone", "latitude", "longitude", "local_time", "carrier",
    "domain", "isp", "connection_type", "proxy_type", "region",
)
DEVICE_FIELDS = ("device", "hardware", "browser", "operating_system")
PLATFORM_FLAGS = (
    ("platform_edge_segmentation", "com_adobe_experience_platform_edge_segmentation"),
    ("platform_edge_destination", "com_adobe_experience_platform_edge_destinations"),
    ("platform_offer_decisionning", "com_adobe_experience_platform_ode"),
    ("platform_brand_concierge", "com_adobe_experience_platform_brand_concierge"),
    ("platform_ajo", "com_adobe_experience_platform_ajo"),
    ("rtml", "com_adobe_experience_platform_rtml"),
)
SERVICE_SETTER_CASES = [
    (
        "setAnalytics",
        {"analytics_rsid": "example.updated-suite", "analytics_rsid_override": [],
         "analytics_visitorId": "example-visitor"},
        {"com_adobe_analytics": {
            "enabled": True, "reportSuites": ["example.updated-suite"],
            "reportSuites__additional": [], "visitorIdNamespace": "example-visitor",
        }},
    ),
    (
        "setPlatform",
        {"platform_event_datasets": [], "platform_profile_datasets": [],
         "platform_edge_segmentation": True, "platform_edge_destination": True,
         "platform_offer_decisionning": False, "platform_brand_concierge": False,
         "platform_ajo": True, "rtml": True},
        {
            "com_adobe_experience_platform": {
                "enabled": True, "datasets": {"event": [], "profile": []},
            },
            "com_adobe_experience_platform_edge_segmentation": {"enabled": True},
            "com_adobe_experience_platform_edge_destinations": {"enabled": True},
            "com_adobe_experience_platform_ode": {"enabled": False, "containerId": "not-used"},
            "com_adobe_experience_platform_brand_concierge": {"enabled": False},
            "com_adobe_experience_platform_ajo": {"enabled": True},
            "com_adobe_experience_platform_rtml": {"enabled": True},
        },
    ),
    (
        "setTarget",
        {"target_envId": 0, "target_token": "example-updated-token",
         "target_token_additional": [], "target_third_party_ns": "example-crm"},
        {"com_adobe_target": {
            "enabled": True, "environmentId": 0, "propertyToken": "example-updated-token",
            "propertyToken__additional": [], "thirdPartyIdNamespace": "example-crm",
        }},
    ),
    (
        "setSSF",
        {"ssf_id": "example-updated-property", "ssf_env": "example-updated-environment"},
        {"com_adobe_launch_ssf": {
            "enabled": True, "propertyId": "example-updated-property",
            "environmentId": "example-updated-environment",
        }},
    ),
    ("setAdvertising", {"advertising": False}, {"com_adobe_advertising": {"enabled": False}}),
    (
        "setAudienceManager",
        {"aam_store_destination": False, "aam_url_destination": True, "aam_xdm": True},
        {"com_adobe_audiencemanager": {
            "enabled": True, "storedDestinationsEnabled": False,
            "urlDestinationsEnabled": True, "xdmFlattenedFieldsEnabled": True,
        }},
    ),
]


@pytest.fixture
def service():
    instance = object.__new__(Edge)
    instance.connector = Mock()
    instance.headers = {"x-api-key": "client-key", "x-sandbox-name": "dev"}
    instance.config = {"sandbox": "dev"}
    instance.connector.getData.return_value = {
        "data": {
            "title": "Original",
            "description": "Original description",
            "enabled": True,
            "settings": {
                "input": {"schemaId": "old-schema"},
                "geo_lookup": {"fields": {"country": False, "city": True}, "custom": 1},
                "device_lookup": {
                    "enabled": True,
                    "info": {"device": True, "browser": False},
                },
                "ip_obfuscation": "full",
                "access_type": "authenticated",
                "user_agent_collection": {"enabled": False},
                "custom_service": {"keep": True},
            },
            "custom_metadata": {"keep": [1, 2]},
        },
    }
    instance.connector.putData.return_value = {"data": {"title": "Saved"}}
    return instance


def sent_definition(service):
    return service.connector.putData.call_args.kwargs["data"]["data"]


def test_create_datastream_matches_minimum_response(service, datastream_minimal_response):
    definition = datastream_minimal_response["data"]
    service.connector.postData.return_value = deepcopy(datastream_minimal_response)
    original_headers = deepcopy(service.headers)

    assert service.createDatastream(
        name=definition["title"],
        description=definition["description"],
        geoLookup=False,
        ipObfuscation="none",
        agentCollection=True,
    ) == definition

    service.connector.postData.assert_called_once_with(
        ENDPOINT.removesuffix("stream-id"),
        data={"data": definition},
        headers={**original_headers, "x-api-key": "Activation-DTM", "Accept": "application/json"},
    )
    assert service.headers == original_headers


@pytest.mark.parametrize("arguments", [
    {},
    {"schemaId": "https://ns.adobe.com/exampletenant/schemas/example-schema",
     "firstPartyCookie": "example-cookie"},
])
def test_create_datastream_preserves_minimum_structure_and_defaults(
    service, datastream_minimal_response, arguments,
):
    expected = deepcopy(datastream_minimal_response["data"])
    expected["description"] = "Generated by aepp"
    settings = expected["settings"]
    settings["geo_lookup"]["fields"] = dict.fromkeys(settings["geo_lookup"]["fields"], True)
    settings["ip_obfuscation"] = "partial"
    settings["user_agent_collection"]["enabled"] = False
    if arguments:
        settings["input"]["schemaId"] = arguments["schemaId"]
        settings["state"]["first_party_id"]["cookie"] = {
            "enabled": True, "name": arguments["firstPartyCookie"],
        }
    service.connector.postData.return_value = {"data": {"title": "Created"}}

    assert service.createDatastream(name=expected["title"], **arguments) == {"title": "Created"}

    assert service.connector.postData.call_args.kwargs["data"] == {"data": expected}


@pytest.mark.parametrize("cookie_name", ["example-cookie", ""])
def test_update_first_party_cookie_uses_existing_state(
    service, datastream_minimal_response, cookie_name,
):
    record = deepcopy(datastream_minimal_response)
    record["data"]["settings"]["state"]["first_party_id"]["cookie"].update({
        "enabled": True, "name": "example-old-cookie", "custom": "keep",
    })
    service.connector.getData.return_value = deepcopy(record)
    expected = deepcopy(record["data"])
    cookie = expected["settings"]["state"]["first_party_id"]["cookie"]
    cookie["enabled"] = bool(cookie_name)
    if cookie_name:
        cookie["name"] = cookie_name
    else:
        cookie.pop("name")

    service.updateDatastream(record["_system"]["id"], firstPartyCookie=cookie_name)

    assert sent_definition(service) == expected
    assert service.connector.getData.return_value == record


def test_get_datastreams_parses_paginated_api_response(service, datastream_response):
    records = datastream_response["_embedded"]["records"]
    next_record = deepcopy(records[3])
    next_record["_system"]["id"] = "00000000-0000-0000-0000-000000000011"
    next_record["data"]["title"] = "Example next page"
    next_record["_links"]["self"]["href"] = (
        "/metadata/namespaces/edge/datasets/datastreams/records/"
        "00000000-0000-0000-0000-000000000011"
    )
    expected = [
        {**deepcopy(record["data"]), "id": record["_system"]["id"]}
        for record in [*records, next_record]
    ]
    pages = [
        deepcopy(datastream_response),
        {"_embedded": {"records": [next_record]}},
    ]
    calls = []

    def get_data(endpoint, **kwargs):
        calls.append((endpoint, deepcopy(kwargs)))
        return pages.pop(0)

    service.connector.getData.side_effect = get_data

    assert service.getDatastreams() == expected

    endpoint = ENDPOINT.removesuffix("stream-id")
    headers = {
        **service.headers,
        "x-api-key": "Activation-DTM",
        "Accept": "application/vnd.adobe.edge-datastreams-collection+json;version=v1",
    }
    assert calls == [
        (endpoint, {"headers": headers, "params": {"limit": 50, "orderby": "-updatedAt"}}),
        (
            endpoint,
            {"headers": headers, "params": {
                "limit": 50, "orderby": "-updatedAt",
                "start": "example-pagination-token%3D",
            }},
        ),
    ]


def test_update_audience_manager_and_advertising_from_api_response(service, datastream_response):
    record = datastream_response["_embedded"]["records"][0]
    service.connector.getData.return_value = deepcopy(record)
    expected = deepcopy(record["data"])
    expected["settings"]["com_adobe_audiencemanager"].update({
        "enabled": False,
        "storedDestinationsEnabled": False,
        "urlDestinationsEnabled": False,
        "xdmFlattenedFieldsEnabled": True,
    })
    expected["settings"]["com_adobe_advertising"]["enabled"] = False

    service.updateDatastream(
        record["_system"]["id"],
        aam_store_destination=False,
        aam_url_destination=False,
        aam_xdm=True,
        advertising=False,
    )

    assert sent_definition(service) == expected
    assert "id" not in sent_definition(service)
    assert service.connector.getData.return_value == record


@pytest.mark.parametrize("record_index", [0, 1, 2])
def test_update_preserves_integrations_from_api_response(service, datastream_response, record_index):
    record = datastream_response["_embedded"]["records"][record_index]
    service.connector.getData.return_value = deepcopy(record)
    expected = deepcopy(record["data"])
    expected["title"] = "Example renamed datastream"

    service.updateDatastream(record["_system"]["id"], name=expected["title"])

    assert sent_definition(service) == expected
    assert service.connector.getData.return_value == record


def test_get_datastream_parses_api_detail_response(service, datastream_detail_response):
    service.connector.getData.return_value = deepcopy(datastream_detail_response)
    datastream_id = datastream_detail_response["_system"]["id"]
    expected = {**deepcopy(datastream_detail_response["data"]), "id": datastream_id}
    headers = {
        **service.headers,
        "x-api-key": "Activation-DTM",
        "Accept": "application/json",
    }

    assert service.getDatastream(datastream_id) == expected

    service.connector.getData.assert_called_once_with(
        ENDPOINT.removesuffix("stream-id") + datastream_id, headers=headers,
    )


@pytest.mark.parametrize(
    ("arguments", "expected_aam", "expected_advertising"),
    [
        (
            {"aam_store_destination": None, "aam_url_destination": None,
             "aam_xdm": None, "advertising": None},
            {"enabled": True, "storedDestinationsEnabled": True,
             "urlDestinationsEnabled": True, "xdmFlattenedFieldsEnabled": False},
            True,
        ),
        (
            {"aam_store_destination": False, "advertising": False},
            {"enabled": True, "storedDestinationsEnabled": False,
             "urlDestinationsEnabled": True, "xdmFlattenedFieldsEnabled": False},
            False,
        ),
        (
            {"aam_store_destination": False, "aam_url_destination": False,
             "aam_xdm": True, "advertising": False},
            {"enabled": False, "storedDestinationsEnabled": False,
             "urlDestinationsEnabled": False, "xdmFlattenedFieldsEnabled": True},
            False,
        ),
    ],
)
def test_update_preserves_other_services_from_api_detail_response(
    service, datastream_detail_response, arguments, expected_aam, expected_advertising,
):
    service.connector.getData.return_value = deepcopy(datastream_detail_response)
    expected = deepcopy(datastream_detail_response["data"])
    expected["settings"]["com_adobe_audiencemanager"] = expected_aam
    expected["settings"]["com_adobe_advertising"]["enabled"] = expected_advertising

    service.updateDatastream(datastream_detail_response["_system"]["id"], **arguments)

    assert sent_definition(service) == expected
    assert service.connector.getData.return_value == datastream_detail_response


@pytest.mark.parametrize("setter,arguments,service_updates", SERVICE_SETTER_CASES)
@pytest.mark.parametrize("existing", [False, True])
def test_service_setters_add_or_update_only_their_service(
    service, datastream_detail_response, setter, arguments, service_updates, existing,
):
    record = deepcopy(datastream_detail_response)
    if not existing:
        record["data"]["settings"] = {
            "input": {}, "custom_service": {"keep": True},
        }
    service.connector.getData.return_value = deepcopy(record)
    expected = deepcopy(record["data"])
    for key, updates in service_updates.items():
        expected["settings"].setdefault(key, {}).update(deepcopy(updates))

    assert getattr(service, setter)(record["_system"]["id"], **arguments) == {"title": "Saved"}

    assert sent_definition(service) == expected
    service.connector.getData.assert_called_once()
    service.connector.putData.assert_called_once()
    assert service.connector.getData.return_value == record


@pytest.mark.parametrize("setter", [case[0] for case in SERVICE_SETTER_CASES])
def test_service_setters_preserve_omitted_settings(service, datastream_detail_response, setter):
    service.connector.getData.return_value = deepcopy(datastream_detail_response)
    with patch("aepp.edge.catalog.Catalog") as catalog:
        getattr(service, setter)(datastream_detail_response["_system"]["id"])
        catalog.assert_not_called()
    assert sent_definition(service) == datastream_detail_response["data"]


def test_set_platform_resolves_only_supplied_dataset_type(service, datastream_detail_response):
    record = deepcopy(datastream_detail_response)
    profile = [{
        "datasetId": "example-profile", "xdmSchema": "example-profile-schema",
        "primary": True, "flowId": "example-profile-flow",
    }]
    record["data"]["settings"]["com_adobe_experience_platform"]["datasets"]["profile"] = profile
    service.connector.getData.return_value = deepcopy(record)
    expected = deepcopy(record["data"])
    expected["settings"]["com_adobe_experience_platform"]["datasets"]["event"] = [{
        "id": "example-event", "xdmSchema": "example-event-schema", "primary": True,
    }]

    with patch("aepp.edge.catalog.Catalog") as catalog:
        catalog.return_value.getDataSets.return_value = {
            "example-event": {"schemaRef": {"id": "example-event-schema"}},
        }
        service.setPlatform(record["_system"]["id"], platform_event_datasets="example-event")
        catalog.assert_called_once_with(config=service.config, header=service.headers)
        catalog.return_value.getDataSets.assert_called_once_with()

    assert sent_definition(service) == expected
    assert service.connector.getData.return_value == record


def test_update_preserves_omitted_values_and_does_not_mutate_source(service):
    original = deepcopy(service.connector.getData.return_value)
    headers = deepcopy(service.headers)

    assert service.updateDatastream("stream-id", name="Renamed") == {"title": "Saved"}

    expected = deepcopy(original["data"])
    expected["title"] = "Renamed"
    assert sent_definition(service) == expected
    expected_headers = {
        **headers,
        "x-api-key": "Activation-DTM",
        "Accept": "application/vnd.adobe.edge-datastreams-collection+json;version=v1",
    }
    service.connector.getData.assert_called_once_with(ENDPOINT, headers=expected_headers)
    service.connector.putData.assert_called_once_with(
        ENDPOINT, data={"data": expected}, headers=expected_headers,
    )
    assert service.connector.getData.return_value == original
    assert service.headers == headers


def test_update_accepts_optional_name_and_updates_scalar_settings(service):
    service.updateDatastream(
        "stream-id", description="", schemaId="new-schema",
        ipObfuscation="none", authType="mixed",
    )
    definition = sent_definition(service)
    assert definition["title"] == "Original"
    assert definition["description"] == ""
    assert definition["settings"]["input"]["schemaId"] == "new-schema"
    assert definition["settings"]["ip_obfuscation"] == "none"
    assert definition["settings"]["access_type"] == "mixed"


def test_update_explicit_none_preserves_existing_definition(service):
    original = deepcopy(service.connector.getData.return_value["data"])
    service.connector.getData.return_value = original
    with patch("aepp.edge.catalog.Catalog") as catalog:
        service.updateDatastream(
            "stream-id", name=None, geoLookup=None, deviceLookup=None,
            mediaAnalytics=None, idSync=None, country=None,
            platform_event_datasets=None, analytics_rsid=None,
        )
        catalog.assert_not_called()
    assert sent_definition(service) == original


@pytest.mark.parametrize(
    "arguments",
    [
        {"geoLookup": "False"}, {"mediaAnalytics": 0}, {"country": ""}, {"rtml": []},
        {"aam_store_destination": "False"}, {"aam_url_destination": 0},
        {"aam_xdm": []}, {"advertising": 1},
    ],
)
def test_update_rejects_non_boolean_values_before_requesting(service, arguments):
    with pytest.raises(TypeError, match="True, False or None"):
        service.updateDatastream("stream-id", **arguments)
    service.connector.getData.assert_not_called()
    service.connector.putData.assert_not_called()


@pytest.fixture
def audience_advertising_service(service):
    service.connector.getData.return_value["_system"] = {"id": "stream-id"}
    return service


@pytest.mark.parametrize(
    ("existing", "arguments", "expected"),
    [
        ({}, {"aam_store_destination": True},
         {"enabled": True, "storedDestinationsEnabled": True}),
        ({}, {"aam_url_destination": True},
         {"enabled": True, "urlDestinationsEnabled": True}),
        (
            {"enabled": True, "storedDestinationsEnabled": True,
             "urlDestinationsEnabled": True, "xdmFlattenedFieldsEnabled": True},
            {"aam_store_destination": False},
            {"enabled": True, "storedDestinationsEnabled": False,
             "urlDestinationsEnabled": True, "xdmFlattenedFieldsEnabled": True},
        ),
        (
            {"enabled": True, "storedDestinationsEnabled": False,
             "urlDestinationsEnabled": True},
            {"aam_url_destination": False},
            {"enabled": False, "storedDestinationsEnabled": False,
             "urlDestinationsEnabled": False},
        ),
        ({}, {"aam_store_destination": False, "aam_url_destination": False},
         {"enabled": False, "storedDestinationsEnabled": False,
          "urlDestinationsEnabled": False}),
        ({}, {"aam_store_destination": True, "aam_url_destination": False, "aam_xdm": True},
         {"enabled": True, "storedDestinationsEnabled": True,
          "urlDestinationsEnabled": False, "xdmFlattenedFieldsEnabled": True}),
    ],
)
def test_update_audience_manager_destination_flags(
    audience_advertising_service, existing, arguments, expected,
):
    service = audience_advertising_service
    if existing:
        service.connector.getData.return_value["data"]["settings"][
            "com_adobe_audiencemanager"
        ] = {**existing, "custom": "keep"}
        expected = {**expected, "custom": "keep"}
    original = deepcopy(service.connector.getData.return_value)

    service.updateDatastream("stream-id", **arguments)

    assert sent_definition(service)["settings"]["com_adobe_audiencemanager"] == expected
    assert service.connector.getData.return_value == original


@pytest.mark.parametrize(
    ("existing", "enabled", "expected"),
    [
        (None, True, {"enabled": False, "xdmFlattenedFieldsEnabled": True}),
        (
            {"enabled": True, "storedDestinationsEnabled": True,
             "xdmFlattenedFieldsEnabled": True},
            False,
            {"enabled": True, "storedDestinationsEnabled": True,
             "xdmFlattenedFieldsEnabled": False},
        ),
        (
            {"enabled": False, "urlDestinationsEnabled": True},
            True,
            {"enabled": False, "urlDestinationsEnabled": True,
             "xdmFlattenedFieldsEnabled": True},
        ),
    ],
)
def test_update_audience_manager_xdm_preserves_enabled_state(
    audience_advertising_service, existing, enabled, expected,
):
    service = audience_advertising_service
    if existing is not None:
        service.connector.getData.return_value["data"]["settings"][
            "com_adobe_audiencemanager"
        ] = existing

    service.updateDatastream("stream-id", aam_xdm=enabled)

    assert sent_definition(service)["settings"]["com_adobe_audiencemanager"] == expected


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("existing", [False, True])
def test_update_advertising_creates_or_preserves_service_metadata(
    audience_advertising_service, enabled, existing,
):
    service = audience_advertising_service
    if existing:
        service.connector.getData.return_value["data"]["settings"][
            "com_adobe_advertising"
        ] = {"enabled": not enabled, "custom": "keep"}

    service.updateDatastream("stream-id", advertising=enabled)

    expected = {"enabled": enabled}
    if existing:
        expected["custom"] = "keep"
    assert sent_definition(service)["settings"]["com_adobe_advertising"] == expected


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("arguments", [
    {},
    {"aam_store_destination": None, "aam_url_destination": None,
     "aam_xdm": None, "advertising": None},
])
def test_update_preserves_omitted_audience_manager_and_advertising_settings(
    audience_advertising_service, existing, arguments,
):
    service = audience_advertising_service
    if existing:
        service.connector.getData.return_value["data"]["settings"].update({
            "com_adobe_audiencemanager": {
                "enabled": True, "storedDestinationsEnabled": True,
                "urlDestinationsEnabled": False, "xdmFlattenedFieldsEnabled": True,
                "custom": "keep",
            },
            "com_adobe_advertising": {"enabled": False, "custom": "keep"},
        })
    original = deepcopy(service.connector.getData.return_value["data"])

    service.updateDatastream("stream-id", **arguments)

    assert sent_definition(service) == original


@pytest.mark.parametrize("enabled", [True, False])
def test_update_applies_all_geo_overrides_including_false(service, enabled):
    service.updateDatastream(
        "stream-id", geoLookup=not enabled,
        **dict.fromkeys(GEO_FIELDS, enabled),
    )
    lookup = sent_definition(service)["settings"]["geo_lookup"]
    assert lookup == {"fields": dict.fromkeys(GEO_FIELDS, enabled), "custom": 1}


@pytest.mark.parametrize(
    ("arguments", "stored_agent", "expected_agent", "expected_device"),
    [
        ({"deviceLookup": True}, False, False, dict.fromkeys(DEVICE_FIELDS, True)),
        ({"deviceLookup": False}, False, False, dict.fromkeys(DEVICE_FIELDS, False)),
        ({"agentCollection": True, "deviceLookup": True, "browser": True},
         False, True, dict.fromkeys(DEVICE_FIELDS, False)),
        ({"deviceLookup": True}, True, True, dict.fromkeys(DEVICE_FIELDS, False)),
        ({"agentCollection": False, "deviceLookup": True},
         True, False, dict.fromkeys(DEVICE_FIELDS, True)),
        ({"device": False}, False, False, {"device": False, "browser": False}),
        ({"hardware": True}, False, False,
         {"device": True, "browser": False, "hardware": True}),
    ],
)
def test_update_device_lookup_respects_effective_agent_collection(
    service, arguments, stored_agent, expected_agent, expected_device,
):
    service.connector.getData.return_value["data"]["settings"][
        "user_agent_collection"
    ]["enabled"] = stored_agent
    service.updateDatastream("stream-id", **arguments)
    settings = sent_definition(service)["settings"]
    assert settings["device_lookup"] == {
        "enabled": any(expected_device.values()), "info": expected_device,
    }
    assert settings["user_agent_collection"]["enabled"] is expected_agent


@pytest.mark.parametrize("enabled", [True, False])
def test_update_identity_cookie_and_media_settings(service, enabled):
    service.connector.getData.return_value["_system"] = {"id": "stream-id"}
    service.connector.getData.return_value["data"]["settings"].update({
        "state": {"first_party_id": {"cookie": {"enabled": True, "name": "old"}}},
        "com_adobe_identity": {"idSyncEnabled": not enabled, "custom": "keep"},
        "com_adobe_media_analytics": {"enabled": not enabled},
    })
    service.updateDatastream(
        "stream-id", firstPartyCookie="new-cookie" if enabled else "",
        mediaAnalytics=enabled, idSync=enabled, containerId="container",
        containerId_additional=[],
    )
    settings = sent_definition(service)["settings"]
    assert settings["state"]["first_party_id"]["cookie"] == (
        {"enabled": True, "name": "new-cookie"} if enabled else {"enabled": False}
    )
    assert settings["com_adobe_identity"] == {
        "idSyncEnabled": enabled, "custom": "keep", "idSyncContainerId": "container",
        "idSyncContainerId__additional": [],
    }
    assert settings["com_adobe_media_analytics"]["enabled"] is enabled


@pytest.mark.parametrize("enabled", [True, False])
def test_update_platform_flags_without_replacing_existing_settings(service, enabled):
    settings = service.connector.getData.return_value["data"]["settings"]
    for _, key in PLATFORM_FLAGS:
        settings[key] = {"enabled": not enabled, "custom": "keep"}
    service.updateDatastream(
        "stream-id", **{argument: enabled for argument, _ in PLATFORM_FLAGS},
    )
    updated = sent_definition(service)["settings"]
    for _, key in PLATFORM_FLAGS:
        assert updated[key]["enabled"] is enabled
        assert updated[key]["custom"] == "keep"
    if enabled:
        assert updated["com_adobe_experience_platform_ode"]["containerId"] == "not-used"


def test_update_creates_absent_integrations_and_normalizes_analytics_strings(service):
    service.updateDatastream(
        "stream-id", platform_ajo=True, platform_offer_decisionning=True,
        analytics_rsid="suite", analytics_rsid_override="override",
        analytics_visitorId="visitor", target_envId=0, target_token="token",
        target_token_additional=["extra"], target_third_party_ns="crm",
        ssf_id="property", ssf_env="environment",
    )
    settings = sent_definition(service)["settings"]
    assert settings["com_adobe_experience_platform_ajo"] == {"enabled": True}
    assert settings["com_adobe_experience_platform_ode"] == {
        "enabled": True, "containerId": "not-used",
    }
    assert settings["com_adobe_analytics"] == {
        "enabled": True, "reportSuites": ["suite"],
        "reportSuites__additional": ["override"], "visitorIdNamespace": "visitor",
    }
    assert settings["com_adobe_target"] == {
        "enabled": True, "environmentId": 0, "propertyToken": "token",
        "propertyToken__additional": ["extra"], "thirdPartyIdNamespace": "crm",
    }
    assert settings["com_adobe_launch_ssf"] == {
        "enabled": True, "propertyId": "property", "environmentId": "environment",
    }


def test_update_changes_secondary_integration_settings_independently(service):
    settings = service.connector.getData.return_value["data"]["settings"]
    settings.update({
        "com_adobe_analytics": {"enabled": True, "reportSuites": ["original"]},
        "com_adobe_target": {"enabled": True, "environmentId": "original"},
        "com_adobe_launch_ssf": {"enabled": True, "propertyId": "original"},
        "com_adobe_identity": {"idSyncEnabled": True, "idSyncContainerId": "original"},
    })
    service.updateDatastream(
        "stream-id", analytics_rsid_override=[], analytics_visitorId="visitor",
        target_token="new", target_token_additional=[], ssf_env="new",
        containerId_additional=["extra"],
    )
    updated = sent_definition(service)["settings"]
    assert updated["com_adobe_analytics"] == {
        "enabled": True, "reportSuites": ["original"],
        "reportSuites__additional": [], "visitorIdNamespace": "visitor",
    }
    assert updated["com_adobe_target"] == {
        "enabled": True, "environmentId": "original",
        "propertyToken": "new", "propertyToken__additional": [],
    }
    assert updated["com_adobe_launch_ssf"] == {
        "enabled": True, "propertyId": "original", "environmentId": "new",
    }
    assert updated["com_adobe_identity"] == {
        "idSyncEnabled": True, "idSyncContainerId": "original",
        "idSyncContainerId__additional": ["extra"],
    }


def test_update_replaces_only_supplied_datasets_using_catalog_schema_refs(service):
    profile = [{"id": "keep-profile", "xdmSchema": "profile-schema", "primary": True}]
    service.connector.getData.return_value["data"]["settings"][
        "com_adobe_experience_platform"
    ] = {"enabled": True, "custom": "keep", "datasets": {"event": [], "profile": profile}}
    with patch("aepp.edge.catalog.Catalog") as catalog:
        catalog.return_value.getDataSets.return_value = {
            "event-1": {"schemaRef": {"id": "schema-1"}},
            "event-2": {"schemaRef": {"id": "schema-2"}},
        }
        service.updateDatastream("stream-id", platform_event_datasets=["event-2", "event-1"])
        catalog.assert_called_once_with(config=service.config, header=service.headers)
        catalog.return_value.getDataSets.assert_called_once_with()
    platform = sent_definition(service)["settings"]["com_adobe_experience_platform"]
    assert platform == {
        "enabled": True, "custom": "keep",
        "datasets": {
            "event": [
                {"id": "event-2", "xdmSchema": "schema-2", "primary": True},
                {"id": "event-1", "xdmSchema": "schema-1", "primary": False},
            ],
            "profile": profile,
        },
    }


def test_update_accepts_single_dataset_ids_and_initializes_platform(service):
    with patch("aepp.edge.catalog.Catalog") as catalog:
        catalog.return_value.getDataSets.return_value = {
            "event": {"schemaRef": {"id": "event-schema"}},
            "profile": {"schemaRef": {"id": "profile-schema"}},
        }
        service.updateDatastream(
            "stream-id", platform_event_datasets="event", platform_profile_datasets="profile",
        )
        catalog.return_value.getDataSets.assert_called_once_with()
    assert sent_definition(service)["settings"]["com_adobe_experience_platform"] == {
        "enabled": True,
        "datasets": {
            "event": [{"id": "event", "xdmSchema": "event-schema", "primary": True}],
            "profile": [{"id": "profile", "xdmSchema": "profile-schema", "primary": True}],
        },
    }


def test_update_clears_dataset_list_without_catalog_lookup(service):
    service.connector.getData.return_value["data"]["settings"][
        "com_adobe_experience_platform"
    ] = {
        "enabled": True,
        "datasets": {"event": [{"id": "old"}], "profile": [{"id": "keep"}]},
    }
    with patch("aepp.edge.catalog.Catalog") as catalog:
        service.updateDatastream("stream-id", platform_event_datasets=[])
        catalog.assert_not_called()
    assert sent_definition(service)["settings"]["com_adobe_experience_platform"]["datasets"] == {
        "event": [], "profile": [{"id": "keep"}],
    }


@pytest.mark.parametrize("dataset_info", [{}, {"event": {}}])
def test_update_rejects_missing_dataset_schema_before_put(service, dataset_info):
    with patch("aepp.edge.catalog.Catalog") as catalog:
        catalog.return_value.getDataSets.return_value = dataset_info
        with pytest.raises(ValueError, match="Schema ID not found for dataset: event"):
            service.updateDatastream("stream-id", platform_event_datasets=["event"])
    service.connector.putData.assert_not_called()


@pytest.mark.parametrize("response", [{"error": "denied"}, {"data": {"settings": None}}])
def test_update_stops_when_current_definition_is_invalid(service, response):
    service.connector.getData.return_value = response
    with pytest.raises(ValueError, match="datastream"):
        service.updateDatastream("stream-id")
    service.connector.putData.assert_not_called()


def test_update_propagates_read_failure_and_returns_unwrapped_put_response(service):
    service.connector.getData.side_effect = RuntimeError("read failed")
    with pytest.raises(RuntimeError, match="read failed"):
        service.updateDatastream("stream-id")
    service.connector.putData.assert_not_called()

    service.connector.getData.side_effect = None
    service.connector.putData.return_value = {"error": "write failed"}
    assert service.updateDatastream("stream-id") == {"error": "write failed"}


def test_update_works_with_constructor_configuration():
    with patch("aepp.connector.AdobeRequest") as connector:
        connector.return_value.header = {
            "x-api-key": "client-key", "x-sandbox-name": "dev",
        }
        connector.return_value.config = {"sandbox": "dev"}
        connector.return_value.getData.return_value = {"data": {"settings": {}}}
        connector.return_value.putData.return_value = {"data": {"title": "Saved"}}
        service = Edge(config={"sandbox": "dev"})
        assert service.updateDatastream("stream-id", name="Saved") == {"title": "Saved"}
