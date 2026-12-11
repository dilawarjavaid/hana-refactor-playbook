"""
Build a column-level lineage graph from parsed calculation views.

Graph nodes are columns, named "<owner>::<COLUMN>", where owner is one of:
    EDW_RAW.TIMESHEETS              a source table
    CV_REVENUE_CONVERTED/Join_TS_FX  a node inside a view
    CV_REVENUE_CONVERTED             a view's published output
Edges point downstream (source -> target) and carry a "kind":
    mapping, rename, formula, output
"""

from __future__ import annotations

import networkx as nx

from lineage.parser import CalcView


def col(owner: str, column: str) -> str:
    return f"{owner}::{column}"


def _input_owner(view: CalcView, input_node: str) -> str:
    """Resolve '#X' in a node input to the owner of its columns."""
    if input_node in view.data_sources:
        return view.data_sources[input_node].ref     # a table or another view's output
    return f"{view.id}/{input_node}"                 # a node in the same view


def build_column_graph(views: dict[str, CalcView]) -> nx.DiGraph:
    g = nx.DiGraph()

    for view in views.values():
        for node in view.nodes.values():
            owner = f"{view.id}/{node.id}"

            for inp in node.inputs:
                src_owner = _input_owner(view, inp.node)
                for m in inp.mappings:
                    kind = "mapping" if m.source == m.target else "rename"
                    g.add_edge(col(src_owner, m.source), col(owner, m.target), kind=kind)

            for calc in node.calculated:
                target = col(owner, calc.id)
                g.add_node(target)
                for ref in calc.columns:
                    g.add_edge(col(owner, ref), target, kind="formula", formula=calc.formula)

        out_owner = f"{view.id}/{view.output_node}"
        for c in view.output_columns:
            g.add_edge(col(out_owner, c), col(view.id, c), kind="output")

    return g


def build_view_graph(views: dict[str, CalcView]) -> nx.DiGraph:
    """View-level dependencies: table -> view and view -> view."""
    g = nx.DiGraph()
    for view in views.values():
        g.add_node(view.id, kind="view")
        for t in view.depends_on_tables:
            g.add_node(t, kind="table")
            g.add_edge(t, view.id)
        for v in view.depends_on_views:
            g.add_edge(v, view.id)
    return g


def build_order(views: dict[str, CalcView]) -> list[str]:
    """Views in dependency order: what to migrate first."""
    vg = build_view_graph(views)
    return [n for n in nx.topological_sort(vg) if vg.nodes[n].get("kind") == "view"]


def is_source(node: str) -> bool:
    return node.split("::")[0].startswith("EDW_RAW.")


def trace_column(g: nx.DiGraph, views: dict[str, CalcView], view_id: str, column: str) -> dict:
    """Everything upstream of one output column of a view."""
    target = col(view_id, column)
    upstream = nx.ancestors(g, target)
    sources = sorted(n for n in upstream if is_source(n))

    hops = [nx.shortest_path_length(g, s, target) for s in sources]
    longest = max(
        (len(p) - 1 for s in sources for p in nx.all_simple_paths(g, s, target)),
        default=0,
    )

    # Owners (view/node) the column passes through, so we can collect
    # the filters and parameters that shape it.
    touched = {n.split("::")[0] for n in upstream | {target}}
    filters, joins, parameters = [], [], set()
    for view in views.values():
        for node in view.nodes.values():
            if f"{view.id}/{node.id}" in touched:
                if node.join_type:
                    joins.append({"view": view.id, "node": node.id, "type": node.join_type,
                                  "on": node.join_attributes, "temporal": node.temporal})
                if node.filter:
                    filters.append({"view": view.id, "node": node.id, "filter": node.filter})
                parameters.update(node.filter_parameters)
                for calc in node.calculated:
                    parameters.update(calc.parameters)

    formulas = sorted({
        d["formula"] for u, v, d in g.edges(data=True)
        if d.get("kind") == "formula" and v in upstream | {target}
    })

    return {
        "column": column,
        "sources": sources,
        "min_hops": min(hops, default=0),
        "max_hops": longest,
        "formulas": formulas,
        "filters": filters,
        "joins": joins,
        "parameters": sorted(parameters),
    }
