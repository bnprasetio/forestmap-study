"""Agreement maps: PNG previews for the README and optional full-resolution GeoTIFF exports."""

import urllib.request
from pathlib import Path

import ee

from . import config as C

# Sequential blue ramp, light to dark: more maps agree on forest -> darker.
SEQUENTIAL_BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac",
                   "#0e3d7e"]


def ramp(n_maps: int):
    """n_maps + 1 colours, from 0 maps (lightest) to all maps (darkest)."""
    steps = SEQUENTIAL_BLUE
    if n_maps + 1 > len(steps):
        raise ValueError("Too many maps for the ramp")
    idx = [round(i * (len(steps) - 1) / n_maps) for i in range(n_maps + 1)]
    return [steps[i] for i in idx]


def agreement_preview(agreement, region, n_maps: int, path, dimensions: int = 1600) -> Path:
    """Save a PNG of the agreement count inside the region (transparent outside)."""
    inside = ee.Image().byte().paint(region, 1)
    img = agreement.updateMask(inside.eq(1)).updateMask(
        ee.Image(C.HANSEN_ID).select("datamask").eq(1))
    url = img.getThumbURL({
        "region": region.geometry().bounds(maxError=100),
        "dimensions": dimensions,
        "format": "png",
        "min": 0,
        "max": n_maps,
        "palette": [c.lstrip("#") for c in ramp(n_maps)],
    })
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=300) as resp:
        path.write_bytes(resp.read())
    return path


def export_geotiff(image, region, proj_info: dict, description: str, folder: str):
    """Start a Drive export of ``image`` on the comparison grid. Returns the task."""
    task = ee.batch.Export.image.toDrive(
        image=image.toInt16(),
        description=description,
        folder=folder,
        region=region.geometry().bounds(maxError=100),
        crs=proj_info["crs"],
        crsTransform=proj_info["transform"],
        maxPixels=C.MAX_PIXELS,
        fileFormat="GeoTIFF",
        formatOptions={"cloudOptimized": True},
    )
    task.start()
    return task
