from copy import deepcopy
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from requests import Request

from aepp.ajo import AJO


SCHEMA_ID = "https://ns.adobe.com/testtenant/schemas/decision-item"
LIST_OPERATIONS = [
    ("getDecisionItems", "/offer-items", {"schemaId": SCHEMA_ID}, []),
    ("getItemCollections", "/item-collections", {}, []),
    ("getSelectionStrategies", "/selection-strategies", {}, []),
    ("getEligibilityRules", "/offer-rules", {}, ["exdRule==true"]),
    ("getRankingFormulas", "/ranking-formulas", {}, ["exdFunction==true"]),
    ("getExdPlacements", "/exd-placements", {}, []),
]
RESOURCE_OPERATIONS = [
    ("DecisionItem", "/offer-items", "itemId", {"schemaId": SCHEMA_ID}),
    ("ItemCollection", "/item-collections", "collectionId", {}),
    ("SelectionStrategy", "/selection-strategies", "strategyId", {}),
    ("EligibilityRule", "/offer-rules", "ruleId", {}),
    ("RankingFormula", "/ranking-formulas", "formulaId", {}),
    ("ExdPlacement", "/exd-placements", "placementId", {}),
]
UPDATE_OPERATIONS = [
    ("patchDecisionItem", "/offer-items", "itemId", "patchData", {"schemaId": SCHEMA_ID}),
    ("patchItemCollection", "/item-collections", "collectionId", "patchData", {}),
    ("patchSelectionStrategy", "/selection-strategies", "strategyId", "patchData", {}),
    ("patchEligibilityRule", "/offer-rules", "ruleId", "patchData", {}),
    ("putRankingFormula", "/ranking-formulas", "formulaId", "putData", {}),
    ("putExdPlacement", "/exd-placements", "placementId", "putData", {}),
]


@pytest.fixture
def service():
    with patch("aepp.connector.AdobeRequest") as connector, patch.dict(
        "aepp.config.endpoints", {"global": "https://platform.adobe.io"},
    ):
        connector.return_value.header = {
            "x-sandbox-name": "dev",
            "x-api-key": "test-key",
            "x-gw-ims-org-id": "test-org",
            "Content-Type": "application/json",
        }
        connector.return_value.config = {"sandbox": "dev"}
        yield AJO()


@pytest.mark.parametrize(("method", "path", "kwargs", "default_filters"), LIST_OPERATIONS)
def test_decisioning_lists_follow_next_start_and_keep_filters(service, method, path, kwargs, default_filters):
    next_link = f"{path}?orderby=-modified&limit=2&start=2026-10-01T12%3A00%3A00%2B00%3A00"
    responses = [
        {"results": [{"id": "first"}], "_links": {"next": {"href": next_link}}},
        {"results": [{"id": "second"}]},
    ]
    recorded_calls = []

    def fake_get_data(endpoint, params=None, headers=None):
        recorded_calls.append((endpoint, deepcopy(params), deepcopy(headers)))
        return responses[len(recorded_calls) - 1]

    service.connector.getData.side_effect = fake_get_data
    result = getattr(service, method)(
        prop=["name~Welcome.*", "description!=expired"], orderBy="+name", limit=2, **kwargs,
    )
    assert result == [{"id": "first"}, {"id": "second"}]
    assert responses[0]["results"] == [{"id": "first"}]
    assert len(recorded_calls) == 2
    first_endpoint, first_params, first_headers = recorded_calls[0]
    next_endpoint, next_params, next_headers = recorded_calls[1]
    assert first_endpoint == service.endpoint_offer_decisioning + path
    assert first_params == {
        "limit": 2,
        "property": default_filters + ["name~Welcome.*", "description!=expired"],
        "orderby": "+name",
    }
    assert next_endpoint == first_endpoint
    request = Request("GET", next_endpoint, params=next_params).prepare()
    query = parse_qs(urlparse(request.url).query)
    assert query == {
        "start": ["2026-10-01T12:00:00+00:00"],
        "limit": ["2"],
        "property": default_filters + ["name~Welcome.*", "description!=expired"],
        "orderby": ["+name"],
    }
    if "schemaId" in kwargs:
        assert first_headers == {**service.header, "x-schema-id": SCHEMA_ID}
        assert next_headers == {**service.header, "x-schema-id": SCHEMA_ID}
    assert "x-schema-id" not in service.header


