import importlib.util
from pathlib import Path

from forestagree import stats
from forestagree.report import write_outputs
from tests.synthetic import KEYS, synthetic_pixels, to_groups

ROOT = Path(__file__).resolve().parents[1]


def test_figures_render(tmp_path):
    groups = to_groups(synthetic_pixels(2000))
    labels = {k: k.upper() for k in KEYS}
    meta = {"maps": [{"key": k, "label": k.upper(), "native": "30m", "definition": k} for k in KEYS],
            "regions": []}
    run = write_outputs(tmp_path / "run", groups, stats.all_tables(groups, KEYS), labels, meta)
    spec = importlib.util.spec_from_file_location("make_figures", ROOT / "scripts" / "make_figures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main(run, tmp_path / "figs")
    for name in ["forest_share", "agreement_by_stratum", "pairwise_kappa", "sole_dissent"]:
        assert (tmp_path / "figs" / f"{name}.png").stat().st_size > 1000
