import itertools

import pytest

from forestagree.compute import make_tiles, reduce_tiles, split_tile


def _area(t):
    return (t[2] - t[0]) * (t[3] - t[1])


def test_tiles_cover_bounds_without_overlap():
    bounds = (100.03, -1.17, 103.81, 2.92)
    tiles = make_tiles(bounds, 1.0)
    assert min(t[0] for t in tiles) <= bounds[0] and max(t[2] for t in tiles) >= bounds[2]
    assert min(t[1] for t in tiles) <= bounds[1] and max(t[3] for t in tiles) >= bounds[3]
    assert len(tiles) == 4 * 5
    for a, b in itertools.combinations(tiles, 2):
        ox = min(a[2], b[2]) - max(a[0], b[0])
        oy = min(a[3], b[3]) - max(a[1], b[1])
        assert ox <= 1e-9 or oy <= 1e-9


def test_tile_edges_fall_on_both_grids():
    # edges must be whole multiples of the 0.00025 deg (Hansen) and 0.0001 deg grids
    for tile in make_tiles((110.7, -3.6, 116.1, 0.8), 1.0):
        for sub in split_tile(split_tile(tile)[0]):
            for v in sub:
                assert abs(v / 0.00025 - round(v / 0.00025)) < 1e-6
                assert abs(v / 0.0001 - round(v / 0.0001)) < 1e-6


def test_split_tile_preserves_area():
    t = (100.0, 0.0, 101.0, 1.0)
    parts = split_tile(t)
    assert sum(_area(p) for p in parts) == pytest.approx(_area(t))


def test_reduce_tiles_sums_and_splits_on_timeout():
    calls = []

    def fake_reduce(tile):
        calls.append(tile)
        if _area(tile) > 0.5:  # whole tiles "time out", quarters succeed
            raise RuntimeError("Computation timed out.")
        return {0: 1.0, 5: _area(tile)}

    tiles = make_tiles((100.0, 0.0, 102.0, 1.0), 1.0)
    total = reduce_tiles(tiles, fake_reduce, workers=2, log=lambda m: None)
    assert total[0] == pytest.approx(8.0)  # 2 tiles x 4 quarters
    assert total[5] == pytest.approx(2.0)  # areas add back up to the full extent
    assert len(calls) == 2 + 8


def test_reduce_tiles_retries_rate_limits():
    state = {"n": 0}

    def flaky(tile):
        state["n"] += 1
        if state["n"] == 1:
            raise RuntimeError("Too many concurrent aggregations.")
        return {1: 2.0}

    total = reduce_tiles([(0.0, 0.0, 1.0, 1.0)], flaky, workers=1, pause_s=0, log=lambda m: None)
    assert total[1] == 2.0


def test_reduce_tiles_raises_other_errors():
    def broken(tile):
        raise RuntimeError("Image.load: Asset not found")

    with pytest.raises(RuntimeError, match="Asset not found"):
        reduce_tiles([(0.0, 0.0, 1.0, 1.0)], broken, workers=1, log=lambda m: None)
