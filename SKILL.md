---
name: schematic-routing-rules
description: "Re-layout and re-route a JLCEDA / EasyEDA Pro schematic (嘉立创EDA 专业版) so it obeys readable-wiring rules: no wire over a symbol or pin, no wire or component over or touching silkscreen/designator/value/net-label/net-flag/comment text (minimum 5 px clearance), no touching or overlapping silkscreen labels (minimum 5 px gap), minimal connection points and bends via T-junction tree routing (no U-shaped detours, no small 5 px jogs — translate a component or align the trunk to make straight connections), short local routes, orthogonal right-angle wiring, direct wire connection for connectable pins within the same module (NetLabels must be anchored on their own wires, never displaced far away; unused pins explicitly marked NC), one continuous directly-wired signal loop per functional block with no same-name NetLabel islands, power/GND (ACC/VCC/GND) via dedicated power/ground circuit symbols instead of net numbers whose glyph AND name text keep 5 px from every component body, module groups kept together, plus visual topology review (audit-zero is not enough: reposition parts to the correct side of existing trunks so series/anti-series chains read as straight direct connections with no pin-escape crossings or avoidable wire crossings; all NetLabels upright and readable). Also covers the full CLI workflow: dump component geometry and text bounding boxes, plan a layout, route with an A* orthogonal router that avoids text boxes, merge overlapping wires, write back through the CLI, verify the netlist against the truth netlist, audit text occlusion, topology, power/ground symbols, connectivity and geometry, render a preview and back up before writing. Trigger on: \"原理图布线\", \"优化连线\", \"重新布线\", \"schematic routing\", \"自动布线\", \"schematic cleanliness\", \"整理原理图走线\", \"clean up schematic wires\", \"丝印遮挡\", \"标号遮挡\", \"T形连接\", \"减少连接点\", \"绕线优化\", \"小弯\", \"直线连接\", \"调整元件位置\", \"电源符号\", \"地符号\", \"ACC\", \"GND\", \"网络号\", \"悬空\", \"直接连接\", \"标号贴回导线\", \"NC\", \"同名标签孤岛\", \"回路直连\", \"接地符号遮挡\", \"符号本体间距\", \"单点接地\", \"线交叉\", \"避免交叉\", \"元件位置不对\", \"引脚走线穿过\". Companion: easyeda-cli skill (CLI discovery and `doc` query). This skill is the \"what good routing looks like + how to do it reliably\" layer on top of that."
---

# Schematic Routing Rules (JLCEDA / EasyEDA Pro)

Re-layout and re-route a schematic so it reads well and is electrically identical to the
original netlist. Built from a real 79-component / 78-net PSTN telephone schematic project.

## The 29 rules (condensed)

These are the acceptance criteria. Every routing decision must be justified against them.

1. No wire may pass over a symbol body **or its pin marks** (the pin bar + pin number).
2. Prefer short wires; connect locally. Do not route a long wire across the sheet when a
   nearby path or a label exists.
3. Prefer horizontal/vertical only; corners at right angles; no diagonal segments, no
   zig-zag garbage.
4. Crossings: re-route to avoid them (move a bend, move a part). If unavoidable, leave the
   crossing for a human to judge — never draw a wire across the entire sheet.
5. Wire each functional group compactly; **cross-module signals use a NetLabel** instead of
   a wire that spans the sheet.
6. Power and ground branch locally near the consumer; no single supply wire runs across
   several modules.
7. Op-amps and resistor networks: connect locally, never route them far away.
8. Keep the signal flow legible: audio path, PSTN path and digital/control path each stay
   in their own region and do not interleave.
9. Do not draw a long detour just to have zero crossings: short first, no body crossing,
   readability first.
10. **Ground and power use the dedicated power/ground symbol** (`addNetFlag`), never only a
    NetLabel. See rule 16 for the full symbolization requirement.
11. Parallel wire spacing: reasonable pitch — not glued together, not absurdly far apart.
12. **Silkscreen and label legibility: text must never be covered by — or even touch — a wire or
    a component; keep a real clear gap.** Every visible text box — component designator
    (`Designator`), value/part text (`Name` on the component), pin name / pin number, NetLabel
    text, NetFlag name text, and free comment text — must stay at least `text_clearance` px
    (**default 5 px = one 5 px routing grid, ≈0.6× text height; never 0**) away from every wire
    segment and every component symbol body. Zero-overlap is NOT acceptable: a label whose
    bounding box touches or sits 1–2 px from a wire, a pin mark, or a symbol outline is a
    violation. Move the wire route, the NetLabel/NetFlag anchor (`updateNetLabel`), the
    component, or its attribute position (`updateAttribute`) to resolve it; do not accept "the
    netlist is still correct" when a label is unreadable or cramped. Pin names/numbers drawn
    by their own library symbol are inherent to that symbol (their distance to the symbol
    outline is fixed by the library) and are exempt from the **self-body** clearance check;
    a wire that attaches to that very pin is also exempt from its own pin-number/name gap
    (library symbols place pin numbers ~4.8 px from the pin, so an attached wire cannot do
    better). A NetLabel anchored on its own wire is exempt from the gap to **same-net** wires
    (no short risk), and a NetLabel on a tightly pitched connector pin escape (≤ 12 px pitch,
    e.g. adjacent RJ11 TIP/RING pins) is exempt from the 5 px gap to the neighboring pin escape
    of the **same component** provided there is no actual overlap. All other wires, foreign
    symbol bodies and other texts still require the full gap.
13. **Silkscreen/labels must not overlap or touch each other; keep a real clear gap.** Visible
    text boxes (designators, values, pin names/numbers, NetLabel text, NetFlag names, comments)
    must be pairwise separated by at least `text_gap` px (**default 5 px, same as
    `text_clearance`**). Resolve by moving the attribute position (`updateAttribute`), the
    NetLabel/NetFlag anchor, or the component — never by hiding text or shrinking the font. Pin
    name/number boxes belonging to the same library symbol are laid out by the symbol itself
    and are exempt from mutual overlap.
14. **Minimize connection points and bends; prefer a T-junction over a U-shaped detour.**
    For a net with 3 or more terminals, grow one trunk with T-branches (rectilinear
    Steiner-like tree), not a star of parallel legs or a daisy-chained loop. A pattern where
    two parallel legs of the same net are joined by a cap at one end while the outer leg
    exits sideways (a U / loop detour) is **forbidden** — collapse it into a T-branch on the
    trunk at the outer leg's exit level. Minimize total wire length, corner vertices and
    junction dots simultaneously while preserving rules 1–13. A T-junction must split the
    through-wire at the T point into separate wire objects so EDA renders a filled junction
    dot; each resulting wire keeps the same net name (its own NetLabel/NetFlag).
