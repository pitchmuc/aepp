import json
from copy import deepcopy
from decimal import Decimal
from datetime import datetime, timezone
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest
from rich.console import Console

from aepp.cli import __main__ as cli


QUERY_COMMANDS = [
    "get_queries",
    "get_query",
    "get_query_templates",
    "get_query_template",
    "get_queries_scheduled",
    "create_query_scheduled",
    "enable_query_scheduled",
    "disable_query_scheduled",
    "query",
    "query_audience_population",
    "query_history_meta",
    "query_profiles_trend",
    "query_namespaces_distribution",
    "query_namespaces_trend",
    "query_audience_population_trend",
]

FLOW_COMMANDS = [
    "get_flows",
    "get_flow_runs",
    "get_flow_run",
    "get_flow_errors",
    "get_flow_partial_success",
]

LANDING_ZONE_COMMANDS = [
    "get_landing_zone_tree",
    "get_landing_zone_folder_infos",
    "download_landing_zone_file",
    "upload_file_to_landing_zone",
]

DATASTREAM_COMMANDS = ["get_datastreams", "get_datastream"]
BATCH_COMMANDS = ["get_batches", "get_batches_errors"]

INTERACTIVE_REPORTS = [
    ("query_history_meta accounts", "queryHistoryMeta", {"table": "accounts"}, "dev_history_meta.csv"),
    ("query_profiles_trend", "queryProfilesTrend", {}, "dev_profiles_trend.csv"),
    ("query_namespaces_distribution", "queryNamespacesDistribution", {}, "dev_namespaces_distribution.csv"),
    ("query_namespaces_trend", "queryNamespacesTrend", {"namespace": None}, "dev_namespaces_trend.csv"),
    ("query_audience_population_trend", "queryAudiencePopulationTrend", {"segment": None}, "dev_audience_population_trend.csv"),
]

TREND_REPORTS = [INTERACTIVE_REPORTS[index] for index in (1, 3, 4)]


