"""Earth Engine layers: one binary 2020 forest mask per map, the oil palm stratum and the
combined code image that is summed per region.

Each forest map is turned into a 0/1 image on its own grid first. ``to_grid`` then puts it on
the common comparison grid (see config). ``code_image`` packs every map's 0/1 value and the
oil palm stratum into one integer per pixel, so a single grouped area sum gives every
combination of maps and strata at once. All statistics are then computed locally from those
sums (``forestagree.stats``), which keeps the Earth Engine side small and the maths testable.
"""

from dataclasses import dataclass, field
from typing import Callable, List, Optional

import ee

from . import config as C


@dataclass
class ForestMap:
    key: str                # used in tables and file names
    label: str              # used in figures
    native: str             # "10m", "30m" or "vector"
    definition: str         # one line, written to the run metadata
    build: Callable[[], "ee.Image"] = field(repr=False)


def _mosaic(collection_id: str, band: str) -> "ee.Image":
    """Mosaic a tiled collection and keep the tiles' own projection.

    A plain mosaic has a 1-degree default projection, which would break the aggregation to
    the comparison grid, so the first tile's projection is set back on it.
    """
    col = ee.ImageCollection(collection_id).select(band)
    return col.mosaic().setDefaultProjection(col.first().projection())


def gfc2020() -> "ee.Image":
    return ee.Image(C.GFC2020_ID).select("Map").eq(1).unmask(0).rename("forest")


def tmf() -> "ee.Image":
    dec = _mosaic(C.TMF_ID, f"Dec{C.BASELINE_YEAR}")
    ones = [1] * len(C.TMF_FOREST_CLASSES)
    return dec.remap(C.TMF_FOREST_CLASSES, ones, 0).unmask(0).rename("forest")


def worldcover() -> "ee.Image":
    lc = ee.ImageCollection(C.WORLDCOVER_ID).first().select("Map")
    ones = [1] * len(C.WORLDCOVER_FOREST_CLASSES)
    return lc.remap(C.WORLDCOVER_FOREST_CLASSES, ones, 0).unmask(0).rename("forest")


def hansen(threshold: int) -> "ee.Image":
    h = ee.Image(C.HANSEN_ID)
    last_code = C.BASELINE_YEAR - 2000  # lossyear 1..20 = 2001..2020
    lossyear = h.select("lossyear").unmask(0)
    lost_by_2020 = lossyear.gte(1).And(lossyear.lte(last_code))
    return (
        h.select("treecover2000").gte(threshold).And(lost_by_2020.Not()).unmask(0).rename("forest")
    )


def klhk(asset_id: str, field_name: Optional[str], include_planted: bool) -> "ee.Image":
    """National land cover 2020 from an asset the user uploaded (image or polygons)."""
    classes = list(C.KLHK_NATURAL_FOREST_CLASSES)
    if include_planted:
        classes += C.KLHK_PLANTED_FOREST_CLASSES
    asset_type = ee.data.getAsset(asset_id)["type"]
    if asset_type == "TABLE":
        if not field_name:
            raise ValueError("--klhk-asset is a table: pass --klhk-field with its class column.")
        fc = ee.FeatureCollection(asset_id).filter(ee.Filter.notNull([field_name]))
        lc = fc.reduceToImage([field_name], ee.Reducer.first())
    else:
        img = ee.Image(asset_id)
        lc = img.select(field_name) if field_name else img.select(0)
    return lc.remap(classes, [1] * len(classes), 0).unmask(0).rename("forest")


def build_maps(
    hansen_thresholds: List[int],
    klhk_asset: Optional[str] = None,
    klhk_field: Optional[str] = None,
    klhk_include_planted: bool = True,
) -> List[ForestMap]:
    maps = [
        ForestMap("gfc2020", "JRC GFC2020", "10m",
                  "JRC GFC2020 V4, Map == 1", gfc2020),
        ForestMap("tmf", "JRC TMF", "30m",
                  f"JRC TMF Dec{C.BASELINE_YEAR} in {C.TMF_FOREST_CLASSES} (undisturbed or degraded)",
                  tmf),
        ForestMap("worldcover", "ESA WorldCover", "10m",
                  f"ESA WorldCover 2020 Map in {C.WORLDCOVER_FOREST_CLASSES} (tree cover, mangroves)",
                  worldcover),
    ]
    for t in hansen_thresholds:
        maps.append(ForestMap(
            f"hansen{t}", f"Hansen GFC ≥{t}%", "30m",
            f"Hansen treecover2000 >= {t}% and no loss 2001-{C.BASELINE_YEAR}",
            lambda t=t: hansen(t),
        ))
    if klhk_asset:
        what = "natural + planted forest" if klhk_include_planted else "natural forest"
        maps.append(ForestMap(
            "klhk", "KLHK land cover", "vector",
            f"Ministry of Forestry land cover 2020, {what} classes, asset {klhk_asset}",
            lambda: klhk(klhk_asset, klhk_field, klhk_include_planted),
        ))
    if len(maps) > 7:
        raise ValueError("At most 7 forest maps can be packed into one code image.")
    return maps