15. **No unnecessary small jogs; align pins and trunks into straight lines.** A short
    stair-step segment (≤ `max_jog` = 15 px, typically 5 px) whose two ends both connect to
    perpendicular same-net runs is forbidden — e.g. a vertical trunk dropping down and
    dog-legging 5 px sideways to reach a resistor pin. Prefer **translating the component**
    (`eda.sch_SourcePrimitiveComponent.update({...ID, primitiveId, x, y})`, then move its
    `Designator`/`Name` attributes and any attached wires by the same delta) or **aligning
    the trunk coordinate** to the pin column/row so the connection is one straight segment.
    Never leave a 5 px dog-leg just because it is electrically correct; small component
    repositioning is explicitly allowed (rules 1–13 still apply). `audit_topology.py`
    reports `jogs` and both `u_detours` and `jogs` must be 0.
16. **Power / ground (ACC / VCC / +5V / 3V3 / GND / AGND / DGND / LINE_GND) must be drawn with
    the dedicated circuit symbols, not NetLabel net numbers.** Every supply and ground net is
    represented by `addNetFlag` (`type: "Power"` for supplies, `"Ground"` / `"AnalogGround"` /
    `"ProtectGround"` for grounds) placed on a same-net wire endpoint; **no NetLabel may exist
    on a power/GND net**, and a power/GND connection must never be a plain blue network text.
    Do not leave a signal NetLabel and a power/ground symbol stacked on the same stub — replace
    the NetLabel with the symbol (`removeNetLabel` after placing the anchored `addNetFlag`).
    Flag anchors must touch a same-net wire (≤ 5 px), otherwise the wire silently falls back
    to an auto net `$1Nxxxx`; after relocating flags, always re-run the pin-by-pin netlist diff.
    For cramped areas (e.g. an LDO's ADJ/VOUT/VIN pins 10 px apart) rotate the flag
    (`rotation: 0/90/180/270`) and/or move the component's `Designator`/`Name` attributes to
    keep rules 12/13 at 5 px. `scripts/audit_power_flags.py` checks this rule.
17. **Connect every connectable pin directly; never leave a "visual island".** Within the same
    functional module, pins that belong to the same net must be joined by a real wire rather
    than two separate short stubs each carrying a distant NetLabel. Orient components
    (`sch_SourcePrimitiveComponent.update` with `rotation` / `mirror`) so facing pins align and
    straight horizontal/vertical wires connect them (e.g. rotate/mirror an MB6S bridge so its
    AC pins face an RJ11 jack with matching TIP/RING order). **Every NetLabel must be anchored
    on its own parent wire** (`updateNetLabel({...ID, primitiveId, x, y, rotation:0})`), never
    displaced 20–85 px away to dodge a clearance check — a detached label leaves the wire end
    looking floating/unconnected. If a label cannot meet 5 px clearance at the stub tip,
    extend the stub straight outward (no jog, no extra connection point) or move the colliding
    component attribute (`updateAttribute`), never park the label far from its wire. Pins that
    are genuinely unused (e.g. spare RJ11 pair, unused transformer pins) must be explicitly
    marked `NC` with a free comment text (`sch_PrimitiveText.create(x, y, "NC", 0)`) placed
    with rule 12/13 clearance. `scripts/audit_connectivity.py` checks detached labels,
    orphan flags, dangling stubs, power net labels and floating pins.
18. **Wire a functional loop end-to-end; never split it into same-name "NetLabel islands".**
    Inside one functional block (delimited by its section comment / component grouping),
    a signal net must be drawn as one continuous, directly wired path — e.g. `D_bridge DC+`
    → `SW_HOOK` → `R_lim` → `RV_hook` in a manual off-hook loop. Two NetLabels carrying the
    same non-power net name inside the same block are a **visual island** and a violation
    whenever a clean orthogonal path exists between them (rules 1/3/4/12/13): delete the
    labels and replace the stubs with one real wire, anchoring a single NetLabel on that wire.
    NetLabel separation is reserved for **cross-module** signals (rule 5) and for power/ground
    symbols placed near their consumers (rule 6) — do not force a long supply return wire just
    to remove a ground symbol. `scripts/audit_islands.py` checks same-zone duplicate signal labels.
19. **A power/ground symbol's glyph and its name text must keep 5 px from every component body;
    never stack symbols on one part.** `getPrimitivesBBox()` on a `NetFlag` returns only its
    name text (above the anchor), NOT the drawn power/ground glyph (below the anchor, typically
    `[x-10, y, x+10, y+19]`, available as the `__<flagId>` entry in the raw CLI geometry dump).
    Both the glyph and the name text are subject to rule 12's 5 px clearance against every symbol
    body, pin mark and text box; a flag pressed against or overlapping a resistor/trim-pot body
    is a violation even when its text bbox alone passes. Move the flag outward by extending the
    stub (or rotating the flag) so the whole symbol clears the part by ≥5 px. When a component has
    two same-net power/ground pins (e.g. a wiper-shorted trim pot), connect them with the shortest
    legal pin escape and place **one flag per wire** at the wire's free endpoint — JLCEDA requires
    each wire to carry its own NetLabel/NetFlag, and `addNetFlag` only names the wire when placed
    at a **wire endpoint** (a mid-wire flag silently leaves the net as `$1Nxxxx`). Two flags for
    the same part are acceptable only if both clear the body by ≥5 px and do not crowd each other.
    `scripts/audit_islands.py` and `scripts/audit_text.py` (flag-graphic check) enforce this rule.
20. **Zero audit violations is necessary but NOT sufficient — visually review component placement
    and re-position parts when the wiring shape is unnatural.** Scripts check clearance,
    topology and connectivity, but cannot judge whether two series/anti-series parts (e.g. a
    clamp diode pair `D3`/`D4`, a bridge, a resistor divider) are placed so that their shared
    node needs a U-shaped or S-shaped detour around them. Before declaring done, render the
    full sheet AND zoom into every multi-part local loop: if a shared net loops around a part
    or two parts of one series chain are stacked offset instead of facing each other, **move /
    rotate the components** (`sch_SourcePrimitiveComponent.update({...ID, primitiveId, x, y,
    rotation, mirror})`, then move their `Designator`/`Name` attributes and all attached wires,
    NetLabels and NetFlags by the same delta) so the chain reads as one straight horizontal or
    vertical line with a short direct connection between facing pins. Re-run the full netlist
    diff and all audits after moving parts: EDA wire absorption can truncate overlapping wires
    and auto-generate rotated NetLabels (`rotation: 90`), so verify the final dump. When a
    pin sits inside a long straight segment, add a **colinear vertex** at that pin coordinate
    in the wire polyline — JLCEDA only connects pins at polyline endpoints / bend points.
    Feedback such as "明显应该调整 XXX 的位置" always means: fix the component geometry
    first, not the wire workaround.
21. **Place components on the side of the existing trunks their net already occupies, so no
    foreign wire cuts a pin escape or crosses a local loop.** Rule 20 fixes *which* parts face
    each other; rule 21 fixes *which side* of the surrounding wiring they belong on. Before
    moving a part, trace every net wire in its corridor: if the part's pin escape would force a
    foreign-net wire to pass within `clearance` (5 px) of a connected pin, or would create an
    avoidable wire crossing, move the part **below / above / to the other side** of that wire
    instead of squeezing a wire through a 5 px gap. Classic case: a clamp diode pair above a
    bridge forces `NODE_A` to climb through the `R2.2 → NODE_B` pin escape (visual cut at
    `280,1030` even though clearance scripts pass); placing the pair **below `R1/R2`** lets
    `NODE_A` drop straight down from `R1.2` with zero crossing. `scripts/audit_crossings.py`
    checks `pin_escape_cross = 0` and `near_endpoints = 0`, and lists structural cross-net
    intersections (`crossings_review`) for human judgment under rule 4 (document any unavoidable
    ones rather than silently ignoring them).

22. **NetLabels must be upright and readable (`rotation: 0`); eliminate auto-generated 180°
    upside-down labels.** When EDA rebuilds a wire it can create `rotation: 90` or `rotation: 180`
    NetLabels. A vertical label is always a defect (rule 17 audit rejects it); a 180° label renders
    upside down (`"B EDON"`, `"NNI A4U"`) and is equally unacceptable. Re-anchor it with
    `sch_SourcePrimitiveAttribute.updateNetLabel({...ID, primitiveId, x, y, rotation: 0})` on a
    point of its **own parent wire** where the horizontal text box (`[x, y, x+width, y+8]` in EDA
    coordinates; `rotation: 0` places the text above the anchor, `rotation: 180` below-left) keeps
    ≥5 px from all foreign wires, component bodies and other texts. Moving the anchor along the
    parent wire is usually required — flipping rotation in place often collides with a nearby
    trunk. If two adjacent signal wires sit only 10 px apart (e.g. a 2.54 mm connector's pin 1/2),
    no 8 px text + 5 px clearance can fit between them; place the 180° label on the **outer** side
    of its wire (away from the neighbouring net) and document the geometric exception.
    `audit_connectivity.py` enforces `rotation % 180 == 0` and `audit_text.py` enforces the 5 px
    clearance of the resulting box, but neither script flags rot180 — visually scan the rendered
    sheet for upside-down text as a final check.

23. **Crossing resolution planning: find the nearest connection point and reposition parts
    before accepting a crossing or a wire-over-body.** When two nets would cross, or a wire
    would overlap a symbol body (rule 1, hard fail), do NOT accept a wire workaround such as
    routing a horizontal trunk straight through a resistor/header body. First identify the
    nearest legal connection point — an existing wire endpoint, a T-junction, or a pin of the
    conflicting nets — then try moving / rotating the nearby component(s) (`Component.update`,
    plus their `Designator`/`Name` attributes and attached wires) to the side of the trunk
    their net already occupies, so that direct connections increase and crossings decrease.
    Typical fixes: drop a resistor below the trunk so only a clean perpendicular wire crossing
    remains; flip a pin header 180° so its pins face the destination resistor instead of forcing
    a wire through the header body. `scripts/audit_crossings.py --geom geom.json` hard-fails
    `wire_body_cross > 0` (rule 1; own pin marks drawn inside a symbol outline are exempt),
    `pin_escape_cross > 0` and `near_endpoints > 0`, and prints `nearest_anchor` for every
    remaining structural `crossings_review` entry (rule 4 / rule 23). Only after this
    repositioning search may a crossing be documented and retained.

24. **Swap whole opposite-net branches before accepting a crossing (branch-pair
    reconstruction).** When a horizontal trunk and a vertical branch intersect, first
    check whether the parts above and below the trunk belong to *opposite* nets whose
    roles can be exchanged. Do not nudge a single component or add a detour: move each
    branch as a whole unit — its resistor/diode/header, its `Designator`/`Name`
    attributes, its power/ground flags and its attached wires — to the opposite side,
    then move that net's companion parts to the same side so every component of a net
    lies on one side of its trunk. The test is whether `crossings_review` drops before
    any wire workaround is considered. In this sheet the `NODE_A` trunk at `y=970`
    had `R2` (`NODE_B`) above and `D3/D4` (`NODE_A`) below, forcing `NODE_B` to cross
    `NODE_A` to reach `R_bal1` and `R5`; swapping `D3/D4` to `y=1030` and `R2/R5` to
    `y=900..930` eliminated both `(320,970) NODE_A×NODE_B` and
    `(470,970) U4A_INN×U4A_INP`, reducing structural crossings 3 → 1 while keeping
    pin-by-pin netlist equivalence (0 diffs). `scripts/audit_crossings.py` prints
    `BRANCH_SWAP_HINT` with `trunk_net`, `branch_net`, `upper_parts` and `lower_parts`
    for every remaining structural crossing; `tests/case11_branch_swap.py` verifies
    the hint on the old layout and 0 crossings after the swap.

25. **Never graze a symbol body or cut through a component's pin escape lead
    (5 px body exclusion + lead-cross hard fail).** A wire running exactly along a
    body edge (gap 0 px), or crossing the short external lead between a 2-pin
    discrete part's body edge and its pin, is visually an occlusion even when the
    wire does not "penetrate" the body interior. Move the component into a clear
    corridor (attributes + attached wires together) instead of squeezing a wire
    through a 10 px lead gap: in this sheet the `U4A_INP` trunk at `x=430`
    grazed `R5`'s right body edge (`x=430`) and cut through `R5-2`'s escape lead
    `(430,930)→(440,930)`; moving `R5` from `y=930` to `y=870` and rerouting
    `NODE_B`, `U4A_INN` and `V_REF` cleared the entire corridor without changing
    the netlist. `scripts/audit_crossings.py --geom` now hard-fails
    `wire_body_cross` (interior penetration **or** body graze < 5 px) and
    `wire_lead_cross > 0`; `tests/case12_lead_cross.py` reproduces both the
    defect and the fix.

26. **Before accepting a crossing, try rerouting the whole horizontal trunk
    around the opposing branch group (trunk detour).** A crossing labelled
    "structural" after branch swapping may still be avoidable by moving the
    trunk into a clear band outside the entire opposing group (components,
    power/ground flags and text), keeping ≥5 px clearance from every symbol
    graphic. In this sheet `V_REF` horizontal at `y=865` crossed `BAL_MID`
    vertical at `(320,865)`; instead of accepting it, the `V_REF` trunk was
    rerouted to `y=735` (11 px below the `R_bal2`/`C_bal` AGND flag graphics),
    stepping right to `x=190` first to avoid `C_b`'s body, reducing
    `crossings_review` in the bias area 1 → 0. `scripts/audit_crossings.py`
    emits `TRUNK_DETOUR_HINT` with `clear_bands` for every crossing; only after
    that band search fails may a crossing be documented under rule 4.

27. **Before accepting a crossing or detouring a wire, relocate the whole
    source/load group of the horizontal trunk net ABOVE the opposing branch
    group (upstream group placement).** When a net's source (divider, power/
    ground flags) and its load (resistor, op-amp input) sit below or inside the
    branch cluster, its horizontal trunk has to cut through foreign-net branches.
    Move the *entire* group — source parts, load part, `Designator`/`Name`
    attributes, power/ground NetFlags and NetLabels — as a unit into the clear
    upper band (larger EDA `y`, visually higher), then let the trunk run
    horizontally across the upper band and drop straight down to the load pin.
    In this sheet `R_b1`/`R_b2`/`C_b` and `R4` were moved up to `y=1045..1130`,
    `3V3_AVDD`/`AGND` flags and attributes moved with them, and `V_REF` now runs
    along `y=1065` then descends at `x=490` to `R4-1` `(435,930)`; the
    `U4A_INN` trunk stays below at `y=926` with an explicit T vertex at
    `(620,926)` for the `R6-1` branch. Result: `crossings_review` 1 → 0 (true
    zero crossings), `wire_body_cross=0 / wire_lead_cross=0 /
    pin_escape_cross=0 / near_endpoints=0`, 27 upright NetLabels with 0 detached
    labels, and 35 components / 86 pins netlist 0 diff. Always move the group
    together (never leave flags or text behind), keep ≥5 px clearance, and
    re-verify the per-pin netlist. `scripts/audit_crossings.py` emits
    `UPSTREAM_PLACE_HINT` (`trunk_net`, `upper_parts`, `suggested_upper_band`);
    `tests/case13_upstream_place.py` reproduces the old crossing and the clean
    upper-group layout.

28. **Align collinear multi-pin nets into one straight trunk (no end jogs).**
    When a net joins three or more pins along an apparent horizontal or vertical
    line, do not accept a trunk whose two ends dog-leg down/up to reach misaligned
    parts. Translate the end components (with their `Designator`/`Name` attributes,
    attached wires, NetLabels and power/ground flags) onto the trunk coordinate so
    all pins are collinear, then draw one straight wire with explicit T vertices
    at the intermediate pins. In this sheet `NODE_B` originally had `R2-2` at
    `(280,900)`, `R_bal1-1` at `(320,930)` and `R5-1` at `(400,870)`, forcing two
    end jogs on `y=930`; moving `R2` to `(260,930)` and `R5` to `(420,930)` made
    `NODE_B` a single straight wire `[[280,930],[320,930],[400,930]]` with a T
    vertex at `(320,930)`. Prefer this over any wire detour; verify `jogs = 0`
    and total wire length decrease. `tests/case14_straighten.py` reproduces the
    old two-corner jog and the straight positive layout.

29. **Re-orient / reposition a series part so both pins connect by straight lines
    instead of a U-shaped approach.** When a resistor or diode sits between an
    upper supply/reference trunk and a lower op-amp input, rotate (e.g. 180°) and
    translate the part so its two pins align directly with the two neighbouring
    trunks, then let the supply trunk descend straight to pin 1 and the signal
    trunk pass straight through pin 2. In this sheet rotating `R4` 180° and
    moving it to `(460,1010)` let `V_REF` descend straight along `x=460` to
    `R4-1 (460,1030)` and `R4-2 (460,990)` rise straight to the horizontal
    `U4A_INP` line `y=970`, cutting the old four-corner approach
    `[[390,1065],[490,1065],[490,960],[445,960],[445,930],[435,930]]` down to a
    single corner. Move `Designator`/`Name` attributes together with the part,
    and use a NET attribute's `align` (`LEFT_TOP` / `RIGHT_BOTTOM`) plus anchor
    position along its own wire to keep ≥5 px from pin numbers and symbol bodies
    (rule 12/13) without detaching labels (rule 17). Verify the pin-by-pin
    netlist after every repositioning.

## Workflow

Work on one schematic page at a time. The CLI session is stateful; pass the same session
id to every `invoke` call.

### Step 0 — Discover the CLI and the open session

```
lceda-pro --help                     # or easyeda-pro on the international build
lceda-pro session list              # find the session that has the project open
lceda-pro invoke --session SID --code-file route.js --timeout MS
```

The `invoke` command runs a JS module body with top-level `await`; every script must
declare the page itself:

```js
const ID = { projectId: "PROJECT_ID", schematicName: "Schematic1", pageName: "P1" };
```

Query the API instead of guessing: `lceda-pro doc api --class-name SCH_Document`.
Class names are the exact exported names (`SCH_Document`, `SCH_Netlist`, ...), not
`eda.*` dotted paths.

### Step 1 — Snapshot the geometry

Dump every component's `get()` (anchor, rotation, pins) plus `getGeometry()`
(pin side / length / body bbox) for every page symbol. For multi-unit parts
(`U4A..U4D`) `get().pins` returns only that unit's pins — always filter with it,
never with `getGeometry()`.

Output a JSON like `{ "ref": { "anchor": [x,y], "rot": 0, "mir": false,
"body": [x1,y1,x2,y2], "pins": [["1", x, y, "left", 10], ...] } }`.
`scripts/board_model.py` builds that model from a dump; it also accepts the raw CLI
shape `{ "value": { "comps": [ { "ref": ..., "x": ..., "y": ..., "bbox": [...],
"pins": [ { "no": ..., "x": ..., "y": ..., "side": ..., "len": ... } ] } ] } }` and a
plain list of components — no pre-normalising needed.

**Snapshot text boxes too (rule 12).** Run `scripts/dump_text.js` through `invoke`; it returns
visible attribute boxes (`SCH_PrimitiveAttribute.getAll()` filtered by
`getState_ValueVisible()`), free text boxes (`SCH_PrimitiveText.getAll()`), plus all
`NetLabel`, `NetFlag` and `Wire` records, each with its exact `ISCH_PrimitiveBBox` from
`eda.sch_Primitive.getPrimitivesBBox([id])`. Save the result as `text_dump.json`. The
`[x1,y1,x2,y2]` boxes of **fixed** text (Designator, component value/Name, pin name/number,
free comments) become `text_boxes` in `plan.json`; do **not** feed the old sheet's NetLabel /
NetFlag boxes into the router — those are regenerated with the new wiring.

### Step 2 — Snapshot the truth netlist

Take the original netlist (before touching wires) as the single source of truth:

```
lceda-pro invoke ... then eda.sch_Netlist.getNetlist("JLCEDA")
```

**The return value is a JSON string**, not an object — `JSON.parse` it first.
`components[ggeN].pinInfoMap[pin].net` holds the net name; empty string = unconnected.
Save `{ netName: ["REF-pin", ...] }` as `nets_truth.json` and never edit it.

### Step 3 — Re-layout the components (optional but recommended)

Move parts into functional zones (PSTN front-end, detection, hook/bridge, op-amps + RX,
TX PWM, MIC/op-amp, power, amplifier, MCU/headers). Keep ~30–40 px gaps; overlaps must be
empty and tight (under 20 px) gaps flagged. Move with

```
eda.sch_SourcePrimitiveComponent.update({...ID, primitiveId, x, y})
```

only for components whose anchor actually changes. Then re-read `get()` for new pin
coordinates — never reuse pre-move coordinates.

### Step 4 — Route with the A* orthogonal router

`scripts/route_schematic.py` implements this in one pass. Its strategy:

- Every pin of every wired net first gets a short escape stub (`stub`, 10–20 px along the
  pin's outward side) — reserve all stubs **before** any A* so no stub can be stolen.
- Classify nets:
  - **PWR** (ground/supply nets) → stub + `addNetFlag` (type `Ground` / `Power`) at the stub
    end. Never a wire between them.
  - **LABEL** (cross-module signals) → stub + `addNetLabel` at the stub end.
  - **SINGLE** (one-pin nets) → stub + `addNetLabel`; when `single` is omitted from the
    plan every one-pin net is treated this way automatically.
  - **EXPLICIT** (`explicit` list: hand-laid buses, e.g. a keypad) → stub per pin + the
    given polyline(s); excluded from A*.
  - **DIRECT** (everything else inside a module) → A* orthogonal route between the stubs.
- A* moves on a lattice (5 px in the reference), penalises bends (`bend≈0.9`), and
  refuses: foreign-net occupied cells, symbol bodies (true bbox, not a padded halo),
  foreign pin bars, pins sitting between lattice samples (sample at 1 px granularity),
  foreign-net rays out of a pin, and **fixed text boxes inflated by `plan.text_margin`
  (default 5 px)** so rule 12 is satisfied by construction with a real gap. Generated
  NetLabel/NetFlag placement reserves its own bbox inflated by `plan.label_clearance`
  (default 5 px) against symbol bodies, fixed text, other labels and wires (`label_rect_ok`),
  and later wires must avoid those reserved boxes. If a pin escape is blocked by its own
  component's designator/value text, move that attribute with `updateAttribute` (or widen
  `stub_dists`) rather than cutting through the text.
- Pin bars: a wire of another net must not touch the pin's outward stub either; the pin
  tip itself is allowed only for its own net.

### Step 5 — Merge overlapping wires

Multi-pin nets routed "root to each pin" overlay the same corridor several times. Merge
each net's polylines into the **union of unit-length segments**, but keep a break point at
**every pin coordinate and every original wire endpoint** — the CAD connectivity engine
only joins at endpoints, a pin in the middle of a merged segment silently loses its
connection (this is exactly how `R1-1` and `G1-1` were lost once).

`scripts/merge_wires.py` does the union + break points.

### Step 6 — Write back

Order matters:

1. `getElementsInRegion(... types:["NetLabel"])` → `removeNetLabel` for each
2. same for `"NetFlag"` → `removeNetFlag`
3. same for `"Wire"` → `removeWire`

Then add: wires first (`sch_SourcePrimitiveWire.add({...ID, line, net})` — a polyline,
segments must be axis-aligned, one `net` per call), then labels
(`sch_SourcePrimitiveAttribute.addNetLabel({...ID, net, x, y, rotation, mirror})`), then
flags (`sch_SourcePrimitiveComponent.addNetFlag({...ID, type:"Ground"|"Power", net, x, y,
rotation, mirror})`).

Finish with:

```js
await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 120000 });
await eda.sch_Document.waitForAllDocsConsistent({ ...ID, timeoutMs: 120000 });
await eda.sch_Document.save({ ...ID });
```

and `format validate --file PATH/TO/P1.esch2` — the CANVAS warning and REF_UNVERIFIABLE info are
pre-existing baseline noise on this project; anything else is a real error.

### Step 7 — Verify before declaring done

1. **Netlist equals truth** — re-run the JLCEDA netlist export and diff pin-by-pin
   against `nets_truth.json`: same net count, same pin count per net, zero wrong/extra/
   missing. `scripts/verify_netlist.py` does the comparison.
2. **Geometry audit** — diagonals 0, body crossings 0, pin-bar hits 0, cross-net
   overlap 0, component overlaps `[]`.
3. **Text-clearance audit (rules 12 & 13)** — run
   `scripts/audit_text.py text_dump.json geom.json --clearance 5`.
   It re-checks every visible text box against every wire segment and every component body
   (rule 12), and text boxes against each other (rule 13), enforcing the **minimum 5 px gap**
   (not merely zero overlap). Require **0 wire-text / 0 body-text / 0 text-text violations**
   (only the `inherent` pin-name/pin-number-inside-own-symbol cases may remain). The report
   also separates `*_overlaps` (true overlap) from clearance-shortfall violations so you can
   distinguish a visibly crossed label from a merely cramped one. If a designator or value text
   is misplaced rather than the wire, move it with
   `eda.sch_SourcePrimitiveComponent.updateAttribute({...ID, primitiveId, key, x, y})`
   (key = `Designator` / `Name`, never rewrite the attribute table); for NetLabel/NetFlag use
   `updateNetLabel` / `updateNetFlag` or re-place the flag on a same-net wire point.
3b. **Topology audit (rules 14 & 15)** — run `scripts/audit_topology.py text_dump.json`.
    Require `U_detours = 0` **and** `jogs = 0`. For each U detour, collapse it into a T-branch
    at the reported `suggested_T` point (split the trunk wire there so the editor draws a
    junction dot), keep every terminal/pin coordinate as an explicit vertex. For each
    `SMALL_JOG` (short stair-step span + its two perpendicular side lengths), either shift the
    trunk coordinate onto the pin row/column or translate the component (`update`) plus its
    attributes and attached wires by the same delta so the short segment disappears — then
    re-run the netlist + text-clearance audits. `scripts/route_schematic.py` uses
    `tree_routing: true` by default to grow T-branch trees instead of star/U detours.
3c. **Power / ground symbol audit (rule 16)** — run
    `scripts/audit_power_flags.py text_dump.json`.
    Require `netlabel_violations = 0` (no NetLabel on any supply/GND net) and
    `floating_flags = 0` (every NetFlag anchored on a same-net wire ≤ 5 px). Supply/GND
    nets are detected by name pattern (`GND`, `AGND`, `DGND`, `LINE_GND`, `VCC`, `ACC`,
    `+5V`, `3V3_*`, ...); add unusual names with `--power-nets`.
3d. **Connectivity audit (rule 17)** — run
    `scripts/audit_connectivity.py text_dump.json geom.json --pins pins.json`.
    Require `detached_labels = 0`, `orphan_flags = 0`, `dangling_stubs = 0` and
    `power_netlabels = 0`; `floating_pins` lists pins that need an explicit `NC` mark or a
    connection. For each detached label, move its anchor onto its parent wire with
    `rotation: 0` and resolve clearance by extending the stub or moving nearby attributes.
    For two nearby devices on the same net (e.g. RJ11 jack + bridge rectifier), rotate/mirror
    one so the pins align and replace the two stubs with one straight wire, keeping the net
    name via a NetLabel anchored on that wire.
3e. **Signal-island & flag-occlusion audit (rules 18 & 19)** — run
    `scripts/audit_islands.py text_dump.json geom.json --clearance 5`.
    Require `island_labels = 0`, `flag_body_clashes = 0` and `crowded_components = 0`.
    For every same-zone duplicate signal label, replace the two labelled stubs with a single
    direct wire (check that it does not cross another net — if the pin order forces a crossing,
    rotate/mirror the component so the pins align before wiring). For every flag-graphic clash,
    extend the stub outward and place the flag at the free endpoint, then delete the auto-created
    power NetLabel (`removeNetLabel`) and re-verify that the pin-by-pin netlist did not fall back
    to `$1Nxxxx`.
3f. **Crossing / pin-escape audit (rule 21)** — run
    `scripts/audit_crossings.py text_dump.json --pins pins.json --geom geom.json` (rules 1/21/23/24/25/26/27/28/29).
    Require `pin_escape_cross = 0` and `near_endpoints = 0`. Any foreign-net wire within
    5 px of a connected pin means a part sits on the wrong side of a trunk: move the part
    to the side its net occupies (e.g. below a bridge) and rewire before re-checking.
    Review any `crossings_review` entries: eliminate avoidable ones by moving parts, and
    document structural ones that must remain.
4. **Render** — `renderRegion({...ID, region, width, format:"png"})`; the PNG is RGBA
   with a transparent background, composite it on white before viewing. Zoom the editor
   with `eda.dmt_EditorControl.zoomToAllPrimitives()`.

### Step 8 — Back up before writing

`P1.esch2` is a binary-ish zip-like file. Copy it to
PROJECT_ROOT/.workbuddy/backups/P1.esch2.bak-LABEL-YYYYMMDD-HHMM (and optionally next to
the sheet) before any destructive step: clearing wires is destructive, moving parts is
reversible only if you kept the snapshot.

## Pitfalls already paid for

- Junction dot: the renderer only puts a filled dot where 3+ wire **endpoints** meet. A
  T-junction must have the crossing wire split at the T point into two separate `add`
  calls — a single polyline that passes through a branch point is not a junction.
- A crossing of two wires does not connect; only endpoint-on-segment and endpoint-on-
  endpoint connect. Never rely on a wire crossing to join a net.
- `getNetlist("JLCEDA")` returns a string; `getNetlist("Protel2")` returns a text with
  component blocks and no nets when nothing is wired.
- `getElementsInRegion` gives one flat array per type; Wire records look like
  `{primitiveId, type:"Wire", net, line:[[x,y],...]}`.
- NetLabel auto-attached to a wire carries a `parentId`; an explicit
  `addNetLabel(...)` does too and can be re-created. After a rewrite, NetLabel count ==
  wire count is normal (one display label per wire).
- After a batch of `add`, an editor re-read can show a snapshot; closing and reopening
  the project is the refresh.
- Delete order = labels → flags → wires; deleting a wire takes its attached label with
  it (so labels are deleted first to avoid wasted work and double counting).
- **NetFlag placement renames the wire it lands on.** `addNetFlag` at a wire endpoint sets
  that wire's `NET` to the flag's net. When relocating a colliding ground/power flag, never
  put its anchor on a wire of a different net, or you will silently merge two nets (the
  netlist diff will catch it). Ground flag bbox is `[x-10.5, y-19.5, x+10.5, y-9.5]`
  (above the anchor); Power flag bbox is `[x-5.5, y+4.5, x+5.5, y+10.5]` (below).
- **Every wire needs its own NetLabel/NetFlag**: `sch_SourcePrimitiveWire.add` gives each
  wire an auto net like `$1Nxxxx`; the `net` argument only names the auto-created NetLabel.
  Deleting a wire's NetLabel makes that wire fall back to `$1Nxxxx` even if its endpoints
  touch other named wires — net names do **not** propagate through endpoint connectivity.
  Therefore you cannot prune labels by connected component; pruning 264/398 labels broke 74
  pins. Instead, **reduce the number of wire objects**: a polyline wire whose vertices
  include every pin coordinate connects all those pins to the same net (verified on a 2-pin
  resistor). Decompose each net's merged segment graph into minimal edge-disjoint trails
  (greedy trail walk, starting at odd-degree vertices) → 398 segments became 222 polylines,
  cutting auto NetLabels by 44% with zero netlist change. Keep every pin coordinate as an
  explicit vertex.
- **Auto-attached NetLabels**: `sch_SourcePrimitiveWire.add` automatically creates one
  NetLabel per wire (EDA picks its own rotation/anchor). On dense sheets set
  `plan["defer_label_avoidance"] = true`, then move only the offending labels with
  `updateNetLabel({...ID, primitiveId, x, y, rotation})` after writing, using the exact
  measured bbox width/height; this is faster and more reliable than forcing A* detours.
  For a clean sheet, run a **global placement pass** for all labels: force `rotation: 0`
  (horizontal), search endpoints of the label's parent wire in 5 px steps, reject any
  candidate intersecting fixed text / NetFlag bbox / symbol body / wire segment / already
  placed label, and add forbidden corridors around dense header pairs so labels sit outside
  the pin-number strips. `updateNetLabel` changes only display position, not the binding.
- **Rule 16 power/GND symbolization**: replace, don't stack. For each supply/GND NetLabel,
  find its parent wire, take the endpoint farthest from the component pin (the outer stub
  end), place `addNetFlag({type:"Power"|"Ground", net, x, y, rotation:0, mirror:false})`
  there, then `removeNetLabel`. Keep only one symbol per stub. `addNetFlag` overwrites the
  net of the wire it lands on — never put a flag on a different-net wire, and verify every
  flag anchor touches a same-net wire (`audit_power_flags.py`), or EDA silently assigns
  `$1Nxxxx` to the wire. `sch_SourcePrimitiveWire.add` auto-creates a NetLabel on the new
  wire; remove that auto label after adding the NetFlag (and check the netlist afterwards).
- **NetFlag rotation is reliable** (verified on v4.1.128). For an anchor `(x,y)` and the
  measured `rotation: 0` bbox corners `(dx,dy)` relative to the anchor, rotation `r` maps
  `(dx,dy)` to: `0:(dx,dy)`, `90:(-dy,dx)`, `180:(-dx,-dy)`, `270:(dy,-dx)`. Typical
  rot-0 text boxes: Ground `[x-10.5, y-19.5, x+10.5, y-9.5]` (above anchor), Power
  `[x-5.5, y+4.5, x+5.5, y+10.5]` (below anchor). Use `0/180` first (horizontal text),
  `90/270` only when pins are ≤10 px apart and horizontal labels would overlap.
- **`audit_text.py` exemptions for rule 16**: a power/GND symbol's own same-net attach stub
  (endpoint within 15 px of the flag anchor) is inherent to the symbol and exempt from the
  wire-text gap; a fixed library pin number/name within 20 px of a flag anchored at that pin
  is exempt from the text-text gap. All foreign wires/bodies/texts still require 5 px.
- **Clearance beats zero-overlap**: the earlier 1.5 px breathing gap / 2 px text margin still
  produced labels visually glued to wires and symbol outlines (76 wire-text pairs within 1.5 px
  on the 35-component minimal sheet). Rules 12/13 now enforce a 5 px clear gap by default;
  `--clearance` / `--text-gap` and `plan.text_margin` / `plan.label_clearance` must never be
  set to 0. Enlarging component spacing and placing NetLabels outside pin-number strips is
  usually required when tightening clearance.
- **T-junction must be a real split**: a polyline that merely passes through a branch point
  does NOT produce a junction dot in the renderer. Split the through-wire into two wire objects
  at the T coordinate (3+ wire endpoints at one point), and give each wire its own NetLabel
  with the same net name — otherwise endpoint connectivity will not carry the net name.
- **Rule 14 vs label count**: collapsing a U detour into a T-branch may increase the number of
  wire objects by 1 (3 wire objects meeting at a T point vs 2 chained polylines), hence one
  extra NetLabel; that is the correct trade-off for fewer bends, shorter wires and fewer
  connection points. Place the extra label with ≥5 px clearance.
- **Rule 15: translate the whole component, not just the wire**: `sch_SourcePrimitiveComponent.update`
  moves the symbol body and pins, but its `Designator`/`Name` attribute positions and the
  attached wire endpoints stay behind unless updated explicitly. Move the attributes by the
  same `(dx, dy)` with `updateAttribute`, and rewrite every wire touching a moved pin; then
  re-check 5 px clearance and the truth netlist. Aligning the trunk coordinate instead of
  moving a component is often less invasive when the trunk has no other pin constraints.
- **Rule 17: label anchoring beats label displacement**: moving a NetLabel 20–85 px away from
  its parent wire to satisfy a 5 px check makes the wire end look floating and can park the
  label on top of the symbol body. Instead keep `updateNetLabel` anchors on the parent wire
  (distance ≤ 2 px, `rotation: 0`), and resolve clearance by (a) extending the short stub
  straight outward (replace the wire via `remove` + `add`, keep the pin endpoint), (b) moving
  the nearby component `Designator`/`Name` attribute, (c) rotating/mirroring the component so
  facing pins align and can be wired directly, or (d) removing genuinely redundant duplicate
  NetLabels on the same net (verify the pin-by-pin netlist afterwards — net names do NOT
  propagate through endpoint connectivity, so the wire that loses its last label becomes
  `$1Nxxxx`).
- **`sch_PrimitiveText.create(x, y, content, rotation)` is positional**: passing a single object
  creates a broken text with `content:"undefined"`. Use `sch_PrimitiveText.delete(id)` to clean
  up. `sch_SourcePrimitiveComponent.update({..., rotation, mirror})` supports rotation and
  mirroring; `sch_SourcePrimitiveComponent.updateAttribute({..., primitiveId, key, x, y, rotation})`
  moves `Designator` / `Name` without touching their values. `sch_SourcePrimitiveWire` has
  `add` / `remove` only (no `update`): replace a wire to change its geometry.
- **Rules 12/13 audit requires normalized geometry**: `audit_text.py` expects either
  `{REF: {anchor, body, pins}}` or the raw CLI dump `{REF: {geom:[{bodyBBox}], pins}}`.
  Passing a geometry file that lacks `body` / `bodyBBox` silently makes `bodies=0` and disables
  the entire body-text check — a real regression that hid component-over-label collisions for
  several rounds. Always check `bodies=<expected component count>` in the audit output.
  Raw CLI dumps also include `__<flagId>` pseudo-entries: those are NetFlag *glyph bodies*,
  not components; `audit_text.py` and `audit_islands.py` separate them automatically.
- **Rule 16/19 `addNetFlag` endpoint rule**: a `NetFlag` placed at the **middle** of a wire
  displays its symbol but does NOT rename the wire — all pins on that wire stay `$1Nxxxx` once
  its NetLabel is removed. Always place the flag at a **wire endpoint** (extend the stub if
  needed), then remove any auto-created power `NetLabel`. `addNetFlag` may create that label
  asynchronously, so re-read `getElementsInRegion` in a later call before deleting it.
- **Rule 18 planar pin order**: two adjacent pins of a bridge rectifier (`+` below `-`) that
  both feed the right-hand load cannot both be wired rightward without a crossing. Rotate/mirror
  the component (`sch_SourcePrimitiveComponent.update({..., rotation, mirror})`) so the pin order
  matches the circuit flow before routing; mirror is horizontal, rotation steps are 0/90/180/270.
- **Rule 13 audit scope**: `audit_text.py` checks *all* visible text boxes pairwise
  (including `NETLABEL` and `NETFLAG`) with the full `text_gap` (default 5 px), not just fixed text.
- Attribute dedup: a NetLabel's text appears both as a `Name` attribute (value = net name,
  parent = Wire id) and as a NetLabel item; a NetFlag's designator appears both as a
  `Designator` attribute and a NetFlag item. `audit_text.py` keeps only one of each.

