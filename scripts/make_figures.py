"""Make the README figures from a run's output folder.

    python scripts/make_figures.py outputs docs/figures

Reads the CSVs written by run_study.py (and the agreement_*.png previews if present) and
writes PNG figures. Needs matplotlib.
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.image as mpimg  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
SERIES_1 = "#257de0"  # blue
SERIES_2 = "#f47230"  # orange
# ordinal blue ramp, light to dark (first step dark enough to read on white)
ORDINAL = ["#84b9f3", "#519ced", "#338ced", "#2370cd", "#1757ac", "#0f4a96", "#0e3d7e"]
PREVIEW_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

plt.rcParams.update({
    "font.size": 10, "text.color": TEXT, "axes.labelcolor": TEXT_2, "axes.edgecolor": GRID,
    "xtick.color": TEXT_2, "ytick.color": TEXT, "axes.spines.top": False,
    "axes.spines.right": False, "figure.dpi": 150, "savefig.bbox": "tight",
})


def ramp(steps, n):
    idx = [round(i * (len(steps) - 1) / max(n - 1, 1)) for i in range(n)]
    return [steps[i] for i in idx]


def load(run_dir: Path):
    meta = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))
    labels = {m["key"]: m["label"] for m in meta["maps"]}
    tables = {p.stem: pd.read_csv(p, encoding="utf-8") for p in run_dir.glob("*.csv")}
    return meta, labels, tables


def regions_of(df):
    return list(dict.fromkeys(df["region"]))


def fig_forest_share(tables, labels, out):
    t = tables["map_totals"]
    regions = regions_of(t)
    fig, axes = plt.subplots(1, len(regions), figsize=(4.2 * len(regions), 0.45 * len(labels) + 1.2),
                             sharey=True, squeeze=False)
    for ax, region in zip(axes[0], regions):
        d = t[t.region == region].iloc[::-1]
        y = range(len(d))
        ax.barh(y, d["forest_pct"], color=SERIES_1, height=0.55)
        for yi, (pct, ha) in enumerate(zip(d["forest_pct"], d["forest_ha"])):
            label = f"{pct:.0f}%  ({ha / 1e6:.2f} Mha)"
            if pct > 70:  # long bars: label inside, so it never runs into the next panel
                ax.text(pct - 1, yi, label, va="center", ha="right", fontsize=8.5, color="white")
            else:
                ax.text(pct + 1, yi, label, va="center", fontsize=8.5, color=TEXT)
        ax.set_yticks(list(y), [labels.get(k, k) for k in d["map"]])
        ax.set_xlim(0, 100)
        ax.set_title(region, loc="left", fontsize=11, color=TEXT)
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.set_xlabel("share of land mapped as forest in 2020")
    fig.savefig(out / "forest_share.png")
    plt.close(fig)


def fig_agreement(tables, labels, out):
    ac = tables["agreement_counts_by_stratum"]
    n = int(ac["n_maps_forest"].max())
    colours = ["#efefef"] + ramp(ORDINAL, n)  # 0 maps = neutral grey
    rows = []
    for region in regions_of(ac):
        for stratum in dict.fromkeys(ac[ac.region == region]["stratum_name"]):
            d = ac[(ac.region == region) & (ac.stratum_name == stratum)].sort_values("n_maps_forest")
            rows.append((f"{region}: {stratum}", d["pct"].tolist(), d["area_ha"].sum()))
    fig, ax = plt.subplots(figsize=(9, 0.42 * len(rows) + 1.4))
    for yi, (name, pcts, land) in enumerate(reversed(rows)):
        left = 0
        for k, pct in enumerate(pcts):
            ax.barh(yi, pct, left=left, color=colours[k], height=0.6,
                    edgecolor="white", linewidth=1.5)
            if pct >= 7:
                ax.text(left + pct / 2, yi, f"{pct:.0f}%", ha="center", va="center", fontsize=8,
                        color=TEXT if k < 3 else "white")
            left += pct
        ax.text(101, yi, f"{land / 1e6:.2f} Mha", va="center", fontsize=8, color=TEXT_2)
    ax.set_yticks(range(len(rows)), [r[0] for r in reversed(rows)])
    ax.set_xlim(0, 100)
    ax.set_xlabel("share of land")
    legend = [Patch(facecolor=colours[k], edgecolor="#cccccc" if k == 0 else colours[k],
                    label=f"{k} of {n}") for k in range(n + 1)]
    ax.legend(handles=legend, title="maps calling it forest", ncol=n + 1, frameon=False,
              loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=8.5, title_fontsize=9)
    fig.savefig(out / "agreement_by_stratum.png")
    plt.close(fig)


def fig_kappa(tables, labels, out):
    pw = tables["pairwise"]
    keys = list(dict.fromkeys(list(pw["map_a"]) + list(pw["map_b"])))
    regions = regions_of(pw)
    fig, axes = plt.subplots(1, len(regions), figsize=(3.6 * len(regions) + 0.8, 3.6), squeeze=False)
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list(
        "blue", ["#ffffff", "#cce3fd", "#6aabf1", "#2370cd", "#0e3d7e"])
    rows_k, cols_k = keys[1:], keys[:-1]  # lower triangle only, no empty row or column
    def short(k):
        return (labels.get(k, k).replace("JRC ", "").replace("ESA ", "")
                .replace("Hansen GFC ", "Hansen "))
    for ax, region in zip(axes[0], regions):
        d = pw[pw.region == region]
        m = pd.DataFrame(float("nan"), index=rows_k, columns=cols_k)
        for r in d.itertuples():
            m.loc[r.map_b, r.map_a] = r.kappa
        im = ax.imshow(m.values, cmap=cmap, vmin=0, vmax=1)
        for i in range(len(rows_k)):
            for j in range(len(cols_k)):
                v = m.values[i, j]
                if pd.notna(v):
                    ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=9,
                            color="white" if v > 0.6 else TEXT)
        ax.set_xticks(range(len(cols_k)), [short(k) for k in cols_k], rotation=35, ha="right")
        ax.set_yticks(range(len(rows_k)),
                      [short(k) for k in rows_k] if ax is axes[0][0] else [])
        ax.set_title(region, loc="left", fontsize=11)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.tick_params(length=0)
    fig.colorbar(im, ax=axes[0].tolist(), shrink=0.8, label="Cohen's kappa")
    fig.savefig(out / "pairwise_kappa.png")
    plt.close(fig)


def fig_sole_dissent(tables, labels, out):
    sd = tables["sole_dissent"]
    regions = regions_of(sd)
    fig, axes = plt.subplots(1, len(regions), figsize=(4.4 * len(regions), 0.6 * len(labels) + 1.4),
                             sharey=True, squeeze=False)
    for ax, region in zip(axes[0], regions):
        d = sd[sd.region == region].iloc[::-1]
        y = list(range(len(d)))
        h = 0.36
        ax.barh([v + h / 2 for v in y], d["sole_forest_ha"] / 1e3, height=h, color=SERIES_1,
                label="forest only in this map")
        ax.barh([v - h / 2 for v in y], d["sole_nonforest_ha"] / 1e3, height=h, color=SERIES_2,
                label="not forest only in this map")
        ax.set_yticks(y, [labels.get(k, k) for k in d["map"]])
        ax.set_title(region, loc="left", fontsize=11)
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.set_xlabel("thousand hectares")
    axes[0][0].legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.08), ncol=2, fontsize=8.5)
    fig.savefig(out / "sole_dissent.png")
    plt.close(fig)


def fig_preview_maps(run_dir, meta, out):
    pngs = [(r["label"], run_dir / f"agreement_{r['key']}.png") for r in meta.get("regions", [])]
    pngs = [(label, p) for label, p in pngs if p.exists()]
    if not pngs:
        return
    n = len(meta["maps"])
    fig, axes = plt.subplots(1, len(pngs), figsize=(5.2 * len(pngs), 5.4), squeeze=False)
    for ax, (label, p) in zip(axes[0], pngs):
        ax.imshow(mpimg.imread(p))
        ax.set_title(label, loc="left", fontsize=11)
        ax.axis("off")
    colours = ramp(PREVIEW_RAMP, n + 1)
    legend = [Patch(facecolor=colours[k], label=f"{k} of {n}") for k in range(n + 1)]
    fig.legend(handles=legend, title="maps calling it forest in 2020", ncol=n + 1, frameon=False,
               loc="lower center", bbox_to_anchor=(0.5, -0.02), fontsize=9)
    fig.savefig(out / "agreement_maps.png")
    plt.close(fig)


def main(run_dir, out_dir):
    run_dir, out = Path(run_dir), Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    meta, labels, tables = load(run_dir)
    fig_forest_share(tables, labels, out)
    fig_agreement(tables, labels, out)
    fig_kappa(tables, labels, out)
    fig_sole_dissent(tables, labels, out)
    fig_preview_maps(run_dir, meta, out)
    print(f"Figures written to {out}/")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
