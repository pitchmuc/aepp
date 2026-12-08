# Knowledge Graph aepp

The `knowledgegraph` module builds an [RDF](https://www.w3.org/RDF/) knowledge graph of the artefacts living in a single AEP sandbox (classes, schemas, field groups, data types, datasets, identities, ingestion flows, merge policies, audiences, datastreams) and the relationships between them (implements, contains, linked identity, relationship/lookup, used in audience, datastream-to-dataset/flow links, ...).

It crawls the other `aepp` modules ([schema](./schema.md), [catalog](./catalog.md), [customerprofile](./customerprofile.md), [identity](./identity.md), [segmentation](./segmentation.md), [flowservice](./flowservice.md), [edge](./edge.md)) and turns the discovered artefacts into a set of RDF triples using [rdflib](https://rdflib.readthedocs.io/). The triple store can then be serialized to Turtle, or rendered as an interactive or static diagram.

**Dependencies**
* `rdflib` : REQUIRED : installed as part of `aepp`, used to build and serialize the graph.
* `pyvis` : OPTIONAL : installed as part of `aepp`, required for `exportInteractiveDiagram` and the HTML output of `exportNodeDiagram`.
* `graphviz` (Python package + [Graphviz binaries](https://graphviz.org/download/)) : OPTIONAL : required only for the PNG/SVG output of `exportNodeDiagram`.

## Menu
- [Knowledge Graph aepp](#knowledge-graph-aepp)
  - [Menu](#menu)
  - [Instantiation](#instantiation)
  - [Knowledge Graph attributes](#knowledge-graph-attributes)
  - [Building the graph](#building-the-graph)
    - [buildGraph](#buildgraph)
    - [buildSchemaRelationships](#buildschemarelationships)
    - [addPathAttributes](#addpathattributes)
    - [addSchemaAttributes](#addschemaattributes)
    - [addDatasetAttributes](#adddatasetattributes)
    - [loadGraph](#loadgraph)
    - [exportTurtle](#exportturtle)
    - [query](#query)
    - [exportInteractiveDiagram](#exportinteractivediagram)
    - [exportNodeDiagram](#exportnodediagram)
  - [Full example](#full-example)
  - [Ontology](#ontology)
    - [Namespaces](#namespaces)
    - [Node types](#node-types)
    - [Predicates](#predicates)
    - [Datastream metadata](#datastream-metadata)
    - [Mermaid Diagram](#mermaid-diagram)
  - [Knowledge Graph usage](#knowledge-graph-usage)

## Instantiation

The `KnowledgeGraph` class is part of the `knowledgegraph` module and it takes the following parameters:

* config : REQUIRED : a [`ConnectObject`](./getting-started.md#the-connectinstance-parameter) (or a config dict) pointing at the sandbox you want to graph.
* header : OPTIONAL : header object from the config module.
* loggingObject : OPTIONAL : logging object to log messages. See [logging documentation](./logging.md) for more details.

```python
import aepp
from aepp import knowledgegraph

mySandbox = aepp.importConfigFile('myconfig.json',sandbox='mysandbox',connectInstance=True)

myGraph = knowledgegraph.KnowledgeGraph(config=mySandbox)
```

During instantiation, the class instantiates its own copy of the `Schema`, `Catalog`, `Profile`, `FlowService`, `Identity`, `Segmentation` and `Edge` classes (`schemaAPI`, `catalogAPI`, `customerProfileAPI`, `flowServiceAPI`, `identityAPI`, `segmentationAPI`, `edgeAPI` attributes) so no additional instantiation is required before calling `buildGraph`.

## Knowledge Graph attributes

Once instantiated, the `KnowledgeGraph` object exposes the following attributes:

* sandbox : name of the sandbox being graphed.
* config : the `ConnectObject` (or dict) used to connect to the sandbox.
* triples : list kept for reference (the actual triples live inside the `rdflib.Graph` returned by `buildGraph`).
* schemaAPI, catalogAPI, customerProfileAPI, flowServiceAPI, identityAPI, segmentationAPI, edgeAPI : the underlying module instances used to crawl the sandbox.
* tenant : tenant ID of the sandbox, as returned by `schemaAPI.getTenantId()`.
* tenantNamespace : `rdflib.Namespace` built from the tenant ID.
* tenantGlobal : `rdflib.Namespace("Adobe")`, used for OOTB (global) artefacts.
* SANDBOX, SCHEMA, CATALOG, IDENTITY, PROFILE, FLOWS, AUDIENCES, EDGES : the `rdflib.Namespace` instances used to mint node URIs for each artefact family. See [Namespaces](#namespaces).
* global_graph : the last `rdflib.Graph` produced by `buildGraph()` (`None` until built or loaded).
* schema_graph : the last `rdflib.Graph` produced by `buildSchemaRelationships()` (`None` until built or loaded).
* ARTEFACT_TYPES : class attribute listing the artefact types the class knows how to crawl: `schema`, `class`, `fieldgroup`, `datatype`, `dataset`, `identity`, `audience`, `mergePolicy`.

## Building the graph

### buildGraph

Crawls the sandbox (classes, schemas, field groups, data types, datasets, Profile snapshots, ingestion flows, identities, merge policies, audiences, datastreams) and returns the populated `rdflib.Graph`. The result is also cached on `self.global_graph`.\
Arguments:
* hasdata : OPTIONAL : if True, filters datasets to those with a data lake storage size greater than zero. This also applies to Profile snapshot datasets. Default `True`.
* detail : OPTIONAL : if True, adds field-level schema information (observable field paths, `xdmType`, identity metadata, descriptions, ...), including observable paths from selected Profile snapshot schemas. Default `True`.
* enabled : OPTIONAL : if True, filters datasets down to the ones enabled for Profile and/or Identity. Default `False`.\
Possible kwargs: 
* verbose : OPTIONAL : if True, prints progress messages to the console. Default `False`.


```python
myGraph.buildGraph(enabled=True, detail=True)
```

Dataset metadata includes Query Service table-name information. Selected Profile snapshot datasets also carry a snapshot marker and a link to their merge policy. These dataset-level triples are added even with `detail=False`; only the field-path enrichment requires `detail=True`. See [Dataset metadata and Profile snapshots](#dataset-metadata-and-profile-snapshots) for the predicates and selection rules.

Datastreams are retrieved through `edgeAPI.getDatastreams()` and include service enablement flags and configured event-dataset/flow references. They are included even with `detail=False`. See [Datastream metadata](#datastream-metadata).

### buildSchemaRelationships

A lighter version of `buildGraph` restricted to the XDM artefacts (class, schema, field group, data type). It skips datasets, identities, ingestion flows, audiences and datastreams. The result is cached on `self.schema_graph`.\
Arguments:
* detail : OPTIONAL : if True, adds row-level field path information, same as `buildGraph`. Default False.

```python
myGraph.buildSchemaRelationships(detail=True)
```

### addPathAttributes

Attaches custom attributes to an existing schema-path node. The path node must already exist in the graph, which means the graph has to have been built (or loaded) with `detail=True` beforehand.\
Arguments:
* path : REQUIRED : the XDM field path in dot notation (e.g. `"person.name.firstName"`).
* attributes : REQUIRED : a dictionary of `{predicate: value}` added as literal triples on that path node.
* graph : OPTIONAL : the graph to mutate. Defaults to `self.global_graph`, then `self.schema_graph`.

```python
myGraph.buildGraph(detail=True)

myGraph.addPathAttributes(
    "person.name.firstName",
    {"piiType": "name", "owner": "marketing"}
)
```

### addSchemaAttributes

Attaches custom attributes to an existing schema node. The schema node must already exist in the graph (created when `buildGraph` or `buildSchemaRelationships` was run).\
Arguments:
* schemaId : REQUIRED : the XDM schema `$id` or altId.
* attributes : REQUIRED : a dictionary of `{predicate: value}` added as literal triples on that schema node.
* graph : OPTIONAL : the graph to mutate. Defaults to `self.global_graph`, then `self.schema_graph`.

```python
myGraph.buildGraph()

myGraph.addSchemaAttributes(
    "https://ns.adobe.com/mytenant/schemas/loyaltymembers",
    {"owner": "marketing", "classification": "PII"}
)
```

### addDatasetAttributes

Attaches custom attributes to an existing dataset node. The dataset node must already exist in the graph (created when `buildGraph` or `buildSchemaRelationships` was run).\
Arguments:
* datasetId : REQUIRED : the dataset ID (from the catalog).
* attributes : REQUIRED : a dictionary of `{predicate: value}` added as literal triples on that dataset node.
* graph : OPTIONAL : the graph to mutate. Defaults to `self.global_graph`, then `self.schema_graph`.

```python
myGraph.buildGraph()

myGraph.addDatasetAttributes(
    "5f7a1b2c3d4e5f6a7b8c9d0e",
    {"owner": "marketing", "refreshFrequency": "daily"}
)
```

### loadGraph

Loads a previously exported RDF graph from disk, so diagrams can be regenerated without re-crawling the sandbox.\
Arguments:
* path : REQUIRED : path to the serialized graph file (e.g. produced by `exportTurtle`).
* format : OPTIONAL : rdflib serialization format of the file (`"turtle"`, `"xml"`, `"n3"`, `"nt"`, `"json-ld"`, ...). Default `"turtle"`.
* target : OPTIONAL : where to store the loaded graph, either `"global"` (`self.global_graph`) or `"schema"` (`self.schema_graph`). Default `"global"`.

```python
myGraph.loadGraph("mysandbox.ttl", target="global")
```

### exportTurtle

Serializes the graph to RDF [Turtle](https://www.w3.org/TR/turtle/) format.\
Arguments:
* path : OPTIONAL : if provided, writes the Turtle content to this file.
* graph : OPTIONAL : the graph to export. Defaults to `self.global_graph`, then `self.schema_graph`.

```python
myGraph.buildGraph()
myGraph.exportTurtle("mysandbox.ttl")
```

### query

Runs a SPARQL query against the graph and returns the results as a `list` of plain Python `dict` (one per result row, values converted with `.toPython()`) instead of raw `rdflib` `Result` rows - easier to load straight into a `pandas.DataFrame`.\
Arguments:
* sparql_string : REQUIRED : the SPARQL query to execute.
* graph : OPTIONAL : the graph to query. Defaults to `self.global_graph`, then `self.schema_graph`.

```python
myGraph.buildGraph()

rows = myGraph.query(f"""
    PREFIX schema: <{myGraph.SCHEMA}>
    SELECT ?schema ?label WHERE {{
        ?schema a schema:schema .
        ?schema rdfs:label ?label .
    }}
    LIMIT 10
""")

import pandas as pd
df = pd.DataFrame(rows)
```

### exportInteractiveDiagram

Renders the graph to an interactive HTML file using [pyvis](https://pyvis.readthedocs.io/). The output opens in any browser and supports zoom, pan, drag and a physics-based layout. Requires `pip install pyvis`.\
Arguments:
* path : REQUIRED : output file path, should end with `.html`.
* graph : OPTIONAL : the graph to render. Defaults to `self.global_graph`, then `self.schema_graph`.
* simplified : OPTIONAL : if True, only class, schema, dataset and identity nodes are shown, with human-readable labels instead of URI fragments. Default False.

```python
myGraph.buildGraph(detail=True)
myGraph.exportInteractiveDiagram("mysandbox.html", simplified=True)
```

### exportNodeDiagram

Exports a single node and all of its direct connections — useful to inspect the neighbourhood of one specific schema, dataset or identity without rendering the full sandbox graph.\
Arguments:
* node : REQUIRED : the node to focus on, either a full URI or a (partial) label. A `ValueError` is raised if a partial label matches several nodes.
* path : REQUIRED : output file path (`.html`, `.png` or `.svg`).
* graph : OPTIONAL : the source graph. Defaults to `self.global_graph`, then `self.schema_graph`.
* format : OPTIONAL : `"html"` (default, interactive pyvis diagram) or `"png"` / `"svg"` (static hierarchical diagram via [graphviz](https://graphviz.org/)).\
  PNG/SVG require `pip install graphviz` and the [Graphviz binaries](https://graphviz.org/download/) installed on your machine.

```python
myGraph.buildGraph(detail=True)

## interactive neighbourhood of a schema, matched by (partial) label
myGraph.exportNodeDiagram("Loyalty Members", "loyalty-members.html")

## static hierarchical diagram of the same node
myGraph.exportNodeDiagram("Loyalty Members", "loyalty-members.svg", format="svg")
```

Both `exportInteractiveDiagram` and `exportNodeDiagram` (HTML output) inject a fixed-position colour legend in the generated HTML file, matching the node-type colours listed in [Node types](#node-types).

## Full example

```python
import aepp
from aepp import knowledgegraph

mySandbox = aepp.importConfigFile('myconfig.json', sandbox='mysandbox', connectInstance=True)

myGraph = knowledgegraph.KnowledgeGraph(config=mySandbox)

## crawl the sandbox, restrict to datasets enabled for Profile/Identity, and add field-level detail
myGraph.buildGraph(enabled=True, detail=True)

## persist the graph so it can be reloaded later without re-crawling the sandbox
myGraph.exportTurtle("mysandbox.ttl")

## query it - e.g. every schema and its label
rows = myGraph.query(f"""
    PREFIX schema: <{myGraph.SCHEMA}>
    SELECT ?schema ?label WHERE {{
        ?schema a schema:schema .
        ?schema rdfs:label ?label .
    }}
""")
for row in rows:
    print(row['schema'], row['label'])

## full interactive diagram, simplified to the main artefact types
myGraph.exportInteractiveDiagram("mysandbox-overview.html", simplified=True)

## zoom on one schema and its direct relationships
myGraph.exportNodeDiagram("Loyalty Members", "loyalty-members.html")

## later, in a new session, reload the graph instead of re-crawling
myGraph2 = knowledgegraph.KnowledgeGraph(config=mySandbox)
myGraph2.loadGraph("mysandbox.ttl")
myGraph2.exportNodeDiagram("Loyalty Members", "loyalty-members-again.html", graph=myGraph2.global_graph)
```

## Ontology

### Namespaces

For a sandbox named `mysandbox` with tenant `mytenant`, the following namespaces are minted:

| Attribute | URI pattern |
| -- | -- |
| SANDBOX | `https://sandbox/mysandbox` |
| SCHEMA | `https://sandbox/mysandbox/xdm/` |
| CATALOG | `https://sandbox/mysandbox/catalog/` |
| IDENTITY | `https://sandbox/mysandbox/identity/` |
| PROFILE | `https://sandbox/mysandbox/profile/` |
| FLOWS | `https://sandbox/mysandbox/flows/` |
| AUDIENCES | `https://sandbox/mysandbox/audiences/` |
| EDGES | `https://sandbox/mysandbox/edges/` |

XDM artefacts (classes, schemas, field groups, data types) keep their real `$id` as node URI, they are not re-namespaced under `SCHEMA` — the `SCHEMA` namespace is only used for structural nodes (e.g. `SCHEMA.contains`, field-path nodes when `detail=True`).

The `EDGES` namespace is bound to the Turtle/SPARQL prefix `Edges`. Datastream node URIs are `EDGES[datastream_id]`, e.g. `https://sandbox/mysandbox/edges/my-datastream-id`.

### Node types

Nodes are typed with `rdf:type` (`RDF.type`) using the following values:

| rdf:type | Meaning |
| -- | -- |
| `IDENTITY.namespace` | an Identity namespace |
| `XDM.class` | an XDM class |
| `XDM.schema` | an XDM schema |
| `XDM.fieldgroup` | an XDM field group |
| `XDM.datatype` | an XDM data type |
| `XDM.path` | a path (ex:_tenant.path.value) usedIn Schema, defines in a Field Group |
| `DCAT.Dataset` | a dataset |
| `Flows.IngestionFlow` | an ingestion flow (source connector) |
| `Flows.DestinationFlow` | a destination flow |
| `Audiences.audience` | an audience  |
| `Profile.MergePolicy` | a merge policy |
| `"Datastream"` (literal) | an Edge datastream |

Identity namespace nodes (under `IDENTITY`) and audience nodes (under `AUDIENCES`) are not typed with `rdf:type`; they are recognized by the predicates that point to them (`IDENTITY.linked`, `AUDIENCES.contains`).

Datastreams use `RDF.type` with `Literal("Datastream")`, not an `EDGES.Datastream` class URI. A SPARQL type match therefore uses `?datastream a "Datastream"`.

### Predicates

The most relevant predicates used across the graph:

| Predicate | Usage |
| -- | -- |
| `RDF.type` | node type  (could be IdentityNamespace, class, schema, fieldgroup, datatype, path, DCAT.Dataset, Ingestion Flow, audience, Datastream )|
| `RDFS.label` | human-readable title of a node |
| `DCTERMS.title` | dataset / merge policy title |
| `SANDBOX.contains` | sandbox contains a top-level family (schema, catalog, flows, audiences, profile, identity, edges) or a dataset/flow |
| `PROFILE.contains` | the Profile Node contains the `UPS`/`UIS` sub-containers, the `MERGE_POLICIES` sub-container, and any dataset enabled for Profile/Identity |
| `XDM.contains` | The Schema Node contains classes and selected Profile snapshot schemas; a schema contains a field path (`detail=True`) |
| `XDM.implements` | a schema implements a class and Field Groups, a dataset implements a schema |
| `XDM.relationship` | a schema (or field path) has a lookup/relationship to another schema, or to an identity namespace |
| `XDM.defines_on` | a field group defines a field path, and the reverse link (`detail=True`) |
| `XDM.path` | back-reference from a field path node to its schema (`detail=True`) |
| `XDM.description` | description of a field path (`detail=True`) |
| `XDM.xdmType` | XDM type of a field path (`detail=True`) |
| `XDM.identityField` / `SCHEMA.isPrimary` | a field path is used as an identity field, and whether it is the primary identity (`detail=True`) |
| `XDM.origin` | For field defines at field group level, if it is defined directly in the Field Group or via Data Type reference (`detail=True`) |
| `XDM.usedIn` | a field path is used in a schema definition (`detail=True`) |
| `IDENTITY.contains` | The Identity Node contains different namespaces |
| `IDENTITY.counts` | number of full IDs in an identity namespace |
| `IDENTITY.linked` | a schema (or a dataset via profile) is linked to an identity namespace |
| `CATALOG.contains` | The Catalog containing the different datasets |
| `CATALOG.hasData` | a field path has ingested data, including observable Profile snapshot fields (`detail=True`) |
| `CATALOG.rows` | number of data lake rows in a dataset |
| `CATALOG.tableName` | Query Service table-name metadata for a dataset |
| `CATALOG.is_edge` | marks an event dataset referenced by an AEP-enabled datastream with the boolean literal `true` |
| `CATALOG.edge_entity` | links an event dataset to its datastream URI |
| `PROFILE.participates`| a dataset can participates in `UPS` or `UIS` |
| `PROFILE.counts` | number of profiles in a dataset |
| `PROFILE.linked` | a dataset is linked to the Profile Node if it has been enabled |
| `PROFILE.snapshot` | marks a selected Profile snapshot dataset with the boolean literal `true`; no `false` marker is emitted |
| `PROFILE.mergePolicyId` | links a selected Profile snapshot dataset to its merge policy URI, `PROFILE["MERGE_POLICIES/{id}"]`; the object is not a literal ID |
| `PROFILE.schema` | the XDM schema name a merge policy applies to |
| `PROFILE.activeOnEdge` | whether a merge policy is the one currently active on edge (boolean) |
| `PROFILE.default` | whether a merge policy is the sandbox's default merge policy (boolean) |
| `PROFILE.policyType` | the attribute-merge strategy of a merge policy, e.g. `timestampOrdered`, `dataSetPrecedence` |
| `FLOWS.frequency` | frequency of a flow, either STREAMING or BATCH |
| `FLOWS.loads` | a flow loads data into a dataset |
| `FLOWS.usedIn` | a field path or an audience is used in a flow (`detail=True`) |
| `FLOWS.audiences` | The list of audiences that are part of destination flow (`detail=True`) |
| `FLOWS.sharedAttributes` | The list of shared attributes for a destination flow (`detail=True`) |
| `FLOWS.mandatoryAttributes` | The list of mandatory attributes for a destination flow (`detail=True`) |
| `FLOWS.primaryAttributes` | The list of primary attributes for a destination flow (`detail=True`) |
| `AUDIENCES.contains`| audience containment of different audiences IDs |
| `AUDIENCES.description` | the audience's description |
| `AUDIENCES.lifecycleState` | the audience's lifecycle state (e.g. `PUBLISHED`, `DRAFT`) |
| `AUDIENCES.evaluation` | evaluation methods for the audience, either `BATCH`, `STREAMING`, `EDGE` |
| `AUDIENCES.totalProfiles` | number of profiles currently qualified for the audience, when available in its metrics |
| `AUDIENCES.mergePolicy` | links an audience to the `Profile.MergePolicy` node used to evaluate it |
| `AUDIENCES.usedIn` | a field path is used by an audience definition (`detail=True`) |
| `AUDIENCES.behavior` | a field path is used by an audience definition (`detail=True`) and the behavior type, either `Profile-based`, `Event-based` or `Relationship-based` |
| `EDGES.contains` | the Edges container contains datastream nodes |
| `EDGES.description` | the datastream's description (emitted only when present and non-empty) |
| `EDGES.aepEnabled` | whether Adobe Experience Platform is enabled on the datastream (boolean) |
| `EDGES.offer_decisionning` | whether Offer Decisioning is enabled (boolean; emitted only when AEP is enabled; spelling matches the implementation) |
| `EDGES.edge_segmentation` | whether Edge Segmentation is enabled (boolean; emitted only when AEP is enabled) |
| `EDGES.edge_destinations` | whether Edge Destinations are enabled (boolean; emitted only when AEP is enabled) |
| `EDGES.dataset_id` | a configured event dataset ID as a literal, not a dataset URI |
| `EDGES.catalog_entity` | links a datastream to a configured event dataset URI, `CATALOG[dataset_id]` |
| `EDGES.primary_dataset` | links a datastream to its primary configured event dataset URI, `CATALOG[dataset_id]` (emitted only when `primary` is `true`) |
| `EDGES.flowId` | links a datastream to a configured event dataset's ingestion flow URI, `FLOWS[flow_id]` |
| `EDGES.edge_entity` | links a configured ingestion flow URI to its datastream URI |
| `EDGES.targetEnabled` | whether Adobe Target is enabled (boolean) |
| `EDGES.analyticsEnabled` | whether Adobe Analytics is enabled (boolean) |
| `EDGES.userAgent` | whether user-agent collection is enabled (boolean) |
| `EDGES.advertisingEnabled` | whether Adobe Advertising is enabled (boolean) |
| `EDGES.audienceEnabled` | whether Adobe Audience Manager is enabled (boolean) |

### Datastream metadata

Datastream discovery is independent of the `hasdata`, `enabled` and `detail` filters. Those filters still control dataset/schema enrichment, so a datastream can reference dataset or flow nodes without their usual type, label or other metadata if they were excluded from that enrichment.

When `EDGES.aepEnabled` is `true`, the graph adds the AEP-specific feature flags and iterates `settings.com_adobe_experience_platform.datasets.event` to add dataset IDs, dataset links, primary dataset links and flow references. Profile dataset settings are not included. The other service flags are emitted for every datastream, including when AEP is disabled.

Use `EDGES.catalog_entity` to navigate from a datastream to all configured event datasets, `EDGES.primary_dataset` to navigate directly to the primary event dataset, `CATALOG.edge_entity` for the reverse link, `EDGES.flowId` to navigate from a datastream to a flow, and `EDGES.edge_entity` for the reverse link from a flow to a datastream. A datastream's schema can be reached through the dataset's `XDM.implements` link when that dataset's schema metadata is present.

`EDGES.dataset_id` is a literal value on the datastream node (kept alongside the `EDGES.catalog_entity` and `EDGES.primary_dataset` URI links).

### Mermaid Diagram 

Below is a Mermaid diagram of the main artefacts and relationships in the knowledge graph. It is not exhaustive, but it gives a good overview of the sandbox structure.

```mermaid
graph TD
    Sandbox --> XDM
    Sandbox --> Catalog["Catalog (Datasets)"]
    Sandbox --> Flows["Flows(Ingestion Flows)"]
    Sandbox --> Audiences
    Sandbox --> Profile
    Sandbox --> Identity
    Sandbox -->|contains| Edges["Edges (Datastreams)"]
    Identity -->|contains| Namespace
    Profile --> |contains| UPS
    Profile --> |contains| UIS
    Profile --> |contains| MergePolicyId
    MergePolicyId -->|schema| Schema
    MergePolicyId -->|activeOnEdge| True
    MergePolicyId -->|default| True
    MergePolicyId -->|policyType| timestampOrdered
    XDM --> Class
    XDM -->|contains| SnapshotSchema["Profile snapshot schema (union)"]
    Schema -->|implements| Class
    Schema --> Path["Path (field path)"]
    SnapshotSchema -->|contains| Path
    Schema -->|implements| FieldGroup
    Schema -->|relationship| Schema
    FieldGroup -->|defines| Path
    FieldGroup --> |contains| DataType
    Path -->|usedIn| Schema
    Path -->|usedIn| AudienceId
    Path -->|defines_on| FieldGroup
    Path -->|linked| Namespace
    Path -->|hasData| True
    Path -->|hasData| False
    Path -->|origin| FieldGroup
    Path -->|origin| DataType
    Path -->|usedIn| FlowId
    Catalog -->|contains| Dataset
    Catalog -->|contains| SnapshotDataset["Profile snapshot dataset"]
    Dataset -->|implements| Schema
    Dataset -->|tableName| TableName["Query Service table-name metadata"]
    SnapshotDataset -->|implements| SnapshotSchema
    SnapshotDataset -->|tableName| TableName
    SnapshotDataset -->|snapshot| True
    SnapshotDataset -->|mergePolicyId| MergePolicyId
    Dataset -->|linked| UIS
    Dataset -->|linked| UPS
    Dataset -->|is_edge| True
    Dataset -->|CATALOG.edge_entity| Datastream
    Flows --> |contains| SourceFlows
    Flows --> |contains| DestinationFlows
    SourceFlows -->|contains| FlowId
    DestinationFlows -->|contains| FlowId
    FlowId -->|linked| Dataset
    FlowId -->|frequency| STREAMING
    FlowId -->|frequency| BATCH
    FlowId -->|attributes | Path
    FlowId -->|sharedAttributes | Path
    FlowId -->|mandatoryAttributes | Path
    FlowId -->|primaryAttributes | Path
    FlowId -->|EDGES.edge_entity| Datastream
    Audiences --> |contains | AudienceId
    Audiences -->|contains| Path
    AudienceId --> |evaluation| Batch
    AudienceId --> |evaluation| Streaming
    AudienceId --> |evaluation| Edge
    AudienceId --> |mergePolicy| MergePolicyId
    AudienceId --> |usedIn| FlowId
    Edges -->|contains| Datastream
    Datastream -->|aepEnabled| BooleanValue["true / false (boolean literals)"]
    Datastream -->|offer_decisionning| BooleanValue
    Datastream -->|edge_segmentation| BooleanValue
    Datastream -->|edge_destinations| BooleanValue
    Datastream -->|targetEnabled| BooleanValue
    Datastream -->|analyticsEnabled| BooleanValue
    Datastream -->|userAgent| BooleanValue
    Datastream -->|advertisingEnabled| BooleanValue
    Datastream -->|audienceEnabled| BooleanValue
    Datastream -->|dataset_id| DatasetId["Event dataset ID (literal)"]
    Datastream -->|catalog_entity| Dataset
    Datastream -->|primary_dataset| Dataset
    Datastream -->|flowId| FlowId
    
```

Datastream feature flags and dataset/flow relationships that require AEP are present only when `aepEnabled` is `true`. Literal values in the diagram are attributes, not links to dataset or flow nodes.

## Knowledge Graph usage

The knowledge graph can be used in an AI/LLM context to provide additional context and information about the data model, relationships, and structure of the AEP sandbox. This can help the AI model understand the data better and generate more accurate responses.
You can find a full documentation on how to integrate the results of the knowledge graph into an AI/LLM context in the [Knowledge Graph Usage](./knowledge-graph-usage.md) document.