## Resources

- `scripts/board_model.py` — build the pin/body/net model from a geometry dump and a
  truth netlist.
- `scripts/route_schematic.py` — the A* orthogonal router + net classification +
  escape-stub reservation (reference implementation, Python 3, stdlib only).
- `scripts/merge_wires.py` — union of collinear/overlapping wire segments with pin
  break points.
- `scripts/verify_netlist.py` — truth-vs-current netlist comparison.
- `scripts/dump_text.js` — CLI JS to dump visible text boxes + NetLabel/NetFlag/Wire records
  with exact `getPrimitivesBBox` boxes (rule-12 input).
- `scripts/audit_text.py` — rules 12/13 audit: wire/body/text occlusion + minimum-clearance report.
- `scripts/audit_topology.py` — rules 14/15 audit: U-shaped detour + small-jog detection,
  junction / length metrics.
- `scripts/audit_power_flags.py` — rule 16 audit: power/GND nets must use NetFlag symbols
  (no NetLabel) and every flag must be anchored on a same-net wire.
- `scripts/audit_connectivity.py` — rule 17 audit: NetLabel anchoring, orphan flags, dangling
  wire ends, power net labels and floating (NC) pins.
- `scripts/audit_islands.py` — rules 18/19 audit: same-zone duplicate signal NetLabels (visual
  islands) and NetFlag glyph/name occlusion or crowding of component bodies.
