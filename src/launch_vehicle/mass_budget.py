"""Bottom-up component masses via statistical mass-estimating relationships (MERs).

Each component has exactly one source of truth here. In 'aggregate_s' structure mode none of these are used
(the aggregate inert mass replaces them) so nothing is counted twice. MER sources (printed page numbers):
Table 8.8 (p.495) structures/avionics/wiring/PAF; Table 8.9 (p.495) engines & gimbals; Table 8.6/8.7 tanks (pp.494-495).
MERs are statistical fits and are meaningful to ~3 significant digits at best (Edberg & Costa p.493).
"""
from __future__ import annotations
import math
from . import propulsion as prop
from .geometry import segment_area, cone_area, cylinder_area


def avionics_mass_by_stage(spec) -> dict:
    m = spec.mer
    N = len(spec.stages)
    total = m["avionics_large_kg"] if spec.payload_mass_kg > m["avionics_payload_threshold_kg"] else m["avionics_small_kg"]
    out = {}
    for st in spec.stages:
        if st.avionics_kg_override is not None:
            out[st.index] = st.avionics_kg_override
        elif N == 1:
            out[st.index] = total
        elif st.index == N:
            out[st.index] = m["avionics_upper_share"] * total
        else:
            out[st.index] = (1.0 - m["avionics_upper_share"]) * total / (N - 1)
    return out


def paf_mass(spec) -> float:
    """Payload attach fitting / launch vehicle adapter.

    'mer'      : Table 8.8 item 4, m = 0.0755 m_PL + 50 kg.
    'fraction' : m = k m_PL (k = 0.15). The 1st-edition errata (p.443) adds to Table 8.8 item 3:
                 "Use m_PAF = 0.15 m_PL for smaller payloads", because the +50 kg constant of the MER does not
                 scale down (it is 33 % of a 150 kg payload). Table 8.8 item 5 of the 2nd edition uses the same
                 0.15 m_PL for payload mounts below 20 kg.
    'auto'     : the fraction form below the small-launcher payload threshold, the MER above it.
    """
    method = spec.paf_method
    if method == "user":
        # 'Mass I give': mission.payload_adapter_mass_kg. Under any other method that input is not read (2026-12-25:
        # it had been an override beside the method, in another tab)
        return float(spec.paf_mass_override_kg)
    m, pl = spec.mer, spec.payload_mass_kg
    mer_val = m["paf_a"] * pl + m["paf_b"]
    frac_val = m["paf_small_payload_fraction"] * pl
    if method == "mer":
        return mer_val
    if method == "fraction":
        return frac_val
    if method == "auto":
        # <= so a payload exactly at the threshold is on the same side as for the avionics, whose large value needs
        # MORE than it (review round 56, N2)
        return frac_val if pl <= m["paf_fraction_payload_threshold_kg"] else mer_val
    raise ValueError(f"unknown payload-adapter method '{method}' (use mer, fraction, auto or user)")


def fairing_mass(spec, fairing_segs: list) -> float:
    f = spec.fairing
    if f.mass_override_kg is not None:
        return f.mass_override_kg
    k = spec.mer["composite_fairing_kg_m2"] if f.material == "composite" else spec.mer["unpressurized_kg_m2"]
    return k * sum(segment_area(s) for s in fairing_segs)