@pytest.fixture
def shell(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    output = StringIO()
    monkeypatch.setattr(cli, "console", Console(file=output, width=200, color_system=None))
    service = Mock()
    monkeypatch.setattr(cli.queryservice, "QueryService", Mock(return_value=service))
    instance = cli.ServiceShell()
    instance.config = SimpleNamespace(sandbox="dev")
    return instance, service, output


@pytest.fixture
def trend_figures(monkeypatch):
    import matplotlib
    matplotlib.use("Agg", force=True)
    from matplotlib import pyplot as plt

    original = set(plt.get_fignums())
    figures = []

    def show(*, block):
        assert block is True
        figure = plt.gcf()
        figure.canvas.draw()
        figures.append(figure)

    monkeypatch.setattr(plt, "show", Mock(side_effect=show))
    yield figures
    for number in set(plt.get_fignums()) - original:
        plt.close(number)


@pytest.mark.parametrize("command", QUERY_COMMANDS + FLOW_COMMANDS + LANDING_ZONE_COMMANDS + DATASTREAM_COMMANDS + BATCH_COMMANDS + ["get_descriptor", "get_dataset", "get_snapshot_datasets", "extend_fieldgroup_classes", "get_last_audience_job", "activate_audiences", "activate_datasets"])
def test_commands_require_login(shell, command, capsys):
    instance, service, output = shell
    instance.config = None
    instance.onecmd(command)
    assert "Access Denied" in capsys.readouterr().out
    cli.queryservice.QueryService.assert_not_called()


@pytest.fixture
def datastream_service(monkeypatch):
    api = Mock()
    monkeypatch.setattr(cli.edge, "Edge", Mock(return_value=api))
    return api


@pytest.fixture
def batch_service(monkeypatch):
    api = object.__new__(cli.catalog.Catalog)
    api.endpoint = "https://example.invalid/catalog"
    api.header = {"x-sandbox-name": "dev"}
    api.loggingEnabled = False
    api.connector = Mock()
    monkeypatch.setattr(cli.catalog, "Catalog", Mock(return_value=api))
    return api


@pytest.fixture
def batch_records() -> dict:
    return {
        f"batch-{index:02d}": {
            "status": "failed",
            "created": 1700000000000 + index * 60000,
            "sandboxId": "example-sandbox",
            "relatedObjects": [{"type": "dataSet", "id": "example-dataset"}],
            "metrics": {"recordsSize": 100 + index, "invalidRecordCount": 1},
            "tags": {"flowId": ["example-flow"]},
            "errors": [{
                "code": f"ERROR_{index:02d}",
                "description": f"Example ingestion failure {index:02d}",
            }],
        }
        for index in range(12)
    }


@pytest.mark.parametrize("arguments,dataset,limit", [
    ("", None, 100),
    ("-d example-dataset -l 12", "example-dataset", 12),
    ("--dataSet example-dataset --limit 250", "example-dataset", 100),
])
def test_batches_display_ids_and_export_all_retrieved_records(
    shell, batch_service, batch_records, tmp_path, arguments, dataset, limit,
):
    instance, _, output = shell
    batch_service.connector.getData.return_value = deepcopy(batch_records)
    expected = [{**record, "id": batch_id} for batch_id, record in batch_records.items()]
    filename = f"dev_{dataset}_batches.json" if dataset else "dev_batches.json"

    instance.onecmd(f"get_batches {arguments}")

    params = {"limit": limit, "orderBy": "desc:created"}
    if dataset:
        params["dataSet"] = dataset
    batch_service.connector.getData.assert_called_once_with(
        batch_service.endpoint + "/batches", headers=batch_service.header, params=params,
    )
    assert json.loads((tmp_path / filename).read_text(encoding="utf-8")) == expected
    text = output.getvalue()
    for batch_id in list(batch_records)[:10]:
        assert batch_id in text
    for batch_id in list(batch_records)[10:]:
        assert batch_id not in text
    assert f"Batches exported to {filename}" in text
    assert "(!) Error" not in text


@pytest.mark.parametrize("arguments,dataset,limit", [
    ("", None, 100),
    ("-d example-dataset -l 12", "example-dataset", 12),
    ("--dataSet example-dataset --limit 250", "example-dataset", 100),
])
def test_batches_errors_are_displayed_and_exported_from_failed_summaries(
    shell, batch_service, batch_records, tmp_path, arguments, dataset, limit,
):
    instance, _, output = shell
    batch_service.connector.getData.return_value = deepcopy(batch_records)
    filename = f"dev_{dataset}_batches_errors.json" if dataset else "dev_batches_errors.json"
    expected = [
        {
            "batchId": batch_id,
            "timestamp": record["created"],
            "recordsSize": record["metrics"]["recordsSize"],
            "invalidRecordsProfile": 0,
            "invalidRecordsIdentity": 0,
            "invalidRecordCount": 1,
            "invalidRecordsStreamingValidation": 0,
            "invalidRecordsMapper": 0,
            "invalidRecordsUnknown": 0,
            "errorCode": [record["errors"][0]["code"]],
            "errorMessage": [record["errors"][0]["description"]],
            "flowId": "example-flow",
            "dataSetId": "example-dataset",
            "sandbox": "example-sandbox",
        }
        for batch_id, record in list(batch_records.items())[:10]
    ]

    instance.onecmd(f"get_batches_errors {arguments}")

    params = {"limit": limit, "status": "failed", "orderBy": "desc:created"}
    if dataset:
        params["dataSet"] = dataset
    batch_service.connector.getData.assert_called_once_with(
        batch_service.endpoint + "/batches", headers=batch_service.header, params=params,
    )
    assert json.loads((tmp_path / filename).read_text(encoding="utf-8")) == expected
    text = output.getvalue()
    for batch in expected:
        assert batch["batchId"] in text
        assert batch["errorCode"][0] in text
        assert batch["errorMessage"][0] in text
    for batch_id in list(batch_records)[10:]:
        assert batch_id not in text
    assert f"Batches errors exported to {filename}" in text
    assert "(!) Error" not in text


@pytest.mark.parametrize("command", BATCH_COMMANDS)
def test_batches_commands_have_grouped_and_detailed_help(
    shell, batch_service, capsys, command,
):
    instance, _, _ = shell
    assert set(BATCH_COMMANDS) <= set(instance.get_grouped_commands()["Datasets"])
    instance.stdout = StringIO()

    instance.onecmd(f"help {command}")

    assert "Usage:" in instance.stdout.getvalue()
    assert "export" in instance.stdout.getvalue().lower()
    instance.onecmd(f"{command} -h")
    assert f"usage: {command}" in capsys.readouterr().out
    batch_service.connector.getData.assert_not_called()


@pytest.mark.parametrize("option,expected_ids", [
    ("", ["web-1", "mobile-1"]),
    ("-f WEB", ["web-1"]),
    ("--filter mobile", ["mobile-1"]),
])
def test_datastreams_display_and_export_matching_records(
    shell, datastream_service, tmp_path, option, expected_ids,
):
    instance, service, output = shell
    records = [
        {
            "id": "web-1", "updatedAt": "2026-12-03T10:00:00Z",
            "data": {
                "title": "Web collection", "description": "Browser events",
                "enabled": False,
                "settings": {
                    "com_adobe_experience_platform": {"enabled": True},
                    "com_adobe_analytics": {"enabled": False},
                    "com_adobe_target": {"enabled": True},
                    "custom": True,
                },
            },
        },
        {
            "id": "mobile-1", "title": "Mobile collection", "enabled": True,
            "settings": {
                "com_adobe_analytics": {"enabled": True},
                "com_adobe_launch_ssf": {"enabled": True},
            },
        },
    ]
    datastream_service.getDatastreams.return_value = records

    instance.onecmd(f"get_datastreams {option}")

    cli.edge.Edge.assert_called_once_with(config=instance.config)
    datastream_service.getDatastreams.assert_called_once_with()
    exported = json.loads((tmp_path / "dev_datastreams.json").read_text(encoding="utf-8"))
    assert exported == [record for record in records if record["id"] in expected_ids]
    expected_cells = {
        "web-1": ["web-1", "Web", "collection", "True", "False", "True", "False", "False", "False"],
        "mobile-1": ["mobile-1", "Mobile", "collection", "False", "True", "False", "True", "False", "False"],
    }
    for record_id in expected_ids:
        line = next(line for line in output.getvalue().splitlines() if record_id in line)
        assert line.replace("\u2502", " ").split() == expected_cells[record_id]
    for column in ("ID", "Name", "Platform", "Analytics", "Target", "SSF", "Audience Manager", "Advertising"):
        assert column in output.getvalue()
    if "web-1" in expected_ids:
        assert "Web collection" in output.getvalue()
        assert "False" in output.getvalue()
    assert "Datastreams exported to dev_datastreams.json" in output.getvalue()
    assert "(!) Error" not in output.getvalue()
    assert records[0]["data"]["title"] == "Web collection"
    assert "title" not in records[0]


def test_datastreams_display_audience_manager_and_advertising_flags(
    shell, datastream_service, tmp_path,
):
    instance, _, output = shell
    records = [
        {
            "id": "enabled", "title": "Enabled",
            "settings": {
                "com_adobe_audiencemanager": {"enabled": True},
                "com_adobe_advertising": {"enabled": True},
            },
        },
        {
            "id": "disabled", "title": "Disabled",
            "settings": {
                "com_adobe_audiencemanager": {"enabled": False},
                "com_adobe_advertising": {"enabled": False},
            },
        },
        {
            "id": "mixed", "title": "Mixed",
            "settings": {
                "com_adobe_audiencemanager": {"enabled": False},
                "com_adobe_advertising": {"enabled": True},
            },
        },
        {"id": "missing", "title": "Missing", "settings": {}},
    ]
    datastream_service.getDatastreams.return_value = records

    instance.onecmd("get_datastreams")

    text = output.getvalue()
    assert "Audience Manager" in text
    assert "Advertising" in text
    for record, flags in zip(records, [
        ["True", "True"], ["False", "False"], ["False", "True"], ["False", "False"],
    ]):
        line = next(line for line in text.splitlines() if record["id"] in line)
        assert line.replace("\u2502", " ").split() == [
            record["id"], record["title"], "False", "False", "False", "False", *flags,
        ]
    assert json.loads((tmp_path / "dev_datastreams.json").read_text(encoding="utf-8")) == records
    assert "(!) Error" not in text


def test_datastreams_display_and_export_paginated_api_response(
    shell, monkeypatch, datastream_response, tmp_path,
):
    instance, _, output = shell
    api = object.__new__(cli.edge.Edge)
    api.headers = {"x-api-key": "example-client", "x-sandbox-name": "dev"}
    api.connector = Mock()
    api.connector.getData.side_effect = [
        deepcopy(datastream_response),
        {"_embedded": {"records": []}},
    ]
    monkeypatch.setattr(cli.edge, "Edge", Mock(return_value=api))
    expected = [
        {**deepcopy(record["data"]), "id": record["_system"]["id"]}
        for record in datastream_response["_embedded"]["records"]
    ]

    instance.onecmd("get_datastreams")

    assert json.loads((tmp_path / "dev_datastreams.json").read_text(encoding="utf-8")) == expected
    text = output.getvalue()
    for definition, flags in zip(expected, [
        ["False", "False", "False", "False", "True", "True"],
        ["True", "True", "True", "False", "False", "False"],
        ["True", "True", "True", "True", "False", "False"],
        ["False", "False", "False", "False", "False", "False"],
    ]):
        line = next(line for line in text.splitlines() if definition["id"] in line)
        assert line.replace("\u2502", " ").split() == [
            definition["id"], *definition["title"].split(), *flags,
        ]
    assert "Datastreams exported to dev_datastreams.json" in text
    assert "(!) Error" not in text
    assert api.connector.getData.call_count == 2


@pytest.mark.parametrize("records,arguments", [
    ([], ""),
    ([{"id": "web-1", "title": "Web collection"}], "--filter absent"),
])
def test_datastreams_empty_results_export_empty_json_list(
    shell, datastream_service, tmp_path, records, arguments,
):
    instance, service, output = shell
    datastream_service.getDatastreams.return_value = records

    instance.onecmd(f"get_datastreams {arguments}")

    exported = json.loads((tmp_path / "dev_datastreams.json").read_text(encoding="utf-8"))
    assert exported == []
    assert "No datastreams found" in output.getvalue()
    assert "(!) Error" not in output.getvalue()


def test_datastream_definition_is_displayed_and_automatically_exported(
    shell, datastream_service, tmp_path,
):
    instance, service, output = shell
    definition = {
        "title": "Web collection", "enabled": False,
        "description": "Caf\u00e9 events", "settings": {"custom": {"keep": [1, 2]}},
    }
    datastream_service.getDatastream.return_value = definition

    instance.onecmd("get_datastream web-1")

    cli.edge.Edge.assert_called_once_with(config=instance.config)
    datastream_service.getDatastream.assert_called_once_with(datastreamId="web-1")
    datastream_service.getDatastreams.assert_not_called()
    assert json.loads((tmp_path / "datastream_web-1.json").read_text(encoding="utf-8")) == definition
    assert "Web collection" in output.getvalue()
    assert "Datastream definition exported to datastream_web-1.json" in output.getvalue()
    assert "(!) Error" not in output.getvalue()


def test_datastream_definition_from_api_detail_response_is_displayed_and_exported(
    shell, monkeypatch, datastream_detail_response, tmp_path,
):
    instance, _, output = shell
    api = object.__new__(cli.edge.Edge)
    api.headers = {"x-api-key": "example-client", "x-sandbox-name": "dev"}
    api.connector = Mock()
    api.connector.getData.return_value = deepcopy(datastream_detail_response)
    monkeypatch.setattr(cli.edge, "Edge", Mock(return_value=api))
    datastream_id = datastream_detail_response["_system"]["id"]
    expected = {**deepcopy(datastream_detail_response["data"]), "id": datastream_id}
    filename = f"datastream_{datastream_id}.json"

    instance.onecmd(f"get_datastream {datastream_id}")

    assert json.loads((tmp_path / filename).read_text(encoding="utf-8")) == expected
    text = output.getvalue()
    assert expected["title"] in text
    assert "com_adobe_audiencemanager" in text
    assert "com_adobe_advertising" in text
    assert f"Datastream definition exported to {filename}" in text
    assert "(!) Error" not in text
    api.connector.getData.assert_called_once()
    api.connector.putData.assert_not_called()


@pytest.mark.parametrize("command,method,response", [
    ("get_datastreams", "getDatastreams", {"errorMessage": "Permission denied"}),
    ("get_datastreams", "getDatastreams", [{"error": "Permission denied"}]),
    ("get_datastreams", "getDatastreams", [{"id": "invalid", "data": None}]),
    ("get_datastream web-1", "getDatastream", {"errorMessage": "Permission denied"}),
    ("get_datastream web-1", "getDatastream", {"title": "Invalid", "settings": None}),
])
def test_datastream_commands_reject_error_and_malformed_responses_without_export(
    shell, datastream_service, tmp_path, command, method, response,
):
    instance, service, output = shell
    getattr(datastream_service, method).return_value = response

    instance.onecmd(command)

    assert "(!) Error" in output.getvalue()
    if "Permission denied" in str(response):
        assert "Permission denied" in output.getvalue()
    assert "exported" not in output.getvalue()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("command,method", [
    ("get_datastreams", "getDatastreams"),
    ("get_datastream web-1", "getDatastream"),
])
def test_datastream_commands_report_api_exceptions_without_export(
    shell, datastream_service, tmp_path, command, method,
):
    instance, service, output = shell
    getattr(datastream_service, method).side_effect = RuntimeError("Permission denied")

    instance.onecmd(command)

    assert "(!) Error: Permission denied" in output.getvalue()
    assert "exported" not in output.getvalue()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("command", [
    "get_datastream", "get_datastreams --unknown", 'get_datastream ""',
])
def test_datastream_commands_reject_invalid_arguments_before_requests(
    shell, datastream_service, capsys, command,
):
    instance, service, output = shell

    instance.onecmd(command)

    assert "error:" in capsys.readouterr().err
    cli.edge.Edge.assert_not_called()


def test_datastream_commands_have_grouped_and_detailed_help(
    shell, datastream_service, capsys,
):
    instance, service, output = shell
    assert set(DATASTREAM_COMMANDS) <= set(instance.get_grouped_commands()["Edge"])
    for command in DATASTREAM_COMMANDS:
        instance.stdout = StringIO()
        instance.onecmd(f"help {command}")
        assert "Usage:" in instance.stdout.getvalue()
        assert "export" in instance.stdout.getvalue().lower()
        instance.onecmd(f"{command} -h")
        assert f"usage: {command}" in capsys.readouterr().out
    cli.edge.Edge.assert_not_called()


@pytest.mark.parametrize("option", ["", "-s", "--save"])
def test_latest_audience_job_display_and_save(shell, monkeypatch, tmp_path, option):
    instance, service, output = shell
    job = {"id": "job-1", "creationTime": 1793448000000, "status": "SUCCEEDED", "extra": "metadata"}
    segmentation_service = Mock()
    segmentation_service.getLatestJob.return_value = job
    monkeypatch.setattr(cli.segmentation, "Segmentation", Mock(return_value=segmentation_service))

    instance.onecmd(f"get_last_audience_job {option}")

    segmentation_service.getLatestJob.assert_called_once_with()
    assert "job-1" in output.getvalue()
    assert "SUCCEEDED" in output.getvalue()
    assert "(!) Error" not in output.getvalue()
    export = tmp_path / "dev_last_audience_job.json"
    if option:
        assert json.loads(export.read_text()) == job
    else:
        assert not export.exists()


def test_latest_audience_job_handles_no_jobs(shell, monkeypatch, tmp_path):
    instance, service, output = shell
    segmentation_service = Mock()
    segmentation_service.getLatestJob.return_value = None
    monkeypatch.setattr(cli.segmentation, "Segmentation", Mock(return_value=segmentation_service))

    instance.onecmd("get_last_audience_job --save")

    assert "No audience jobs found" in output.getvalue()
    assert not (tmp_path / "dev_last_audience_job.json").exists()


@pytest.mark.parametrize("command,method,kwargs,response", [
    ("activate_audiences flow-1 audience-1 audience-2", "createAdhocAudienceExport",
     {"activationInfo": {"flow-1": ["audience-1", "audience-2"]}, "streaming": False},
     {"order": [{"segment": "audience-1", "order": "flow-1"}]}),
    ("activate_audiences flow-1 audience-1 -s", "createAdhocAudienceExport",
     {"activationInfo": {"flow-1": ["audience-1"]}, "streaming": True},
     {"jobs": [{"jobId": "activation-1", "status": "QUEUED"}]}),
    ("activate_audiences flow-1 audience-1 --streaming", "createAdhocAudienceExport",
     {"activationInfo": {"flow-1": ["audience-1"]}, "streaming": True},
     {"jobs": [{"jobId": "activation-1", "status": "QUEUED"}]}),
    ("activate_datasets flow-1 dataset-1 dataset-2", "createAdHocDatasetExport",
     {"flowIdToDatasetIds": {"flow-1": ["dataset-1", "dataset-2"]}},
     {"destinations": [{"flowId": "flow-1", "runId": "activation-1"}]}),
])
def test_activation_commands_forward_ids_and_display_response(shell, monkeypatch, command, method, kwargs, response):
    instance, service, output = shell
    destination_service = Mock()
    getattr(destination_service, method).return_value = response
    factory = Mock(return_value=destination_service)
    monkeypatch.setattr(cli.destinationinstanceservice, "DestinationInstanceService", factory)

    instance.onecmd(command)

    factory.assert_called_once_with(config=instance.config)
    getattr(destination_service, method).assert_called_once_with(**kwargs)
    assert "flow-1" in output.getvalue()
    assert "Activation response" in output.getvalue()
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize("command,method", [
    ("activate_audiences", "createAdhocAudienceExport"),
    ("activate_datasets", "createAdHocDatasetExport"),
])
def test_activation_commands_display_api_errors_without_success(shell, monkeypatch, command, method):
    instance, service, output = shell
    destination_service = Mock()
    getattr(destination_service, method).return_value = {"error": "Activation not allowed"}
    monkeypatch.setattr(cli.destinationinstanceservice, "DestinationInstanceService", Mock(return_value=destination_service))

    instance.onecmd(f"{command} flow-1 resource-1")

    assert "Activation not allowed" in output.getvalue()
    assert "submitted" not in output.getvalue()
    assert "successfully" not in output.getvalue()


@pytest.mark.parametrize("command", [
    "get_last_audience_job --unknown", "activate_audiences", "activate_audiences flow-1",
    "activate_datasets", "activate_datasets flow-1",
])
def test_new_audience_and_activation_commands_reject_invalid_arguments(shell, monkeypatch, capsys, command):
    instance, service, output = shell
    segmentation_factory = Mock()
    destination_factory = Mock()
    monkeypatch.setattr(cli.segmentation, "Segmentation", segmentation_factory)
    monkeypatch.setattr(cli.destinationinstanceservice, "DestinationInstanceService", destination_factory)

    instance.onecmd(command)

    assert "error:" in capsys.readouterr().err
    segmentation_factory.assert_not_called()
    destination_factory.assert_not_called()


@pytest.mark.parametrize("command,group,option", [
    ("get_last_audience_job", "Audiences", "--save"),
    ("activate_audiences", "Flows", "--streaming"),
    ("activate_datasets", "Flows", "datasets"),
])
def test_new_audience_and_activation_commands_have_help(shell, monkeypatch, capsys, command, group, option):
    instance, service, output = shell
    segmentation_factory = Mock()
    destination_factory = Mock()
    monkeypatch.setattr(cli.segmentation, "Segmentation", segmentation_factory)
    monkeypatch.setattr(cli.destinationinstanceservice, "DestinationInstanceService", destination_factory)

    assert command in instance.get_grouped_commands()[group]
    help_output = StringIO()
    instance.stdout = help_output
    instance.onecmd(f"help {command}")
    assert "Usage:" in help_output.getvalue()
    instance.onecmd(f"{command} -h")
    assert option in capsys.readouterr().out
    segmentation_factory.assert_not_called()
    destination_factory.assert_not_called()


@pytest.mark.parametrize("command,function", [
    ("extract_artifacts", "extractSandboxArtifacts"),
    ('extract_artifact "Customer Events" -at schema', "extractSandboxArtifact"),
])
@pytest.mark.parametrize("option,expected_verbose", [
    ("", False),
    ("-v", True),
    ("--verbose", True),
    ("-v True", True),
    ("--verbose True", True),
    ("-v False", False),
    ("--verbose False", False),
    ("-v true", True),
    ("--verbose false", False),
    ("--verbose=True", True),
    ("--verbose=False", False),
])
def test_extraction_verbose_accepts_flag_or_boolean(shell, monkeypatch, command, function, option, expected_verbose):
    instance, service, output = shell
    extraction = Mock()
    monkeypatch.setattr(cli.aepp, function, extraction)

    instance.onecmd(f'{command} {option} -lf "folder with spaces"')

    expected = {
        "sandbox": instance.config,
        "localFolder": "folder with spaces",
        "verbose": expected_verbose,
    }
    if function == "extractSandboxArtifacts":
        expected.update(filters=None, artifactTypes=None)
    else:
        expected.update(artifact="Customer Events", artifactType="schema")
    extraction.assert_called_once_with(**expected)
    assert extraction.call_args.kwargs["verbose"] is expected_verbose
    assert "Extraction completed!" in output.getvalue()
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize("command,function", [
    ("extract_artifacts", "extractSandboxArtifacts"),
    ('extract_artifact "Customer Events" -at schema', "extractSandboxArtifact"),
])
@pytest.mark.parametrize("option", ["-v invalid", "--verbose invalid"])
def test_extraction_verbose_rejects_invalid_boolean(shell, monkeypatch, capsys, command, function, option):
    instance, service, output = shell
    extraction = Mock()
    monkeypatch.setattr(cli.aepp, function, extraction)

    instance.onecmd(f"{command} {option}")

    extraction.assert_not_called()
    assert "Boolean value expected" in capsys.readouterr().err
    assert "Extraction completed!" not in output.getvalue()


def test_query_template_list_uses_library_list(shell):
    instance, service, output = shell
    service.getTemplates.return_value = [
        {"id": "template-1", "name": "Daily accounts", "created": "2026-10-01T12:00:00.000Z"}
    ]
    instance.onecmd("get_query_templates")
    service.getTemplates.assert_called_once_with(n_results="inf")
    assert "template-1" in output.getvalue()
    assert "Daily accounts" in output.getvalue()
    assert "(!) Error" not in output.getvalue()


def test_query_template_is_displayed_and_exported(shell, tmp_path):
    instance, service, output = shell
    template = {"id": "template-1", "name": "Daily accounts", "sql": "SELECT 1"}
    service.getTemplate.return_value = template
    instance.onecmd("get_query_template template-1")
    service.getTemplate.assert_called_once_with(templateId="template-1")
    assert json.loads((tmp_path / "query_template_template-1.json").read_text()) == template


def test_schedules_display_api_states_and_export(shell, tmp_path):
    instance, service, output = shell
    schedules = [
        {
            "id": f"schedule-{state}",
            "state": state,
            "query": {"name": state},
            "schedule": {"startDate": "2026-10-01T12:00:00.000Z", "schedule": "@daily"},
        }
        for state in ("ENABLED", "DISABLED", "REGISTERING")
    ]
    service.getSchedules.return_value = schedules
    instance.onecmd("get_queries_scheduled")
    service.getSchedules.assert_called_once_with(n_results="inf")
    text = output.getvalue()
    assert "True" in text
    assert "False" in text
    assert "REGISTERING" in text
    assert "(!) Error" not in text
    assert json.loads((tmp_path / "queries_scheduled_dev.json").read_text()) == schedules


@pytest.mark.parametrize("source", ['-q "SELECT $value"', "-t template-1"])
def test_create_schedule_uses_active_sandbox_and_parameters(shell, source):
    instance, service, output = shell
    service.createSchedule.return_value = {"id": "schedule-1", "state": "REGISTERING"}
    instance.onecmd(
        f'create_query_scheduled {source} -n "Daily accounts" -d "Daily load" '
        '-a "value=a=b,table=accounts" -sch "@daily" '
        '-sd "2026-11-01T10:00:00+02:00" -ed "2026-12-01T08:00:00Z"'
    )
    query = {
        "dbName": "dev:all",
        "name": "Daily accounts",
        "description": "Daily load",
        "queryParameters": {"value": "a=b", "table": "accounts"},
    }
    query.update({"sql": "SELECT $value"} if source.startswith("-q") else {"templateId": "template-1"})
    service.createSchedule.assert_called_once_with(
        scheduleQuery={
            "query": query,
            "schedule": {
                "schedule": "@daily",
                "startDate": "2026-11-01T08:00:00.000Z",
                "endDate": "2026-12-01T08:00:00.000Z",
            },
        }
    )
    assert "schedule-1" in output.getvalue()
    assert "REGISTERING" in output.getvalue()


def test_create_schedule_omits_optional_fields(shell):
    instance, service, output = shell
    service.createSchedule.return_value = {"id": "schedule-1", "state": "REGISTERING"}
    instance.onecmd('create_query_scheduled -q "SELECT 1" -sch "@once" -sd "2026-11-01T00:00:00Z"')
    service.createSchedule.assert_called_once_with(
        scheduleQuery={
            "query": {"dbName": "dev:all", "sql": "SELECT 1"},
            "schedule": {"schedule": "@once", "startDate": "2026-11-01T00:00:00.000Z"},
        }
    )


def test_create_schedule_preserves_fractional_timestamp_precision(shell):
    instance, service, output = shell
    service.createSchedule.return_value = {"id": "schedule-1", "state": "REGISTERING"}
    instance.onecmd(
        'create_query_scheduled -q "SELECT 1" -sch "@once" '
        '-sd "2026-11-01T00:00:00.000123Z" -ed "2026-11-01T00:00:00.000124Z"'
    )
    schedule = service.createSchedule.call_args.kwargs["scheduleQuery"]["schedule"]
    assert schedule["startDate"] == "2026-11-01T00:00:00.000123Z"
    assert schedule["endDate"] == "2026-11-01T00:00:00.000124Z"


@pytest.mark.parametrize(
    "arguments",
    [
        '',
        '-sch "@daily" -sd "2026-11-01T00:00:00Z"',
        '-q "SELECT 1" -t template-1 -sch "@daily" -sd "2026-11-01T00:00:00Z"',
        '-q "SELECT 1" -sd "2026-11-01T00:00:00Z"',
        '-q "SELECT 1" -sch "@daily"',
        '-q "SELECT 1" -sch "@daily" -sd "not-a-date"',
        '-q "SELECT 1" -sch "@daily" -sd "2026-11-01T00:00:00"',
        '-q "SELECT 1" -sch "@daily" -sd "2026-11-01T00:00:00Z" -ed "2026-10-01T00:00:00Z"',
        '-q "SELECT 1" -sch "@daily" -sd "2026-11-01T00:00:00Z" -a "invalid"',
        '-q "SELECT 1" -sch "@daily" -sd "2026-11-01T00:00:00Z" -a "=value"',
        '-q "" -sch "@daily" -sd "2026-11-01T00:00:00Z"',
    ],
)
def test_create_schedule_rejects_invalid_input(shell, arguments, capsys):
    instance, service, output = shell
    instance.onecmd(f"create_query_scheduled {arguments}")
    cli.queryservice.QueryService.assert_not_called()
    assert "error:" in capsys.readouterr().err


@pytest.mark.parametrize("action", ["enable", "disable"])
def test_schedule_state_change_reports_acceptance(shell, action):
    instance, service, output = shell
    method = getattr(service, f"{action}Schedule")
    method.return_value = {"message": "Request to patch accepted", "statusCode": 202}
    instance.onecmd(f"{action}_query_scheduled schedule-1")
    method.assert_called_once_with(scheduleId="schedule-1")
    assert "accepted" in output.getvalue()
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize("action", ["enable", "disable"])
def test_schedule_state_change_does_not_report_success_on_api_error(shell, action):
    instance, service, output = shell
    getattr(service, f"{action}Schedule").return_value = {"statusCode": 400, "errorMessage": "Inactive schedule"}
    instance.onecmd(f"{action}_query_scheduled schedule-1")
    text = output.getvalue()
    assert "(!) Error" in text
    assert "Inactive schedule" in text
    assert "successfully" not in text
    assert "accepted" not in text


def test_create_schedule_does_not_report_success_on_api_error(shell):
    instance, service, output = shell
    service.createSchedule.return_value = {"errorMessage": "Invalid SQL"}
    instance.onecmd('create_query_scheduled -q "SELECT 1" -sch "@daily" -sd "2026-11-01T00:00:00Z"')
    assert "Invalid SQL" in output.getvalue()
    assert "(!) Error" in output.getvalue()
    assert "accepted" not in output.getvalue()


def test_query_metadata(shell):
    instance, service, output = shell
    service.getQuery.return_value = {"id": "query-1", "state": "SUCCESS"}
    instance.onecmd("get_query query-1")
    service.getQuery.assert_called_once_with(queryId="query-1")
    assert "query-1" in output.getvalue()


def test_query_history_filters_and_exports_without_duplicate_rows(shell, monkeypatch, tmp_path):
    instance, service, output = shell

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 10, 14, 12, 0, tzinfo=timezone.utc)

    monkeypatch.setattr(cli, "datetime", FixedDatetime)
    service.getQueries.return_value = [
        {"id": "query-1", "client": "Adobe Query Service UI", "created": "2026-10-14T11:30:00Z", "elapsedTime": 42},
        {"id": "query-2", "client": "Generic PostgreSQL", "created": "2026-10-14T11:45:00Z", "elapsedTime": 12},
        {"id": "query-3", "client": "other"},
    ]
    instance.onecmd("get_queries -ds dataset-1 -st running -H 1")
    service.getQueries.assert_called_once_with(
        property="created>=2026-10-14T11:00:00Z,referenced_datasets==dataset-1,state==IN_PROGRESS",
        orderby="-created",
    )
    exported = pd.read_csv(tmp_path / "dev_queries.csv")
    assert exported["id"].tolist() == ["query-1", "query-2"]
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize("arguments", ["-mn -1", "-st unknown"])
def test_query_history_rejects_invalid_filters(shell, arguments, capsys):
    instance, service, output = shell
    instance.onecmd(f"get_queries {arguments}")
    cli.queryservice.QueryService.assert_not_called()
    assert "error:" in capsys.readouterr().err


