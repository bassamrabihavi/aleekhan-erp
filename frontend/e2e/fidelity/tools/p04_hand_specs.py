"""Hand specs of the PHASE_04 pages 15 and 16 (04.8, REV-0452; README.md "PHASE_04 pages").

``13_20_engineering_supply/index.html`` has no ``assets/`` in the handoff (it does not render); the employer approved
the bottom-left (15) and bottom-right (16) renders of ``previews/contact_engineering.jpg`` (docs/ui/MOCKUP_SIGNOFF.md
rows 15, 16). Both use the PHASE_03 template of pages 13 / 14 / 17, so the method of those hand specs applies
unchanged (README.md "PHASE_03 hand pages" and its 03.5 amendment, ``p03_rescale.py``):

* 1440: boxes read off the sheet (sheet pixels below; content boxes / the content width, page boxes / the page
  width). Page 15: content x 50, top y 1247, width 977 (its right edge hidden by the expanded side menu of the
  capture, a capture flaw: the width puts the visible left padding of 18 px on the right too, as 13 / 14);
  page 16: content x 1293, top y 1244, width 877 (rail 2170..2210; page origin 1293 / 1193, width 917).
* 1180: content boxes keep the 1440 x / w with y / h x 1376 / 1116; shell = the 1440 shell boxes.
* 390: shell regions from the template page at 390 (13 for 15, 17 for 16: the copies of page-29.json); the body is the
  1440 sections stacked in one column in reading order with the template's estimated heights (the table height
  scaled from its 1440 height as on 13 / 14 / 17: x 3.78).
* 768: shell regions from the template page at 768; content boxes = the 390 boxes with y / h x 390 / 704.
* Labels: the visible headings / labels of the picture, never its numbers or demo rows; form features counted off the
  same picture by eye (the template's form of 13 / 17; 15 / 16 draw the tree / graph as boxes, not as an image).
* Structure: the region's 1440 box in the sheet at every width (config.ts SHEET_FRAMES).

Run from frontend/: python e2e/fidelity/tools/p04_hand_specs.py (writes specs/page-15.json and page-16.json; the
generator is deterministic and re-runnable: it never reads its own output).
"""

import copy
import hashlib
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SPECS = HERE.parent / "specs"
REPO = HERE.parents[3]
SHEET = "handoff/08_UI_AND_UX/DESIGN_CATALOG_52/13_20_engineering_supply/previews/contact_engineering.jpg"
CW = {"1440": 1376, "1180": 1116, "768": 704, "390": 390}
TABLE_390 = 3.78  # 390 table height / 1440 table height on 13 / 14 / 17 (0.78 / 0.2071, 1.22 / 0.3223)
SHELL = ("side-menu", "topbar", "topbar-search", "topbar-date", "topbar-user", "menu-toggle")
CHIPS = [
    "مدیریت مقر و جیگ",
    "نقشه و عملیات لیویس",
    "ویرایشگر BOM و کنترل معنایی",
    "مسیر عملیات و OPC",
    "بسته فنی و آزادسازی مهندسی",
    "جداسازی و رزرو مواد",
    "کسری‌ها و پرونده GAP",
    "نیازسنجی و تأمین تجمیعی",
]


def r4(v: float) -> float:
    return round(v, 4)


def box(frame: dict, x0: float, y0: float, x1: float, y1: float, *, page: bool = False) -> dict:
    if page:
        ox, oy, w = frame["origin"][0], frame["origin"][1], frame["page_w"]
    else:
        ox, oy, w = frame["content"][0], frame["content"][1], frame["content"][2]
    return {"x": r4((x0 - ox) / w), "y": r4((y0 - oy) / w), "w": r4((x1 - x0) / w), "h": r4((y1 - y0) / w)}


