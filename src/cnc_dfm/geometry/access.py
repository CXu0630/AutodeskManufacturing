"""Tool access by straight-line visibility: a face is reachable from direction d if every sample point on it
can see out of the part along d. Undercuts are faces reachable from no candidate direction.

ponytail: visibility ignores tool diameter and holder; T-slot / keyseat side access is not modelled, so undercut
features are low-confidence (review) rather than fails.
"""

from itertools import combinations

from .brep import PRINCIPAL, add, dot, principal_name, unit
from .common import feature

EPS_MM = 0.01


def candidate_directions(model, extra_axes=()):
    """Six principal directions, plus oblique hole axes / face normals (both senses) for indexed machines."""
    dirs = dict(PRINCIPAL)
    for a in extra_axes:
        if principal_name(a) is None:
            for s in (1, -1):
                v = tuple(s * x for x in unit(a))
                dirs.setdefault(tuple(round(x, 6) for x in v), v)
    return dirs


def face_access(model, directions):
    """face index -> [direction keys] it is reachable from."""
    out = {}
    for f in model.faces:
        samples = f.samples(3)
        ok = []
        for key, d in directions.items():
            if all(dot(n, d) >= -0.02 and model.ray_free(add(p, n, EPS_MM), d) for p, n in samples):
                ok.append(key)
        out[f.index] = ok
    return out


def min_setups(face_access, allowed):
    """Smallest set of allowed directions that reaches every reachable face (exact over <= 6 directions)."""
    reachable = {i: set(ds) & set(allowed) for i, ds in face_access.items()}
    need = [s for s in reachable.values() if s]
    for k in range(1, len(allowed) + 1):
        for combo in combinations(allowed, k):
            if all(s & set(combo) for s in need):
                return list(combo)
    return list(allowed)


def recognize(model, face_access, directions, allowed):
    """machined_surface per face (A-01, A-11) and undercut features for faces nothing can reach.

    A face no allowed setup can see, but some other direction can, may still be cut by a T-slot or keyseat cutter
    from an allowed setup: its confidence is low, so access rules on it are review, not fail.
    """
    feats, undercut_faces = [], []
    for f in model.faces:
        dirs = [d if isinstance(d, str) else list(d) for d in face_access[f.index]]
        seen_by_setup = any(isinstance(d, str) and d in allowed for d in face_access[f.index])
        feats.append(
            feature(
                "machined_surface",
                selectors=["machined_surface"],
                faces=[f.index],
                point=f.center,
                axis=f.normal if f.kind == "plane" else None,
                recognizer="access",
                access=dirs,
                confidence="heuristic" if seen_by_setup else "low",
            )
        )
        if not dirs:
            undercut_faces.append(f)
    for f in undercut_faces:
        feats.append(
            feature(
                "undercut",
                selectors=["undercut"],
                faces=[f.index],
                point=f.center,
                recognizer="access",
                access=[],
                confidence="low",
                uncertainty=EPS_MM,
            )
        )
    return feats
