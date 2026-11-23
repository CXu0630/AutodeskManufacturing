"""What each geometry recognizer produces. Data only (no CadQuery import), so coverage can read it anywhere.

Each entry: selectors it recognizes, parameters it measures, and absence/presence items it decides. Keep in step
with src/cnc_dfm/geometry/ (tests/test_geometry.py checks the probe output against this table).
"""

RECOGNIZERS: dict[str, dict[str, set[str]]] = {
    "part_summary": {
        "parameters": {"bounding_box", "overall_dimensions", "setup_count", "distinct_corner_radius_count",
                       "distinct_hole_diameter_count", "min_concave_radius_or_gap"},
        "items": {"insert_body_in_model", "non_functional_freeform_surface", "non_functional_draft_or_taper",
                  "hole_cavity_intersection", "parallel_clamping_faces"},
    },
    "hole": {
        "selectors": {"hole", "drilled_hole", "blind_hole", "blind_drilled_hole", "partial_hole", "hole_on_curved_face",
                      "hole_or_pocket_near_wall", "machined_feature"},
        "parameters": {"hole_diameter", "hole_depth", "hole_type", "bottom_geometry", "entry_face_type",
                       "axis_to_entry_exit_normal_angle", "material_to_wall", "plane_normal_alignment",
                       "hole_area_inside_material", "hole_area"},
    },
    "wall": {"selectors": {"wall", "unsupported_wall"}, "parameters": {"wall_thickness", "wall_height"}},
    "pocket": {
        "selectors": {"pocket", "cavity", "deep_cavity", "milled_feature", "machined_feature", "end_milled_slot",
                      "slot_or_keyway", "opposing_pocket_walls", "hole_or_pocket_near_wall"},
        "parameters": {"pocket_depth", "cavity_depth", "cavity_width", "feature_depth", "slot_depth", "gap",
                       "min_gap_between_features", "min_concave_radius_or_gap", "width_profile", "end_geometry",
                       "material_to_wall", "plane_normal_alignment"},
    },
    "access": {"selectors": {"machined_surface", "undercut"}, "parameters": {"access_directions"}},
    "internal_corner": {"selectors": {"internal_vertical_corner"}, "parameters": {"corner_radius", "pocket_depth"}},
    "floor_fillet": {
        "selectors": {"floor_fillet", "bottom_fillet"},
        "parameters": {"floor_fillet_radius", "wall_floor_angle", "corner_radius"},
    },
    "outside_edge": {"selectors": {"outside_edge"}, "parameters": {"edge_break_type"}},
}  # fmt: skip


def produced(key: str) -> set[str]:
    return set().union(*(r.get(key, set()) for r in RECOGNIZERS.values()))
