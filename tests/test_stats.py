import math

import numpy as np
import pytest

from forestagree import stats
from tests.synthetic import KEYS, synthetic_pixels, to_groups


@pytest.fixture(scope="module")
def data():
    px = synthetic_pixels()
    return px, stats.all_tables(to_groups(px), KEYS)


def test_decode_roundtrip():
    px = synthetic_pixels(500)
    dec = stats.decode(to_groups(px), KEYS)
    # every code decodes to the masks and stratum it was built from
    for key in KEYS + ["stratum"]:
        direct = px.groupby(["region", key])["area_ha"].sum()
        decoded = dec.groupby(["region", key])["area_ha"].sum()
        assert np.allclose(direct.sort_index().values, decoded.sort_index().values)


def test_map_totals(data):
    px, t = data
    mt = t["map_totals"].set_index(["region", "map"])
    for region, g in px.groupby("region"):
        for key in KEYS:
            assert mt.loc[(region, key), "forest_ha"] == pytest.approx(g.loc[g[key] == 1, "area_ha"].sum())
            assert mt.loc[(region, key), "land_ha"] == pytest.approx(g["area_ha"].sum())
    # the combined row is the sum of the regions
    for key in KEYS:
        assert mt.loc[(stats.ALL, key), "forest_ha"] == pytest.approx(px.loc[px[key] == 1, "area_ha"].sum())


def test_pairwise_matches_direct_kappa(data):
    px, t = data
    row = t["pairwise"].query("region == 'Region A' and map_a == 'gfc2020' and map_b == 'hansen30'").iloc[0]
    g = px[px.region == "Region A"]
    w = g["area_ha"].values
    a, b = g["gfc2020"].values, g["hansen30"].values
    total = w.sum()
    p_o = w[a == b].sum() / total
    fa, fb = w[a == 1].sum() / total, w[b == 1].sum() / total
    p_e = fa * fb + (1 - fa) * (1 - fb)
    assert row.agreement_pct == pytest.approx(100 * p_o)
    assert row.kappa == pytest.approx((p_o - p_e) / (1 - p_e))
    assert row.both_ha + row.a_only_ha + row.b_only_ha + row.neither_ha == pytest.approx(total)
    assert row.forest_iou == pytest.approx(w[(a == 1) & (b == 1)].sum() / w[(a == 1) | (b == 1)].sum())


def test_pairwise_count(data):
    _, t = data
    n_regions = 3  # two regions plus "All regions"
    assert len(t["pairwise"]) == n_regions * math.comb(len(KEYS), 2)


def test_identical_maps_have_kappa_one():
    px = synthetic_pixels(300)
    px["tmf"] = px["gfc2020"]
    t = stats.all_tables(to_groups(px), KEYS)
    row = t["pairwise"].query("map_a == 'gfc2020' and map_b == 'tmf'").iloc[0]
    assert row.kappa == pytest.approx(1.0)
    assert row.a_only_ha == 0 and row.b_only_ha == 0


def test_agreement_counts_sum_to_land(data):
    px, t = data
    ac = t["agreement_counts"]
    for region, g in px.groupby("region"):
        sub = ac[ac.region == region]
        assert sub["area_ha"].sum() == pytest.approx(g["area_ha"].sum())
        assert sub["pct"].sum() == pytest.approx(100)
        unanimous = g.loc[g[KEYS].sum(axis=1) == len(KEYS), "area_ha"].sum()
        assert sub.loc[sub.n_maps_forest == len(KEYS), "area_ha"].iloc[0] == pytest.approx(unanimous)


def test_sole_dissent(data):
    px, t = data
    g = px[px.region == "Region B"]
    others = [k for k in KEYS if k != "worldcover"]
    sole_f = g.loc[(g.worldcover == 1) & (g[others].sum(axis=1) == 0), "area_ha"].sum()
    sole_nf = g.loc[(g.worldcover == 0) & (g[others].sum(axis=1) == len(others)), "area_ha"].sum()
    row = t["sole_dissent"].query("region == 'Region B' and map == 'worldcover'").iloc[0]
    assert row.sole_forest_ha == pytest.approx(sole_f)
    assert row.sole_nonforest_ha == pytest.approx(sole_nf)


def test_stratum_totals(data):
    px, t = data
    st = t["stratum_totals"].query("region == 'Region A' and stratum == 'industrial oil palm' and map == 'tmf'").iloc[0]
    g = px[(px.region == "Region A") & (px.stratum == 1)]
    assert st.land_ha == pytest.approx(g["area_ha"].sum())
    assert st.forest_ha == pytest.approx(g.loc[g.tmf == 1, "area_ha"].sum())


def test_patterns_named_and_sorted(data):
    _, t = data
    p = t["patterns"][t["patterns"].region == "Region A"]
    assert list(p["area_ha"]) == sorted(p["area_ha"], reverse=True)
    assert {"all maps", "no map"} <= set(p["forest_in"])


def test_single_region_has_no_combined_rows():
    px = synthetic_pixels(300)
    px["region"] = "Only"
    t = stats.all_tables(to_groups(px), KEYS)
    assert set(t["map_totals"]["region"]) == {"Only"}
