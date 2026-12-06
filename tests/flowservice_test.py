#  Copyright 2023 Adobe. All rights reserved.
#  This file is licensed to you under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License. You may obtain a copy
#  of the License at http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software distributed under
#  the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR REPRESENTATIONS
#  OF ANY KIND, either express or implied. See the License for the specific language
#  governing permissions and limitations under the License.

from aepp.schema import Schema
from aepp.flowservice import FlowService
from azure.core.exceptions import HttpResponseError, ResourceNotFoundError
from azure.storage.blob import BlobProperties
from pathlib import Path
import unittest
from unittest.mock import patch, MagicMock, ANY

import pytest


@pytest.fixture
def flow_api():
    with patch("aepp.connector.AdobeRequest"):
        yield FlowService()


@pytest.fixture
def landing_zone_client(flow_api):
    with patch.object(flow_api, "getLandingZoneCredential", return_value={"SASUri": "https://example.invalid/container"}):
        with patch("aepp.flowservice.ContainerClient.from_container_url") as factory:
            client = factory.return_value
            client.__enter__.return_value = client
            yield client


def _blob_properties(name: str, size: int = 0, metadata: dict[str, str] | None = None) -> BlobProperties:
    return BlobProperties(name=name, metadata=metadata, **{"Content-Length": size})


@pytest.mark.parametrize("directory_suffix", ["", "/"])
def test_landing_zone_tree_includes_empty_directories_without_counting_them(
    flow_api, landing_zone_client, directory_suffix
):
    directory_metadata = {"hdi_isfolder": "true"}
    landing_zone_client.list_blobs.return_value = [
        _blob_properties("root.txt", 1),
        _blob_properties(f"empty{directory_suffix}", metadata=directory_metadata),
        _blob_properties("folder/direct.txt", 3),
        _blob_properties("folder/sub/file.txt", 4),
        _blob_properties("folder/sub/zero.txt"),
        _blob_properties(f"folder/empty{directory_suffix}", metadata=directory_metadata),
    ]

    assert flow_api.getLandingZoneTree() == {
        "empty": 0,
        "folder": {"folder/sub": 2, "folder/empty": 0},
    }
    landing_zone_client.list_blobs.assert_called_once_with(include=["metadata"])


@pytest.mark.parametrize("folder_path", ["", "folder/"])
def test_landing_zone_folder_infos_requests_metadata_and_excludes_directory_markers(
    flow_api, landing_zone_client, folder_path
):
    landing_zone_client.walk_blobs.return_value = [
        _blob_properties(f"{folder_path}empty", metadata={"hdi_isfolder": "true"}),
        _blob_properties(f"{folder_path}zero.txt"),
    ]

    assert flow_api.getLandingZoneFolderInfos(folder_path=folder_path) == [{
        "path": f"{folder_path}zero.txt",
        "name": "zero.txt",
        "size_bytes": 0,
        "size_mb": 0.0,
        "last_modified": None,
    }]
    landing_zone_client.walk_blobs.assert_called_once_with(
        name_starts_with=folder_path, delimiter="/", include=["metadata"]
    )


@pytest.mark.parametrize("destination_exists", [False, True])
@pytest.mark.parametrize("failure_stage", ["start", "stream"])
def test_landing_zone_download_failures_preserve_destination_and_remove_temporary_files(
    flow_api, landing_zone_client, tmp_path, destination_exists, failure_stage
):
    destination = tmp_path / "download.bin"
    if destination_exists:
        destination.write_bytes(b"original contents")
    blob_client = landing_zone_client.get_blob_client.return_value
    error = ResourceNotFoundError("offline download failed")
    if failure_stage == "start":
        blob_client.download_blob.side_effect = error
    else:
        def interrupted_download(stream):
            stream.write(b"partial download")
            raise error

        blob_client.download_blob.return_value.readinto.side_effect = interrupted_download
        blob_client.download_blob.return_value.readall.side_effect = error

    with pytest.raises(ResourceNotFoundError, match="offline download failed"):
        flow_api.downloadLandingZoneFile(file_path="remote/download.bin", destination_path=str(destination))

    if destination_exists:
        assert destination.read_bytes() == b"original contents"
        assert set(tmp_path.iterdir()) == {destination}
    else:
        assert not destination.exists()
        assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("use_default_destination", [False, True])