def solid_stage_components(spec, stage, case, layout, avionics_kg, wiring_kg) -> dict:
    """Bottom-up components of a SERIAL SOLID stage (Edberg & Costa Sec. 8.5, p.490).

    The casing MER (Eq. 8:18) already contains the internal insulation, the nozzle, the thrust structure and the
    TVC, so no engine, thrust-structure, gimbal, feed-system or pressurant mass may be added here. Forward and aft
    skirts and the interstage are ordinary unpressurised structure (Table 8.8 line 1).
    """
    m = spec.mer
    sf = stage.structure_mass_factor
    if getattr(case, "stage_level_inert", False):
        # A published stage-level relation already contains the skirts, interstage, avionics and wiring.
        # Adding the bottom-up components on top would count them twice, so the build-up stops here. The
        # structure_mass_factor still applies: it is the user's composite credit, not part of the relation.
        c = {f"Solid stage inert ({case.mass_method})": sf * case.mass_tank_kg}
        # ...but not a cone up to a wider fairing kept on the stage (fairing.boattail: stage): the published stage
        # carried no such cone, so its relation cannot hold one. It was dropped here until the third review
        # (review/REVIEW_3.md B1, 2026-12-24) found the vehicle 0.4-5.7 % light in 6 of 6 pairs
        for seg in layout:
            if seg.kind == "fwd_adapter":
                c["Forward adapter cone"] = m["unpressurized_kg_m2"] * sf * segment_area(seg)
        return c
    c = {"Motor casing (incl. insulation, nozzle, thrust structure, TVC)": sf * case.mass_tank_kg}
    k = m["unpressurized_kg_m2"] * sf
    names = {"aft_skirt": "Aft skirt", "fwd_skirt": "Forward skirt", "interstage": "Interstage",
             "fwd_adapter": "Forward adapter cone"}
    for seg in layout:
        if seg.kind in names:
            c[names[seg.kind]] = k * segment_area(seg)
    c["Avionics"] = avionics_kg
    c["Wiring"] = wiring_kg
    if stage.motor.tvc_mass_kg:
        c["TVC actuators (user, outside the casing MER)"] = stage.motor.tvc_mass_kg
    if stage.motor.igniter_mass_kg:
        c["Igniter (user, outside the casing MER)"] = stage.motor.igniter_mass_kg
    if stage.separation_hw_kg:
        c["Separation hardware"] = stage.separation_hw_kg
    if stage.other_mass_kg:
        c["Other equipment"] = stage.other_mass_kg
    blend = getattr(case, "blend", None)
    if blend:
        # the in_range hand-over band: this build-up at its share, Kibbey's whole stage at the rest
        w, whole = blend
        c = {name: w * v for name, v in c.items()}
        c["Whole-stage relation share (Kibbey nominal, in-range hand-over)"] = (1.0 - w) * sf * whole
    return c


#: a liquid strap-on's tanks, bottom to top, when the stage it is strapped to has no tank order of its own: the
#: oxidiser forward, as on Soyuz's strap-ons. The booster has no tank-order input, and its mass does not depend on it
BOOSTER_TANK_ORDER = ("fuel", "oxidizer")


def booster_fits(spec, diameter_m: float, m_load: float) -> bool:
    """Whether a strap-on booster of this diameter holds this propellant load: its casing (solid) or its skin and its two
    tanks (liquid). The load and width fixes are checked with it: worked out from the casing alone, a liquid booster's
    were refused next by its tanks (review/REVIEW_27.md F2, F3)."""
    import copy
    from . import solid_motor as sm
    from .tank_sizing import InfeasibleGeometry
    b = spec.boosters
    if not (diameter_m and diameter_m > 0 and m_load > 0):
        return False
    m_loaded = m_load * (1.0 + b.residual_fraction)
    if b.kind == "solid":
        rho, pname = spec.solid_propellants[b.propellant].density_kg_m3, b.propellant
    else:
        po, pf = spec.propellants[b.oxidizer], spec.propellants[b.fuel]
        m_ox = m_loaded * b.of_ratio / (1.0 + b.of_ratio)
        rho, pname = m_loaded / (m_ox / po.density_kg_m3 + (m_loaded - m_ox) / pf.density_kg_m3), f"{b.oxidizer}/{b.fuel}"
    from . import tank_sizing as ts
    s = copy.copy(spec)
    s.boosters = copy.copy(b)
    s.boosters.diameter_m = diameter_m
    # Checked as the converged design is, with no tolerance: inside the sizing loop a too-wide tank is let through
    # (tank_sizing.tolerate_oversized_tanks), and every load "fitted" there, so none was narrowed (review/REVIEW_28.md F2)
    prev = ts.oversized_tanks_tolerated()
    ts._tolerance.allow = False
    try:
        case = sm.size_motor_case(diameter_m, m_loaded, rho, b.dome_AR, b.wall_t_assumed_m, b.casing_volume_factor, pname)
        if b.kind != "solid":
            _liquid_booster_stack(s, case, m_loaded, b.casing_volume_factor)
    except InfeasibleGeometry:
        return False
    finally:
        ts._tolerance.allow = prev
    return True


