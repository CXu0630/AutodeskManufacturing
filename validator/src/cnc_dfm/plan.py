"""Planned evaluation status of every ruleset statement (docs/coverage_plan.md). Read by the engine and by coverage."""

REVIEW_ONLY = {
    "E-02": "which edges must stay sharp is design intent",
    "E-03": "every fillet is tangent; whether a tangent blend is required is intent",
    "E-04": "no measurable definition of burr relief space",
    "P-03": "corner-relief (dog-bone) recognition is unreliable",
    "W-03": "manual: rigidity under clamping and cutting forces",
    "T-07.2": "an extra solid may or may not be a modelled insert",
    "A-07": "'large' mounting surface is undefined",
    "A-09": "parting lines, flash and welds are not in the solid",
    "A-10": "whether volume justifies a constant cross-section is judgment",
    "M-01.1": "manual: material machinability",
    "M-02": "manual: tight tolerances on thin plastic geometry",
}

BY_DESIGN = {
    "P-09": "needs the blank to tell machined from unmachined faces",
    "TX-01": "no text recognizer; B-rep text is not reliably distinguishable from pockets",
    "TX-02": "depends on TX-01 detecting text",
    "A-12": "tool, holder and fixture collision is toolpath-level (deferred in docs/system-proposal.md)",
    "S-02": "blank allowance is a property of the stock, not the solid (ruleset_issues R4)",
    "S-04": "finishing stock is a property of the process, not the solid (ruleset_issues R4)",
}

IMPLEMENT = {
    "F-01", "F-02.1", "F-02.2", "F-03", "F-04", "F-05", "F-06", "F-07", "F-08", "F-09", "F-10", "F-11",
    "E-01",
    "H-01", "H-02", "H-03.1", "H-03.2", "H-04", "H-05.1", "H-05.2", "H-06.1", "H-06.2", "H-07.1", "H-07.2",
    "H-08", "H-09", "H-10.1", "H-10.2", "H-11", "H-12",
    "P-01.1", "P-01.2", "P-02", "P-04", "P-06", "P-07.1", "P-07.2", "P-07.3", "P-08",
    "W-01.1", "W-01.2", "W-01.3", "W-02",
    "T-01.1", "T-01.2", "T-02.1", "T-02.2", "T-03", "T-04", "T-05", "T-06", "T-07.1",
    "U-01", "U-02", "U-03", "U-04",
    "A-01", "A-02", "A-03", "A-04", "A-05", "A-06", "A-08", "A-11",
    "S-01", "S-03",
    "TOL-01.1", "TOL-01.2", "TOL-02.1", "TOL-02.2", "TOL-03", "TOL-04", "TOL-05", "TOL-06", "TOL-07",
    "M-01.2",
}  # fmt: skip


def status(rule_id: str) -> str | None:
    if rule_id in REVIEW_ONLY:
        return "review-only"
    if rule_id in BY_DESIGN:
        return "not_evaluated_by_design"
    if rule_id in IMPLEMENT:
        return "implement"
    return None
