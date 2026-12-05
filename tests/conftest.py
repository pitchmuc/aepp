import json
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def datastream_response() -> dict:
    path = Path(__file__).parent / "fixtures" / "datastreams_response.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def datastream_detail_response(datastream_response: dict) -> dict:
    """Synthetic single-record response with the supplied integration settings."""
    response = deepcopy(datastream_response["_embedded"]["records"][2])
    response["data"]["settings"].update({
        "com_adobe_advertising": {"enabled": True},
        "com_adobe_audiencemanager": {
            "enabled": True,
            "storedDestinationsEnabled": True,
            "urlDestinationsEnabled": True,
            "xdmFlattenedFieldsEnabled": False,
        },
    })
    return response


@pytest.fixture
def datastream_minimal_response(datastream_response: dict) -> dict:
    """Synthetic single-record response containing only the minimum settings."""
    response = deepcopy(datastream_response["_embedded"]["records"][5])
    response["data"]["title"] = "Example minimal datastream"
    response["data"]["description"] = "Example description"
    response["data"]["settings"]["input"] = {}
    return response