def fitting_diameter(spec, m_load: float, start_m: float | None = None) -> float | None:
    """The widest booster, in centimetres, at or below `start_m` (else the design's diameter) that holds `m_load`; None if
    none down to a tenth of it does. Steps of 5 % (ASSUMED)."""
    D = float(start_m or spec.boosters.diameter_m or 0.0)
    for _ in range(45):
        d = math.floor(D * 100.0) / 100.0
        if d <= 0:
            return None
        if booster_fits(spec, d, m_load):
            return d
        D *= 0.95
    return None


def fitting_load(spec, m_from: float, diameter_m: float | None = None) -> float | None:
    """The least propellant load per booster, to 10 kg, from `m_from` up in steps of 10 % (ASSUMED), that a booster of
    this diameter holds with a barrel between its domes; None past a hundred times `m_from`."""
    D = float(diameter_m or spec.boosters.diameter_m)
    m = max(float(m_from), 10.0)
    for _ in range(50):
        v = float(math.ceil(m / 10.0) * 10.0)
        if booster_fits(spec, D, v):
            return v
        m *= 1.1
    return None


def fit_load_fix(spec, opt: dict) -> dict:
    """A fix that sets the booster's propellant load, made to build: when the booster at its width cannot hold the new load,
    it narrows the booster too (to the widest that holds it), or the fix says it was not checked."""
    v = opt.get("value") if opt.get("path") == "boosters.propellant_mass_each_kg" else None
    if spec.boosters is None or not v:
        return opt
    try:
        if booster_fits(spec, spec.boosters.diameter_m, v):
            return opt
        m0 = float(spec.boosters.prop_mass_each_kg or v)
        D = fitting_diameter(spec, v, start_m=spec.boosters.diameter_m * (v / m0) ** (1.0 / 3.0) if m0 > 0 else None)
    except (KeyError, AttributeError, ValueError, TypeError):
        return opt
    if D is None:
        return dict(opt, note=(opt.get("note", "") + "; " if opt.get("note") else "")
                    + f"the booster at {spec.boosters.diameter_m:.2f} m is then too wide for its domes: narrow it too")
    out = {k: x for k, x in opt.items() if k not in ("path", "value")}
    out.update(label=f"{opt['label']}, on {D:.2f} m boosters",
               set={"boosters.propellant_mass_each_kg": v, "boosters.diameter_m": D},
               note=(opt.get("note", "") + "; " if opt.get("note") else "")
               + f"narrowed from {spec.boosters.diameter_m:.2f} m, the widest booster whose domes still leave it a barrel")
    return out


