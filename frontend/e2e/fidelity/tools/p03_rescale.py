"""One-off spec transform (PHASE_03 / 03.5, orchestrator-authorised harness change).

See README.md "PHASE_03 pages".

1. Hand pages 13, 14, 17 at 1180: content boxes keep the 1440 x / w; y / h are rescaled so
   that the pixel heights equal the 1440 pixel heights (x cw1440 / cw1180).
2. Hand pages 13, 14, 17 at 768: shell regions unchanged (the page-29 copies); content boxes
   follow the 390 stacked one-column layout: x / w = the 390 fractions, y / h = the 390
   fractions x cw390 / cw768 (same pixel heights).
3. Page 08 at 768 and 390: content boxes that overflow the content area are clamped to it:
   x' = max(0, x), w' = min(1, x + w) - x'.

cw = width of the built content area (main#main) by which the harness normalises content
boxes, in the shared shell: the viewport minus the 64 px side menu at >= 601 px, the full
viewport on phones (no classic scrollbar in the run). The specs keep their byte format
(json.dumps indent 2, ensure_ascii False, trailing newline: verified round trip).
Run ONCE from frontend/: python e2e/fidelity/tools/p03_rescale.py
(not idempotent: never re-run on amended specs).
"""

import json
import pathlib

SPECS = pathlib.Path(__file__).resolve().parent.parent / "specs"
CW = {"1440": 1376, "1180": 1116, "768": 704, "390": 390}
HAND_NOTE = (
    " AMENDED (03.5, orchestrator-authorised, tools/p03_rescale.py): 1180 content boxes keep"
    " the 1440 x / w with y / h x 1376/1116 (the same pixel heights as at 1440); 768 content"
    " boxes follow the 390 stacked one-column layout (x / w of 390, y / h x 390/704: the same"
    " pixel heights as at 390; shared-shell rule for pages without a tablet mockup); shell"
    " regions unchanged. cw = built content width (main#main) 1376 / 1116 / 704 / 390 at"
    " 1440 / 1180 / 768 / 390. STRUCTURE is unchanged (the 1440 sheet box at every width)."
)
NOTE_08 = (
    " AMENDED (03.5, orchestrator-authorised, tools/p03_rescale.py): at 768 and 390 the"
    " die-list / selected-die boxes of the mockup overflow the content area (the table is"
    " wider than the tablet / phone screen); they are clamped to it: x' = max(0, x),"
    " w' = min(1, x + w) - x'. The structure crop of a rendered mockup region is its rectangle"
    " intersected with the viewport (fidelity.spec.ts mockupCrops)."
)


def r4(v: float) -> float:
    return round(v, 4)


def load(page: str) -> dict:
    return json.loads((SPECS / f"page-{page}.json").read_text(encoding="utf-8"))


def save(page: str, spec: dict) -> None:
    text = json.dumps(spec, indent=2, ensure_ascii=False) + "\n"
    (SPECS / f"page-{page}.json").write_text(text, encoding="utf-8", newline="\n")


def fmt(b: dict) -> str:
    return f"{b['x']}, {b['y']}, {b['w']}, {b['h']}"


def main() -> None:
    rows = []
    for page in ("13", "14", "17"):
        spec = load(page)
        for reg in spec["regions"]:
            if reg["frame"] != "content":
                continue
            w = reg["widths"]
            if w.get("1440") and w.get("1180"):
                a, before = w["1440"]["box"], dict(w["1180"]["box"])
                k = CW["1440"] / CW["1180"]
                w["1180"]["box"] = {"x": a["x"], "y": r4(a["y"] * k), "w": a["w"], "h": r4(a["h"] * k)}
                rows.append((page, reg["id"], "1180", before, w["1180"]["box"]))
            if w.get("390") and w.get("768"):
                p, before = w["390"]["box"], dict(w["768"]["box"])
                k = CW["390"] / CW["768"]
                w["768"]["box"] = {"x": p["x"], "y": r4(p["y"] * k), "w": p["w"], "h": r4(p["h"] * k)}
                rows.append((page, reg["id"], "768", before, w["768"]["box"]))
        spec["source_note"] += HAND_NOTE
        save(page, spec)

    spec = load("08")
    for reg in spec["regions"]:
        if reg["frame"] != "content":
            continue
        for width in ("768", "390"):
            at = reg["widths"].get(width)
            if not at:
                continue
            b = at["box"]
            if b["x"] >= 0 and b["x"] + b["w"] <= 1:
                continue
            before = dict(b)
            x = max(0, b["x"])
            at["box"] = {"x": x, "y": b["y"], "w": r4(min(1, b["x"] + b["w"]) - x), "h": b["h"]}
            rows.append(("08", reg["id"], width, before, at["box"]))
    spec["source_note"] += NOTE_08
    save("08", spec)

    print("| page | region | width | before (x, y, w, h) | after (x, y, w, h) |")
    print("|---|---|---|---|---|")
    for page, rid, width, before, after in rows:
        print(f"| {page} | {rid} | {width} | {fmt(before)} | {fmt(after)} |")


if __name__ == "__main__":
    main()