def test_landing_zone_download_streams_before_replacing_destination(
    flow_api, landing_zone_client, tmp_path, monkeypatch, use_default_destination
):
    monkeypatch.chdir(tmp_path)
    destination = tmp_path / ("download.bin" if use_default_destination else "renamed.bin")
    destination.write_bytes(b"original contents")
    downloader = landing_zone_client.get_blob_client.return_value.download_blob.return_value

    def stream_download(stream):
        assert destination.read_bytes() == b"original contents"
        return stream.write(b"new contents")

    downloader.readinto.side_effect = stream_download
    downloader.readall.side_effect = AssertionError("Downloads must stream rather than buffer the entire blob")

    flow_api.downloadLandingZoneFile(
        file_path="remote/download.bin",
        destination_path=None if use_default_destination else str(destination),
    )

    assert destination.read_bytes() == b"new contents"
    assert set(tmp_path.iterdir()) == {destination}
    downloader.readinto.assert_called_once()
    downloader.readall.assert_not_called()


def test_landing_zone_download_replacement_failure_preserves_destination_and_cleans_up(
    flow_api, landing_zone_client, tmp_path
):
    destination = tmp_path / "download.bin"
    destination.write_bytes(b"original contents")
    downloader = landing_zone_client.get_blob_client.return_value.download_blob.return_value
    downloader.readinto.side_effect = lambda stream: stream.write(b"new contents")
    downloader.readall.return_value = b"new contents"

    with patch.object(Path, "replace", side_effect=PermissionError("offline replacement failed")):
        with pytest.raises(PermissionError, match="offline replacement failed"):
            flow_api.downloadLandingZoneFile(file_path="download.bin", destination_path=str(destination))

    assert destination.read_bytes() == b"original contents"
    assert set(tmp_path.iterdir()) == {destination}


def test_landing_zone_upload_returns_azure_response_and_closes_resources(
    flow_api, landing_zone_client, tmp_path
):
    source = tmp_path / "source.bin"
    source.write_bytes(b"upload contents")
    blob_client = landing_zone_client.get_blob_client.return_value
    response = {"etag": "upload-etag"}

    def upload(*, data, overwrite):
        assert not data.closed
        assert data.read() == b"upload contents"
        assert overwrite is True
        return response

    blob_client.upload_blob.side_effect = upload

    assert flow_api.uploadFileToLandingZone(str(source), "folder/source.bin") is response

    flow_api.getLandingZoneCredential.assert_called_once_with(dlz_type="user_drop_zone")
    landing_zone_client.get_blob_client.assert_called_once_with("folder/source.bin")
    assert blob_client.upload_blob.call_args.kwargs["data"].closed
    landing_zone_client.__exit__.assert_called_once_with(None, None, None)


@pytest.mark.parametrize("failure_stage", ["input", "upload"])
def test_landing_zone_upload_failures_close_resources_and_propagate_errors(
    flow_api, landing_zone_client, tmp_path, failure_stage
):
    source = tmp_path / "source.bin"
    blob_client = landing_zone_client.get_blob_client.return_value
    if failure_stage == "upload":
        source.write_bytes(b"upload contents")
        error = HttpResponseError("offline upload failed")
        blob_client.upload_blob.side_effect = error
        error_type = HttpResponseError
    else:
        error_type = FileNotFoundError

    with pytest.raises(error_type) as caught:
        flow_api.uploadFileToLandingZone(str(source), "folder/source.bin")

    landing_zone_client.__exit__.assert_called_once_with(
        error_type, caught.value, ANY
    )
    if failure_stage == "upload":
        assert caught.value is error
        assert blob_client.upload_blob.call_args.kwargs["data"].closed
    else:
        blob_client.upload_blob.assert_not_called()


@pytest.mark.parametrize("method", ["getFlows", "getRuns"])
@pytest.mark.parametrize("response", [
    {"errorMessage": "Permission denied"}, None, {}, {"items": None}, {"items": [None]},
])
@pytest.mark.parametrize("on_next_page", [False, True])
def test_flow_collections_reject_error_responses(flow_api, method, response, on_next_page):
    if on_next_page:
        flow_api.connector.getData.side_effect = [
            {"items": [], "_links": {"next": {"href": "?continuationToken=second"}}},
            response,
        ]
    else:
        flow_api.connector.getData.return_value = response

    with pytest.raises(ValueError, match="retrieval failed"):
        getattr(flow_api, method)(n_results="inf")


@pytest.mark.parametrize("method", ["getFlows", "getRuns"])
def test_flow_collections_follow_pagination_without_final_links(flow_api, method):
    flow_api.connector.getData.side_effect = [
        {"items": [{"id": "first", "name": "First"}],
         "_links": {"next": {"href": "?continuationToken=second"}}},
        {"items": [{"id": "second", "name": "Second"}]},
    ]
    result = getattr(flow_api, method)(n_results="inf")
    assert [item["id"] for item in result] == ["first", "second"]
    assert flow_api.connector.getData.call_count == 2


