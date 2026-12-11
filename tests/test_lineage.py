from pathlib import Path

import pytest

from lineage.graph import build_column_graph, build_order, trace_column
from lineage.parser import parse_folder

CV_DIR = Path(__file__).resolve().parents[1] / "legacy" / "calcviews"
REPORT = "CV_ENGAGEMENT_REVENUE_RPT"


@pytest.fixture(scope="module")
def views():
    return parse_folder(CV_DIR)


@pytest.fixture(scope="module")
def graph(views):
    return build_column_graph(views)


def test_parses_all_views(views):
    assert set(views) == {
        "CV_ENGAGEMENT_DIM", "CV_TIMESHEET_BASE",
        "CV_REVENUE_CONVERTED", "CV_ENGAGEMENT_REVENUE_RPT",
    }


def test_parameters_and_defaults(views):
    params = views[REPORT].parameters
    assert params["P_TARGET_CCY"].default == "CAD"
    assert params["P_SERVICE_LINE"].default == "ALL"


def test_build_order_respects_dependencies(views):
    order = build_order(views)
    assert order.index("CV_TIMESHEET_BASE") < order.index("CV_REVENUE_CONVERTED")
    assert order.index("CV_REVENUE_CONVERTED") < order.index(REPORT)
    assert order.index("CV_ENGAGEMENT_DIM") < order.index(REPORT)


def test_revenue_traces_to_hours_rate_and_fx(views, graph):
    t = trace_column(graph, views, REPORT, "REVENUE_TARGET")
    assert set(t["sources"]) == {
        "EDW_RAW.TIMESHEETS::HOURS",
        "EDW_RAW.TIMESHEETS::BILL_RATE",
        "EDW_RAW.FX_RATES::RATE",
    }
    assert 'IFNULL("RATE", 1)' in " ".join(t["formulas"])


def test_revenue_is_shaped_by_target_currency(views, graph):
    t = trace_column(graph, views, REPORT, "REVENUE_TARGET")
    assert "P_TARGET_CCY" in t["parameters"]
    assert any(j["temporal"] for j in t["joins"])


def test_client_name_comes_from_clients(views, graph):
    t = trace_column(graph, views, REPORT, "CLIENT_NAME")
    assert t["sources"] == ["EDW_RAW.CLIENTS::CLIENT_NAME"]


def test_pii_column_never_reaches_report(views, graph):
    for column in views[REPORT].output_columns:
        t = trace_column(graph, views, REPORT, column)
        assert "EDW_RAW.CLIENTS::TAX_ID" not in t["sources"]
