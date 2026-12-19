"""End-to-end run of the CLI with Earth Engine replaced by a stand-in.

This checks the glue (regions, tiling, merging, metadata, outputs), not Earth Engine itself:
the stand-in accepts any call and the area sums come from a fake reducer.
"""

import json
import sys
from unittest import mock

import pandas as pd

import run_study


def fake_ee_module():
    ee = mock.MagicMock(name="ee")
    ee.__version__ = "test"
    proj = mock.MagicMock()
    proj.getInfo.return_value = {"crs": "EPSG:4326", "transform": [0.00025, 0, -180, 0, -0.00025, 80]}
    ee.Image.return_value.select.return_value.projection.return_value = proj
    ee.FeatureCollection.return_value.filter.return_value.filter.return_value.size.return_value.getInfo.return_value = 1
    bounds = {"coordinates": [[[100.2, -1.0], [102.6, -1.0], [102.6, 1.4], [100.2, 1.4], [100.2, -1.0]]]}
    (ee.FeatureCollection.return_value.filter.return_value.filter.return_value
       .geometry.return_value.bounds.return_value.getInfo.return_value) = bounds
    return ee


def test_cli_run_with_fake_ee(tmp_path):
    ee = fake_ee_module()

    def fake_reduce(image, tile, proj_info):
        assert proj_info["crs"] == "EPSG:4326"
        return {0: 10.0, 15: 30.0, 15 + 16: 5.0}  # none / all four maps / all four in palm

    with mock.patch.dict(sys.modules, {"ee": ee}), \
         mock.patch("forestagree.compute.reduce_tile_ee", fake_reduce):
        run_study.main(["--project", "p", "--regions", "riau", "--no-preview",
                        "--out", str(tmp_path)])

    meta = json.loads((tmp_path / "metadata.json").read_text(encoding="utf-8"))
    assert [m["key"] for m in meta["maps"]] == ["gfc2020", "tmf", "worldcover", "hansen30"]
    assert meta["regions"][0]["tiles"] == 3 * 3
    totals = pd.read_csv(tmp_path / "map_totals.csv", encoding="utf-8")
    assert set(totals["forest_ha"]) == {9 * 35.0}
    assert set(totals["land_ha"]) == {9 * 45.0}