# sheet-pixel boxes (x0, y0, x1, y1) read off contact_engineering.jpg (2500 x 2260)
PAGES = {
    "15": {
        "title_fa": "ویرایشگر BOM و کنترل معنایی",
        "route": "/engineering/bom/{bom_revision_id}",
        "ready_testid": "bom-page",
        "template": "13",
        "frame": {"content": (50, 1247, 977), "origin": (50, 1203), "page_w": 993},
        "where": "bottom-left panel; one desktop render scaled to 993 sheet px (content x 50, top y 1247, width 977)",
        "shell": {
            "side-menu": ((1002, 1203, 1043, 1823), True),
            "topbar": ((50, 1203, 1002, 1247), True),
            "topbar-search": ((427, 1212, 820, 1236), True),
            "topbar-date": ((126, 1218, 171, 1231), True),
            "topbar-user": ((68, 1214, 90, 1236), True),
        },
        "regions": {
            "page-header": ((810, 1258, 1010, 1312), ["BOM و کنترل معنایی"]),
            "header-actions": ((67, 1283, 276, 1305), ["منبع و مالک داده", "قواعد و کنترل‌ها", "افزودن متریال"]),
            "page-chips": ((148, 1321, 1010, 1341), CHIPS),
            "kpis": ((68, 1357, 1008, 1421), ["پوشش کد معتبر", "Revision", "مغایرت نام و کد"]),
            "filters": ((545, 1433, 1010, 1467), ["وضعیت اطلاعات", "جستجو در جدول"]),
            "qa-gate": ((68, 1477, 365, 1732), ["کنترل‌های پیش از تأیید"]),
            "visual": ((374, 1477, 1010, 1732), ["منبع الگو", "تعداد مبنا", "OPC مرتبط", "وضعیت BOM"]),
            "table": ((68, 1742, 1012, 1976), ["عنوان استاندارد", "نقش", "مصرف خالص", "واحد", "پرت", "عملیات"]),
            "tasks": ((68, 1985, 535, 2073), ["تسک‌ها و هشدارهای مرتبط"]),
            "process": ((545, 1985, 1012, 2073), ["مسیر فرآیند و مالکیت", "DXF", "AutoBOM", "بازبینی", "تأیید"]),
        },
        "hidden": "the expanded side-menu overlay of the capture hides the right edge (title start, the visual panel title, the fourth KPI card, the filter for product / serial and the first table column): a capture flaw (sign-off row 15), those labels are not required",
    },
    "16": {
        "title_fa": "مسیر عملیات و OPC",
        "route": "/engineering/opc/{opc_revision_id}",
        "ready_testid": "opc-page",
        "template": "17",
        "frame": {"content": (1293, 1244, 877), "origin": (1293, 1193), "page_w": 917},
        "where": "bottom-right panel; one desktop render scaled to 917 sheet px (page origin 1293 / 1193; content x 1293, top y 1244, width 877; side rail 2170..2210)",
        # the shell of this render is drawn taller than the shared app shell of the same catalogue family (its top bar
        # 51 sheet px against 41 px on page 17 at the same scale; a capture difference): the shared-shell rule keeps
        # page 17's shell boxes (the same shell, README.md), as for every page at 768 / 390
        "shell": {},
        "regions": {
            "page-header": ((1989, 1257, 2155, 1300), ["مسیر عملیات و OPC"]),
            "header-actions": ((1305, 1277, 1502, 1297), ["منبع و مالک داده", "قواعد و کنترل‌ها", "افزودن عملیات"]),
            "page-chips": ((1353, 1312, 2154, 1331), CHIPS),
            "kpis": ((1305, 1345, 2155, 1406), ["عملیات استاندارد", "زمان نفر", "زمان انتظار", "خطاهای وابستگی"]),
            "filters": ((1721, 1416, 2154, 1447), ["شناسه محصول / سریال", "وضعیت اطلاعات", "جستجو در جدول"]),
            "qa-gate": ((1306, 1457, 1573, 1693), ["کنترل‌های پیش از تأیید"]),
            "visual": (
                (1582, 1457, 2154, 1693),
                ["گراف وابستگی عملیات", "Style", "OPC Revision", "تدوین‌کننده", "تأییدکننده", "روش زمان‌سنجی", "تخصیص خط"],
            ),
            "table": (
                (1306, 1702, 2154, 1985),
                ["جدول عملیات و زمان استاندارد", "شناسه", "عملیات", "زمان", "منبع موردنیاز", "پیش‌نیاز", "وضعیت"],
            ),
            "tasks": ((1306, 1996, 1725, 2075), ["تسک‌ها و هشدارهای مرتبط"]),
            "process": ((1735, 1996, 2154, 2075), ["مسیر فرآیند و مالکیت", "نمونه‌سازی", "زمان‌سنجی", "مهندسی", "Planning"]),
        },
        "hidden": "nothing hidden (no side-menu overlay in this render)",
    },
}
# 390 stacked one-column layout (y, h) of the template pages (13 / 14 / 17); the table height follows its 1440 height
STACK = [
    ("page-header", 0.03, 0.2),
    ("header-actions", 0.27, 0.11),
    ("page-chips", 0.42, 0.11),
    ("kpis", 0.57, 0.64),
    ("filters", 1.25, 0.56),
    ("qa-gate", 1.85, 0.84),
    ("visual", 2.73, 1.06),
    ("table", 3.83, None),
    ("tasks", None, 0.42),
    ("process", None, 0.42),
]