def test_interactive_query_preserves_small_result_export(shell, monkeypatch, tmp_path):
    instance, service, output = shell
    interactive = Mock()
    interactive.query.return_value = pd.DataFrame({"value": [1, 2]})
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd('query "SELECT 1" -fn sample')
    interactive.query.assert_called_once_with(sql="SELECT 1")
    assert pd.read_csv(tmp_path / "sample.csv")["value"].tolist() == [1, 2]


@pytest.mark.parametrize(("extra_fields_option", "expected_fields"), [
    ("", None),
    ("-ef email", ["email"]),
    ("--extra_fields email", ["email"]),
    ('-ef "email,_tenant.score"', ["email", "_tenant.score"]),
    ('--extra_fields " email , _tenant.score "', ["email", "_tenant.score"]),
])
def test_audience_population_forwards_arguments(shell, monkeypatch, tmp_path, extra_fields_option, expected_fields):
    instance, service, output = shell
    interactive = Mock()
    interactive.queryAudiencePopulation.return_value = pd.DataFrame({"count": [10]})
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd(f"query_audience_population audience-1 audience-2 {extra_fields_option} -c -fn population")
    interactive.queryAudiencePopulation.assert_called_once_with(
        audienceId=["audience-1", "audience-2"], extraFields=expected_fields, count=True
    )
    assert pd.read_csv(tmp_path / "population.csv")["count"].tolist() == [10]
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize(("command", "method", "kwargs", "filename"), INTERACTIVE_REPORTS)
def test_interactive_reports_export_display_and_close(shell, monkeypatch, tmp_path, command, method, kwargs, filename):
    instance, service, output = shell
    interactive = Mock()
    getattr(interactive, method).return_value = pd.DataFrame({"metric": [10, 20]})
    factory = Mock(return_value=interactive)
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", factory)
    instance.onecmd(command)
    factory.assert_called_once_with(service.connection.return_value, config=instance.config)
    getattr(interactive, method).assert_called_once_with(**kwargs)
    interactive.close.assert_called_once_with()
    assert pd.read_csv(tmp_path / filename).to_dict("list") == {"metric": [10, 20]}
    assert "metric" in output.getvalue()
    assert filename in output.getvalue()
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize(("command", "method", "kwargs", "filename"), INTERACTIVE_REPORTS)
@pytest.mark.parametrize(("option", "name"), [("-fn", "custom report"), ("--filename", "custom report.csv")])
def test_interactive_reports_accept_custom_filenames(shell, monkeypatch, tmp_path, command, method, kwargs, filename, option, name):
    instance, service, output = shell
    interactive = Mock()
    getattr(interactive, method).return_value = pd.DataFrame({"metric": [10]})
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd(f'{command} {option} "{name}"')
    assert (tmp_path / "custom report.csv").exists()
    assert not (tmp_path / filename).exists()
    interactive.close.assert_called_once_with()