def _liquid_booster_stack(spec, case, m_loaded, vf):
    """A liquid strap-on built as its core is: a fuel tank and an oxidiser tank, in the core stage's order (else
    BOOSTER_TANK_ORDER), each with its own
    domes at the booster's diameter and holding `vf` (the casing volume factor: room for ullage) times its propellant's
    volume, with an intertank between them and skirts at each end in the proportions of the stage it is strapped to
    (assumed: Delta IV's and Falcon Heavy's boosters ARE their core stage). Asked for 2026-12-23: the booster was one
    casing at a bulk density. The casing `case` becomes the skin over the stack - the same outside diameter, its
    length the stack's - so the drag, the outline and the CAD read it as before; `case.stack` holds the tanks, each
    with `dz`, its bottom above the skin's bottom."""
    from .tank_sizing import size_tank_stack, InfeasibleGeometry
    b = spec.boosters
    po, pf = spec.propellants[b.oxidizer], spec.propellants[b.fuel]
    m_ox = m_loaded * b.of_ratio / (1.0 + b.of_ratio)
    liq = {"oxidizer": (b.oxidizer, m_ox, m_ox / po.density_kg_m3),
           "fuel": (b.fuel, m_loaded - m_ox, (m_loaded - m_ox) / pf.density_kg_m3)}
    core = spec.stages[b.attach_stage - 1]
    # in the order of the stage it is strapped to: Delta IV's and Falcon Heavy's side boosters are their core stage
    order = list(getattr(getattr(core, "tank", None), "order_bottom_to_top", None) or BOOSTER_TANK_ORDER)
    if sorted(order) != ["fuel", "oxidizer"]:
        order = list(BOOSTER_TANK_ORDER)
    try:
        tanks = size_tank_stack(b.diameter_m, [{"role": r, "propellant": liq[r][0], "V_int": vf * liq[r][2],
                                               "V_liquid": liq[r][2], "m_liquid": liq[r][1]} for r in order],
                                b.dome_AR, {r: b.wall_t_assumed_m for r in order}, "separate")
    except InfeasibleGeometry as ex:
        # The tank sizer names a stage's leaves (`tank.diameter_m`); a strap-on's tanks are as wide as the strap-on, and
        # its domes are the booster's, so the ways out are the booster's own fields (a bare path failed the one-click
        # fix with "KeyError: 'tank'", found by tests/test_strap_ons.py 2026-12-23)
        to = {"tank.diameter_m": ("boosters.diameter_m", "Narrow the strap-ons to"),
              "tank.dome_aspect_ratio": ("boosters.dome_aspect_ratio", None)}
        opts = []
        for o in getattr(ex, "options", None) or []:
            p = o.get("path")
            if p in to:
                path, lab = to[p]
                o = dict(o, path=path, label=(f"{lab} {o['value']:.2f} m" if lab else o.get("label")))
                if lab:
                    # it spoke of a stage and its envelope (review/REVIEW_29.md R4)
                    o["note"] = "the widest booster whose domes still leave a barrel between them"
            elif p:
                continue
            elif str(o.get("label", "")).startswith("Give the stage more propellant"):
                # a booster's load is typed, not worked out from a delta-v split (review/REVIEW_28.md R4); the load
                # that fills the tank was offered and refused next (twice the load: the core no longer outlasts it)
                continue
            opts.append(o)
        ex.options = opts
        ex.field = next((o["path"] for o in opts if o.get("path")), "boosters.diameter_m")
        msg = str(ex).replace("Either set this stage's tank.diameter_m below that - a stage whose tanks do not fill its "
                              "envelope is normal, and several real upper stages are built that way - or flatten the "
                              "domes by raising tank.dome_aspect_ratio, or give the stage more propellant",
                              "Either make the booster narrower (boosters.diameter_m), or flatten its domes "
                              "(boosters.dome_aspect_ratio)")
        ex.args = (f"strap-on booster '{b.name}': a tank: " + msg,)
        raise
    D = b.diameter_m
    aft, inter, fwd = (getattr(core, k, f) * D for k, f in (("aft_skirt_over_D", 0.3), ("intertank_over_D", 0.3),
                                                          ("fwd_skirt_over_D", 0.3)))
    stack, z = [], aft
    for k, t in enumerate(tanks):
        if k:
            z += inter
        stack.append({"dz": z, "tank": t})
        z += t.L_ext
    L = z + fwd
    case.stack = stack
    case.skirts_m = {"aft": aft, "intertank": inter, "forward": fwd}
    # the skin: a cylinder the stack's length (its "domes" are the skirts' flat ends, so h_dome is kept for the shell
    # integrals of mass_properties and the barrel takes the rest)
    case.h_cyl = max(L - 2.0 * (case.h_dome + case.t_wall), 0.0)
    case.L_int = L - 2.0 * case.t_wall
    case.L_ext = L


#: rounds to settle a landing booster's descent propellant with its inert mass (each a few percent of the last change)
DESCENT_ROUNDS = 40


