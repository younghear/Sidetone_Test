# JLCEDA / EasyEDA Pro CLI — verified calls for schematic routing

All calls are verified against the mainland build (`lceda-pro.exe`, 嘉立创EDA 专业版).
The international build (`easyeda-pro`) exposes the same API.

## Invoke

```
export NODE_OPTIONS=""
"<lceda-pro.exe>" invoke --session <SID> --code-file <js> --timeout <ms>
```

- Output is one JSON object: `{ ok, value, logs, durationMs }`; `value` is whatever the
  script returns. Node's `console.log` output is captured in `logs`.
- A session is opened once (`open --path <project.eprj3>`) and reused; the open editor
  shows the changes live.
- Every script declares the page:
  `const ID = { projectId: "<PID>", schematicName: "Schematic1", pageName: "P1" };`
  The project id is a 64-hex string; the page uuid of the sheet is a different value
  (`getElementsInRegion` returns `pageUuid`).

## API signatures used (names are exact member names of the `eda` namespace)

Class names in `doc api --class-name` are the exported names: `SCH_Document`,
`SCH_Netlist`, ... (not the dotted `eda.sch_Document` form).

### Schematic document

| Call | Notes |
|---|---|
| `eda.sch_Document.getElementsInRegion({...ID, region:{minX,minY,maxX,maxY}, types:["Wire","NetLabel","Component","NetFlag"]})` | returns `{ok:true, value:[...]}`; unwrap with `(r && r.ok) ? r.value : r`. Wire: `{primitiveId, type:"Wire", net, line:[[x,y],...]}`; NetFlag: `{primitiveId, type:"NetFlag", net, x, y, rotation, mirror}`; Component: `{primitiveId, designator, x, y, rotation, mirror}` |
| `eda.sch_Document.checkComponentOverlaps({...ID})` | `{ok:true, value:{pageUuid, checkedCount, overlaps:[], uncheckedComponents:[]}}` |
| `eda.sch_Document.waitForAllDocsConsistent({...ID, timeoutMs})` | barrier after a batch of writes |
| `eda.sch_Document.save({...ID})` | flushes the document to disk |
| `eda.sch_Document.renderRegion({...ID, region:{minX,minY,maxX,maxY}, width, format:"png"|"svg"})` | PNG: `new Uint8Array(await r.value.arrayBuffer())` — RGBA, **transparent background**; SVG: `await r.value.text()` |
| `eda.sch_SourceDocument.waitForPersistReady({projectId, timeoutMs})` | waits for pending saves |

### Components and pins

| Call | Notes |
|---|---|
| `eda.sch_SourcePrimitiveComponent.get({...ID, primitiveId})` | `{primitiveId, designator, x, y, rotation, mirror, subPartName, properties, pins:[{pinId,pinNumber,pinName,x,y}]}` |
| `eda.sch_SourcePin.getGeometry({...ID, primitiveId})` | returns ALL pins, for a multi-unit part that includes the other units' duplicate coordinates — filter by `get().pins` (`{pinNumber}`) |
| `eda.sch_SourcePrimitiveComponent.update({...ID, primitiveId, x, y, rotation, mirror})` | partial update is allowed (e.g. only `x, y`) |
| `eda.sch_SourcePrimitiveComponent.updateAttribute({...ID, primitiveId, key, x, y, rotation})` | move a displayed `Designator` / `Name` (value) text without touching its value or triggering auto-layout; `key` is the attribute key, not its primitive id |
| `eda.sch_SourcePrimitiveComponent.addNetFlag({...ID, type, net, x, y, rotation, mirror})` | `type` is the exact enum string: `"Power"`, `"Ground"`, `"AnalogGround"`, `"ProtectGround"` (all caps fails with `PARAM_INVALID`) |
| `eda.sch_SourcePrimitiveComponent.removeNetFlag({...ID, primitiveId})` | |

### Wires and labels

| Call | Notes |
|---|---|
| `eda.sch_SourcePrimitiveWire.add({...ID, line:[[x1,y1],[x2,y2],...], net})` | one polyline, every consecutive pair must be axis-aligned (`WIRE_GEOMETRY_INVALID` otherwise); `net:""` creates an auto name `$1Nxxxx`; returns `{ok:true, value:{primitiveId, net}}` |
| `eda.sch_SourcePrimitiveWire.remove({...ID, primitiveId})` | |
| `eda.sch_SourcePrimitiveAttribute.addNetLabel({...ID, net, x, y, rotation, mirror})` | `x, y` mandatory; `rotation` 0 = horizontal, 90 = vertical |
| `eda.sch_SourcePrimitiveAttribute.removeNetLabel({...ID, primitiveId})` | deleting a wire auto-removes the NetLabel attached to it |

