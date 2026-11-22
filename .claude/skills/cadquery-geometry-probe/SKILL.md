---
name: cadquery-geometry-probe
description: Run and critically read the CadQuery geometry probe (features.json) for CNC DFM validation - holes, pockets, slots, walls, internal corners, floor fillets, edge breaks, tool access, critical-feature binding and unrecognized faces. Use when probing a model, when features.json looks wrong, when a critical feature fails to bind, or before trusting any geometry-based DFM result.
---

# Geometry probe: run it, then distrust it

`cnc-dfm probe --request REQUEST.yaml` runs the model in a separate process with a timeout, exports the solid and
measures it. Output: `runs/<request_id>/iter-<n>/features.json` (`schemas/feature_inventory.schema.json`).
The script is deterministic and fast (about 1 s per part), but it is a heuristic recognizer. **Its numbers are not
independent evidence**; the review skill cross-checks them by other means.

## What the file says

- `part`: bounding box, volume, solid count, face types, the minimum set of setups, part-level parameters, and
  `items` (presence of absence/presence check items; `null` = unknown).
- `recognized_selectors`: the feature kinds a recognizer looked for. A rule on a kind **not** listed is
  `not_evaluated` (never "absent").
- `features[]`: `type`, `selectors` (every ruleset feature name it answers to), `parameters` (ruleset names, mm and
  degrees), `access_directions`, `confidence` (`exact | heuristic | low`), `uncertainty_mm`, `critical_feature_id`,
  `faces` (indices for this run only; never use them as locators).
- `bindings[]`: per critical feature, `bound | ambiguous | not_found` with candidates.
- `unrecognized[]`: connected face regions no recognizer claimed.

## Read it critically: a checklist

1. **Count against the source.** Open the model file. If it cuts 6 holes, expect 6 `hole` features. More or fewer
   is a recognition problem, not a design fact. For converted models, a mismatch against the original may be a
   conversion loss (see the conversion report), which you report but never treat as a DFM finding.
2. **Bounding box.** `part.bbox_mm.size` must match the model's overall dimensions.
3. **Holes.** Diameter and depth should match the code (`hole(d, depth)`). Check `hole_type`: a blind hole reported
   `through` means the probe looked past the bottom (rare; flag it). A counterbore is **one** hole: `hole_diameter`
   is the drilled size and `hole_depth` the drilled section. `bottom_geometry: flat` on a `hole()` call is correct:
   CadQuery's `hole()` makes flat bottoms.
4. **Pockets and slots.** `pocket_depth` and `cavity_width` (the gap between opposing walls). A through-cut with no
   floor is not a pocket: its walls show up in `unrecognized[]` and its corners as `internal_vertical_corner`.
5. **Corners.** `corner_radius: 0` means a truly sharp concave edge. Common false positives the recognizer avoids,
   and you should re-check if counts look off:
   - an **outside** round is convex and must never be an internal corner;
   - the inside edge of an L-bracket, seen from the setup that cuts its floor, is a floor edge, not a corner;
   - a slot end is a half-cylinder and appears as a corner with radius = width / 2.
6. **Walls.** Thin material is found between any two opposing flat faces, whatever cuts made them, so walls appear
   in pairs for symmetric parts and between neighbouring pockets. Only flat faces are paired: thin material between
   a hole and a wall is `material_to_wall` on the hole, and thin material between two curved faces is **not measured**.
   `unsupported_wall` features are always `low` confidence (no support analysis), so W-02 is a review item.
7. **Edges.** `chamfer_45` needs both bridged faces at 45° ± 0.5°. A large tilted face is a draft
   (`part.items.non_functional_draft_or_taper`), not a chamfer.
8. **Access.** Visibility only: a face is reachable from a direction if every sample point on it sees out of the
   part. Tool diameter and holder are ignored. A face no allowed setup can see is `low` confidence (a T-slot or
   keyseat cutter may still reach it), so access rules on it become review items, not fails.
9. **Binding.** `ambiguous`: more than one feature of that type contains the locator point; ask the user for a
   `direction` or `selector`. `not_found`: the point is not inside any feature of that type within
   `options.binding_tolerance_mm`. Never re-bind by hand or pick a candidate yourself: every rule on that critical
   feature stays `not_evaluated` and it is a user item.

## What to do with `unrecognized[]`

Every region becomes a user item; never ignore one silently. For each, say what it probably is from the model
source (e.g. "through-slot walls", "hex flats", "turned diameter") and that rules on it were not checked. If a
region is large or sits where a rule matters (a thin web, a deep feature), say that explicitly.

## Failure modes

| Symptom | Meaning | Action |
| --- | --- | --- |
| Counts disagree with the source | Recognizer miss or false positive | Cross-check (review skill); report the discrepancy |
| A feature with `confidence: low` decides a `shall` result | Not trustworthy | It is already `review`; judge it with independent evidence |
| `solid_count > 1` | Separate bodies (e.g. modelled inserts) | T-07.2 review; say which bodies |
| Probe error | Model or export failed | Stop; report the error |

## Exit criteria

You have compared feature counts and key dimensions with the model source, listed every `unrecognized` region and
every non-`bound` binding as a user item, and noted any feature whose numbers you do not trust.
