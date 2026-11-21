"""The session file is a contract with the editors (docs/guide/editor-contract.md): its schema accepts what Python writes."""
import json
from pathlib import Path
from types import SimpleNamespace

import jsonschema
import pytest

from spulse import session

SCHEMA = json.loads((Path(__file__).resolve().parent.parent / "spulse" / "schemas" / "session.schema.json").read_text())
MONITOR = SimpleNamespace(url="http://127.0.0.1:8050", host="127.0.0.1", port=8050, ws_port=8050)


def test_the_schema_is_a_valid_json_schema():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)


def test_the_file_python_writes_follows_the_schema(session_file):
    assert session.write(MONITOR) == session_file
    jsonschema.validate(json.loads(session_file.read_text()), SCHEMA)


def test_a_session_without_websocket_or_script_is_valid():
    jsonschema.validate({"protocol": 1, "url": "http://h:1", "host": "h", "port": 1, "ws_port": None, "pid": 4, "script": None}, SCHEMA)


@pytest.mark.parametrize("change", [{"protocol": 2}, {"port": "8050"}, {"pid": 0}, {"url": None}])
def test_a_file_that_breaks_the_contract_is_refused(change):
    good = {"protocol": 1, "url": "http://h:1", "host": "h", "port": 1, "pid": 4}
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**good, **change}, SCHEMA)


def test_a_missing_field_is_refused():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"protocol": 1, "url": "http://h:1", "host": "h", "port": 1}, SCHEMA)
