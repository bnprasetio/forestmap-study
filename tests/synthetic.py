"""Synthetic pixels with known forest masks, to check the statistics against direct sums."""

import numpy as np
import pandas as pd

KEYS = ["gfc2020", "tmf", "worldcover", "hansen30"]


def synthetic_pixels(n=5000, seed=7):
    rng = np.random.default_rng(seed)
    base = rng.random(n) < 0.55
    px = pd.DataFrame({
        "region": np.where(rng.random(n) < 0.6, "Region A", "Region B"),
        "area_ha": rng.uniform(0.07, 0.09, n),  # about one 30 m pixel
        "stratum": rng.choice([0, 1, 2], n, p=[0.7, 0.2, 0.1]),
    })
    for i, key in enumerate(KEYS):
        flip = rng.random(n) < 0.05 + 0.04 * i
        px[key] = (base ^ flip).astype(int)
    return px


def to_groups(px):
    code = px["stratum"] * 2 ** len(KEYS)
    for i, key in enumerate(KEYS):
        code = code + px[key] * 2 ** i
    g = px.assign(code=code).groupby(["region", "code"], as_index=False)["area_ha"].sum()
    return g[["region", "code", "area_ha"]]
