"""
Parse HANA-style .hdbcalculationview XML files into plain Python objects.

Only the parts we need for lineage are read: data sources, nodes, column
mappings, calculated columns, filters, input parameters and the output node.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
COLUMN_REF = re.compile(r'"([A-Z_][A-Z0-9_]*)"')      # "HOURS"
PARAM_REF = re.compile(r"\$\$([A-Z_][A-Z0-9_]*)\$\$")  # $$P_TARGET_CCY$$


@dataclass
class DataSource:
    id: str
    kind: str              # "TABLE" or "CALCULATION_VIEW"
    ref: str               # "EDW_RAW.TIMESHEETS" or "CV_TIMESHEET_BASE"


@dataclass
class Mapping:
    source: str
    target: str


@dataclass
class NodeInput:
    node: str              # id of a data source or another node in this view
    mappings: list[Mapping]


@dataclass
class CalculatedColumn:
    id: str
    formula: str

    @property
    def columns(self) -> list[str]:
        return COLUMN_REF.findall(self.formula)

    @property
    def parameters(self) -> list[str]:
        return PARAM_REF.findall(self.formula)


@dataclass
class Node:
    id: str
    type: str              # ProjectionView, JoinView, AggregationView, ...
    inputs: list[NodeInput]
    calculated: list[CalculatedColumn]
    filter: str | None
    join_type: str | None = None
    join_attributes: list[str] = field(default_factory=list)
    temporal: dict | None = None

    @property
    def filter_columns(self) -> list[str]:
        return COLUMN_REF.findall(self.filter or "")

    @property
    def filter_parameters(self) -> list[str]:
        return PARAM_REF.findall(self.filter or "")


@dataclass
class Parameter:
    id: str
    datatype: str
    default: str | None


@dataclass
class CalcView:
    id: str
    data_category: str
    path: Path
    parameters: dict[str, Parameter]
    data_sources: dict[str, DataSource]
    nodes: dict[str, Node]
    output_node: str
    output_columns: list[str]

    @property
    def depends_on_views(self) -> list[str]:
        return [ds.ref for ds in self.data_sources.values() if ds.kind == "CALCULATION_VIEW"]

    @property
    def depends_on_tables(self) -> list[str]:
        return [ds.ref for ds in self.data_sources.values() if ds.kind == "TABLE"]


def _parse_data_source(el: ET.Element) -> DataSource:
    ds_id = el.get("id")
    if el.get("type") == "CALCULATION_VIEW":
        uri = el.findtext("resourceUri", default="")
        return DataSource(ds_id, "CALCULATION_VIEW", uri.rstrip("/").split("/")[-1])
    col = el.find("columnObject")
    return DataSource(ds_id, "TABLE", f"{col.get('schemaName')}.{col.get('columnObjectName')}")


def _parse_node(el: ET.Element) -> Node:
    inputs = []
    for inp in el.findall("input"):
        mappings = [Mapping(m.get("source"), m.get("target")) for m in inp.findall("mapping")]
        inputs.append(NodeInput(inp.get("node").lstrip("#"), mappings))

    calculated = [
        CalculatedColumn(c.get("id"), (c.findtext("formula") or "").strip())
        for c in el.findall("calculatedViewAttributes/calculatedViewAttribute")
    ]

    temporal = None
    if el.get("temporalColumn"):
        temporal = {
            "column": el.get("temporalColumn"),
            "from": el.get("temporalFromColumn"),
            "to": el.get("temporalToColumn"),
        }

    return Node(
        id=el.get("id"),
        type=el.get(XSI_TYPE, "").split(":")[-1],
        inputs=inputs,
        calculated=calculated,
        filter=(el.findtext("filter") or "").strip() or None,
        join_type=el.get("joinType"),
        join_attributes=[j.get("name") for j in el.findall("joinAttribute")],
        temporal=temporal,
    )


def parse_calcview(path: Path) -> CalcView:
    root = ET.parse(path).getroot()

    parameters = {}
    for var in root.findall("localVariables/variable"):
        if var.get("parameter") == "true":
            props = var.find("variableProperties")
            parameters[var.get("id")] = Parameter(
                var.get("id"), props.get("datatype"), props.get("defaultValue")
            )

    data_sources = {ds.id: ds for ds in map(_parse_data_source, root.findall("dataSources/DataSource"))}
    nodes = {n.id: n for n in map(_parse_node, root.findall("calculationViews/calculationView"))}

    logical = root.find("logicalModel")
    output_columns = [a.get("id") for a in logical.findall("attributes/attribute")]
    output_columns += [m.get("id") for m in logical.findall("baseMeasures/measure")]

    return CalcView(
        id=root.get("id"),
        data_category=root.get("dataCategory"),
        path=path,
        parameters=parameters,
        data_sources=data_sources,
        nodes=nodes,
        output_node=logical.get("id"),
        output_columns=output_columns,
    )


def parse_folder(folder: Path) -> dict[str, CalcView]:
    views = [parse_calcview(p) for p in sorted(folder.glob("*.hdbcalculationview"))]
    return {v.id: v for v in views}
