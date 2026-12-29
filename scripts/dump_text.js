// Dump visible text boxes + net labels/flags + wires for rule-12 checks.
// Replace projectId / schematicName / pageName with the target page before running.
const ID = {
  projectId: "e2e3a704673ad20f6bcd4097541fe71a9d19f702532aacc0857aaa15fb5be5af",
  schematicName: "Schematic1",
  pageName: "P1",
};

let out = { ok: true };

// 1) visible attribute texts (Designator, value/Name, pin name/number)
const attrs = await eda.sch_PrimitiveAttribute.getAll();
out.attrs = [];
for (const a of (attrs || [])) {
  if (!a.getState_ValueVisible()) continue;
  const id = a.getState_PrimitiveId();
  let bbox = null;
  try { bbox = await eda.sch_Primitive.getPrimitivesBBox([id]); } catch (e) { bbox = null; }
  if (!bbox) continue;
  out.attrs.push({
    id, key: a.getState_Key(), value: a.getState_Value(),
    x: a.getState_X(), y: a.getState_Y(), rot: a.getState_Rotation(),
    parent: a.getState_ParentPrimitiveId(), visible: true, bbox,
  });
}

// 2) free comment texts
const texts = await eda.sch_PrimitiveText.getAll();
out.texts = [];
for (const t of (texts || [])) {
  const id = t.getState_PrimitiveId();
  let bbox = null;
  try { bbox = await eda.sch_Primitive.getPrimitivesBBox([id]); } catch (e) { bbox = null; }
  if (!bbox) continue;
  out.texts.push({
    id, content: t.getState_Content(), x: t.getState_X(), y: t.getState_Y(),
    rot: t.getState_Rotation(), bbox,
  });
}

// 3) NetLabel / NetFlag / Wire with exact bboxes
const r = await eda.sch_Document.getElementsInRegion({
  ...ID,
  region: { minX: -200, minY: -200, maxX: 5000, maxY: 4000 },
  types: ["NetLabel", "NetFlag", "Wire"],
});
out.items = (r && r.ok) ? r.value : [];
for (const e of out.items) {
  if (e.type !== "NetLabel" && e.type !== "NetFlag") continue;
  try { e.bbox = await eda.sch_Primitive.getPrimitivesBBox([e.primitiveId]); }
  catch (err) { e.bbox = null; }
}
return out;