@pytest.mark.parametrize(
    ("command", "method", "kwargs"),
    [
        ('query_namespaces_trend -ns "Email"', "queryNamespacesTrend", {"namespace": "Email"}),
        ('query_namespaces_trend --namespace "CRM ID"', "queryNamespacesTrend", {"namespace": "CRM ID"}),
        ('query_audience_population_trend -a "VIP Customers"', "queryAudiencePopulationTrend", {"segment": "VIP Customers"}),
        ("query_audience_population_trend --audience audience-1", "queryAudiencePopulationTrend", {"segment": "audience-1"}),
    ],
)
def test_interactive_report_filters_are_forwarded(shell, monkeypatch, command, method, kwargs):
    instance, service, output = shell
    interactive = Mock()
    getattr(interactive, method).return_value = pd.DataFrame({"metric": [10]})
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd(command)
    getattr(interactive, method).assert_called_once_with(**kwargs)


@pytest.mark.parametrize(("command", "method", "kwargs", "filename"), INTERACTIVE_REPORTS)
def test_interactive_reports_close_and_report_query_errors(shell, monkeypatch, tmp_path, command, method, kwargs, filename):
    instance, service, output = shell
    interactive = Mock()
    getattr(interactive, method).side_effect = RuntimeError("Query failed")
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd(command)
    interactive.close.assert_called_once_with()
    assert "(!) Error: Query failed" in output.getvalue()
    assert "exported" not in output.getvalue()
    assert not (tmp_path / filename).exists()


@pytest.mark.parametrize(("command", "method", "kwargs", "filename"), INTERACTIVE_REPORTS)
def test_interactive_reports_handle_empty_results(shell, monkeypatch, tmp_path, command, method, kwargs, filename):
    instance, service, output = shell
    interactive = Mock()
    getattr(interactive, method).return_value = pd.DataFrame(columns=["metric"])
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd(command)
    assert pd.read_csv(tmp_path / filename).empty
    assert "No rows returned." in output.getvalue()
    assert "(!) Error" not in output.getvalue()
    interactive.close.assert_called_once_with()


def test_interactive_reports_close_and_report_export_errors(shell, monkeypatch):
    instance, service, output = shell
    interactive = Mock()
    interactive.queryProfilesTrend.return_value = pd.DataFrame({"metric": [10]})
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    monkeypatch.setattr(pd.DataFrame, "to_csv", Mock(side_effect=OSError("Export denied")))
    instance.onecmd("query_profiles_trend")
    interactive.close.assert_called_once_with()
    assert "(!) Error: Export denied" in output.getvalue()
    assert "exported" not in output.getvalue()


def test_interactive_reports_report_connection_errors(shell, monkeypatch, tmp_path):
    instance, service, output = shell
    service.connection.side_effect = RuntimeError("Connection denied")
    factory = Mock()
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", factory)
    instance.onecmd("query_profiles_trend")
    factory.assert_not_called()
    assert "(!) Error: Connection denied" in output.getvalue()
    assert "exported" not in output.getvalue()
    assert not list(tmp_path.glob("*.csv"))


@pytest.mark.parametrize(
    "command",
    ["query_history_meta", "query_profiles_trend --unknown", "query_namespaces_trend -ns", "query_audience_population_trend -a"],
)
def test_interactive_reports_reject_invalid_arguments(shell, command, capsys):
    instance, service, output = shell
    instance.onecmd(command)
    cli.queryservice.QueryService.assert_not_called()
    assert "error:" in capsys.readouterr().err


