"""Regression coverage for optional descriptions on inherited CDO contracts."""
import pytest
import yaml

from cdo_governance.semantic.contract_registry import load_registry


def _write_registry(tmp_path, child):
    parent = {
        "name": "cdo.all",
        "version": 1,
        "attributes": [
            {"name": "position_id", "data_type": "text", "description": "Position ID"}
        ],
        "metrics": [],
    }
    (tmp_path / "cdo_all_v1.yml").write_text(yaml.safe_dump(parent), encoding="utf-8")
    (tmp_path / "cdo_position_v1.yml").write_text(yaml.safe_dump(child), encoding="utf-8")


def _child():
    return {
        "name": "cdo.position",
        "version": 1,
        "uses": {"name": "cdo.all", "version": 1},
        "include": {"attributes": ["position_id"], "metrics": []},
    }


@pytest.mark.parametrize("description", ["A child-owned position concept", ""])
def test_child_description_is_preserved_in_resolved_registry(tmp_path, description):
    child = _child()
    child["description"] = description
    _write_registry(tmp_path, child)
    resolved = load_registry(tmp_path)[("cdo.position", "1")]
    assert resolved["description"] == description
    assert [item["name"] for item in resolved["attributes"]] == ["position_id"]


def test_existing_child_without_description_still_loads(tmp_path):
    _write_registry(tmp_path, _child())
    resolved = load_registry(tmp_path)[("cdo.position", "1")]
    assert "description" not in resolved


def test_child_description_must_be_string(tmp_path):
    child = _child()
    child["description"] = 42
    _write_registry(tmp_path, child)
    with pytest.raises(ValueError, match="description must be text"):
        load_registry(tmp_path)
