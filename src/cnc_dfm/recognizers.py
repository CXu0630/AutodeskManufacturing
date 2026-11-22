"""What each geometry recognizer produces. Data only (no CadQuery import), so coverage can read it anywhere.

Each entry: selectors it recognizes, parameters it measures, and absence/presence items it decides.
Phase 3 adds an entry when a recognizer is built and tested.
"""

RECOGNIZERS: dict[str, dict[str, set[str]]] = {}


def produced(key: str) -> set[str]:
    return set().union(*(r.get(key, set()) for r in RECOGNIZERS.values()))
