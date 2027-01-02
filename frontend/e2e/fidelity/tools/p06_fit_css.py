"""Writes ``src/styles/phase06-fit.css`` (06.5, DEC-061) from the PHASE_06 spec files.

* Pages 18 / 19 / 20 use the 13_20 template of page 17 (pages/engTemplate.tsx). Page 17's fit rules in
  ``phase03-fit.css`` (generated from its spec in 03.5) are copied to 18 / 19 / 20 with every region height (and the
  table scroll cap, the title / action block widths) scaled by the ratio of the page's spec box to page 17's at the
  same catalogue width (the method of ``p04_fit_css.py`` for 15 / 16, generalised to every region).
* Page 24 (21_28 template, no template page built before): page 17's head / KPI rules scaled the same way; the body
  regions get min-heights = spec height x content / page container ratio (``content_pad_px`` of the spec), in cqw.
* Pages 43 / 44 / 49 (29_36-style shell, like page 51): min-heights = spec height x the content / page ratio of the
  PHASE_05 pages (``p05_fit_css.py``: MAINW / PAD), in cqw of ``.p5fit``; long tables scroll inside their wrap.

Content may grow taller (never clipped). Run from frontend/: ``python3 e2e/fidelity/tools/p06_fit_css.py >
src/styles/phase06-fit.css`` (``--check`` compares with the committed file and exits 1 on a difference).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = HERE.parent / "specs"
STYLES = HERE.parents[2] / "src" / "styles"
OUT = STYLES / "phase06-fit.css"
P3_BANDS = {None: "1440", "(max-width: 1200px)": "1180", "(max-width: 900px)": "768", "(max-width: 600px)": "390"}
P24_MEDIA = {
    "1440": "(min-width: 1201px)",
    "1180": "(min-width: 901px) and (max-width: 1200px)",
    "768": "(min-width: 601px) and (max-width: 900px)",
    "390": "(max-width: 600px)",
}
# PHASE_05 shell pages (p05_fit_css.py)
MAINW = {1440: 1376, 1180: 1116, 768: 704, 390: 390}
PAD = {1440: 20, 1180: 18, 768: 14, 390: 10}
MEDIA5 = {
    1440: "(min-width: 1391px)",
    1180: "(min-width: 1101px) and (max-width: 1390px)",
    768: "(min-width: 641px) and (max-width: 1100px)",
    390: "(max-width: 640px)",
}
P5_PAGES = {
    "43": ["kpis", "wizard", "mapping", "load-control", "data-flow"],
    "44": ["kpis", "findings", "control", "authority"],
    "49": ["kpis", "stock", "counts", "flow"],
}
CAP = {("43", "mapping"): 150, ("44", "findings"): 130, ("44", "control"): 300, ("49", "stock"): 230, ("49", "counts"): 270}
P24_BODY = ["flow", "table", "standard", "alerts", "tasks", "rules"]
P24_CAP = {"1440": 175, "1180": 175, "768": 160, "390": 250}
# template pages 18 / 19 / 20: only the body regions are scaled; the head / chips / KPI rules stay page 17's (their
# spec boxes equal 17's within the sheet reading error, and the vertical flow of the head must stay 17's); the title
# block width follows the page's own (shorter) title
BODY = ("filters", "qa-gate", "visual", "table", "tasks", "process")


def spec(page: str) -> dict:
    return json.loads((SPEC / f"page-{page}.json").read_text(encoding="utf-8"))


def box(page: str, rid: str, w: str) -> dict | None:
    r = next((x for x in spec(page)["regions"] if x["id"] == rid), None)
    if r is None or not r["widths"].get(w):
        return None
    return r["widths"][w]["box"]


def parse_p3() -> list[tuple[str | None, str, list[str]]]:
    """(media, selector, declarations) of phase03-fit.css, in order."""
    text = (STYLES / "phase03-fit.css").read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    out: list[tuple[str | None, str, list[str]]] = []
    media: str | None = None
    depth = 0
    sel = ""
    decls: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("@media"):
            media = line[len("@media") :].rstrip("{").strip()
            depth = 1
            continue
        if line.endswith("{"):
            sel = line[:-1].strip()
            decls = []
            continue
        if line == "}":
            if sel:
                out.append((media, sel, decls))
                sel = ""
            elif depth:
                media, depth = None, 0
            continue
        decls.append(line)
    return out


def scale_decl(d: str, ratio: float) -> str:
    def num(m: re.Match[str]) -> str:
        return f"{float(m.group(1)) * ratio:.1f}cqw"

    return re.sub(r"(\d+(?:\.\d+)?)cqw", num, d)


def template_rules(page: str, only: tuple[str, ...] | None = None) -> list[tuple[str | None, str, list[str]]]:
    out = []
    for media, sel, decls in parse_p3():
        if ".p3page--p17" not in sel:
            continue
        w = P3_BANDS.get(media)
        if w is None:
            continue
        m = re.search(r'\[data-fid="([a-z-]+)"\]', sel)
        rid = m.group(1) if m else ("page-header" if "p3head__intro" in sel else "header-actions" if "p3head__actions" in sel else None)
        new = []
        mine, tpl = (box(page, rid, w), box("17", rid, w)) if rid else (None, None)
        for d in decls:
            if rid == "page-header" and d.startswith("max-width") and any(x.startswith("width") and "cqw" in x for x in decls):
                continue  # replaced by the max-width below
            if "cqw" in d and mine and tpl and rid == "page-header" and d.startswith("width"):
                # the title block is as wide as the page's own title (never narrower than the scaled box, never
                # wider than page 17's): a short title keeps one line instead of wrapping in a narrow box
                new += [scale_decl(d.replace("width", "min-width", 1), mine["w"] / tpl["w"]), "width: max-content;", d.replace("width", "max-width", 1)]
            elif "cqw" in d and mine and tpl and rid in BODY:
                key = "h" if d.startswith(("min-height", "max-height")) else "w"
                if key == "w" and float(re.search(r"(\d+(?:\.\d+)?)cqw", d).group(1)) >= 90:
                    new.append(d)  # full-width stacked block
                    continue
                new.append(scale_decl(d, mine[key] / tpl[key] if tpl[key] else 1.0))
            else:
                new.append(d)
        if rid and not mine:
            continue  # region the page does not have
        if only is not None and rid is not None and rid not in only:
            continue
        out.append((media, sel.replace(".p3page--p17", f".p3page--p{page}"), new))
    return out


def emit(rules: list[tuple[str | None, str, list[str]]]) -> list[str]:
    lines: list[str] = []
    order: list[str | None] = []
    for media, _s, _d in rules:
        if media not in order:
            order.append(media)
    for media in order:
        ind = "  " if media else ""
        if media:
            lines.append(f"@media {media} {{")
        for m, sel, decls in rules:
            if m != media:
                continue
            lines += [f"{ind}{sel} {{", *[f"{ind}  {d}" for d in decls], f"{ind}}}"]
        if media:
            lines.append("}")
    return lines


def p24_rules() -> list[tuple[str | None, str, list[str]]]:
    s = spec("24")
    out = []
    for w, media in P24_MEDIA.items():
        pad = s["widths"][w]["content_pad_px"]
        cw = {"1440": 1376, "1180": 1116, "768": 704, "390": 390}[w]
        f = cw / (cw - 2 * pad)
        for rid in P24_BODY:
            b = box("24", rid, w)
            if not b:
                continue
            v = round(b["h"] * f * 100, 1)
            out.append((media, f'.p6qa [data-fid="{rid}"]', [f"min-height: {v}cqw;"]))
            if rid == "table":
                out.append((media, f'.p6qa [data-fid="{rid}"] .p3tablewrap', [f"max-height: max(120px, calc({v}cqw - {P24_CAP[w]}px));", "overflow: auto;"]))
    return out


def p5_rules() -> list[str]:
    out = [".p6fit {", "  container-type: inline-size;", "}"]
    for w in (1440, 1180, 768, 390):
        out.append(f"@media {MEDIA5[w]} {{")
        for page, regs in P5_PAGES.items():
            for rid in regs:
                b = box(page, rid, str(w))
                if not b:
                    continue
                v = round(b["h"] * MAINW[w] / (MAINW[w] - 2 * PAD[w]) * 100, 1)
                out += [f'  .p6fit--p{page} [data-fid="{rid}"] {{', f"    min-height: {v}cqw;", "  }"]
                if (page, rid) in CAP:
                    out += [
                        f'  .p6fit--p{page} [data-fid="{rid}"] .p3tablewrap {{',
                        f"    max-height: max(120px, calc({v}cqw - {CAP[(page, rid)]}px));",
                        "    overflow: auto;",
                        "  }",
                    ]
        out.append("}")
    return out


def build() -> str:
    lines = [
        "/* Region geometry of the PHASE_06 pages (06.5, DEC-061), generated by e2e/fidelity/tools/p06_fit_css.py from the",
        "   spec files: 18 / 19 / 20 = page 17's template rules scaled per region; 24 = the 21_28 template proportions;",
        "   43 / 44 / 49 = the 29_36 / 45_52 shell proportions (as page 51). Content may grow taller (never clipped). */",
        ".p6qa {",
        "  container-type: inline-size;",
        "}",
    ]
    for page in ("18", "19", "20"):
        lines.append(f"/* ---- page {page} (template 17) ---- */")
        lines += emit(template_rules(page))
    lines.append("/* ---- page 24 (21_28 template) ---- */")
    lines += emit(template_rules("24", ("page-header", "header-actions", "kpis")))
    lines += emit(p24_rules())
    lines.append("/* ---- pages 43 / 44 / 49 (29_36 / 45_52 shell) ---- */")
    lines += p5_rules()
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    css = build()
    if "--check" in sys.argv:
        same = OUT.read_text(encoding="utf-8") == css
        print("phase06-fit.css up to date" if same else "phase06-fit.css differs from the generator")
        sys.exit(0 if same else 1)
    sys.stdout.write(css)