### Text bounding boxes (rule 12)

| Call | Notes |
|---|---|
| `eda.sch_PrimitiveAttribute.getAll()` | all attribute primitives on the page (5097 on the reference sheet); use `getState_ValueVisible()` to filter to ~795 visible ones, `getState_Key()` (`Designator`, `Name`, `Pin Number`, `Pin Name`), `getState_Value()`, `getState_ParentPrimitiveId()` |
| `eda.sch_PrimitiveText.getAll()` | free comment text primitives (`getState_Content()`, `getState_X/Y/Rotation()`) |
| `eda.sch_Primitive.getPrimitivesBBox([primitiveId])` | **exact rendered bbox** `{minX, minY, maxX, maxY}` for a single attribute, text, NetLabel or NetFlag primitive; works for any of the ids above and for `NetLabel`/`NetFlag` ids from `getElementsInRegion` |
| `scripts/dump_text.js` | one-call CLI dump of all visible text boxes + NetLabel/NetFlag/Wire records with bboxes |

Observed bbox scale: font height ≈ 8 units, Latin glyph ≈ 4.1 units wide (e.g. `J1` → 7.4×8,
`SPK_N` NetLabel → 23×8, `AGND` NetLabel → 20.2×8, `DGND` NetFlag → 21×10).
NetLabel bbox by rotation (anchor `(x,y)`, text width `w`):
rot 0 `[x, y, x+w, y+8]`, rot 90 `[x-8, y, x, y+w]`, rot 180 `[x-w, y-8, x, y]`,
rot 270 `[x, y-w, x+8, y]`. NetFlag rot 0 bbox: Ground `[x-10.5, y-19.5, x+10.5, y-9.5]`,
Power `[x-5.5, y+4.5, x+5.5, y+10.5]`. Pin name/number attributes sit inside their own
library symbol body by design — exclude those from body-occlusion violations.
`addNetFlag` at a wire endpoint **renames that wire's `NET`**; never place a flag on a
different-net wire when relocating it.

### Netlist

| Call | Notes |
|---|---|
| `eda.sch_Netlist.getNetlist("JLCEDA")` | **returns a JSON string**; `components.<ggeN>.props.Designator` is the ref, `components.<ggeN>.pinInfoMap[pin].net` is the net name (empty = unconnected) |
| `eda.sch_Netlist.getNetlist("Protel2")` | plain text; on an empty sheet it has only the component blocks and no net section |

### Editor view

`eda.dmt_EditorControl.zoomToAllPrimitives()` — fit the whole page in the viewport.

## Connectivity semantics (measured)

- Connection happens when a wire **endpoint** lies on another wire's **endpoint** or
  runs to its interior (T), or a pin tip sits on a wire endpoint.
- Two wires that merely cross (interior on interior) are **not** connected.
- Junction dots render where 3+ wire endpoints meet. A T junction therefore needs the
  through-wire split at the T point into two separate `add` calls; a single polyline
  whose segment passes through the branch point is not a junction.
- Overlapping collinear wires of different nets short silently — never let two nets
  share a grid point.
- Merging wires into longer segments: keep a break point at every pin coordinate, else a
  pin that lands in the middle of a segment is lost from the netlist.

## Project facts from the reference run (2026-12-23)

- 79 components, 78 nets, 222 wired pins, 20 single-pin nets.
- Final routed sheet: 346 wire segments, 53 explicit NetLabels, 65 NetFlags
  (AGND 17, DGND 11, LINE_GND 11, 3V3_DVDD 8, V_REF 7, +5V_IN 6, 3V3_AVDD 5).
- P1.esch2 sits at `<project>/sch/Schematic1/P1.esch2`; the project file is
  `<project>/Telephone.eprj3`.

## Tooling notes

- On Windows the CLI is a GUI-subsystem exe; run it through bash/`subprocess` and read
  stdout. Clear `NODE_OPTIONS` in the environment before invoking.
- Large returns (>~1 MB) come back truncated; return base64 chunks or write files from
  inside the script instead.
- Render preview: composite RGBA PNG onto white first, otherwise it looks black in
  most viewers.
