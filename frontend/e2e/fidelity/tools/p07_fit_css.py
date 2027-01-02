"""Writes ``src/styles/phase07-fit.css`` (07.5, DEC-061) from the specs of the PHASE_07 pages, with the reader and the
writer of ``p06_fit_css.py`` (page 24, the same 21_28 template). Heading, page chips and KPI cards take the distances and
the heights of their spec boxes; every body region gets spec height x page / content ratio, in cqw of the
page container: as height where its content depends on the data (KEEPS: it scrolls inside, phase07.css .p7scroll, REV-1961,
REV-2121), as min-height where the page alone decides what stands there (cycle and rules). Each of these heights has a floor: the
pixels it has at the measured width of its band. So a window between two measured widths, or a zoomed one, never gets a
lower panel than the measured one, and the measured widths themselves are unchanged (REV-2164).

Run from frontend/: ``python3 e2e/fidelity/tools/p07_fit_css.py > src/styles/phase07-fit.css`` (``--check`` compares).
"""

from __future__ import annotations

import sys

from p06_fit_css import MAINW, MEDIA5, P24_MEDIA, PAD, STYLES, box, emit, spec

OUT = STYLES / "phase07-fit.css"
CONTENT = {"1440": 1376, "1180": 1116, "768": 704, "390": 390}
TOP = {"1440": 20, "1180": 18, "768": 14, "390": 10}  # px of the page above its first line (phase03 .page padding)
PAGES = {
    "23": ("flow", "table", "work", "alerts", "tasks", "rules"),
    "28": ("flow", "table", "oversight", "alerts", "tasks", "rules"),
    "22": ("flow", "table", "resources", "alerts", "tasks", "rules"),
}

#: the regions whose content depends on the data: they keep the room of the picture
KEEPS = ("table", "work", "resources", "oversight", "alerts", "tasks")


def heading(page: str) -> list[tuple[str | None, str, list[str]]]:
    """The regions above the body, one under the other at the distances of the picture."""
    out: list[tuple[str | None, str, list[str]]] = []
    root = f".p7t.p3page--p{page}"
    for w, media in P24_MEDIA.items():
        cw = CONTENT[w]
        f = 100 * cw / (cw - 2 * spec(page)["widths"][w]["content_pad_px"])
        head, act, chips, kpis = (box(page, r, w) for r in ("page-header", "header-actions", "page-chips", "kpis"))
        body = box(page, PAGES[page][0] if w in ("1440", "1180") else PAGES[page][2], w)
        assert head and act and chips and kpis and body

        def u(v: float, f: float = f) -> str:
            return f"{v * f:.1f}cqw"

        start = f"margin-block: calc({u(head['y'])} - {TOP[w]}px) 0;"
        if w in ("1440", "1180"):
            out += [
                (media, f"{root} .p3head", ["flex-direction: row;", "align-items: flex-start;", start, f"min-height: {u(chips['y'] - head['y'])};"]),
                (media, f"{root} .p3head__intro", [f"width: {u(head['w'])};", f"min-height: {u(head['h'])};"]),
                (media, f"{root} .p3head__actions", [f"width: {u(act['w'])};", f"min-height: {u(act['h'])};", f"margin-block-start: {u(act['y'] - head['y'])};"]),
            ]
        else:
            out += [
                (media, f"{root} .p3head", ["flex-direction: column;", "align-items: stretch;", "gap: 0;", start, f"min-height: {u(chips['y'] - head['y'])};"]),
                (media, f"{root} .p3head__intro", ["width: 100%;", "max-width: none;", f"min-height: {u(act['y'] - head['y'] - 0.03)};"]),
                (media, f"{root} .p3head__actions", ["width: 100%;", "margin-block-start: auto;", f"margin-block-end: {u(chips['y'] - act['y'] - act['h'])};"]),
            ]
        out += [
            (media, f"{root} .p3chips", [f"margin-block: 0 {u(kpis['y'] - chips['y'] - chips['h'])};", f"min-height: {u(chips['h'])};"]),
            (media, f'{root} [data-fid="kpis"]', [f"margin-block: 0 {u(body['y'] - kpis['y'] - kpis['h'])};", f"min-height: {u(kpis['h'])};"]),
        ]
    return out


def tall(v: float, inner: float) -> str:
    """``v`` cqw, but not less than it is at the measured width (``inner``: the page without its padding, there)."""
    return f"max({v}cqw, {int(v * inner / 100)}px)"


def rules(page: str) -> list[tuple[str | None, str, list[str]]]:
    out: list[tuple[str | None, str, list[str]]] = []
    for w, media in P24_MEDIA.items():
        cw = CONTENT[w]
        inner = cw - 2 * spec(page)["widths"][w]["content_pad_px"]
        f = cw / inner
        for rid in PAGES[page]:
            b = box(page, rid, w)
            if not b:
                continue
            v = round(b["h"] * f * 100, 1)
            # beside each other, table and alerts take what the panel above leaves of their column (phase07.css), so the
            # column carries the height of both; the alerts have a box in the wide pictures only
            above = {"alerts": PAGES[page][2], "table": "flow"}.get(rid)
            if above and w in ("1440", "1180"):
                a = box(page, above, w)
                assert a
                column = "side" if rid == "alerts" else "main"
                total = round((a["h"] + b["h"]) * f * 100, 1)
                out.append((media, f".p7t--p{page} .p7t__{column}", [f"height: calc({tall(total, inner)} + 12px);"]))
            out.append((media, f'.p7t--p{page} [data-fid="{rid}"]', [f"{'height' if rid in KEEPS else 'min-height'}: {tall(v, inner)};"]))
    return out


HALL = ("kpis", "wall", "hall-alerts", "public-data")


def hall() -> list[str]:
    """Page 48 renders in the 45_52 shell: only the heights of its regions, as page 49."""
    out: list[str] = []
    for w, media in MEDIA5.items():
        out.append(f"@media {media} {{")
        for rid in HALL:
            b = box("48", rid, str(w))
            assert b
            v = round(b["h"] * MAINW[w] / (MAINW[w] - 2 * PAD[w]) * 100, 1)
            out += [f'  .p7hall:not(.p7hall--full) [data-fid="{rid}"] {{', f"    min-height: {tall(v, MAINW[w] - 2 * PAD[w])};", "  }"]
        out.append("}")
    return out


def build() -> str:
    lines = [
        "/* Region geometry of the PHASE_07 pages 22 / 23 / 28 / 48 (07.5, DEC-061), generated by",
        "   e2e/fidelity/tools/p07_fit_css.py from the spec files. `height`: the content depends on the data and scrolls inside. */",
    ]
    for page in PAGES:
        lines.append(f"/* ---- page {page} (21_28 template) ---- */")
        lines += emit(heading(page))
        lines += emit(rules(page))
    lines.append("/* ---- page 48 (45_52 shell) ---- */")
    lines += hall()
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    css = build()
    if "--check" in sys.argv:
        same = OUT.read_text(encoding="utf-8") == css
        print("phase07-fit.css up to date" if same else "phase07-fit.css differs from the generator")
        sys.exit(0 if same else 1)
    sys.stdout.write(css)