@pytest.mark.parametrize(("method", "path", "kwargs", "default_filters"), LIST_OPERATIONS)
def test_decisioning_lists_accept_empty_results_without_next_link(service, method, path, kwargs, default_filters):
    service.connector.getData.return_value = {"results": []}
    assert getattr(service, method)(**kwargs) == []
    assert service.connector.getData.call_args.kwargs["params"] == (
        {"limit": 100, "property": default_filters} if default_filters else {"limit": 100}
    )
    service.connector.getData.assert_called_once()


def test_decisioning_pagination_keeps_requests_on_configured_endpoint(service):
    service.connector.getData.side_effect = [
        {
            "results": [{"id": "first"}],
            "_links": {"next": {"href": "https://example.invalid/item-collections?start=next"}},
        },
        {"results": []},
    ]
    assert service.getItemCollections(prop="name==Welcome offers") == [{"id": "first"}]
    request_call = service.connector.getData.call_args
    assert request_call.args == (service.endpoint_offer_decisioning + "/item-collections",)
    assert request_call.kwargs["params"]["property"] == "name==Welcome offers"
    assert request_call.kwargs["params"]["start"] == "next"


@pytest.mark.parametrize(
    ("method", "default_filter"),
    [("getEligibilityRules", "exdRule==true"), ("getRankingFormulas", "exdFunction==true")],
)
def test_decisioning_type_filter_is_combined_with_string_filter(service, method, default_filter):
    service.connector.getData.return_value = {"results": []}
    getattr(service, method)(prop="name==Welcome")
    assert service.connector.getData.call_args.kwargs["params"]["property"] == [
        default_filter, "name==Welcome",
    ]


@pytest.mark.parametrize(("resource", "path", "id_key", "kwargs"), RESOURCE_OPERATIONS)
def test_decisioning_get_resource_forwards_id_and_returns_details(service, resource, path, id_key, kwargs):
    response = {"id": "dps:resource:1234", "name": "Welcome"}
    service.connector.getData.return_value = response
    assert getattr(service, "get" + resource)(**{id_key: response["id"]}, **kwargs) is response
    expected_kwargs = {"headers": {**service.header, "x-schema-id": SCHEMA_ID}} if kwargs else {}
    service.connector.getData.assert_called_once_with(
        service.endpoint_offer_decisioning + path + "/" + response["id"], **expected_kwargs,
    )


@pytest.mark.parametrize(("resource", "path", "id_key", "kwargs"), RESOURCE_OPERATIONS)
def test_decisioning_create_preserves_payload_and_headers(service, resource, path, id_key, kwargs):
    payload = {
        "name": "Welcome",
        "_testtenant": {"customAttribute": [1, 2]},
        "exdRule": True,
        "exdFunction": True,
    }
    original = deepcopy(payload)
    response = {"id": "created", "etag": 1}
    service.connector.postData.return_value = response
    assert getattr(service, "create" + resource)(data=payload, **kwargs) is response
    expected_kwargs = {"headers": {**service.header, "x-schema-id": SCHEMA_ID}} if kwargs else {}
    service.connector.postData.assert_called_once_with(
        service.endpoint_offer_decisioning + path, data=payload, **expected_kwargs,
    )
    assert payload == original
    assert "x-schema-id" not in service.header
    assert "x-schema-id" not in service.connector.header


@pytest.mark.parametrize(("method", "path", "id_key", "connector_method", "kwargs"), UPDATE_OPERATIONS)
def test_decisioning_updates_use_documented_verb_and_payload(service, method, path, id_key, connector_method, kwargs):
    payload = [{"op": "replace", "path": "/name", "value": "Updated"}] if connector_method == "patchData" else {
        "name": "Updated", "status": "archived",
    }
    response = {"id": "dps:resource:1234", "etag": 2}
    connector = getattr(service.connector, connector_method)
    connector.return_value = response
    assert getattr(service, method)(**{id_key: response["id"]}, data=payload, **kwargs) is response
    expected_kwargs = {"headers": {**service.header, "x-schema-id": SCHEMA_ID}} if kwargs else {}
    connector.assert_called_once_with(
        service.endpoint_offer_decisioning + path + "/" + response["id"], data=payload, **expected_kwargs,
    )


def test_eligibility_rule_update_accepts_documented_dictionary_payload(service):
    payload = {
        "name": "Updated",
        "exdRule": True,
        "condition": {"type": "PQL", "format": "pql/text", "value": 'inSegment("audience1234")'},
    }
    service.patchEligibilityRule(ruleId="rule1234", data=payload)
    service.connector.patchData.assert_called_once_with(
        service.endpoint_offer_decisioning + "/offer-rules/rule1234", data=payload,
    )


