"""Named Position compositions keep the published default intact."""
import yaml
import pytest
from cdo_governance.semantic.position_selection import select_composition
from cdo_governance.semantic.selected_position_dbt_generator import generate_selected


def _catalog():
    attrs = [
        {"name": "position_id", "data_type": "text", "description": "Identifier"},
        {"name": "report_date", "data_type": "date", "description": "Report date"},
        {"name": "profit_loss", "data_type": "numeric", "description": "P&L"},
    ]
    return {
        "catalog_format": "cdo-federated-semantic-catalog/v1",
        "name": "cdo_enterprise_positions",
        "contract": {"name": "cdo.position", "version": 1},
        "attribute_definitions": attrs,
        "common_attributes": [item["name"] for item in attrs],
        "metric_definitions": [],
        "implementations": [{
            "semantic_model": "team_a_equity_positions",
            "source_model": "stg_team_a_positions",
            "owner": "lob_team_a",
            "included_attributes": [item["name"] for item in attrs],
            "columns": attrs,
            "metrics": [],
        }],
    }


def _selection(name):
    return {
        "name": name,
        "contract": {"name": "cdo.position", "version": 1},
        "sources": [{
            "semantic_model": "team_a_equity_positions",
            "source_team": "TEAM_A",
            "include": {
                "attributes": ["position_id", "report_date", "profit_loss"],
                "metrics": [],
            },
        }],
        "enterprise_metrics": ["cdo_position_row_count"],
    }


def test_named_selection_generates_separate_model_files(tmp_path):
    source = tmp_path / "selection.yml"
    source.write_text(yaml.safe_dump(_selection("cdo_position_risk"), sort_keys=False), encoding="utf-8")
    output = select_composition(_catalog(), source)
    assert output["name"] == "cdo_position_risk"
    assert output["composition_selection"]["sources"][0]["source_team"] == "TEAM_A"
    result = generate_selected(output, tmp_path / "generated")
    assert result.name == "cdo_position_risk.yml"
    assert (result.parent / "cdo_position_risk.sql").exists()
    assert yaml.safe_load(result.read_text())["models"][0]["name"] == "cdo_position_risk"


def test_default_selection_still_uses_existing_model_name(tmp_path):
    source = tmp_path / "selection.yml"
    source.write_text(yaml.safe_dump(_selection("cdo_enterprise_positions")), encoding="utf-8")
    output = select_composition(_catalog(), source)
    result = generate_selected(output, tmp_path / "generated")
    assert result.name == "cdo_enterprise_positions.yml"


@pytest.mark.parametrize("name", ["bad-name", "../escape"])
def test_invalid_names_rejected_before_generation(tmp_path, name):
    source = tmp_path / "selection.yml"
    source.write_text(yaml.safe_dump(_selection(name)), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid composition name"):
        select_composition(_catalog(), source)


def test_other_contract_versions_remain_unsupported(tmp_path):
    source = tmp_path / "selection.yml"
    spec = _selection("cdo_position_risk")
    spec["contract"]["version"] = 2
    source.write_text(yaml.safe_dump(spec), encoding="utf-8")
    with pytest.raises(ValueError, match="contract version does not match"):
        select_composition(_catalog(), source)



def test_any_source_fields_can_be_excluded_with_null_padding(tmp_path):
    catalog = _catalog()
    second = {**catalog["implementations"][0],
              "semantic_model": "team_c_fi_positions",
              "source_model": "stg_team_c_positions"}
    catalog["implementations"].append(second)
    selection = _selection("cdo_custom_position")
    selection["sources"][0]["include"]["attributes"] = []
    selection["sources"].append({
        "semantic_model": "team_c_fi_positions",
        "source_team": "TEAM_C",
        "include": {"attributes": ["position_id"], "metrics": []},
    })
    source = tmp_path / "selection.yml"
    source.write_text(yaml.safe_dump(selection), encoding="utf-8")
    result = select_composition(catalog, source)
    assert result["implementations"][0]["columns"] == []
    assert set(result["common_attributes"]) == {"position_id", "report_date", "profit_loss"}
    output = generate_selected(result, tmp_path / "output")
    generated_sql = (output.parent / "cdo_custom_position.sql").read_text()
    assert "null::text as position_id" in generated_sql
    assert "null::date as report_date" in generated_sql
    assert "null::numeric as profit_loss" in generated_sql
    assert "'TEAM_C'::text as source_team" in generated_sql


def test_enterprise_metric_requires_at_least_one_contributing_source(tmp_path):
    catalog = _catalog()
    selection = _selection("cdo_custom_position")
    selection["sources"][0]["include"]["attributes"] = []
    source = tmp_path / "selection.yml"
    source.write_text(yaml.safe_dump(selection), encoding="utf-8")
    with pytest.raises(ValueError, match="requires position_id in at least one"):
        select_composition(catalog, source)
    selection["sources"][0]["include"]["attributes"] = ["position_id"]
    source.write_text(yaml.safe_dump(selection), encoding="utf-8")
    assert select_composition(catalog, source)["implementations"][0]["included_attributes"] == ["position_id"]


def test_selected_source_metric_still_requires_its_input_attribute(tmp_path):
    catalog = _catalog()
    catalog["implementations"][0]["columns"] = list(catalog["implementations"][0]["columns"])
    catalog["implementations"][0]["columns"].append(
        {"name": "mtm", "data_type": "numeric", "description": "Mark to market"}
    )
    catalog["implementations"][0]["metrics"].append(
        {"name": "equity_total_mtm", "type": "simple", "agg": "sum", "expr": "mtm"}
    )
    selection = _selection("cdo_custom_position")
    selection["enterprise_metrics"] = []
    selection["sources"][0]["include"] = {
        "attributes": [],
        "metrics": ["equity_total_mtm"],
    }
    source = tmp_path / "selection.yml"
    source.write_text(yaml.safe_dump(selection), encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported or requires an excluded attribute"):
        select_composition(catalog, source)
    selection["sources"][0]["include"]["attributes"] = ["mtm"]
    source.write_text(yaml.safe_dump(selection), encoding="utf-8")
    output = select_composition(catalog, source)
    assert [m["name"] for m in output["implementations"][0]["metrics"]] == ["equity_total_mtm"]