- `scripts/audit_crossings.py` — rules 1/21/23/24/25/26/27/28/29 audit: wire over symbol body and foreign-net wire intruding into a component's
  pin-escape corridor (≤ 5 px from a connected pin), near wire endpoints, and cross-net
  intersections reported for human review with `nearest_anchor`, `BRANCH_SWAP_HINT`,
  `TRUNK_DETOUR_HINT` and `UPSTREAM_PLACE_HINT`.
- `scripts/audit_all_rules.py` — one-shot 29-rule checklist: combines the six audits above with
  orthogonality, parallel-pitch, wire-span, label-orientation and NC-annotation checks, and marks
  visual-only rules as `PASS(visual)` with measurable evidence.
- `scripts/sync_wires.py` — rebuild canonical connected Wire `line` polylines from the
  saved `P1.esch2` LINE records. JLCEDA's `getElementsInRegion` sometimes returns a
  Wire as unordered LINE endpoint pairs after repeated wire delete/re-add; run this
  before any audit so wire geometry matches the saved file exactly.
- `references/eda-api.md` — the CLI calls and argument shapes that were verified to
  work, plus the failure modes seen on this project.

### Running the scripts end to end

```
lceda-pro invoke --session SID --code-file scripts/dump_text.js --timeout 180000 > text_dump.json
python scripts/sync_wires.py text_dump.json sch/Schematic1/P1.esch2 -o audit_text.json
python scripts/audit_text.py audit_text.json geom.json --clearance 5   # rules 12/13 baseline
python scripts/audit_topology.py text_dump.json                       # rules 14/15 U-detour + jog audit
python scripts/audit_power_flags.py text_dump.json                    # rule 16 power/GND symbols
python scripts/audit_connectivity.py text_dump.json geom.json --pins pins.json  # rule 17 direct connection
python scripts/audit_islands.py text_dump.json geom.json --clearance 5          # rules 18/19 islands + flag glyph
python scripts/audit_crossings.py audit_text.json --pins pins.json --geom geom.json  # rules 1/21/23/24/25/26/27/28/29 body, lead, crossing & placement hints
python scripts/audit_all_rules.py --dump audit_text.json --geom geom.json --pins pins.json  # all 29 rules checklist
python scripts/route_schematic.py geom.json nets_truth.json plan.json -o route.json
python scripts/merge_wires.py route.json merged.json --pins geom.json --nets nets_truth.json
python scripts/verify_netlist.py nets_truth.json netlist_now.json   # {REF: {pin: net}}
```

`plan.json` keys: `grid`, `bounds`, `body_margin`, `stub_dists`, `bend_penalty`,
`pwr` (net -> `Ground`/`Power`), `label`, `single`, `explicit`, plus rules-12/13 keys
`text_boxes` (list of `{kind, label, rect:[x1,y1,x2,y2]}` for fixed text, from
`dump_text.js`), `text_margin` (default 5), `label_clearance` (default 5), and
`tree_routing` (default true; T-branch tree routing for rule 14, set false only to
reproduce the legacy star-routing baseline). See the
docstring of `route_schematic.py`.
Verified on the reference project: the router reproduces the
hand-tuned v8 result exactly — 287 wires (222 stub + 57 link + 8 bus), 53 labels,
65 flags, 0 failures; merged 346 segments, identical per-net segment sets; and the
merged netlist matches `nets_truth.json` pin-for-pin (222 pins / 78 nets).
