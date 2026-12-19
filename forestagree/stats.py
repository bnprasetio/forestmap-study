"""Agreement statistics, computed locally from the area sums per code.

Input is a table with one row per (region, code) and the land area in hectares that has that
code. A code packs which maps call the pixel forest (bit i for map i) and the oil palm stratum
(code // 2**n_maps). Everything below is plain pandas, so it is tested without Earth Engine.

Definitions, for two maps A and B over the same land area T:
  both      forest in A and B          a_only    forest in A, not in B
  b_only    forest in B, not in A      neither   forest in neither
  overall agreement  = (both + neither) / T
  forest IoU         = both / (both + a_only + b_only)
  Cohen's kappa      = (p_o - p_e) / (1 - p_e), with p_o the overall agreement and
                       p_e = (fA * fB) + (1 - fA) * (1 - fB), fA and fB the forest shares.
"""

from itertools import combinations
from typing import List, Sequence

import pandas as pd

from .config import STRATA

ALL = "All regions"


def decode(groups: pd.DataFrame, map_keys: Sequence[str]) -> pd.DataFrame:
    """Add a 0/1 column per map and a stratum column to (region, code, area_ha) rows."""
    n = len(map_keys)
    df = groups.copy()
    df["code"] = df["code"].astype(int)
    df["stratum"] = df["code"] // (2 ** n)
    for i, key in enumerate(map_keys):
        df[key] = (df["code"] // (2 ** i)) % 2
    df["n_forest"] = df[list(map_keys)].sum(axis=1)
    df["stratum_name"] = df["stratum"].map(STRATA).fillna("unknown")
    return df


def with_all_regions(dec: pd.DataFrame) -> pd.DataFrame:
    """Append the regions summed together, when there is more than one region."""
    if dec["region"].nunique() < 2:
        return dec
    combined = dec.copy()
    combined["region"] = ALL
    return pd.concat([dec, combined], ignore_index=True)


def map_totals(dec: pd.DataFrame, map_keys: Sequence[str]) -> pd.DataFrame:
    rows = []
    for region, g in dec.groupby("region", sort=False):
        land = g["area_ha"].sum()
        for key in map_keys:
            forest = g.loc[g[key] == 1, "area_ha"].sum()
            rows.append({"region": region, "map": key, "land_ha": land, "forest_ha": forest,
                         "forest_pct": 100 * forest / land if land else float("nan")})
    return pd.DataFrame(rows)


def confusion(g: pd.DataFrame, a: str, b: str) -> dict:
    both = g.loc[(g[a] == 1) & (g[b] == 1), "area_ha"].sum()
    a_only = g.loc[(g[a] == 1) & (g[b] == 0), "area_ha"].sum()
    b_only = g.loc[(g[a] == 0) & (g[b] == 1), "area_ha"].sum()
    neither = g.loc[(g[a] == 0) & (g[b] == 0), "area_ha"].sum()
    total = both + a_only + b_only + neither
    if total == 0:
        nan = float("nan")
        return dict(both_ha=0, a_only_ha=0, b_only_ha=0, neither_ha=0,
                    agreement_pct=nan, forest_iou=nan, kappa=nan)
    p_o = (both + neither) / total
    fa = (both + a_only) / total
    fb = (both + b_only) / total
    p_e = fa * fb + (1 - fa) * (1 - fb)
    kappa = (p_o - p_e) / (1 - p_e) if p_e < 1 else float("nan")
    union = both + a_only + b_only
    return dict(
        both_ha=both, a_only_ha=a_only, b_only_ha=b_only, neither_ha=neither,
        agreement_pct=100 * p_o,
        forest_iou=both / union if union else float("nan"),
        kappa=kappa,
    )


def pairwise(dec: pd.DataFrame, map_keys: Sequence[str]) -> pd.DataFrame:
    rows = []
    for region, g in dec.groupby("region", sort=False):
        for a, b in combinations(map_keys, 2):
            rows.append({"region": region, "map_a": a, "map_b": b, **confusion(g, a, b)})
    return pd.DataFrame(rows)


def agreement_counts(dec: pd.DataFrame, map_keys: Sequence[str], by_stratum=False) -> pd.DataFrame:
    """Land area by how many maps call it forest (0 = none, n = all)."""
    keys = ["region", "stratum_name"] if by_stratum else ["region"]
    rows = []
    for idx, g in dec.groupby(keys, sort=False):
        idx = idx if isinstance(idx, tuple) else (idx,)
        land = g["area_ha"].sum()
        for k in range(len(map_keys) + 1):
            area = g.loc[g["n_forest"] == k, "area_ha"].sum()
            rows.append({**dict(zip(keys, idx)), "n_maps_forest": k, "area_ha": area,
                         "pct": 100 * area / land if land else float("nan")})
    return pd.DataFrame(rows)


def sole_dissent(dec: pd.DataFrame, map_keys: Sequence[str]) -> pd.DataFrame:
    """Where exactly one map disagrees with all the others.

    sole_forest_ha: this map says forest and every other map says not forest.
    sole_nonforest_ha: this map says not forest and every other map says forest.
    """
    n = len(map_keys)
    rows = []
    for region, g in dec.groupby("region", sort=False):
        land = g["area_ha"].sum()
        for key in map_keys:
            sole_f = g.loc[(g[key] == 1) & (g["n_forest"] == 1), "area_ha"].sum()
            sole_nf = g.loc[(g[key] == 0) & (g["n_forest"] == n - 1), "area_ha"].sum()
            rows.append({"region": region, "map": key,
                         "sole_forest_ha": sole_f, "sole_nonforest_ha": sole_nf,
                         "sole_forest_pct_of_land": 100 * sole_f / land if land else float("nan"),
                         "sole_nonforest_pct_of_land": 100 * sole_nf / land if land else float("nan")})
    return pd.DataFrame(rows)


def pattern_name(row: pd.Series, map_keys: Sequence[str]) -> str:
    yes = [k for k in map_keys if row[k] == 1]
    if not yes:
        return "no map"
    if len(yes) == len(map_keys):
        return "all maps"
    return " + ".join(yes)


def patterns(dec: pd.DataFrame, map_keys: Sequence[str], top: int = 12) -> pd.DataFrame:
    """Most common combinations of maps calling a pixel forest, by area."""
    df = dec.copy()
    df["forest_in"] = df.apply(pattern_name, axis=1, map_keys=map_keys)
    out = []
    for region, g in df.groupby("region", sort=False):
        land = g["area_ha"].sum()
        s = g.groupby("forest_in")["area_ha"].sum().sort_values(ascending=False).head(top)
        for name, area in s.items():
            out.append({"region": region, "forest_in": name, "area_ha": area,
                        "pct": 100 * area / land if land else float("nan")})
    return pd.DataFrame(out)


def stratum_totals(dec: pd.DataFrame, map_keys: Sequence[str]) -> pd.DataFrame:
    """Forest area each map reports inside each oil palm stratum."""
    rows = []
    for (region, stratum), g in dec.groupby(["region", "stratum_name"], sort=False):
        land = g["area_ha"].sum()
        for key in map_keys:
            forest = g.loc[g[key] == 1, "area_ha"].sum()
            rows.append({"region": region, "stratum": stratum, "map": key, "land_ha": land,
                         "forest_ha": forest,
                         "forest_pct": 100 * forest / land if land else float("nan")})
    return pd.DataFrame(rows)


def all_tables(groups: pd.DataFrame, map_keys: List[str]) -> dict:
    dec = with_all_regions(decode(groups, map_keys))
    return {
        "map_totals": map_totals(dec, map_keys),
        "pairwise": pairwise(dec, map_keys),
        "agreement_counts": agreement_counts(dec, map_keys),
        "agreement_counts_by_stratum": agreement_counts(dec, map_keys, by_stratum=True),
        "sole_dissent": sole_dissent(dec, map_keys),
        "patterns": patterns(dec, map_keys),
        "stratum_totals": stratum_totals(dec, map_keys),
    }
