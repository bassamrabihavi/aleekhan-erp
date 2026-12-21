"""Writes ``src/styles/phase05-fit.css`` (05.5, DEC-061) from the PHASE_05 spec files.

Region heights of pages 3 / 30 / 31 / 32 / 51 follow the approved mockup proportions: spec box height (normalised by
the mockup content width) x content width / page width, in ``cqw`` of the page container (``.tower`` / ``.p5fit``
with ``container-type: inline-size``). They are MIN heights: content may grow taller and is never clipped; long
tables of 30 / 31 / 32 / 51 scroll inside their own keyboard-reachable wrap (``TableWrap``, tabindex 0).

Usage (from ``frontend``): ``python3 e2e/fidelity/tools/p05_fit_css.py > src/styles/phase05-fit.css``
(``--check`` compares with the committed file and exits 1 on a difference).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = str(HERE.parent / "specs" / "page-{}.json")
OUT = HERE.parents[2] / "src" / "styles" / "phase05-fit.css"
# built content width (main) and page padding per acceptance width; media bands of the built layout
MAINW = {1440: 1376, 1180: 1116, 768: 704, 390: 390}
PAD = {1440: 20, 1180: 18, 768: 14, 390: 10}
MEDIA = {
    1440: "(min-width: 1391px)",
    1180: "(min-width: 1101px) and (max-width: 1390px)",
    768: "(min-width: 641px) and (max-width: 1100px)",
    390: "(max-width: 640px)",
}
WIDTHS = (1440, 1180, 768, 390)
TOWER = ["gantt", "line-load", "bottlenecks", "risk-serials", "decisions", "commitments"]
PAGES = {
    "30": ["kpis", "program-structure", "double-count", "bom-aggregate", "coverage"],
    "31": ["kpis", "gantt", "risk-commitments", "replanning-rules"],
    "32": ["kpis", "transfer-form", "net-effect", "resources"],
    "51": ["kpis", "machines", "maintenance", "service-flow"],
}
# table regions: px kept for the panel head / notes; the table wrap scrolls inside the remaining height
CAP = {
    ("31", "risk-commitments"): 70,
    ("32", "resources"): 70,
    ("51", "machines"): 110,
    ("51", "maintenance"): 150,
    ("32", "net-effect"): 235,
    ("30", "program-structure"): 150,
}


def cq(page: str, rid: str, w: int, key: str = "h") -> float | None:
    d = json.loads(Path(SPEC.format(page)).read_text(encoding="utf-8"))
    r = next(x for x in d["regions"] if x["id"] == rid)
    b = r["widths"][str(w)]
    if not b:
        return None
    f = MAINW[w] / (MAINW[w] - 2 * PAD[w])
    return round(b["box"][key] * f * 100, 1)


def rule(sel: str, *decls: str, indent: str = "  ") -> list[str]:
    return [f"{indent}{sel} {{", *[f"{indent}  {x}" for x in decls], f"{indent}}}"]


def build() -> str:
    out = [
        "/* Region geometry of page 3 (05.5, DEC-061): heights follow the approved 03_planning proportions (spec boxes x the",
        "   content / page width ratio, in cqw of the page container). Content may grow taller (never clipped). */",
        ".tower {",
        "  container-type: inline-size;",
        "}",
    ]
    for w in WIDTHS:
        out.append(f"@media {MEDIA[w]} {{")
        for r in TOWER:
            out += rule(f'.tower [data-fid="{r}"]', f"min-height: {cq('03', r, w)}cqw;")
        out.append("}")
    for w in (1440, 1180, 768):
        out.append(f"@media {MEDIA[w]} {{")
        out += rule(".tower .towerhead__intro", f"width: {cq('03', 'page-header', w, 'w')}cqw;", "max-width: none;")
        act = cq("03", "header-actions", w, "w")
        out += rule(".tower .towerhead__actions", f"max-width: {round((act or 0) + 1.0, 1)}cqw;")
        out.append("}")
    out.append(f"@media {MEDIA[768]} {{")
    out += rule(".tower .towerhead__intro p", "white-space: normal;")
    out.append("}")
    out += [
        "",
        "/* ---- P5FIT pages 30/31/32/51 ---- */",
        "/* Region geometry of pages 30 / 31 / 32 / 51 (05.5, DEC-061): heights follow the approved 29_36 / 45_52 proportions",
        "   (spec boxes x the content / page width ratio, in cqw of the page container), generated from the spec files.",
        "   Content may grow taller (never clipped); long tables scroll inside their own keyboard-reachable wrap. */",
        ".p5fit {",
        "  container-type: inline-size;",
        "}",
    ]
    for w in WIDTHS:
        out.append(f"@media {MEDIA[w]} {{")
        for p, regs in PAGES.items():
            for r in regs:
                v = cq(p, r, w)
                if v is None:
                    continue
                out += rule(f'.p5fit--p{p} [data-fid="{r}"]', f"min-height: {v}cqw;")
                if (p, r) in CAP:
                    out += rule(
                        f'.p5fit--p{p} [data-fid="{r}"] .p3tablewrap',
                        f"max-height: max(120px, calc({v}cqw - {CAP[(p, r)]}px));",
                        "overflow: auto;",
                    )
        out.append("}")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    css = build()
    if "--check" in sys.argv:
        same = OUT.read_text(encoding="utf-8") == css
        print("phase05-fit.css up to date" if same else "phase05-fit.css differs from the generator")
        sys.exit(0 if same else 1)
    sys.stdout.write(css)
