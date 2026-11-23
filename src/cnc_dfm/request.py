"""ValidationRequest loading and context resolution: request field, then shop profile, then nothing (D-33)."""

from dataclasses import dataclass, field

from . import contracts

DEFAULT_OPTIONS = {
    "max_iterations": 3,
    "assumption_policy": "review",
    "fingerprint_grid_mm": 1.0,
    "binding_tolerance_mm": 0.5,
    "timeout_s": 120,
}
DEFAULT_APPROX_REL = 0.05


@dataclass
class Context:
    """Everything the evaluators may read besides the geometry. None means 'not given'."""

    material: dict  # class, detail, tags (list | None), hardness_hrc
    machine: dict  # name, config, setups, envelope_mm, kinematics
    tools: dict | None = None
    thread_series: list | None = None
    stock_sizes_mm: list | None = None
    blank_type: str | None = None
    approx_rel: float = DEFAULT_APPROX_REL
    overrides: list = field(default_factory=list)  # shop overrides first, then the request's
    inputs: dict = field(default_factory=dict)
    general_tolerance_mm: float | None = None
    general_form_tolerance_mm: float | None = None
    general_angle_tolerance_deg: float | None = None
    finish: dict | None = None
    production_volume: int | None = None
    critical_features: dict = field(default_factory=dict)  # cf_id -> critical feature
    options: dict = field(default_factory=lambda: dict(DEFAULT_OPTIONS))
    conversion_report: dict | None = None


def load(path) -> tuple[dict, Context]:
    req = contracts.load_validated(path, "validation_request")
    return req, resolve(req)


def resolve(req: dict) -> Context:
    ctx = req["context"]
    shop = contracts.load_validated(ctx["shop_profile"], "shop_profile") if ctx.get("shop_profile") else {}

    material = dict(ctx["material"])
    shop_mat = next((m for m in shop.get("materials", []) if m["name"] == material.get("detail")), None)
    if shop_mat and shop_mat["class"] != material["class"]:
        raise contracts.ContractError(
            f"material {material.get('detail')!r} is {material['class']} in the request but {shop_mat['class']} in the shop profile"
        )
    for key in ("tags", "hardness_hrc"):
        if material.get(key) is None:
            material[key] = (shop_mat or {}).get(key)

    machine = dict(ctx["machine"])
    if machine.get("name"):
        shop_machine = next((m for m in shop.get("machines", []) if m["name"] == machine["name"]), None)
        if shop_machine is None:
            raise contracts.ContractError(f"machine {machine['name']!r} is not in the shop profile")
        if machine.get("config") not in (None, shop_machine["config"]):
            raise contracts.ContractError(
                f"machine {machine['name']!r} is {shop_machine['config']}, not {machine['config']}"
            )
        for key in ("config", "setups", "envelope_mm", "kinematics"):
            if machine.get(key) is None:
                machine[key] = shop_machine.get(key)
    for key in ("name", "setups", "envelope_mm", "kinematics"):
        machine.setdefault(key, None)

    conversion = req["model"].get("conversion_report")
    return Context(
        material=material,
        machine=machine,
        tools=shop.get("tools"),
        thread_series=shop.get("thread_series"),
        stock_sizes_mm=shop.get("stock_sizes_mm"),
        blank_type=(ctx.get("blank") or {}).get("type") or shop.get("blank_type"),
        approx_rel=shop.get("evaluation", {}).get("approx_tolerance_rel", DEFAULT_APPROX_REL),
        overrides=list(shop.get("rule_overrides", [])) + list(ctx.get("rule_overrides", [])),
        inputs=ctx.get("inputs") or {},
        general_tolerance_mm=ctx.get("general_tolerance_mm"),
        general_form_tolerance_mm=ctx.get("general_form_tolerance_mm"),
        general_angle_tolerance_deg=ctx.get("general_angle_tolerance_deg"),
        finish=ctx.get("finish"),
        production_volume=ctx.get("production_volume"),
        critical_features={cf["id"]: cf for cf in req["critical_features"]},
        options={**DEFAULT_OPTIONS, **req.get("options", {})},
        conversion_report=contracts.load(conversion) if conversion else None,
    )
