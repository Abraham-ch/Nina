"""Limited coverage for free hosting: Peru, Chile and the Chilecito test case (NINA_LIMITED_COVERAGE=true).

The reduced package (scripts/build_lite.py) holds no data elsewhere, so a request outside it is rejected here:
answering it would show a place without data as a place without fire.
"""

import os
from functools import lru_cache

import shapely

COUNTRIES = ("Peru", "Chile")
CHILECITO = shapely.box(-67.75, -29.35, -67.05, -28.75)  # same polygon as CHILECITO in web/src/App.tsx
# A drawn border area may touch a neighbour because the country outlines are generalized.
MAX_OUTSIDE_SHARE = 0.02
MESSAGE = (
    "This free version only covers Peru, Chile and the Chilecito test case. Worldwide data is not available "
    "because of hosting costs. / Esta versión gratuita solo incluye Perú, Chile y el caso de prueba de Chilecito. "
    "Los datos mundiales no están disponibles por los costos de alojamiento."
)


def limited() -> bool:
    return os.getenv("NINA_LIMITED_COVERAGE", "false").lower() == "true"


@lru_cache(maxsize=2)
def _areas(path: str, modified: int):
    from .harmonized import country_shapes

    shapes = country_shapes(path, modified)
    allowed = shapely.union_all([shape for name, shape in shapes if name in COUNTRIES] + [CHILECITO])
    others = shapely.union_all([shape for name, shape in shapes if name not in COUNTRIES])
    return allowed, shapely.difference(others, CHILECITO)


def areas():
    """(covered area, rest of the world's land)."""
    from .harmonized import countries_path

    path = countries_path()
    return _areas(str(path), path.stat().st_mtime_ns)


def covers(country: str, geometry: dict | None) -> bool:
    """Whether the request can be answered. `country` is "world" for a free polygon."""
    if not limited() or country in COUNTRIES:
        return True
    if not geometry:
        return False
    allowed, others = areas()
    shape = shapely.make_valid(shapely.geometry.shape(geometry))
    return shape.intersects(allowed) and shape.intersection(others).area <= MAX_OUTSIDE_SHARE * shape.area