def main() -> None:
    sha = hashlib.sha256((REPO / SHEET).read_bytes()).hexdigest()
    for page, p in PAGES.items():
        tpl = json.loads((SPECS / f"page-{p['template']}.json").read_text(encoding="utf-8"))
        by_id = {r["id"]: r for r in tpl["regions"]}
        frame = {"content": p["frame"]["content"], "origin": p["frame"]["origin"], "page_w": p["frame"]["page_w"]}
        regions = []
        for rid in SHELL:
            reg = copy.deepcopy(by_id[rid])
            if rid in p["shell"]:
                (x0, y0, x1, y1), _ = p["shell"][rid]
                b = box(frame, x0, y0, x1, y1, page=True)
                for w in ("1440", "1180"):
                    if reg["widths"].get(w):
                        reg["widths"][w]["box"] = b
            regions.append(reg)
        y = 0.0
        stack: dict[str, tuple[float, float]] = {}
        for rid, sy, sh in STACK:
            (x0, y0, x1, y1), _ = p["regions"][rid]
            if sh is None:
                sh = r4((y1 - y0) / frame["content"][2] * TABLE_390)
            if sy is None:
                sy = y
            stack[rid] = (sy, sh)
            y = r4(sy + sh + 0.04)
        for rid, ((x0, y0, x1, y1), labels) in p["regions"].items():
            reg = copy.deepcopy(by_id[rid])
            reg["children"] = labels
            b = box(frame, x0, y0, x1, y1)
            k = CW["1440"] / CW["1180"]
            sy, sh = stack[rid]
            b390 = {"x": 0.033, "y": sy, "w": 0.933, "h": sh}
            b768 = {"x": 0.033, "y": r4(sy * CW["390"] / CW["768"]), "w": 0.933, "h": r4(sh * CW["390"] / CW["768"])}
            boxes = {"1440": b, "1180": {"x": b["x"], "y": r4(b["y"] * k), "w": b["w"], "h": r4(b["h"] * k)}, "768": b768, "390": b390}
            for w, at in reg["widths"].items():
                if at:
                    at["box"] = boxes[w]
                    if rid == "visual" and "image" in at.get("form", {}).get("features", {}):
                        del at["form"]["features"]["image"]  # a tree / graph of boxes, not a drawing image
            regions.append(reg)
        spec = {
            "schema": 1,
            "page": page,
            "title_fa": p["title_fa"],
            "route": p["route"],
            "ready_testid": p["ready_testid"],
            "authored": "hand",
            "source_note": (
                "HAND-AUTHORED (PHASE_04 / 04.8, REV-0452; generated by e2e/fidelity/tools/p04_hand_specs.py): "
                "13_20_engineering_supply/index.html has no assets/ in the handoff, so it does not render; the employer "
                f"approved the contact-sheet render as the target (docs/ui/MOCKUP_SIGNOFF.md row {int(page)}). Boxes "
                f"read off contact_engineering.jpg by eye ({p['where']}), with the template of pages 13 / 14 / 17 "
                "(README.md 'PHASE_03 hand pages' and its 03.5 amendment): 1180 = the 1440 x / w with y / h x "
                "1376/1116; 390 = shell regions of the template page (page-29.json copies), body stacked in one column "
                "in reading order with the template heights (table x 3.78 of its 1440 height); 768 = the template "
                "shell, body = the 390 boxes with y / h x 390/704. Assumptions: no laptop / tablet / phone render "
                f"exists. Labels are the visible headings / labels, never numbers or demo rows; {p['hidden']}. FORM: "
                "the template's form (KPI cards with a big value, QA-gate bullets, styled buttons, table, task dots, "
                "process card); the tree / graph is drawn with boxes, not an image slot. STRUCTURE: the region's 1440 box "
                "in the sheet at every width (config.ts SHEET_FRAMES). Style refs (radius 12, border 1, shadow) as 13 / 17."
            ),
            "mockup": {"files": [{"path": SHEET, "sha256": sha}]},
            "excluded": tpl["excluded"],
            "widths": copy.deepcopy(tpl["widths"]),
            "regions": regions,
        }
        text = json.dumps(spec, indent=2, ensure_ascii=False) + "\n"
        (SPECS / f"page-{page}.json").write_text(text, encoding="utf-8", newline="\n")
        print(f"page-{page}.json: {len(regions)} regions")


if __name__ == "__main__":
    main()
