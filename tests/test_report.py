import json

import pandas as pd

import run_study
from forestagree import stats
from forestagree.report import write_outputs
from tests.synthetic import KEYS, synthetic_pixels, to_groups

META = {"run_date": "2026-01-01", "grid": "test grid",
        "maps": [{"key": k, "label": k.upper(), "native": "30m", "definition": f"{k} def"} for k in KEYS]}


def test_write_outputs_and_recompute(tmp_path):
    groups = to_groups(synthetic_pixels(800))
    labels = {k: k.upper() for k in KEYS}
    out = write_outputs(tmp_path / "run", groups, stats.all_tables(groups, KEYS), labels, META)
    for name in ["groups", "map_totals", "pairwise", "agreement_counts", "sole_dissent",
                 "patterns", "stratum_totals", "agreement_counts_by_stratum"]:
        assert (out / f"{name}.csv").exists()
    summary = (out / "summary.md").read_text(encoding="utf-8")
    assert "## Region A" in summary and "## All regions" in summary
    assert "GFC2020 / TMF" in summary or "TMF / GFC2020" in summary
    assert json.loads((out / "metadata.json").read_text(encoding="utf-8"))["grid"] == "test grid"

    run_study.main(["--from-groups", str(out / "groups.csv"), "--out", str(tmp_path / "again")])
    a = pd.read_csv(out / "pairwise.csv", encoding="utf-8")
    b = pd.read_csv(tmp_path / "again" / "pairwise.csv", encoding="utf-8")
    pd.testing.assert_frame_equal(a, b)
