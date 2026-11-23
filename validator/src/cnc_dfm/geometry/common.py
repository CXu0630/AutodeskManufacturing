"""Feature records shared by the recognizers."""

import hashlib
import json

from .brep import direction_value, r3, unit

EXACT_MM = 0.0  # analytic planes / cylinders are exact; output rounding (0.001 mm) is below any machining tolerance (D-46)


def feature(
    ftype,
    *,
    selectors,
    faces,
    point,
    axis=None,
    params=None,
    confidence="exact",
    uncertainty=EXACT_MM,
    recognizer,
    subtype=None,
    access=None,
):
    params = {k: v for k, v in (params or {}).items() if v is not None}
    return {
        "feature_id": None,  # set by finalize()
        "type": ftype,
        "subtype": subtype,
        "selectors": sorted(set(selectors) | {ftype}),
        "recognizer": recognizer,
        "location": {
            "point_mm": r3(point),
            "axis": [round(x, 6) + 0.0 for x in unit(axis)] if axis else None,
        },
        "parameters": {k: _round(v) for k, v in params.items()},
        "access_directions": access or [],
        "adjacent_feature_ids": [],
        "confidence": confidence,
        "uncertainty_mm": uncertainty,
        "critical_feature_id": None,
        "faces": sorted(set(faces)),
    }


def _round(v):
    if isinstance(v, float):
        return round(v, 3) + 0.0
    if isinstance(v, (list, tuple)):
        return [_round(x) for x in v]
    return v


def finalize(features):
    """Stable ids (type + hash of rounded geometry), deterministic order."""
    for f in features:
        key = json.dumps([f["type"], f["subtype"], f["location"], f["parameters"]], sort_keys=True)
        f["feature_id"] = f"{f['type']}-{hashlib.sha256(key.encode()).hexdigest()[:8]}"
    seen = {}
    # identical geometry twice (e.g. a symmetric pair at the same point) still needs unique ids
    for f in features:
        n = seen.get(f["feature_id"], 0)
        seen[f["feature_id"]] = n + 1
        if n:
            f["feature_id"] = f"{f['feature_id'][:-2]}{n:02x}"
    features.sort(key=lambda f: (f["type"], f["location"]["point_mm"], f["feature_id"]))
    return features


def access_of(faces, face_access):
    """Directions from which every face of a feature is reachable."""
    sets = [set(map(_key, face_access.get(i, []))) for i in faces]
    common = set.intersection(*sets) if sets else set()
    out = [d for d in face_access.get(faces[0], []) if _key(d) in common] if faces else []
    return [direction_value(d) if not isinstance(d, str) else d for d in out]


def _key(d):
    return d if isinstance(d, str) else tuple(round(x, 6) for x in d)
