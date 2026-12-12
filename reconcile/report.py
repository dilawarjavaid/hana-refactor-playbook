"""Render reconciliation results as a self-contained HTML evidence report."""

from __future__ import annotations

import html
from datetime import datetime, timezone

from reconcile.engine import ReconResult

CSS = """
body{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;margin:0;background:#f6f7f9;color:#1f2328}
main{max-width:980px;margin:0 auto;padding:32px 24px 64px}
h1{font-size:26px;margin:0 0 4px} h2{font-size:19px;margin:36px 0 12px} h3{font-size:15px;margin:20px 0 8px}
.sub{color:#59636e;margin:0 0 24px}
.card{background:#fff;border:1px solid #d1d9e0;border-radius:10px;padding:18px 20px;margin:12px 0}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-weight:600;font-size:13px}
.pass{background:#dafbe1;color:#116329} .warn{background:#fff8c5;color:#7d4e00} .fail{background:#ffebe9;color:#a40e26}
table{border-collapse:collapse;width:100%;font-size:13px;margin-top:8px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid #eaeef2} th{color:#59636e;font-weight:600}
td.n{text-align:right;font-variant-numeric:tabular-nums}
code{background:#eff2f5;padding:1px 5px;border-radius:4px;font-size:12px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.kpi{background:#f6f8fa;border-radius:8px;padding:10px 12px} .kpi b{display:block;font-size:20px}
.kpi span{color:#59636e;font-size:12px}
.sign td{height:28px}
"""


def _badge(verdict: str) -> str:
    cls = "fail" if verdict == "FAIL" else "warn" if "explained" in verdict else "pass"
    return f'<span class="badge {cls}">{html.escape(verdict)}</span>'


def _num(x: float, d: int = 2) -> str:
    return f"{x:,.{d}f}"


def _section(r: ReconResult) -> str:
    params = ", ".join(f"<code>{k} = {html.escape(str(v))}</code>" for k, v in r.parameters.items())
    rows = "".join(
        f"<tr><td><code>{m.measure}</code></td><td class=n>{_num(m.legacy_total)}</td>"
        f"<td class=n>{_num(m.new_total)}</td><td class=n>{_num(m.new_total - m.legacy_total)}</td>"
        f"<td class=n>{m.exact_rows:,}</td><td class=n>{m.explained_rows:,}</td>"
        f"<td class=n>{m.unexplained_rows:,}</td><td class=n>{_num(m.max_abs_diff, 4)}</td>"
        f"<td class=n>{_num(m.tolerance)}</td></tr>"
        for m in r.measures
    )
    detail = ""
    if len(r.unexplained):
        detail = "<h3>Unexplained differences (first 20)</h3>" + r.unexplained.head(20).to_html(index=False)
    if len(r.missing_in_new) or len(r.extra_in_new):
        detail += (f"<h3>Key mismatches</h3><p>Missing in lakehouse: {len(r.missing_in_new)} · "
                   f"Extra in lakehouse: {len(r.extra_in_new)}</p>")
    return f"""
<div class="card">
  <h3>{html.escape(r.name)} &nbsp; {_badge(r.verdict)}</h3>
  <p>{params}</p>
  <div class="grid">
    <div class="kpi"><b>{r.legacy_rows:,}</b><span>legacy rows</span></div>
    <div class="kpi"><b>{r.new_rows:,}</b><span>lakehouse rows</span></div>
    <div class="kpi"><b>{r.matched_rows:,}</b><span>matched on report keys</span></div>
    <div class="kpi"><b>{r.flagged_rows:,}</b><span>rows flagged FX_RATE_MISSING</span></div>
  </div>
  <table>
    <tr><th>Measure</th><th>Legacy total</th><th>Lakehouse total</th><th>Total diff</th>
        <th>Exact rows</th><th>Explained</th><th>Unexplained</th><th>Max |diff|</th><th>Tolerance</th></tr>
    {rows}
  </table>
  {detail}
</div>"""


def render(results: list[ReconResult], known: list[dict], context: dict) -> str:
    overall = ("FAIL" if any(r.verdict == "FAIL" for r in results)
               else "PASS (explained differences)" if any("explained" in r.verdict for r in results)
               else "PASS")
    kd = "".join(
        f"<tr><td><code>{k['id']}</code></td><td>{html.escape(k['title'])}</td>"
        f"<td>{html.escape(k['explanation'].strip())}</td><td>{html.escape(k['approved_by'])}</td></tr>"
        for k in known
    )
    ctx = "".join(f"<tr><th>{html.escape(k)}</th><td>{html.escape(str(v))}</td></tr>"
                  for k, v in context.items())
    when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Reconciliation evidence: CV_ENGAGEMENT_REVENUE_RPT</title><style>{CSS}</style></head>
<body><main>
<h1>Reconciliation evidence report</h1>
<p class="sub">Legacy <code>CV_ENGAGEMENT_REVENUE_RPT</code> (SAP HANA, synthetic) vs
lakehouse <code>cdp.engagement_revenue_rpt</code> · generated {when}</p>

<div class="card"><h3>Overall verdict &nbsp; {_badge(overall)}</h3>
<p>Compared at report grain (<code>FISCAL_YEAR, FISCAL_PERIOD, SERVICE_LINE, CLIENT_ID</code>)
for {len(results)} parameter set(s), using the same input parameters on both sides.
A difference passes only if it is covered by an approved entry in the known-differences register.</p>
<table>{ctx}</table></div>

<h2>Results by parameter set</h2>
{''.join(_section(r) for r in results)}

<h2>Known differences register</h2>
<div class="card"><table>
<tr><th>ID</th><th>Difference</th><th>Explanation</th><th>Approved by</th></tr>{kd}</table></div>

<h2>Sign-off</h2>
<div class="card"><table class="sign">
<tr><th>Role</th><th>Name</th><th>Decision</th><th>Date</th></tr>
<tr><td>Data engineer</td><td></td><td></td><td></td></tr>
<tr><td>Data steward</td><td></td><td></td><td></td></tr>
<tr><td>Report owner</td><td></td><td></td><td></td></tr>
</table></div>
</main></body></html>"""
