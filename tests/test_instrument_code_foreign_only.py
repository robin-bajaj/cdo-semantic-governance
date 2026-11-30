"""Regression: CDO instrument_code is a foreign entity, never a dimension."""
from pathlib import Path

import yaml

from cdo_governance.semantic.position_dbt_generator import generate
from cdo_governance.semantic.selected_position_dbt_generator import generate_selected


DEFINITIONS = [
    {"name": "position_id", "data_type": "text"},
    {"name": "report_date", "data_type": "date"},
    {"name": "profit_loss", "data_type": "numeric"},
    {"name": "instrument_code", "data_type": "integer"},
]
COMMON = [item["name"] for item in DEFINITIONS]
PNL = {"name": "total_profit_loss", "type": "simple", "agg": "sum",
       "expr": "profit_loss", "fill_nulls_with": 0}


def implementations():
    return [
        {
            "semantic_model": name,
            "source_model": source,
            "source_team": team,
            "included_attributes": list(COMMON),
            "columns": list(DEFINITIONS),
            "metrics": [],
        }
        for name, source, team in [
            ("team_a_equity_positions", "stg_team_a_positions", "TEAM_A"),
            ("team_c_fi_positions", "stg_team_c_positions", "TEAM_C"),
        ]
    ]


def assert_instrument_is_foreign_only(path: Path):
    model = yaml.safe_load(path.read_text())["models"][0]
    col = next(c for c in model["columns"] if c["name"] == "instrument_code")
    assert col["data_type"] == "integer"
    assert col["entity"] == {"name": "instrument", "type": "foreign"}
    assert "dimension" not in col
    date = next(c for c in model["columns"] if c["name"] == "report_date")
    assert date["dimension"] == {"type": "time"}
    assert date["granularity"] == "day"


def test_unselected_enterprise_generator_instrument_is_foreign_only(tmp_path):
    catalog = {
        "catalog_format": "cdo-federated-semantic-catalog/v1",
        "contract": {"name": "cdo.position", "version": 1},
        "implementations": implementations(),
        "common_attributes": COMMON,
        "attribute_definitions": DEFINITIONS,
        "metric_definitions": [PNL],
    }
    catalog_path = tmp_path / "catalog.yml"
    catalog_path.write_text(yaml.safe_dump(catalog))
    path = generate(catalog_path, tmp_path / "generated")
    assert_instrument_is_foreign_only(path)


def test_selected_enterprise_generator_instrument_is_foreign_only(tmp_path):
    catalog = {
        "name": "cdo_enterprise_positions",
        "implementations": implementations(),
        "common_attributes": COMMON,
        "attribute_definitions": DEFINITIONS,
        "metric_definitions": [PNL],
        "composition_selection": {
            "sources": [
                {"semantic_model": "team_a_equity_positions"},
                {"semantic_model": "team_c_fi_positions"},
            ],
            "enterprise_metrics": ["cdo_position_row_count"],
        },
    }
    path = generate_selected(catalog, tmp_path / "selected")
    assert_instrument_is_foreign_only(path)