@pytest.mark.parametrize(("command", "method", "kwargs", "filename"), INTERACTIVE_REPORTS[1:])
def test_report_plots_are_optional_and_preserve_exports(shell, trend_figures, monkeypatch, tmp_path, command, method, kwargs, filename):
    instance, service, output = shell
    result = pd.DataFrame({
        "DATE_KEY": [20261003, 20261001, 20261002], "COUNT_OF_PROFILES": [30, 10, 20],
        "NAMESPACE": ["Email"] * 3, "NAMESPACE_DESCRIPTION": ["Email"] * 3,
        "AUDIENCE_NAME": ["VIP Customers"] * 3, "AUDIENCE_ID": ["audience-1"] * 3,
    })
    original = result.copy(deep=True)
    interactive = Mock()
    getattr(interactive, method).return_value = result
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd(command)
    assert not trend_figures
    assert "Namespace profile distribution" not in output.getvalue()
    instance.onecmd(f"{command} --plot")
    if method == "queryNamespacesDistribution":
        assert "Namespace profile distribution" in output.getvalue()
        assert not trend_figures
    else:
        from matplotlib import pyplot as plt
        assert len(trend_figures) == 1
        assert trend_figures[0].axes[0].get_ylabel() == "COUNT_OF_PROFILES"
        assert trend_figures[0].axes[0].get_xlabel() == "Date"
        assert not plt.fignum_exists(trend_figures[0].number)
    assert "(!) Error" not in output.getvalue()
    pd.testing.assert_frame_equal(pd.read_csv(tmp_path / filename), original)
    pd.testing.assert_frame_equal(result, original)
    assert interactive.close.call_count == 2


@pytest.mark.parametrize(
    "dates",
    [[20261010, 20261001, 20261003], ["2026-10-10", "2026-10-01", "2026-10-03"], pd.to_datetime(["2026-10-10", "2026-10-01", "2026-10-03"])],
)
def test_trend_lines_use_sorted_calendar_dates(shell, trend_figures, monkeypatch, dates):
    from matplotlib import dates as mdates
    instance, service, output = shell
    interactive = Mock()
    interactive.queryProfilesTrend.return_value = pd.DataFrame({"DATE_KEY": dates, "COUNT_OF_PROFILES": [10, 0, 5]})
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd("query_profiles_trend --plot")
    axes = trend_figures[0].axes[0]
    line = axes.lines[0]
    assert line.get_xdata(orig=False).tolist() == mdates.date2num(pd.to_datetime(["2026-10-01", "2026-10-03", "2026-10-10"])).tolist()
    assert line.get_ydata().tolist() == [0, 5, 10]
    assert isinstance(axes.xaxis.get_major_formatter(), mdates.ConciseDateFormatter)
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize(
    ("command", "method", "columns"),
    [
        ("query_namespaces_trend", "queryNamespacesTrend", {"NAMESPACE": ["Email", "Email", "CRM", "CRM"]}),
        ("query_audience_population_trend", "queryAudiencePopulationTrend",
         {"AUDIENCE_NAME": ["VIP"] * 4, "AUDIENCE_ID": ["audience-1", "audience-1", "audience-2", "audience-2"]}),
    ],
)
def test_trend_lines_keep_each_series_separate_on_the_same_axes(shell, trend_figures, monkeypatch, command, method, columns):
    instance, service, output = shell
    interactive = Mock()
    getattr(interactive, method).return_value = pd.DataFrame({
        "DATE_KEY": [20261002, 20261001, 20261001, 20261002], "COUNT_OF_PROFILES": [20, 10, 40, 30], **columns,
    })
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd(f"{command} --plot")
    axes = trend_figures[0].axes[0]
    assert [line.get_ydata().tolist() for line in axes.lines] == [[10, 20], [40, 30]]
    assert len({line.get_label() for line in axes.lines}) == 2
    assert axes.get_legend() is not None


@pytest.mark.parametrize("values", [[0], [0, 0, 0], [10, 10, 10], [-2.5, 0, 1.5]])
def test_trend_lines_preserve_single_constant_and_fractional_values(shell, trend_figures, monkeypatch, values):
    instance, service, output = shell
    interactive = Mock()
    interactive.queryProfilesTrend.return_value = pd.DataFrame({
        "DATE_KEY": pd.date_range("2026-10-01", periods=len(values)), "COUNT_OF_PROFILES": values,
    })
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd("query_profiles_trend --plot")
    assert trend_figures[0].axes[0].lines[0].get_ydata().tolist() == values
    assert "(!) Error" not in output.getvalue()


def test_trend_lines_retain_unmapped_namespaces(shell, trend_figures, monkeypatch):
    instance, service, output = shell
    interactive = Mock()
    interactive.queryNamespacesTrend.return_value = pd.DataFrame({
        "DATE_KEY": [20261001, 20261002], "NAMESPACE": [None, None], "COUNT_OF_PROFILES": [10, 20],
    })
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd("query_namespaces_trend --plot")
    line = trend_figures[0].axes[0].lines[0]
    assert line.get_label() == "Unknown"
    assert line.get_ydata().tolist() == [10, 20]
    assert "(!) Error" not in output.getvalue()


def test_namespace_bars_are_sorted_and_scaled_to_the_largest_count(shell, monkeypatch):
    instance, service, output = shell
    interactive = Mock()
    interactive.queryNamespacesDistribution.return_value = pd.DataFrame({
        "NAMESPACE_DESCRIPTION": ["Empty", "CRM", "Email"], "COUNT_OF_PROFILES": [0, 50, 100],
    })
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd("query_namespaces_distribution --plot")
    chart = output.getvalue().split("Namespace profile distribution", 1)[1]
    assert chart.index("Email") < chart.index("CRM") < chart.index("Empty")
    for name, length in [("Email", 30), ("CRM", 15), ("Empty", 0)]:
        line = next(line for line in chart.splitlines() if name in line)
        assert line.count("\u2588") == length


def test_namespace_bars_handle_all_zero_counts_and_literal_names(shell, monkeypatch):
    instance, service, output = shell
    interactive = Mock()
    interactive.queryNamespacesDistribution.return_value = pd.DataFrame({
        "NAMESPACE_DESCRIPTION": ["Email [work]", "CRM"], "COUNT_OF_PROFILES": [0, 0],
    })
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd("query_namespaces_distribution --plot")
    assert "Email [work]" in output.getvalue().split("Namespace profile distribution", 1)[1]
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize(("command", "method", "kwargs", "filename"), INTERACTIVE_REPORTS[1:])
def test_report_plots_handle_empty_data(shell, trend_figures, monkeypatch, command, method, kwargs, filename):
    instance, service, output = shell
    interactive = Mock()
    getattr(interactive, method).return_value = pd.DataFrame(columns=["COUNT_OF_PROFILES"])
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd(f"{command} --plot")
    assert "No rows returned." in output.getvalue()
    assert "(!) Error" not in output.getvalue()
    assert not trend_figures
    interactive.close.assert_called_once_with()


@pytest.mark.parametrize(
    "data",
    [
        {"COUNT_OF_PROFILES": [10]},
        {"DATE_KEY": [20261001]},
        {"DATE_KEY": ["invalid"], "COUNT_OF_PROFILES": [10]},
        {"DATE_KEY": [None], "COUNT_OF_PROFILES": [10]},
        *[{"DATE_KEY": [20261001], "COUNT_OF_PROFILES": [value]} for value in [float("nan"), float("inf"), "invalid"]],
    ],
)
def test_plot_errors_are_explicit_and_do_not_lose_the_csv(shell, trend_figures, monkeypatch, tmp_path, data):
    instance, service, output = shell
    interactive = Mock()
    interactive.queryProfilesTrend.return_value = pd.DataFrame(data)
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd("query_profiles_trend --plot")
    assert "(!) Error:" in output.getvalue()
    assert not trend_figures
    assert (tmp_path / "dev_profiles_trend.csv").exists()
    interactive.close.assert_called_once_with()


def test_namespace_bars_support_legacy_windows_encodings(shell, monkeypatch):
    instance, service, output = shell

    class LegacyOutput(StringIO):
        @property
        def encoding(self):
            return "cp1252"

    output = LegacyOutput()
    monkeypatch.setattr(cli, "console", Console(file=output, width=80, color_system=None))
    interactive = Mock()
    data = pd.DataFrame({
        "COUNT_OF_PROFILES": [0, 10], "NAMESPACE_DESCRIPTION": ["Email", "CRM"],
    })
    interactive.queryNamespacesDistribution.return_value = data
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd("query_namespaces_distribution --plot")
    output.getvalue().encode("ascii")
    assert "#" in output.getvalue()
    assert "(!) Error" not in output.getvalue()


def test_trend_lines_preserve_all_observations(shell, trend_figures, monkeypatch):
    instance, service, output = shell
    monkeypatch.setattr(cli, "console", Console(file=output, width=40, color_system=None))
    interactive = Mock()
    interactive.queryProfilesTrend.return_value = pd.DataFrame({
        "DATE_KEY": pd.date_range("2026-01-01", periods=80), "COUNT_OF_PROFILES": list(range(80)),
    })
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd("query_profiles_trend --plot")
    assert trend_figures[0].axes[0].lines[0].get_ydata().tolist() == list(range(80))
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize(("command", "method", "kwargs", "filename"), INTERACTIVE_REPORTS[1:])
def test_chart_help_describes_the_plot_option(shell, command, method, kwargs, filename, capsys):
    instance, service, output = shell
    instance.onecmd(f"{command} -h")
    assert "--plot" in capsys.readouterr().out
    cli.queryservice.QueryService.assert_not_called()


@pytest.mark.parametrize(("command", "method", "kwargs", "filename"), TREND_REPORTS)
@pytest.mark.parametrize("metric", ["COUNT_OF_IDENTITIES", "count_of_identities"])
def test_trend_metric_selection_uses_the_returned_values(shell, trend_figures, monkeypatch, tmp_path, command, method, kwargs, filename, metric):
    instance, service, output = shell
    result = pd.DataFrame({
        "DATE_KEY": [20261002, 20261001], "COUNT_OF_PROFILES": [10, 20], "COUNT_OF_IDENTITIES": [30, 50],
        "NAMESPACE": ["Email"] * 2, "AUDIENCE_NAME": ["VIP"] * 2, "AUDIENCE_ID": ["audience-1"] * 2,
    })
    interactive = Mock()
    getattr(interactive, method).return_value = result
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd(f"{command} --plot --metric {metric}")
    axes = trend_figures[0].axes[0]
    assert axes.get_ylabel() == "COUNT_OF_IDENTITIES"
    assert axes.lines[0].get_ydata().tolist() == [50, 30]
    pd.testing.assert_frame_equal(pd.read_csv(tmp_path / filename), result)
    assert "(!) Error" not in output.getvalue()


