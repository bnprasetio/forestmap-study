"""Write the tables (CSV), the run metadata (JSON) and a plain summary (Markdown)."""

import json
from pathlib import Path
from typing import Dict

import pandas as pd


def _ha(v: float) -> str:
    return f"{v:,.0f}"


def _pct(v: float) -> str:
    return "" if pd.isna(v) else f"{v:.1f}%"


def _md_table(headers, rows) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" if i == 0 else "---:" for i in range(len(headers))) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def summary_markdown(tables: Dict[str, pd.DataFrame], labels: Dict[str, str], meta: dict) -> str:
    lab = lambda k: labels.get(k, k)  # noqa: E731
    lines = [
        "# 2020 forest map agreement: run summary",
        "",
        f"Run date: {meta.get('run_date', '')}. Grid: {meta.get('grid', '')}. "
        f"Land only (Hansen datamask = 1).",
        "",
    ]
    totals = tables["map_totals"]
    for region in totals["region"].unique():
        t = totals[totals.region == region]
        lines += [f"## {region}", "", f"Land area: {_ha(t['land_ha'].iloc[0])} ha", ""]

        lines += ["### Forest in 2020, by map", ""]
        lines.append(_md_table(["Map", "Forest (ha)", "Share of land"],
                               [[lab(r.map), _ha(r.forest_ha), _pct(r.forest_pct)]
                                for r in t.itertuples()]))

        ac = tables["agreement_counts"]
        ac = ac[ac.region == region]
        n = int(ac["n_maps_forest"].max())
        lines += ["", "### How many maps call the land forest", ""]
        lines.append(_md_table(["Maps saying forest", "Area (ha)", "Share of land"],
                               [[f"{int(r.n_maps_forest)} of {n}", _ha(r.area_ha), _pct(r.pct)]
                                for r in ac.itertuples()]))

        pw = tables["pairwise"]
        pw = pw[pw.region == region].sort_values("kappa", ascending=False)
        lines += ["", "### Pairwise agreement", ""]
        lines.append(_md_table(
            ["Pair", "Overall agreement", "Kappa", "Forest IoU", "Forest in first only (ha)",
             "Forest in second only (ha)"],
            [[f"{lab(r.map_a)} / {lab(r.map_b)}", _pct(r.agreement_pct), f"{r.kappa:.2f}",
              f"{r.forest_iou:.2f}", _ha(r.a_only_ha), _ha(r.b_only_ha)]
             for r in pw.itertuples()]))

        sd = tables["sole_dissent"]
        sd = sd[sd.region == region]
        lines += ["", "### One map against all the others", ""]
        lines.append(_md_table(
            ["Map", "Forest only in this map (ha)", "Not forest only in this map (ha)"],
            [[lab(r.map), _ha(r.sole_forest_ha), _ha(r.sole_nonforest_ha)]
             for r in sd.itertuples()]))

        st = tables["stratum_totals"]
        st = st[st.region == region]
        lines += ["", "### Forest reported inside oil palm (planted by 2020)", ""]
        palm = st[st.stratum != "not oil palm"]
        if palm.empty:
            lines.append("No oil palm mapped in this region.")
        else:
            lines.append(_md_table(
                ["Stratum", "Stratum area (ha)", "Map", "Forest (ha)", "Share of stratum"],
                [[r.stratum, _ha(r.land_ha), lab(r.map), _ha(r.forest_ha), _pct(r.forest_pct)]
                 for r in palm.itertuples()]))
        lines.append("")
    lines += ["## Datasets", ""]
    lines += [f"- `{m['key']}`: {m['definition']}" for m in meta.get("maps", [])]
    return "\n".join(lines) + "\n"


def write_outputs(out_dir, groups: pd.DataFrame, tables: Dict[str, pd.DataFrame],
                  labels: Dict[str, str], meta: dict) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    groups.to_csv(out / "groups.csv", index=False, encoding="utf-8")
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False, float_format="%.4f", encoding="utf-8")
    (out / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "summary.md").write_text(summary_markdown(tables, labels, meta), encoding="utf-8")
    return out