@pytest.mark.parametrize("method", ["getFlows", "getRuns"])
def test_flow_collections_allow_empty_results(flow_api, method):
    flow_api.connector.getData.return_value = {"items": []}
    assert getattr(flow_api, method)() == []


class FlowserviceTest(unittest.TestCase):

    def test_flowservice_get_resource(self):
        assert True

    def test_flowservice_get_connections(self):
        assert True

    def test_flowservice_create_connection(self):
        assert True

    def test_flowservice_create_streaming_connection(self):
        assert True

    def test_flowservice_get_connection(self):
        assert True

    def test_flowservice_connection(self):
        assert True

    def test_flowservice_delete_connection(self):
        assert True

    def test_flowservice_get_connection_specs(self):
        assert True

    def test_flowservice_get_connection_specs_map(self):
        assert True

    def test_flowservice_get_connection_spec(self):
        assert True

    def test_flowservice_get_connection_specid_from_name(self):
        assert True

    def test_flowservice_get_flows(self):
        assert True

    def test_flowservice_get_flow(self):
        assert True

    def test_flowservice_delete_flow(self):
        assert True

    def test_flowservice_create_flow(self):
        assert True

    def test_flowservice_create_flow_data_lake_to_data_landing_zone(self):
        assert True

    def test_flowservice_create_data_landing_zone_to_datalake(self):
        assert True

    def test_flowservice_updateFlow(self):
        assert True

    def test_flowservice_get_flow_specs(self):
        assert True

    def test_flowservice_get_flow_spec_id_from_names(self):
         assert True

    def test_flowservice_get_flow_spec(self):
        assert True

    def test_flowservice_get_runs(self):
        assert True

    @patch("aepp.connector.AdobeRequest")
    def test_flowservice_create_run_default(self, mock_connector):
        instance_conn = mock_connector.return_value
        instance_conn.postData.return_value = {"id": "run-123"}
        flow_service = FlowService()
        result = flow_service.createRun(flowId="flow-abc")
        self.assertEqual(result, {"id": "run-123"})
        instance_conn.postData.assert_called_with(
            flow_service.endpoint + "/runs",
            data={"flowId": "flow-abc", "status": "active"}
        )

    @patch("aepp.connector.AdobeRequest")
    def test_flowservice_create_run_with_params(self, mock_connector):
        instance_conn = mock_connector.return_value
        instance_conn.postData.return_value = {"id": "run-123"}
        flow_service = FlowService()
        params = {
            "startTime": 1640995200,
            "windowStartTime": 1640908800,
            "windowEndTime": 1640995200
        }
        result = flow_service.createRun(flowId="flow-abc", status="active", params=params)
        self.assertEqual(result, {"id": "run-123"})
        instance_conn.postData.assert_called_with(
            flow_service.endpoint + "/runs",
            data={"flowId": "flow-abc", "status": "active", "params": params}
        )

    @patch("aepp.connector.AdobeRequest")
    def test_flowservice_create_run_missing_flowid(self, mock_connector):
        flow_service = FlowService()
        with self.assertRaises(Exception) as cm:
            flow_service.createRun(flowId=None)
        self.assertIn("Require a flowId", str(cm.exception))

    def test_flowservice_get_run(self):
        assert True

    def test_flowservice_get_source_connections(self):
        assert True

    def test_flowservice_get_source_connection(self):
        assert True


    def test_flowsevrice_delete_source_connection(self):
        assert True

    def test_flowservice_create_source_connection(self):
        assert True

    def test_flowservice_create_source_connection_streaming(self):
        assert True

    def test_flowservice_create_source_connectionDataLandingZone(self):
        assert True

    def test_flowservice_create_source_connection_datalake(self):
        assert True

    def test_flowservice_update_source_connection(self):
        assert True


    def test_flowservice_get_target_connections(self):
        assert True

    def test_flowservice_get_target_connection(self):
        assert True

    def test_flowservice_delete_target_connection(self):
        assert True

    def test_flowservice_create_target_connection(self):
        assert True

    def test_flowservice_create_target_connection_data_landin_zone(self):
        assert True

    def test_flowservice_create_target_connection_datalake(self):
        assert True

    def test_flowservice_update_target_connection(self):
        assert True

    def test_flowservice_update_policy(self):
        assert True

    def test_flowservice_get_landing_zone_container(self):
        assert True

    def test_flowservice_get_landing_zone_credential(self):
        assert True

    def test_flowservice_explore_landing_zone(self):
        assert True

    def test_flowservice_get_landing_zone_content(self):
        assert True