def build_booster(spec):
    """Size one strap-on booster and return (BoosterResult, BoosterGroup list ordered by ignition).

    Solid boosters use Edberg & Costa's SRM relations (Eqs. 8:18/8:23/8:24). Liquid boosters are sized geometrically
    from the propellant volumes (an equivalent bulk density) and need a user inert mass or mass fraction, because
    Edberg & Costa give no MER for a complete liquid booster.
    """
    from . import solid_motor as sm, propulsion as prop, solid_inert as si
    from .boosters import BoosterGroup
    from .geometry import cone_area
    from .tank_sizing import InfeasibleGeometry
    from .units import G0
    from . import recovery
    b = spec.boosters
    m_load = b.prop_mass_each_kg
    m_res = b.residual_fraction * m_load
    # a booster that lands keeps its descent propellant out of its load, unburned, and drops it with itself, as Falcon Heavy's
    # side boosters do: the tanks are the same, the booster burns less on the way up (for a shorter time, at the same thrust)
    # and is dropped slower. The descent propellant follows the landed mass, so the two are settled together
    a_d, b_d, c_d = recovery.booster_shares(b)
    m_desc = 0.0
    for _round in range(DESCENT_ROUNDS):
        m_loaded = m_load + m_res
        if b.kind == "solid":
            ps = spec.solid_propellants[b.propellant]
            rho, vf = ps.density_kg_m3, b.casing_volume_factor
            pname = b.propellant
        else:
            po, pf = spec.propellants[b.oxidizer], spec.propellants[b.fuel]
            m_ox = m_loaded * b.of_ratio / (1.0 + b.of_ratio)
            vol = m_ox / po.density_kg_m3 + (m_loaded - m_ox) / pf.density_kg_m3
            rho, vf = m_loaded / vol, b.casing_volume_factor
            pname = f"{b.oxidizer}/{b.fuel}"
        try:
            case = sm.size_motor_case(b.diameter_m, m_loaded, rho, b.dome_AR, b.wall_t_assumed_m, vf, pname)
        except InfeasibleGeometry as ex:
            # The casing sizer names its way out as a bare leaf - `diameter_m` - because it knows the geometry
            # and not what owns it. `solid_motor.size_solid_stage` completes those into `stages[N].…` for a
            # serial stage; nothing completed them for a BOOSTER, so the GUI was handed a path that resolves to
            # nothing and the one-click fix failed with "unknown parameter path 'diameter_m'". Only reachable
            # since boosters could be fitted from the browser, which is how it was found.
            for opt in getattr(ex, "options", ()):
                if opt.get("path") and not opt["path"].startswith("boosters."):
                    opt["path"] = f"boosters.{opt['path']}"
            # a booster's own words and its own input: "this stage", and a propellant "that follows from the split",
            # which for a booster is typed (review/REVIEW_26.md C8)
            m_min = getattr(ex, "m_min_kg", None)
            if b.kind != "solid":
                # the casing algebra stands in for a liquid booster's skin; its values did not clear the tanks that are
                # checked next, and it spoke of a "solid motor" (review/REVIEW_27.md F3)
                D_ok = fitting_diameter(spec, m_load)
                m_ok = fitting_load(spec, m_min or m_load)
                ex.args = (f"each booster's {m_load:,.0f} kg of propellant is too little for a booster {b.diameter_m:.2f} m "
                           "wide: its domes alone hold more, so there is no barrel length left between them"
                           + (f". At this width it holds at least {m_ok:,.0f} kg" if m_ok else "")
                           + (f"; for this load it is at most {D_ok:.2f} m wide" if D_ok else ""),)
                opts = []
                if D_ok:
                    opts.append({"label": f"Make each booster no wider than {D_ok:.2f} m", "path": "boosters.diameter_m",
                                 "value": D_ok, "note": "the widest whose skin and two tanks hold this load, each with a "
                                                        "barrel between its domes"})
                if m_ok:
                    opts.append({"label": f"Carry {m_ok:,.0f} kg of propellant per booster",
                                 "path": "boosters.propellant_mass_each_kg", "value": m_ok,
                                 "note": "the least this booster's skin and two tanks hold at its diameter"})
                ex.options = opts
            for opt in getattr(ex, "options", ()):
                opt["label"] = opt["label"].replace("Make this stage", "Make each booster")
                if m_min and not opt.get("path") and opt["label"].startswith("Carry at least"):
                    v = float(math.ceil(1.05 * m_min / 10.0) * 10.0)
                    opt.update(label=f"Carry {v:,.0f} kg of propellant per booster", path="boosters.propellant_mass_each_kg",
                               value=v, note="5 % above the least the casing holds at this diameter, so that its two domes "
                                             "leave a barrel")
            ex.field = next((o["path"] for o in getattr(ex, "options", ()) if o.get("path")), None)
            ex.args = (f"strap-on booster '{b.name}': " + str(ex),)
            raise
        if b.kind != "solid":
            # size_motor_case is reused for a liquid booster only to get a cylinder-plus-domes envelope that
            # holds the propellant. Its central BORE is a cast-grain concept - the free volume a core burner
            # needs for its flame front - and a liquid booster has no grain to bore. Leaving it set made every
            # consumer of the geometry believe there was one: the schematic drew a hatched grain with a bore
            # down the middle of a hydrogen tank, and the DXF put it on the LV_GRAIN layer. Clearing it here
            # rather than special-casing each drawing keeps the one wrong number from spreading.
            case.R_bore = 0.0
            case.bore_full_length = False
            _liquid_booster_stack(spec, case, m_loaded, vf)
        # in_range on a strap-on is Kibbey nominal at every size: star_motor is fitted to upper-stage motors with no TVC
        # and no flight structure, which a booster has, so handing a small booster to it would make it light for the
        # wrong reason (the validation says so with an INFO). Without this a booster crossing the band's edge jumped.
        b_method = "kibbey_medium" if b.inert_mass_method == si.IN_RANGE else b.inert_mass_method
        if b.kind == "solid":
            m_case, k_eff, src = sm.casing_mass(m_loaded, b_method, b.inert_mass_fraction, b.inert_mass_each_kg)
        else:
            if b.inert_mass_method not in ("mass_fraction", "user_mass"):
                raise ValueError("a liquid strap-on booster needs inert_mass_method 'mass_fraction' or 'user_mass'"
                                 " - the published relations in solid_inert are fitted to SOLID stages and say "
                                 "nothing about a liquid booster")
            m_case, k_eff, src = sm.casing_mass(m_loaded, b.inert_mass_method, b.inert_mass_fraction, b.inert_mass_each_kg)
        case.mass_tank_kg = m_case
        case.stage_level_inert = sm.is_stage_level(b_method, m_loaded)
        # the nose cone exists geometrically whichever way its MASS is accounted for, and the booster's overall
        # length below needs it, so it is computed before the branch rather than inside one arm of it
        L_nose = b.nose_length_over_D * case.D_ext
        if case.stage_level_inert:
            # Same rule as a serial solid stage: a published relation fitted to flown stages already contains
            # the nose cone and the attach hardware, so adding them again would count them twice. Most of the
            # real strap-ons in those fits ARE boosters - Ariane's EAP, the Shuttle SRB, the H-IIA SRB-A - so
            # the relation applies here at least as well as it does to a serial stage.
            comps = {f"Booster inert ({b.inert_mass_method})": m_case}
            comps.update(recovery.hardware(b, m_case))
            m_inert = sum(comps.values()) + m_res
        else:
            comps = {"Casing / dry structure": m_case}
            if L_nose > 0:
                comps["Nose cone"] = spec.mer["unpressurized_kg_m2"] * cone_area(case.D_ext / 2, L_nose)
            if b.attach_hw_mass_each_kg:
                comps["Attach / separation hardware"] = b.attach_hw_mass_each_kg
            comps.update(recovery.hardware(b, sum(comps.values())))
            base = sum(comps.values())
            if b.inert_margin_fraction:
                comps["Mass growth margin"] = b.inert_margin_fraction * base
            m_inert = sum(comps.values()) + m_res
        other = float((b.recovery or {}).get("other_hardware_kg") or 0.0)
        own = m_inert - m_res - sum(v for k, v in comps.items() if k in recovery.HARDWARE)
        if other > own:
            # 1,000 t on a 396 t booster came back as a Python trace, after a landing of 1,419 t (review/REVIEW_26.md C1)
            from .convergence import SizingError
            raise SizingError(f"each booster would carry {other:,.0f} kg of other recovery hardware, more than the "
                              f"{own:,.0f} kg the rest of it weighs dry", field="boosters.recovery.other_hardware_kg",
                              options=[{"label": "Put back 0 kg, the usual value", "path": "boosters.recovery.other_hardware_kg",
                                        "value": 0.0},
                                       {"label": "Throw the boosters away", "path": "boosters.recovery.mode",
                                        "value": "expendable"}])
        # a share of what it burns going up: x = f (load - x)
        m_new = a_d * m_inert + b_d / (1.0 + b_d) * m_load + c_d
        if abs(m_new - m_desc) < 0.01 + 1e-6 * m_new:
            m_desc = m_new
            break
        m_desc = m_new
    m_mission = m_load - m_desc
    if m_mission <= 0.05 * m_load:
        # a refusal the page can show, with fixes aimed at what was typed: it came back as a Python trace whose
        # "land on a ship" button kept the same 10,000 t of descent propellant (review/REVIEW_26.md)
        from .convergence import SizingError
        method = (b.recovery or {}).get("propellant_method")
        f0 = recovery.DEFAULTS["propellant_fraction"]
        keep = {"label": f"Keep {f0:.1%} of the load for the landing instead", "set": {
            "boosters.recovery.propellant_method": "fraction", "boosters.recovery.propellant_fraction": f0},
            "note": "what Goldyn et al. (2025) advise for a landing downrange"}
        expendable = {"label": "Throw the boosters away", "path": "boosters.recovery.mode", "value": "expendable"}
        if method == "user":
            typed = round(f0 / (1.0 + f0) * m_load, -1)
            field = "boosters.recovery.propellant_kg"
            opts = [{"label": f"Keep {typed:,.0f} kg for the landing", "path": field, "value": typed,
                     "note": f"{f0:.1%} of what each booster burns going up"}, expendable]
        elif method == "fraction":
            field, opts = "boosters.recovery.propellant_fraction", [keep, expendable]
        else:
            field = "boosters.recovery.mode"
            opts = ([{"label": "Land the boosters on a ship instead", "path": field, "value": "ship"}]
                    if (b.recovery or {}).get("mode") == "rtls" else []) + [keep, expendable]
        raise SizingError(f"each booster would keep {m_desc:,.0f} kg of its {m_load:,.0f} kg load for its landing, leaving "
                          "almost nothing to burn on the way up", field=field, options=opts)
    # the engines are the same whatever is kept back: the burn time given (or worked out from the thrust) is the full load's
    mdot = m_load / b.burn_time_s
    burn_s = m_mission / mdot
    isp_eff = prop.effective_isp(b.isp_vac_s, b.isp_sl_s, b.isp_mode, b.isp_weight_sl, None)
    F_vac = mdot * G0 * b.isp_vac_s
    F_sl = mdot * G0 * b.isp_sl_s if b.isp_sl_s else None
    length = b.nozzle_length_m + case.L_ext + L_nose
    from .models import BoosterResult
    res = BoosterResult(
        name=b.name, n_total=b.n_total, n_ground_lit=b.n_ground_lit, kind=b.kind, attach_stage=b.attach_stage,
        isp_eff_s=isp_eff, m_prop_each_kg=m_mission, m_inert_each_kg=m_inert, m_loaded_each_kg=m_mission + m_inert,
        m_total_kg=b.n_total * (m_mission + m_inert), thrust_vac_each_N=F_vac, thrust_sl_each_N=F_sl,
        mdot_each_kgs=mdot, burn_time_s=burn_s, diameter_m=case.D_ext, length_m=length, case=case,
        components=comps, structural_factor_s=m_inert / (m_inert + m_mission))
    if m_desc > 0 or b.recovery:
        # inert here is what is dropped at burnout: the hardware and the residual, and the descent propellant with them
        res.m_recovery_prop_each_kg = m_desc
        res.recovery_hardware_each_kg = sum(v for k, v in comps.items() if k in recovery.HARDWARE) * (1 + (b.inert_margin_fraction or 0.0))
        res.m_inert_each_kg = m_inert + m_desc
        res.m_loaded_each_kg = m_mission + m_inert + m_desc
        res.m_total_kg = b.n_total * res.m_loaded_each_kg
        res.warnings.append(f"each booster keeps {m_desc:,.0f} kg of its {m_load:,.0f} kg load for its landing, so it burns "
                            f"{burn_s:.0f} s instead of {b.burn_time_s:.0f} s")
        m_inert = m_inert + m_desc
    res.warnings.append(f"casing/inert mass: {src}")
    if b.kind == "liquid":
        res.warnings.append("liquid booster: an oxidiser tank above a fuel tank, each with its own domes and sized for its "
                            "propellant's volume, with the core stage's skirt and intertank proportions; the inert mass "
                            "comes from the inert mass method, not from these tanks")
    groups = []
    n_air = b.n_total - b.n_ground_lit
    ref_sl = F_sl if F_sl else F_vac
    if b.n_ground_lit > 0:
        groups.append(BoosterGroup(f"{b.name} (ground-lit)", b.n_ground_lit, mdot, isp_eff, m_mission, m_inert,
                                   burn_s, ref_sl))
    if n_air > 0:
        groups.append(BoosterGroup(f"{b.name} (air-lit)", n_air, mdot, isp_eff, m_mission, m_inert, burn_s, F_vac))
    for g in groups:
        g.m_load_each_kg = m_load               # what was typed; the mission propellant is less when the boosters land
    return res, groups