def test_trend_metric_accepts_new_numeric_columns_and_decimal_values(shell, trend_figures, monkeypatch):
    instance, service, output = shell
    interactive = Mock()
    interactive.queryProfilesTrend.return_value = pd.DataFrame({
        "DATE_KEY": [20261001, 20261002], "NEW_METRIC": [Decimal("1.5"), Decimal("2.5")],
    })
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd("query_profiles_trend --plot --metric NEW_METRIC")
    axes = trend_figures[0].axes[0]
    assert axes.get_ylabel() == "NEW_METRIC"
    assert axes.lines[0].get_ydata().tolist() == [1.5, 2.5]
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize("metric", ["UNKNOWN", "DATE_KEY", "NAMESPACE", "IS_DEFAULT", '""'])
def test_invalid_trend_metrics_list_available_numeric_columns(shell, trend_figures, monkeypatch, tmp_path, metric):
    instance, service, output = shell
    interactive = Mock()
    interactive.queryProfilesTrend.return_value = pd.DataFrame({
        "DATE_KEY": [20261001], "COUNT_OF_PROFILES": [10], "COUNT_OF_IDENTITIES": [20],
        "NAMESPACE": ["Email"], "IS_DEFAULT": [True],
    })
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    instance.onecmd(f"query_profiles_trend --plot --metric {metric}")
    text = output.getvalue()
    assert "(!) Error:" in text
    assert "Available metrics: COUNT_OF_PROFILES, COUNT_OF_IDENTITIES" in text
    assert not trend_figures
    assert (tmp_path / "dev_profiles_trend.csv").exists()


@pytest.mark.parametrize(("command", "method", "kwargs", "filename"), TREND_REPORTS)
def test_trend_metric_requires_plotting(shell, command, method, kwargs, filename, capsys):
    instance, service, output = shell
    instance.onecmd(f"{command} --metric COUNT_OF_IDENTITIES")
    cli.queryservice.QueryService.assert_not_called()
    assert "--metric requires --plot" in capsys.readouterr().err


@pytest.mark.parametrize(("command", "method", "kwargs", "filename"), TREND_REPORTS)
def test_trend_help_describes_metric_selection(shell, command, method, kwargs, filename, capsys):
    instance, service, output = shell
    instance.onecmd(f"{command} -h")
    text = capsys.readouterr().out
    assert "--metric" in text
    assert "COUNT_OF_PROFILES" in text
    cli.queryservice.QueryService.assert_not_called()


def test_trend_window_failures_close_the_figure_and_preserve_the_csv(shell, trend_figures, monkeypatch, tmp_path):
    from matplotlib import pyplot as plt
    instance, service, output = shell
    interactive = Mock()
    interactive.queryProfilesTrend.return_value = pd.DataFrame({"DATE_KEY": [20261001], "COUNT_OF_PROFILES": [10]})
    monkeypatch.setattr(cli.queryservice, "InteractiveQuery2", Mock(return_value=interactive))
    monkeypatch.setattr(plt, "show", Mock(side_effect=RuntimeError("Window unavailable")))
    instance.onecmd("query_profiles_trend --plot")
    assert "(!) Error: Window unavailable" in output.getvalue()
    assert not plt.get_fignums()
    assert (tmp_path / "dev_profiles_trend.csv").exists()
    interactive.close.assert_called_once_with()


@pytest.mark.parametrize(
    ("arguments", "default_only"),
    [
        ("", False),
        ("-d", True),
        ("--defaultOnly", True),
        ("-d True", True),
        ("--defaultOnly True", True),
        ("--defaultOnly true", True),
        ("--defaultOnly TRUE", True),
        ("--defaultOnly=True", True),
        ("-d False", False),
        ("--defaultOnly False", False),
        ("--defaultOnly false", False),
        ("--defaultOnly=False", False),
        ("-d 1", True),
        ("-d 0", False),
    ],
)
def test_snapshot_datasets_accept_optional_boolean(shell, monkeypatch, tmp_path, arguments, default_only):
    instance, service, output = shell
    catalog = Mock()
    catalog.getProfileSnapshotDatasets.return_value = [
        {
            "id": "snapshot-1",
            "mergePolicyName": "Default profile",
            "defaultPolicy": True,
            "tags": {
                "adobe/pqs/table": ["profile_snapshot"],
                "unifiedProfile": ["mergePolicyId:policy-1"],
            },
            "extensions": {"adobe_lakeHouse": {"metrics": {"rowCount": 42}}},
        }
    ]
    monkeypatch.setattr(cli.catalog, "Catalog", Mock(return_value=catalog))

    instance.onecmd(f"get_snapshot_datasets {arguments}")

    catalog.getProfileSnapshotDatasets.assert_called_once_with(
        explicitMergePolicy=True, flatten=True, defaultOnly=default_only
    )
    assert pd.read_csv(tmp_path / "dev_snapshot_datasets.csv")["id"].tolist() == ["snapshot-1"]
    text = output.getvalue()
    assert "snapshot-1" in text
    assert "Row Count" in text
    assert "42" in text
    assert "(!) Error" not in text


@pytest.mark.parametrize("value", ["invalid", "2", '""'])
def test_snapshot_datasets_reject_invalid_boolean(shell, monkeypatch, tmp_path, capsys, value):
    instance, service, output = shell
    catalog_factory = Mock()
    monkeypatch.setattr(cli.catalog, "Catalog", catalog_factory)

    instance.onecmd(f"get_snapshot_datasets --defaultOnly {value}")

    catalog_factory.assert_not_called()
    assert "Boolean value expected." in capsys.readouterr().err
    assert not (tmp_path / "dev_snapshot_datasets.csv").exists()


def test_snapshot_datasets_help_describes_optional_boolean(shell, monkeypatch, capsys):
    instance, service, output = shell
    catalog_factory = Mock()
    monkeypatch.setattr(cli.catalog, "Catalog", catalog_factory)

    instance.onecmd("get_snapshot_datasets -h")

    assert "--defaultOnly [BOOL]" in capsys.readouterr().out
    catalog_factory.assert_not_called()


def test_descriptor_is_displayed_and_optionally_exported(shell, monkeypatch, tmp_path):
    instance, service, output = shell
    schema = Mock()
    descriptor = {"@id": "descriptor-1", "@type": "xdm:descriptorIdentity"}
    schema.getDescriptor.return_value = descriptor
    monkeypatch.setattr(cli.schema, "Schema", Mock(return_value=schema))
    instance.onecmd("get_descriptor descriptor-1")
    assert not (tmp_path / "descriptor_descriptor-1.json").exists()
    instance.onecmd("get_descriptor descriptor-1 -sv")
    schema.getDescriptor.assert_called_with(descriptorId="descriptor-1")
    assert json.loads((tmp_path / "descriptor_descriptor-1.json").read_text()) == descriptor


@pytest.mark.parametrize("identifier", ["dataset-1", '"Dataset name"'])
def test_dataset_lookup_by_name_or_id(shell, monkeypatch, tmp_path, identifier):
    instance, service, output = shell
    catalog = Mock()
    catalog.getDataSets.return_value = [{"id": "dataset-1", "name": "Dataset name"}]
    dataset = {"dataset-1": {"name": "Dataset name"}}
    catalog.getDataSet.return_value = dataset
    monkeypatch.setattr(cli.catalog, "Catalog", Mock(return_value=catalog))
    instance.onecmd(f"get_dataset {identifier}")
    catalog.getDataSet.assert_called_once_with("dataset-1")
    assert json.loads((tmp_path / "dataset_dataset-1.json").read_text()) == dataset


@pytest.mark.parametrize(
    ("command", "module_name", "class_name", "method_name"),
    [
        ("get_descriptor descriptor-1 -sv", "schema", "Schema", "getDescriptor"),
        ("get_dataset dataset-1", "catalog", "Catalog", "getDataSet"),
        ("get_query_template template-1", "queryservice", "QueryService", "getTemplate"),
        ("get_query query-1", "queryservice", "QueryService", "getQuery"),
    ],
)
def test_definition_commands_report_api_errors_without_exporting(shell, monkeypatch, tmp_path, command, module_name, class_name, method_name):
    instance, service, output = shell
    api = Mock()
    api.getDataSets.return_value = [{"id": "dataset-1", "name": "Dataset name"}]
    getattr(api, method_name).return_value = {"errorMessage": "Permission denied"}
    monkeypatch.setattr(getattr(cli, module_name), class_name, Mock(return_value=api))
    instance.onecmd(command)
    assert "(!) Error" in output.getvalue()
    assert "Permission denied" in output.getvalue()
    assert not list(tmp_path.glob("*.json"))


def test_missing_dataset_does_not_retrieve_or_export(shell, monkeypatch, tmp_path):
    instance, service, output = shell
    catalog = Mock()
    catalog.getDataSets.return_value = []
    monkeypatch.setattr(cli.catalog, "Catalog", Mock(return_value=catalog))
    instance.onecmd("get_dataset missing")
    catalog.getDataSet.assert_not_called()
    assert "not found" in output.getvalue()
    assert not list(tmp_path.glob("*.json"))


def test_new_commands_have_grouped_and_detailed_help(shell, capsys):
    instance, service, output = shell
    groups = instance.get_grouped_commands()
    assert set(QUERY_COMMANDS) <= set(groups["Queries"])
    assert "get_descriptor" in groups["Schema"]
    assert "get_dataset" in groups["Datasets"]
    for command in QUERY_COMMANDS:
        instance.onecmd(f"{command} -h")
        assert f"usage: {command}" in capsys.readouterr().out
    cli.queryservice.QueryService.assert_not_called()


