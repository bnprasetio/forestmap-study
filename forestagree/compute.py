"""Sum pixel areas per code over a region, in tiles.

A whole province at 30 m is about 100 million pixels, which can exceed Earth Engine's
interactive time limit in one request. The region's bounding box is cut into tiles aligned to
whole multiples of the tile size; each tile is reduced separately and the sums are added.
Tile edges fall on pixel edges of both comparison grids (0.00025 and 0.0001 degrees), so no
pixel is counted twice. A tile that times out or runs out of memory is split into four and
retried; a tile hit by a rate limit is retried after a pause.
"""

import math
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Sequence, Tuple

from . import config as C

Tile = Tuple[float, float, float, float]  # lon_min, lat_min, lon_max, lat_max

SPLIT_MARKERS = ("timed out", "timeout", "memory", "too many pixels", "aggregations")
BACKOFF_MARKERS = ("too many concurrent", "rate limit", "quota", "429")


def make_tiles(bounds: Sequence[float], tile_deg: float = C.TILE_DEG) -> List[Tile]:
    """Tiles covering ``bounds``, aligned to multiples of ``tile_deg``, without overlap."""
    x0, y0, x1, y1 = bounds
    if x1 <= x0 or y1 <= y0:
        raise ValueError(f"Empty bounds: {bounds}")
    def snap_down(v):
        return round(math.floor(v / tile_deg) * tile_deg, 10)
    def snap_up(v):
        return round(math.ceil(v / tile_deg) * tile_deg, 10)
    xs, ys = snap_down(x0), snap_down(y0)
    xe, ye = snap_up(x1), snap_up(y1)
    nx = int(round((xe - xs) / tile_deg))
    ny = int(round((ye - ys) / tile_deg))
    tiles = []
    for j in range(ny):
        for i in range(nx):
            tiles.append((
                round(xs + i * tile_deg, 10), round(ys + j * tile_deg, 10),
                round(xs + (i + 1) * tile_deg, 10), round(ys + (j + 1) * tile_deg, 10),
            ))
    return tiles


def split_tile(tile: Tile) -> List[Tile]:
    x0, y0, x1, y1 = tile
    xm, ym = round((x0 + x1) / 2, 10), round((y0 + y1) / 2, 10)
    return [(x0, y0, xm, ym), (xm, y0, x1, ym), (x0, ym, xm, y1), (xm, ym, x1, y1)]


def _has(msg: str, markers) -> bool:
    low = msg.lower()
    return any(m in low for m in markers)


def reduce_tile_ee(image, tile: Tile, proj_info: dict) -> Dict[int, float]:
    """Area (ha) per code inside one tile, from Earth Engine."""
    import ee

    geom = ee.Geometry.Rectangle(list(tile), proj="EPSG:4326", geodesic=False)
    result = image.reduceRegion(
        reducer=ee.Reducer.sum().group(groupField=1, groupName="code"),
        geometry=geom,
        crs=proj_info["crs"],
        crsTransform=proj_info["transform"],
        maxPixels=C.MAX_PIXELS,
        tileScale=C.TILE_SCALE,
    ).getInfo()
    return {int(g["code"]): float(g["sum"]) for g in (result or {}).get("groups", [])}


def reduce_tiles(
    tiles: List[Tile],
    reduce_fn: Callable[[Tile], Dict[int, float]],
    workers: int = C.WORKERS,
    max_depth: int = C.MAX_SPLIT_DEPTH,
    retries: int = 3,
    pause_s: float = 20.0,
    log: Callable[[str], None] = print,
) -> Counter:
    """Run ``reduce_fn`` on every tile and add up the areas per code."""

    def run(tile: Tile, depth: int) -> Counter:
        for attempt in range(retries + 1):
            try:
                return Counter(reduce_fn(tile))
            except Exception as exc:  # Earth Engine raises ee.EEException
                msg = str(exc)
                if _has(msg, BACKOFF_MARKERS) and attempt < retries:
                    log(f"  rate limited on {tile}, retrying in {pause_s:.0f} s")
                    time.sleep(pause_s)
                    continue
                if _has(msg, SPLIT_MARKERS) and depth < max_depth:
                    log(f"  splitting {tile} ({msg[:60]})")
                    total = Counter()
                    for sub in split_tile(tile):
                        total.update(run(sub, depth + 1))
                    return total
                raise
        raise RuntimeError(f"Tile {tile} failed after {retries} retries")

    total: Counter = Counter()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for n, part in enumerate(pool.map(lambda t: run(t, 0), tiles), start=1):
            total.update(part)
            log(f"  tile {n}/{len(tiles)} done")
    return total