def oil_palm_stratum() -> "ee.Image":
    """0 not oil palm, 1 industrial, 2 smallholder; palm planted after 2020 counts as 0."""
    cls = _mosaic(C.OIL_PALM_ID, "classification").unmask(0)
    planted = _mosaic(C.OIL_PALM_ID, "planting_year").unmask(9999)
    return cls.where(planted.gt(C.BASELINE_YEAR), 0).rename("stratum")


def land_mask() -> "ee.Image":
    """Hansen datamask == 1: mapped land. Permanent water and no-data pixels are left out."""
    return ee.Image(C.HANSEN_ID).select("datamask").eq(1)


def target_projection(scale_m: int) -> "ee.Projection":
    if scale_m == 30:
        return ee.Image(C.HANSEN_ID).select("treecover2000").projection()
    if scale_m == 10:
        return ee.Image(C.GFC2020_ID).select("Map").projection()
    raise ValueError("scale must be 30 (Hansen/TMF grid) or 10 (GFC2020 grid)")


def to_grid(mask: "ee.Image", native: str, proj: "ee.Projection", scale_m: int) -> "ee.Image":
    """Put a 0/1 mask on the comparison grid.

    At 30 m, 10 m maps become the share of forest pixels in each cell, and a cell counts as
    forest when that share is at least AGGREGATION_FOREST_FRACTION. Everything else is
    sampled with nearest neighbour when the reduction asks for the target grid.
    """
    if scale_m == 30 and native == "10m":
        share = mask.reduceResolution(ee.Reducer.mean(), maxPixels=64).reproject(proj)
        return share.gte(C.AGGREGATION_FOREST_FRACTION)
    return mask


def stratum_to_grid(stratum: "ee.Image", proj: "ee.Projection", scale_m: int) -> "ee.Image":
    if scale_m == 30:
        return stratum.reduceResolution(ee.Reducer.mode(), maxPixels=64).reproject(proj)
    return stratum


def gridded_masks(maps: List[ForestMap], proj, scale_m: int) -> List["ee.Image"]:
    return [to_grid(m.build(), m.native, proj, scale_m).toByte() for m in maps]


def code_image(maps: List[ForestMap], proj, scale_m: int) -> "ee.Image":
    """Integer per pixel: bit i set when map i says forest; stratum * 2**len(maps) on top."""
    code = ee.Image.constant(0).toInt16()
    for i, mask in enumerate(gridded_masks(maps, proj, scale_m)):
        code = code.add(mask.toInt16().leftShift(i))
    stratum = stratum_to_grid(oil_palm_stratum(), proj, scale_m).toInt16()
    return code.add(stratum.multiply(2 ** len(maps))).rename("code")


def agreement_image(maps: List[ForestMap], proj=None, scale_m: int = 30,
                    on_grid: bool = True) -> "ee.Image":
    """Number of maps that call the pixel forest (0..len(maps)).

    ``on_grid=False`` skips the aggregation to the comparison grid. Use it for small preview
    images, so Earth Engine can draw from its image pyramids instead of computing every
    30 m cell of a province; the statistics always use ``on_grid=True``.
    """
    masks = (gridded_masks(maps, proj, scale_m) if on_grid
             else [m.build().toByte() for m in maps])
    count = ee.Image.constant(0).toByte()
    for mask in masks:
        count = count.add(mask)
    return count.rename("n_forest")


# --- Regions ---------------------------------------------------------------------------------

def region_from_boundaries(region_key: str) -> "ee.FeatureCollection":
    spec = C.REGIONS[region_key]
    country = ee.FeatureCollection(C.BOUNDARIES_ID).filter(
        ee.Filter.eq(C.BOUNDARIES_COUNTRY_FIELD, C.BOUNDARIES_COUNTRY))
    fc = country.filter(ee.Filter.inList(C.BOUNDARIES_NAME_FIELD, spec["names"]))
    if fc.size().getInfo() == 0:
        names = sorted(country.aggregate_array(C.BOUNDARIES_NAME_FIELD).getInfo())
        raise ValueError(
            f"No boundary named {spec['names']} in {C.BOUNDARIES_ID}. "
            f"Available names: {names}. Add the right spelling to config.REGIONS."
        )
    return fc


def region_from_geojson(geojson: dict) -> "ee.FeatureCollection":
    return ee.FeatureCollection(geojson)


def region_bounds(fc: "ee.FeatureCollection"):
    """(lon_min, lat_min, lon_max, lat_max) of a region."""
    ring = fc.geometry().bounds(maxError=100).getInfo()["coordinates"][0]
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return min(xs), min(ys), max(xs), max(ys)


def area_image(maps: List[ForestMap], region: "ee.FeatureCollection", proj, scale_m: int):
    """Two bands, area (ha) and code, masked to mapped land inside the region."""
    inside = ee.Image().byte().paint(region, 1)
    return (
        ee.Image.pixelArea().divide(1e4).rename("area")
        .addBands(code_image(maps, proj, scale_m))
        .updateMask(land_mask().And(inside.eq(1)))
    )
