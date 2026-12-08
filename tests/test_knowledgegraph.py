from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
from rdflib import Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS

from aepp.knowledgegraph import KnowledgeGraph


def _make_knowledge_graph(datastreams: list[dict]) -> KnowledgeGraph:
    kg = object.__new__(KnowledgeGraph)
    kg.sandbox = "test"
    kg.tenant = "exampletenant"
    for attr, suffix in (
        ("SANDBOX", ""),
        ("SCHEMA", "/xdm/"),
        ("CATALOG", "/catalog/"),
        ("IDENTITY", "/identity/"),
        ("PROFILE", "/profile/"),
        ("FLOWS", "/flows/"),
        ("AUDIENCES", "/audiences/"),
        ("EDGES", "/edges/"),
    ):
        setattr(kg, attr, Namespace(f"https://sandbox/test{suffix}"))
    kg.schemaAPI = Mock()
    for method in ("getClasses", "getClassesGlobal", "getDescriptors", "getSchemas"):
        getattr(kg.schemaAPI, method).return_value = []
    kg.catalogAPI = Mock()
    kg.catalogAPI.getDataSets.return_value = []
    kg.catalogAPI.getProfileSnapshotDatasets.return_value = []
    kg.catalogAPI.data = SimpleNamespace(
        infos=pd.DataFrame(
            {
                "id": pd.Series(dtype=str),
                "schemaId": pd.Series(dtype=str),
                "datalake_storageSize": pd.Series(dtype=int),
            }
        ),
        table_names={},
    )
    kg.flowServiceAPI = Mock()
    kg.flowServiceAPI.getFlows.return_value = []
    kg.segmentationAPI = Mock()
    kg.segmentationAPI.getAudiences.return_value = []
    kg.customerProfileAPI = Mock()
    kg.customerProfileAPI.getMergePolicies.return_value = []
    kg.edgeAPI = Mock()
    kg.edgeAPI.getDatastreams.return_value = datastreams
    kg.__namespace_preview__ = []
    kg.__dataset_preview__ = []
    kg.global_graph = None
    kg._build_schema_managers_ = Mock(return_value=[])
    kg._build_flow_managers_ = Mock(return_value=[])
    kg._build_observable_schema_ = Mock(return_value=[])
    return kg


def test_build_graph_edges_container_uses_uriref_and_handles_all_fixture_datastreams(
    datastream_response,
):
    datastreams = [
        {"id": record["_system"]["id"], **record["data"]}
        for record in datastream_response["_embedded"]["records"]
    ]
    kg = _make_knowledge_graph(datastreams)

    graph = kg.buildGraph(hasdata=False, detail=False)

    sandbox_node = URIRef(str(kg.SANDBOX))
    edges_node = URIRef(str(kg.EDGES))
    assert (sandbox_node, kg.SANDBOX.contains, edges_node) in graph

    for ds in datastreams:
        ds_node = kg.EDGES[ds["id"]]
        assert (edges_node, kg.EDGES.contains, ds_node) in graph
        assert (ds_node, RDF.type, Literal("Datastream")) in graph
        assert (ds_node, RDFS.label, Literal(ds["title"])) in graph
        descriptions = list(graph.objects(ds_node, kg.EDGES.description))
        if ds.get("description"):
            assert descriptions == [Literal(ds["description"])]
        else:
            assert descriptions == []


def test_build_graph_datastream_optional_description_and_flow_uriref_links():
    datastreams = [
        {
            "id": "stream-with-desc",
            "title": "Stream with description",
            "description": "Primary web stream",
            "settings": {
                "com_adobe_experience_platform": {
                    "enabled": True,
                    "datasets": {
                        "event": [
                            {
                                "datasetId": "dataset-1",
                                "primary": True,
                                "flowId": "flow-1",
                            },
                            {
                                "datasetId": "dataset-2",
                                "primary": False,
                            },
                        ]
                    },
                }
            },
        },
        {
            "id": "stream-empty-desc",
            "title": "Stream with empty description",
            "description": "",
            "settings": {},
        },
    ]
    kg = _make_knowledge_graph(datastreams)

    graph = kg.buildGraph(hasdata=False, detail=False)

    with_desc = kg.EDGES["stream-with-desc"]
    empty_desc = kg.EDGES["stream-empty-desc"]

    assert list(graph.objects(with_desc, kg.EDGES.description)) == [
        Literal("Primary web stream")
    ]
    assert list(graph.objects(empty_desc, kg.EDGES.description)) == []

    flow_links = list(graph.objects(with_desc, kg.EDGES.flowId))
    assert flow_links == [kg.FLOWS["flow-1"]]
    assert all(isinstance(link, URIRef) for link in flow_links)
    assert (kg.FLOWS["flow-1"], kg.EDGES.edge_entity, with_desc) in graph


def test_build_graph_datastream_primary_dataset_links_to_dataset_uriref():
    datastreams = [
        {
            "id": "stream-a",
            "title": "Stream A",
            "settings": {
                "com_adobe_experience_platform": {
                    "enabled": True,
                    "datasets": {
                        "event": [
                            {"datasetId": "dataset-1", "primary": True, "flowId": "flow-1"},
                            {"datasetId": "dataset-2", "primary": False, "flowId": "flow-2"},
                        ]
                    },
                }
            },
        },
        {
            "id": "stream-b",
            "title": "Stream B",
            "settings": {
                "com_adobe_experience_platform": {
                    "enabled": True,
                    "datasets": {
                        "event": [
                            {"datasetId": "dataset-1", "primary": False, "flowId": "flow-3"},
                            {"datasetId": "dataset-2", "primary": True, "flowId": "flow-4"},
                        ]
                    },
                }
            },
        },
        {
            "id": "stream-none-primary",
            "title": "Stream without primary",
            "settings": {
                "com_adobe_experience_platform": {
                    "enabled": True,
                    "datasets": {
                        "event": [
                            {"datasetId": "dataset-3", "primary": False},
                        ]
                    },
                }
            },
        },
    ]
    kg = _make_knowledge_graph(datastreams)

    graph = kg.buildGraph(hasdata=False, detail=False)

    stream_a = kg.EDGES["stream-a"]
    stream_b = kg.EDGES["stream-b"]
    stream_none = kg.EDGES["stream-none-primary"]

    assert set(graph.objects(stream_a, kg.EDGES.catalog_entity)) == {
        kg.CATALOG["dataset-1"],
        kg.CATALOG["dataset-2"],
    }
    assert list(graph.objects(stream_a, kg.EDGES.primary_dataset)) == [
        kg.CATALOG["dataset-1"]
    ]
    assert list(graph.objects(stream_b, kg.EDGES.primary_dataset)) == [
        kg.CATALOG["dataset-2"]
    ]
    assert list(graph.objects(stream_none, kg.EDGES.primary_dataset)) == []
    assert all(
        isinstance(obj, URIRef)
        for obj in graph.objects(None, kg.EDGES.primary_dataset)
    )
