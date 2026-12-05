#  Copyright 2023 Adobe. All rights reserved.
#  This file is licensed to you under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License. You may obtain a copy
#  of the License at http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software distributed under
#  the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR REPRESENTATIONS
#  OF ANY KIND, either express or implied. See the License for the specific language
#  governing permissions and limitations under the License.

from aepp.catalog import Catalog
from aepp.schema import Schema
from copy import deepcopy
import unittest
from unittest.mock import patch, MagicMock
import pandas as pd


class CatalogTest(unittest.TestCase):

    def test_catalog_get_catalog__resource(self):
        assert True

    @patch("subprocess.call")
    @patch("aepp.connector.AdobeRequest")
    def test_catalog_get_resource_to_file(self, mock_adobe_request, mock_call):
        conn = mock_adobe_request.return_value
        conn.header = {"Accept": "application/json"}
        conn.config = {"sandbox": "prod", "client_id": "cid", "org_id": "oid"}
        conn.token = "tok"
        cat = Catalog()

        cat.getResourceToFile(
            endpoint="https://platform.adobe.io/data/foundation/export/batches/b1/failed?path=part-00000.json",
            filename="failed.json",
        )

        mock_call.assert_called_once()
        called_cmd = mock_call.call_args[0][0]
        self.assertEqual(called_cmd[0], "curl")
        self.assertEqual(
            called_cmd[1],
            "https://platform.adobe.io/data/foundation/export/batches/b1/failed?path=part-00000.json",
        )
        self.assertEqual(called_cmd[-1], "failed.json")

    def test_catalog_decode_stream_batch(self):
        assert True


    def test_catalog_json_stream_messages(self):
        assert True

    def test_catalog_get_batches(self):
        records = {
            "batch-1": {"status": "failed", "created": 1000},
            "batch-2": {"status": "success", "created": 2000},
        }
        for paginated in (False, True):
            for output in ("raw", "list", "df", "dataframe"):
                with self.subTest(paginated=paginated, output=output):
                    cat = object.__new__(Catalog)
                    cat.endpoint = "https://example.invalid/catalog"
                    cat.header = {"x-sandbox-name": "dev"}
                    cat.loggingEnabled = False
                    cat.connector = MagicMock()
                    pages = (
                        [{"batch-1": records["batch-1"]}, {"batch-2": records["batch-2"]}]
                        if paginated else [records]
                    )
                    cat.connector.getData.side_effect = deepcopy(pages)

                    result = cat.getBatches(
                        limit=1 if paginated else 10,
                        n_results=2 if paginated else None,
                        output=output,
                        dataSet="example-dataset",
                    )

                    if output == "raw":
                        self.assertEqual(result, records)
                    elif output == "list":
                        self.assertEqual(result, [
                            {"status": "failed", "created": 1000, "id": "batch-1"},
                            {"status": "success", "created": 2000, "id": "batch-2"},
                        ])
                    else:
                        pd.testing.assert_frame_equal(result, pd.DataFrame(records).T)
                    self.assertEqual(cat.connector.getData.call_count, 2 if paginated else 1)
                    self.assertEqual(
                        cat.connector.getData.call_args.kwargs["params"]["dataSet"],
                        "example-dataset",
                    )

    def test_catalog_get_failed_batches_df(self):
        assert True

    def test_catalog_get_batch(self):
        assert True

    def test_catalog_create_batch(self):
        assert True

    def test_catalog_get_resources(self):
        assert True

    def test_catalog_get_data_sets(self):
        assert True

    def test_catalog_create_datasets(self):
        assert True

    def test_catalog_get_data_set(self):
        assert True

    def test_catalog_delete_data_set(self):
        assert True

    def test_catalog_get_data_set_views(self):
        assert True

    def test_catalog_get_data_set_view(self):
        assert True

    def test_catalog_get_dataset_view_files(self):
        assert True

    def test_catalog_enable_dataset_profile(self):
       assert True

    def test_catalog_enable_dataset_identity(self):
        assert True

    def test_catalog_disable_dataset_profile(self):
        assert True

    def test_catalog_disable_dataset_identity(self):
        assert True

    def test_catalog_create_union_profile_dataset(self):
        assert True

    def test_catalog_get_mapper_errors(self):
        assert True