@pytest.mark.parametrize(("resource", "path", "id_key", "kwargs"), RESOURCE_OPERATIONS[:-1])
@pytest.mark.parametrize("response", [200, {"status": 409, "title": "Resource in use"}])
def test_decisioning_delete_returns_connector_result(service, resource, path, id_key, kwargs, response):
    service.connector.deleteData.return_value = response
    assert getattr(service, "delete" + resource)(**{id_key: "resource1234"}, **kwargs) == response
    expected_kwargs = {"headers": {**service.header, "x-schema-id": SCHEMA_ID}} if kwargs else {}
    service.connector.deleteData.assert_called_once_with(
        service.endpoint_offer_decisioning + path + "/resource1234", **expected_kwargs,
    )


@pytest.mark.parametrize(
    ("method", "kwargs"),
    [
        ("getDecisionItems", {}),
        ("getDecisionItem", {"itemId": "item1234"}),
        ("createDecisionItem", {"data": {}}),
        ("patchDecisionItem", {"itemId": "item1234", "data": [{"op": "remove", "path": "/custom"}]}),
        ("deleteDecisionItem", {"itemId": "item1234"}),
    ],
)
def test_decision_item_operations_require_schema_header(service, method, kwargs):
    with pytest.raises(ValueError, match="schemaId"):
        getattr(service, method)(**kwargs)
    assert service.connector.mock_calls == []


@pytest.mark.parametrize(("resource", "path", "id_key", "kwargs"), RESOURCE_OPERATIONS)
def test_decisioning_operations_require_resource_id(service, resource, path, id_key, kwargs):
    with pytest.raises(ValueError, match=id_key):
        getattr(service, "get" + resource)(**kwargs)
    update_method = ("put" if resource in ("RankingFormula", "ExdPlacement") else "patch") + resource
    with pytest.raises(ValueError, match=id_key):
        getattr(service, update_method)(data={}, **kwargs)
    if resource != "ExdPlacement":
        with pytest.raises(ValueError, match=id_key):
            getattr(service, "delete" + resource)(**kwargs)
    assert service.connector.mock_calls == []


@pytest.mark.parametrize(("resource", "path", "id_key", "kwargs"), RESOURCE_OPERATIONS)
def test_decisioning_creates_require_dictionary(service, resource, path, id_key, kwargs):
    with pytest.raises(ValueError, match="data"):
        getattr(service, "create" + resource)(data=[], **kwargs)
    service.connector.postData.assert_not_called()


@pytest.mark.parametrize(("method", "path", "id_key", "connector_method", "kwargs"), UPDATE_OPERATIONS)
@pytest.mark.parametrize("payload", [None, "invalid", []])
def test_decisioning_updates_validate_payload_before_request(service, method, path, id_key, connector_method, kwargs, payload):
    with pytest.raises(ValueError, match="data"):
        getattr(service, method)(**{id_key: "resource1234"}, data=payload, **kwargs)
    getattr(service.connector, connector_method).assert_not_called()


@pytest.mark.parametrize("resource", ["DecisionItem", "ItemCollection", "SelectionStrategy", "EligibilityRule"])
def test_decisioning_json_patch_rejects_non_dictionary_operations(service, resource):
    resource_kwargs = {
        "DecisionItem": {"itemId": "item1234", "schemaId": SCHEMA_ID},
        "ItemCollection": {"collectionId": "collection1234"},
        "SelectionStrategy": {"strategyId": "strategy1234"},
        "EligibilityRule": {"ruleId": "rule1234"},
    }[resource]
    with pytest.raises(ValueError, match="data"):
        getattr(service, "patch" + resource)(data=["invalid"], **resource_kwargs)
    service.connector.patchData.assert_not_called()


def test_decision_item_schema_header_does_not_leak_into_other_requests(service):
    service.header["x-schema-id"] = "previous-schema"
    original_headers = service.header.copy()
    service.getDecisionItem(itemId="item1234", schemaId=SCHEMA_ID)
    assert service.header == original_headers
    service.getSelectionStrategy(strategyId="strategy1234")
    service.connector.getData.assert_called_with(
        service.endpoint_offer_decisioning + "/selection-strategies/strategy1234",
    )
    assert service.header == original_headers


def test_decision_item_private_header_is_deep_copied(service):
    service.header["custom-metadata"] = {"values": ["original"]}
    service.getDecisionItem(itemId="item1234", schemaId=SCHEMA_ID)
    private_header = service.connector.getData.call_args.kwargs["headers"]
    private_header["custom-metadata"]["values"].append("changed")
    assert private_header["x-schema-id"] == SCHEMA_ID
    assert service.header["custom-metadata"] == {"values": ["original"]}