@pytest.fixture
def fieldgroup_schema(monkeypatch):
    api = Mock()
    profile = "https://ns.adobe.com/xdm/context/profile"
    event = "https://ns.adobe.com/xdm/context/experienceevent"
    custom = "https://ns.adobe.com/test/classes/custom"
    fieldgroup = "https://ns.adobe.com/test/mixins/example"
    api.data = SimpleNamespace(
        fieldGroups_altId={"Customer fields": "_test.mixins.example"},
        fieldGroups_id={"Customer fields": fieldgroup},
        classes_id={"Custom Class": custom, "XDM Individual Profile": profile, "XDM ExperienceEvent": event},
        classes_altId={"Custom Class": "_test.classes.custom", "XDM Individual Profile": "context/profile",
                       "XDM ExperienceEvent": "context/experienceevent"},
    )
    api.getClasses.return_value = [
        {"title": "Custom Class", "$id": custom, "meta:altId": "_test.classes.custom"}
    ]
    api.getClassesGlobal.return_value = [
        {"title": "XDM Individual Profile", "$id": profile, "meta:altId": "context/profile"},
        {"title": "XDM ExperienceEvent", "$id": event, "meta:altId": "context/experienceevent"},
    ]
    api.extendFieldGroup.return_value = {"$id": fieldgroup, "meta:intendedToExtend": [custom, profile, event]}
    monkeypatch.setattr(cli.schema, "Schema", Mock(return_value=api))
    return api


@pytest.mark.parametrize("identifier,expected", [
    ('"Customer fields"', "_test.mixins.example"),
    ("_test.mixins.example", "_test.mixins.example"),
    ("https://ns.adobe.com/test/mixins/example", "https://ns.adobe.com/test/mixins/example"),
])
def test_extend_fieldgroup_classes_defaults(shell, fieldgroup_schema, identifier, expected):
    instance, service, output = shell

    instance.onecmd(f"extend_fieldgroup_classes {identifier}")

    fieldgroup_schema.extendFieldGroup.assert_called_once_with(expected, values=[
        "https://ns.adobe.com/xdm/context/profile",
        "https://ns.adobe.com/xdm/context/experienceevent",
    ])
    fieldgroup_schema.getClasses.assert_not_called()
    fieldgroup_schema.getClassesGlobal.assert_not_called()
    assert "class compatibility extended" in output.getvalue()
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize("identifier,expected", [
    ('"Custom Class"', "https://ns.adobe.com/test/classes/custom"),
    ("https://ns.adobe.com/test/classes/custom", "https://ns.adobe.com/test/classes/custom"),
    ("_test.classes.custom", "https://ns.adobe.com/test/classes/custom"),
    ('"XDM Individual Profile"', "https://ns.adobe.com/xdm/context/profile"),
    ("https://ns.adobe.com/xdm/context/profile", "https://ns.adobe.com/xdm/context/profile"),
    ("context/profile", "https://ns.adobe.com/xdm/context/profile"),
])
@pytest.mark.parametrize("option", ["-c", "--class_id"])
def test_extend_fieldgroup_classes_resolves_class_identifiers(shell, fieldgroup_schema, identifier, expected, option):
    instance, service, output = shell

    instance.onecmd(f'extend_fieldgroup_classes "Customer fields" {option} {identifier}')

    classes = list(dict.fromkeys([
        "https://ns.adobe.com/xdm/context/profile",
        "https://ns.adobe.com/xdm/context/experienceevent",
        expected,
    ]))
    fieldgroup_schema.extendFieldGroup.assert_called_once_with("_test.mixins.example", values=classes)
    assert "(!) Error" not in output.getvalue()


def test_extend_fieldgroup_classes_accepts_multiple_classes(shell, fieldgroup_schema):
    instance, service, output = shell

    instance.onecmd('extend_fieldgroup_classes "Customer fields" -c "Custom Class" context/profile')

    fieldgroup_schema.extendFieldGroup.assert_called_once_with("_test.mixins.example", values=[
        "https://ns.adobe.com/xdm/context/profile",
        "https://ns.adobe.com/xdm/context/experienceevent",
        "https://ns.adobe.com/test/classes/custom",
    ])
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize("command,message", [
    ("extend_fieldgroup_classes missing", "Field group 'missing' not found"),
    ('extend_fieldgroup_classes "Customer fields" -c missing', "Class 'missing' not found"),
    ('extend_fieldgroup_classes "Customer fields" -c "Custom Class" missing', "Class 'missing' not found"),
])
def test_extend_fieldgroup_classes_rejects_unknown_identifiers(shell, fieldgroup_schema, command, message):
    instance, service, output = shell

    instance.onecmd(command)

    fieldgroup_schema.extendFieldGroup.assert_not_called()
    assert message in output.getvalue()
    assert "class compatibility extended" not in output.getvalue()


@pytest.mark.parametrize("command", [
    "extend_fieldgroup_classes",
    'extend_fieldgroup_classes "Customer fields" -c',
])
def test_extend_fieldgroup_classes_rejects_missing_arguments(shell, fieldgroup_schema, capsys, command):
    instance, service, output = shell

    instance.onecmd(command)

    cli.schema.Schema.assert_not_called()
    assert "error:" in capsys.readouterr().err


@pytest.mark.parametrize("response", [{"errorMessage": "Permission denied"}, None, {}])
def test_extend_fieldgroup_classes_reports_patch_errors(shell, fieldgroup_schema, response):
    instance, service, output = shell
    fieldgroup_schema.extendFieldGroup.return_value = response

    instance.onecmd('extend_fieldgroup_classes "Customer fields"')

    assert "(!) Error" in output.getvalue()
    assert "class compatibility extended" not in output.getvalue()


def test_extend_fieldgroup_classes_has_grouped_and_detailed_help(shell, fieldgroup_schema, capsys):
    instance, service, output = shell

    assert "extend_fieldgroup_classes" in instance.get_grouped_commands()["Schema"]
    instance.stdout = StringIO()
    instance.onecmd("help extend_fieldgroup_classes")
    help_text = instance.stdout.getvalue()
    assert "existing" in help_text
    assert "--class_id" in help_text
    instance.onecmd("extend_fieldgroup_classes -h")
    argument_help = capsys.readouterr().out
    assert "usage: extend_fieldgroup_classes" in argument_help
    assert "existing" in argument_help
    cli.schema.Schema.assert_not_called()


@pytest.fixture
def flow_service(monkeypatch):
    api = Mock()
    sources = [{"id": "source-1", "name": "Customer source", "sourceConnectionIds": [], "targetConnectionIds": []}]
    destinations = [{"id": "destination-1", "name": "CUSTOMER destination"}]
    internal = [{"id": "internal-1", "name": "Customer internal"}]

    def get_flows(**kwargs):
        if kwargs.get("onlySources"):
            return sources
        if kwargs.get("onlyDestinations"):
            return destinations
        return sources + destinations + internal

    api.getFlows.side_effect = get_flows
    api.getRuns.return_value = [{
        "id": "run-1", "flowId": "source-1", "createdAt": 1793361600000,
        "metrics": {"statusSummary": {"status": "success"},
                    "recordSummary": {"inputRecordCount": 20, "createdRecordCount": 18}},
    }]
    api.getRun.return_value = api.getRuns.return_value[0]
    monkeypatch.setattr(cli.flowservice, "FlowService", Mock(return_value=api))

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 10, 30, 12, tzinfo=timezone.utc)

    monkeypatch.setattr(cli, "datetime", FixedDatetime)
    return api


@pytest.mark.parametrize("command,status,suffix", [
    ("get_flow_runs", None, "runs"),
    ("get_flow_errors", "failed", "errors"),
    ("get_flow_partial_success", "partialSuccess", "partial_success"),
])
@pytest.mark.parametrize("options,minutes", [("", 1440), ("-mn 30 -H 2 -d 1", 1590), ("-H 0", 1440)])
def test_flow_run_exports_use_combined_lookback(shell, flow_service, tmp_path, command, status, suffix, options, minutes):
    instance, service, output = shell

    instance.onecmd(f"{command} source-1 {options}")

    cutoff = 1793361600000 - minutes * 60 * 1000
    filters = ([f"metrics.statusSummary.status=={status}"] if status else []) + [
        "flowId==source-1", f"metrics.durationSummary.startedAtUTC>{cutoff}",
    ]
    flow_service.getRuns.assert_called_once_with(prop=filters, n_results="inf")
    assert json.loads((tmp_path / f"flow_source-1_{suffix}.json").read_text()) == flow_service.getRuns.return_value
    if command == "get_flow_runs":
        assert "run-1" in output.getvalue()
        assert "Success" in output.getvalue()
        assert "20" in output.getvalue()
        assert "18" in output.getvalue()
    assert "(!) Error" not in output.getvalue()
    if command == "get_flow_partial_success":
        assert "Partial-success flow runs exported" in output.getvalue()


@pytest.mark.parametrize("command", [command for command in FLOW_COMMANDS if command != "get_flow_run"])
@pytest.mark.parametrize("option", ["-mn -1", "-H -1", "-d -1"])
def test_flow_commands_reject_negative_lookback(shell, flow_service, tmp_path, command, option):
    instance, service, output = shell
    identifier = "" if command == "get_flows" else "source-1"

    instance.onecmd(f"{command} {identifier} {option}")

    cli.flowservice.FlowService.assert_not_called()
    assert "non-negative" in output.getvalue()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("command", FLOW_COMMANDS[1:])
def test_flow_commands_require_identifiers(shell, flow_service, capsys, command):
    instance, service, output = shell
    instance.onecmd(command)
    cli.flowservice.FlowService.assert_not_called()
    assert "error:" in capsys.readouterr().err


@pytest.mark.parametrize("as_list", [False, True])
def test_flow_run_definition_is_exported(shell, flow_service, tmp_path, as_list):
    instance, service, output = shell
    result = flow_service.getRun.return_value
    if as_list:
        result = [result]
    flow_service.getRun.return_value = result

    instance.onecmd("get_flow_run run-1")

    flow_service.getRun.assert_called_once_with(runId="run-1")
    assert json.loads((tmp_path / "flow_run_run-1.json").read_text()) == result
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize("response", [{"errorMessage": "Permission denied"}, None, [{}]])
def test_flow_run_definition_errors_do_not_export(shell, flow_service, tmp_path, response):
    instance, service, output = shell
    flow_service.getRun.return_value = response
    instance.onecmd("get_flow_run run-1")
    assert "(!) Error" in output.getvalue()
    assert "exported" not in output.getvalue()
    assert not (tmp_path / "flow_run_run-1.json").exists()