def stage_components(spec, stage, tanks, layout, T_ref_total_N, F_vac_total_N, m_prop_loaded, avionics_kg,
                     wiring_kg) -> tuple:
    """Return (components dict name->mass, engine_mass_each, gimbal_each) for a bottom-up stage."""
    m = spec.mer
    e = stage.engine
    n = e.n_engines
    T_each_ref = T_ref_total_N / n
    if e.mass_method in ("mer", "mer_calibrated"):
        eng_each = prop.engine_mass_mer(T_each_ref, e.expansion_ratio,
                                        dict(a=m["engine_a"], b=m["engine_b"], c=m["engine_c"]))
        if e.mass_method == "mer_calibrated":
            # R20: measured against every database engine that publishes a dry mass, Edberg & Costa's relation is
            # biased LOW - 14 of 16 come out light, median -24 %. This factor removes that for the typical
            # engine and makes the two exceptional ones (Merlin 1D, RD-253) worse. Opt-in, never the default.
            eng_each *= m["engine_calibration_factor"]
    else:
        eng_each = e.mass_user_kg
    if e.gimbal_method == "mer":
        gim_each = prop.gimbal_mass_mer(T_each_ref, e.chamber_pressure_Pa, m["gimbal_k"], m["gimbal_exp"])
    elif e.gimbal_method == "user":
        gim_each = e.gimbal_user_kg
    else:
        gim_each = 0.0
    c = {}
    c["Engines"] = n * eng_each
    c["Engine gimbals"] = n * gim_each
    c["Thrust structure"] = prop.thrust_structure_mass(T_ref_total_N, m["thrust_structure_k"])
    sf = stage.structure_mass_factor
    for t in tanks:
        c[f"Tank structure ({t.role})"] = sf * t.mass_tank_kg
        if t.mass_insulation_kg:
            c[f"Tank insulation ({t.role})"] = t.mass_insulation_kg
    k = m["unpressurized_kg_m2"] * sf
    names = {"aft_skirt": "Aft skirt", "intertank": "Intertank", "fwd_skirt": "Forward skirt",
             "interstage": "Interstage", "fwd_adapter": "Forward adapter cone"}
    for seg in layout:
        if seg.kind in names:
            c[names[seg.kind]] = k * segment_area(seg)
    # tanks inside a separate skin (tank.construction 'skinned'): the skin over their length is unpressurised
    # structure at the stage diameter, the same relation as the skirts and intertank (Table 8.8 line 1). A structural
    # tank IS that skin, which is why the tank relations alone were enough before
    skin_len = sum(seg.length for seg in layout if seg.kind == "tank_bay" or (seg.kind == "tank" and getattr(seg, "skin_d", 0.0) > 0))
    if skin_len > 0:
        c["Skin over the tanks"] = k * math.pi * stage.diameter_m * skin_len
    c["Avionics"] = avionics_kg
    c["Wiring"] = wiring_kg
    c["Feed system"] = stage.feed_mass_per_engine_kg * n
    from . import pressure_feed as pf
    if pf.is_pressure_fed(stage):
        # the tanks push the propellant in: helium and its bottle from the tanks' own volume and pressure, in place of
        # the pump-fed stage's pressurant fraction (pressure_feed.py)
        h = pf.pressurant(tanks, stage.tank.pressure_Pa, m)
        c["Pressurant helium"] = h["helium_kg"]
        c["Pressurant bottle (COPV)"] = h["bottle_kg"]
    else:
        c["Pressurant system"] = stage.pressurant_fraction * m_prop_loaded
    if stage.separation_hw_kg:
        c["Separation hardware"] = stage.separation_hw_kg
    if stage.other_mass_kg:
        c["Other equipment"] = stage.other_mass_kg
    from . import recovery
    c.update(recovery.hardware(stage, sum(c.values())))
    return c, eng_each, gim_each