@pytest.mark.parametrize("flow_type,include_internal,expected", [
    ("all", "false", ["source-1", "destination-1"]),
    ("source", "false", ["source-1"]),
    ("destination", "false", ["destination-1"]),
    ("internal", "false", ["internal-1"]),
    ("all", "true", ["source-1", "destination-1", "internal-1"]),
])
def test_flow_name_filter_covers_all_types(shell, flow_service, tmp_path, flow_type, include_internal, expected):
    instance, service, output = shell

    instance.onecmd(f"get_flows --name cUsToMeR --type {flow_type} -i {include_internal} -ao false")

    exported = pd.read_csv(next(tmp_path.glob("dev_flows_*.csv")))
    assert exported["id"].tolist() == expected
    for call in flow_service.getFlows.call_args_list:
        assert call.kwargs["n_results"] == "inf"
    flow_service.getRuns.assert_not_called()
    assert "(!) Error" not in output.getvalue()


def test_flow_name_filter_empty_result_has_readable_csv(shell, flow_service, tmp_path):
    instance, service, output = shell
    instance.onecmd("get_flows -n missing -ao false")
    assert pd.read_csv(next(tmp_path.glob("dev_flows_*.csv"))).empty
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize("flow_type", ["source", "destination"])
def test_flow_name_filter_includes_matches_beyond_default_limit(shell, flow_service, tmp_path, flow_type):
    instance, service, output = shell
    flows = [{"id": f"flow-{index}", "name": f"Flow {index}"} for index in range(101)]
    flows[-1]["name"] = "Customer tail"

    def get_flows(**kwargs):
        if kwargs.get("onlySources") and flow_type != "source":
            return []
        if kwargs.get("onlyDestinations") and flow_type != "destination":
            return []
        return flows if kwargs.get("n_results") == "inf" else flows[:100]

    flow_service.getFlows.side_effect = get_flows
    instance.onecmd(f"get_flows --name customer --type {flow_type} -ao false")

    exported = pd.read_csv(next(tmp_path.glob("dev_flows_*.csv")))
    assert exported["id"].tolist() == ["flow-100"]
    assert "(!) Error" not in output.getvalue()


def test_flow_advanced_export_includes_run_counts(shell, flow_service, tmp_path):
    instance, service, output = shell
    base_run = flow_service.getRuns.return_value[0]
    flow_service.getRuns.return_value = [
        dict(base_run, metrics={"statusSummary": {"status": status}})
        for status in ["success", "failed", "partialSuccess"]
    ]

    instance.onecmd("get_flows -n customer -adv true")

    exported = pd.read_csv(next(tmp_path.glob("dev_flows_*_advanced.csv")))
    assert exported["id"].tolist() == ["source-1"]
    assert "sourceConnectionIds" in exported.columns
    assert exported[["Total Runs", "Successful Runs", "Failed Runs", "Partial Success Runs"]].iloc[0].tolist() == [3, 1, 1, 1]
    flow_service.getRuns.assert_called_once_with(
        n_results="inf", prop=["metrics.durationSummary.startedAtUTC>1793275200000"],
    )
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize("command,method", [
    ("get_flows", "getFlows"),
    ("get_flows", "getRuns"),
    ("get_flow_runs source-1", "getRuns"),
    ("get_flow_errors source-1", "getRuns"),
    ("get_flow_partial_success source-1", "getRuns"),
    ("get_flow_run run-1", "getRun"),
])
def test_flow_api_failures_do_not_export(shell, flow_service, tmp_path, command, method):
    instance, service, output = shell
    getattr(flow_service, method).side_effect = ValueError("Permission denied")

    instance.onecmd(command)

    assert "Permission denied" in output.getvalue()
    assert "(!) Error" in output.getvalue()
    assert "exported" not in output.getvalue()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("command,suffix", [
    ("get_flow_runs", "runs"),
    ("get_flow_errors", "errors"),
    ("get_flow_partial_success", "partial_success"),
])
def test_flow_empty_run_collections_are_valid_exports(shell, flow_service, tmp_path, command, suffix):
    instance, service, output = shell
    flow_service.getRuns.return_value = []

    instance.onecmd(f"{command} source-1")

    assert json.loads((tmp_path / f"flow_source-1_{suffix}.json").read_text()) == []
    assert "(!) Error" not in output.getvalue()


def test_flow_list_rejects_unknown_type(shell, flow_service, capsys):
    instance, service, output = shell
    instance.onecmd("get_flows --type invalid")
    cli.flowservice.FlowService.assert_not_called()
    assert "invalid choice" in capsys.readouterr().err


def test_flow_and_landing_zone_commands_have_grouped_and_detailed_help(shell, flow_service, capsys):
    instance, service, output = shell
    commands = FLOW_COMMANDS + LANDING_ZONE_COMMANDS
    assert set(commands) <= set(instance.get_grouped_commands()["Flows"])
    for command in commands:
        instance.stdout = StringIO()
        instance.onecmd(f"help {command}")
        assert "Usage:" in instance.stdout.getvalue()
        instance.onecmd(f"{command} -h")
        assert f"usage: {command}" in capsys.readouterr().out
    cli.flowservice.FlowService.assert_not_called()


@pytest.mark.parametrize("command,method,arguments,expected,result", [
    ("get_landing_zone_tree", "getLandingZoneTree", "",
     {"dlz_type": "user_drop_zone"}, {"folder": {"folder/empty": 0}}),
    ("get_landing_zone_tree", "getLandingZoneTree", "--type dlz_destination",
     {"dlz_type": "dlz_destination"}, {}),
    ("get_landing_zone_folder_infos", "getLandingZoneFolderInfos", "",
     {"dlz_type": "user_drop_zone", "folder_path": ""}, []),
    ("get_landing_zone_folder_infos", "getLandingZoneFolderInfos", '"folder with spaces/" -t dlz_destination',
     {"dlz_type": "dlz_destination", "folder_path": "folder with spaces/"},
     [{"path": "folder with spaces/report.csv", "name": "report.csv", "size_bytes": 5,
       "size_mb": 0.0, "last_modified": "2026-12-06T12:00:00+00:00"}]),
])
def test_landing_zone_listing_commands_forward_arguments_and_display_json(
    shell, flow_service, command, method, arguments, expected, result
):
    instance, _, output = shell
    getattr(flow_service, method).return_value = result

    instance.onecmd(f"{command} {arguments}")

    cli.flowservice.FlowService.assert_called_once_with(config=instance.config)
    getattr(flow_service, method).assert_called_once_with(**expected)
    assert json.loads(output.getvalue()) == result


@pytest.mark.parametrize("arguments,expected,destination", [
    ("exports/report.csv", {"dlz_type": "user_drop_zone", "file_path": "exports/report.csv",
                            "destination_path": None}, "report.csv"),
    (r'"exports/my report.csv" -t dlz_destination -dp "C:\exports\my report.csv"',
     {"dlz_type": "dlz_destination", "file_path": "exports/my report.csv",
      "destination_path": r"C:\exports\my report.csv"}, r"C:\exports\my report.csv"),
])
def test_landing_zone_download_forwards_paths_and_reports_success(
    shell, flow_service, arguments, expected, destination
):
    instance, _, output = shell

    instance.onecmd(f"download_landing_zone_file {arguments}")

    flow_service.downloadLandingZoneFile.assert_called_once_with(**expected)
    assert f"File downloaded to {destination}" in output.getvalue()
    assert "(!) Error" not in output.getvalue()


def test_landing_zone_upload_displays_azure_response_with_datetime(shell, flow_service):
    instance, _, output = shell
    flow_service.uploadFileToLandingZone.return_value = {
        "etag": "azure-upload-etag", "last_modified": datetime(2026, 12, 6, tzinfo=timezone.utc),
    }

    instance.onecmd(r'upload_file_to_landing_zone "C:\imports\source file.csv" "incoming/source file.csv"')

    flow_service.uploadFileToLandingZone.assert_called_once_with(
        file_path=r"C:\imports\source file.csv", blob_file_path="incoming/source file.csv",
    )
    assert "azure-upload-etag" in output.getvalue()
    assert "last_modified" in output.getvalue()
    assert "File uploaded" in output.getvalue()
    assert "(!) Error" not in output.getvalue()


@pytest.mark.parametrize("command,method", [
    ("get_landing_zone_tree", "getLandingZoneTree"),
    ("get_landing_zone_folder_infos folder", "getLandingZoneFolderInfos"),
    ("download_landing_zone_file exports/report.csv", "downloadLandingZoneFile"),
    ("upload_file_to_landing_zone source.csv incoming/source.csv", "uploadFileToLandingZone"),
])
def test_landing_zone_failures_are_reported_without_success(
    shell, flow_service, tmp_path, command, method
):
    instance, _, output = shell
    getattr(flow_service, method).side_effect = RuntimeError("offline landing zone failure")

    instance.onecmd(command)

    text = output.getvalue()
    assert "(!) Error: offline landing zone failure" in text
    assert "File downloaded" not in text
    assert "File uploaded" not in text
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("command", [
    "get_landing_zone_tree --type invalid",
    "get_landing_zone_folder_infos --type invalid",
    "download_landing_zone_file report.csv --type invalid",
    "download_landing_zone_file",
    "upload_file_to_landing_zone",
    "upload_file_to_landing_zone source.csv",
    "upload_file_to_landing_zone source.csv destination.csv --type dlz_destination",
])
def test_landing_zone_invalid_arguments_do_not_call_api(shell, flow_service, capsys, command):
    instance, _, output = shell

    instance.onecmd(command)

    assert "error:" in capsys.readouterr().err
    cli.flowservice.FlowService.assert_not_called()
    assert "File downloaded" not in output.getvalue()
    assert "File uploaded" not in output.getvalue()


@pytest.mark.parametrize('issues', [[], [
    {'component': 'Orders dataset', 'type': 'dataset', 'error': 'Dataset creation failed'},
]])
def test_sync_all_reports_recorded_issues(shell, monkeypatch, issues):
    instance, _, output = shell
    sync = Mock(syncIssues=issues)
    factory = Mock(return_value=sync)
    monkeypatch.setattr(cli.synchronizer, 'Synchronizer', factory)

    instance.onecmd('sync_all --targets target --localfolder extraction --force True')

    factory.assert_called_once_with(
        config=instance.config, targets=['target'], localFolder=['extraction'],
    )
    sync.syncAll.assert_called_once_with(verbose=True, force=True)
    if issues:
        assert 'Sync completed with 1 issue(s).' in output.getvalue()
        assert 'Orders dataset' in output.getvalue()
        assert 'Dataset creation failed' in output.getvalue()
        assert 'Sync completed!' not in output.getvalue()
    else:
        assert 'Sync completed!' in output.getvalue()
