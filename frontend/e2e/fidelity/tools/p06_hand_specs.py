"""Hand specs of the PHASE_06 pages 18, 19, 20 and 24 (06.5; README.md "PHASE_06 pages").

``13_20_engineering_supply/index.html`` and ``21_28_production_quality/index.html`` have no ``assets/`` in the
handoff (they do not render); the contact-sheet renders are the targets, as for pages 13-17 (README.md "PHASE_03
hand pages", "PHASE_04 pages"):

* 18 (top-right), 19 (bottom-left), 20 (bottom-right) of ``13_20/previews/contact_release_warehouse_supply.jpg``
  (page 17 is its top-left). They use the 13_20 template of 13 / 14 / 15 / 16 / 17, so the method of
  ``p04_hand_specs.py`` applies unchanged (template page 17; its shell boxes; 1180 = the 1440 x / w with y / h x
  1376 / 1116; 390 = body stacked in one column with the template heights, table x 3.78 of its 1440 height; 768 =
  the 390 boxes with y / h x 390 / 704). The right edge of 18 is hidden by the expanded side-menu overlay of the
  capture (as 13 / 14 / 15): its width puts the visible left padding on the right too.
* 24 (bottom-right of ``21_28/previews/contact_21_24.jpg``, 1700 x 1160): the 21_28 template (four KPI cards; a
  side column «استاندارد بازرسی» / «هشدارها» beside «چرخه و جریان عملیاتی» / «بازرسی محموله‌ها»; bottom
  «قواعد تخصصی» | «تسک‌ها و رویدادهای اخیر»). Boxes read off a 2x crop of the sheet (sheet = 860 + crop / 2,
  595 + crop / 2): content x 866, top y 621, width 557.5; page origin 866 / 601, width 578 (side rail included). Shell
  regions are page 17's (the catalogue's shared shell, as for every page at 768 / 390). Same 1180 / 768 / 390 rules.
  08.5 (the page is whole now): the labels that the PHASE_06 part could not show are added from the same render - the owner
  chip, both table buttons, the search label, the table columns, the five facts, the history link, the traceability bar -
  and the rule rows are check badges, as in the render (06.5 listed dots). No box and no other form value changed.
* Labels: the visible headings / labels of the picture, never its numbers or demo rows; the chips of 24 are the
  catalogue titles of pages 21-28 as far as readable at the sheet resolution (read by eye).
* Structure: the region's 1440 box in the sheet at every width (config.ts SHEET_FRAMES).

Run from frontend/: python3 e2e/fidelity/tools/p06_hand_specs.py (writes specs/page-18/19/20/24.json; deterministic,
it never reads its own output).
"""

import copy
import hashlib
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SPECS = HERE.parent / "specs"
REPO = HERE.parents[3]
SHEET_13_20 = "handoff/08_UI_AND_UX/DESIGN_CATALOG_52/13_20_engineering_supply/previews/contact_release_warehouse_supply.jpg"
SHEET_21_28 = "handoff/08_UI_AND_UX/DESIGN_CATALOG_52/21_28_production_quality/previews/contact_21_24.jpg"
CW = {"1440": 1376, "1180": 1116, "768": 704, "390": 390}
TABLE_390 = 3.78
SHELL = ("side-menu", "topbar", "topbar-search", "topbar-date", "topbar-user", "menu-toggle")
CHIPS_13_20 = [
    "مدیریت مقر و جیگ",
    "نقشه و عملیات لیویس",
    "ویرایشگر BOM و کنترل معنایی",
    "مسیر عملیات و OPC",
    "بسته فنی و آزادسازی مهندسی",
    "جداسازی و رزرو مواد",
    "کسری‌ها و پرونده GAP",
    "نیازسنجی و تأمین تجمیعی",
]
CHIPS_21_28 = [
    "مدیریت برش و تحویل دسته‌های تولید",
    "مدیریت اجرای خطوط تولید",
    "ترمینال اپراتور",
    "تضمین کیفیت مواد و قرنطینه (QA)",
    "کنترل کیفیت نهایی و درجه‌بندی (QC)",
    "انبار محصول نهایی و تحویل از تولید",
    "ارسال، حواله و تحویل مشتری",
]
ACT = ["منبع و مالک داده", "قواعد و کنترل‌ها"]


def r4(v: float) -> float:
    return round(v, 4)


def box(frame: dict, x0: float, y0: float, x1: float, y1: float) -> dict:
    ox, oy, w = frame["content"]
    return {"x": r4((x0 - ox) / w), "y": r4((y0 - oy) / w), "w": r4((x1 - x0) / w), "h": r4((y1 - y0) / w)}


# ------------------------------------------------------------------- pages 18 / 19 / 20 (template 17)
T_PAGES = {
    "18": {
        "title_fa": "جداسازی و رزرو مواد",
        "route": "/warehouse/separations/{separation_id}",
        "ready_testid": "separation-page",
        "frame": {"content": (1294, 197, 974), "origin": (1294, 152), "page_w": 1019},
        "where": "top-right panel; one desktop render scaled to ~1019 sheet px (content x 1294, top y 197, width 974)",
        "regions": {
            "page-header": ((2092, 210, 2252, 260), ["جداسازی و رزرو مواد"]),
            "header-actions": ((1308, 233, 1510, 255), [*ACT, "رزرو منتخب"]),
            "page-chips": ((1388, 271, 2252, 290), CHIPS_13_20),
            "kpis": ((1308, 305, 2252, 373), ["رزرو کامل", "کسری‌ها", "Hold کیفی"]),
            "filters": ((1785, 380, 2252, 417), ["وضعیت اطلاعات", "جستجو در جدول"]),
            "qa-gate": ((1308, 427, 1606, 680), ["کنترل‌های پیش از تأیید"]),
            "visual": ((1615, 427, 2252, 680), ["انبار آزاد", "انبار سبز", "GAP", "گرید سفارش", "بسته فنی", "وضعیت جداسازی", "تاریخ نیاز"]),
            "table": ((1308, 692, 2252, 925), ["کد", "نیاز BOM", "گرید Lot", "رزرو قطعی", "وضعیت", "عملیات"]),
            "tasks": ((1308, 937, 1775, 1022), ["تسک‌ها و هشدارهای مرتبط"]),
            "process": ((1785, 937, 2252, 1022), ["مسیر فرآیند و مالکیت", "BOM", "رزرو Lot", "انبار سبز", "تحویل"]),
        },
        "hidden": "the expanded side-menu overlay of the capture hides the right edge (the first KPI title, the visual panel title, the first table column): a capture flaw, those labels are not required",
    },
    "19": {
        "title_fa": "کسری‌ها و پرونده GAP",
        "route": "/warehouse/gaps/{gap_case_id}",
        "ready_testid": "gap-page",
        "frame": {"content": (53, 1250, 984), "origin": (53, 1193), "page_w": 1032},
        "where": "bottom-left panel; one desktop render scaled to 1032 sheet px (content x 53, top y 1250, width 984; side rail 1040..1085)",
        "regions": {
            "page-header": ((860, 1265, 1022, 1312), ["کسری‌ها و پرونده GAP"]),
            "header-actions": ((68, 1287, 273, 1308), [*ACT, "ایجاد GAP"]),
            "page-chips": ((120, 1327, 1022, 1346), CHIPS_13_20),
            "kpis": ((68, 1363, 1022, 1432), ["GAP باز", "بحرانی", "وعده تغییر یافته", "در انتظار تأیید انبار"]),
            "filters": ((533, 1440, 1022, 1478), ["شناسه محصول / سریال", "وضعیت اطلاعات", "جستجو در جدول"]),
            "qa-gate": ((68, 1490, 368, 1750), ["کنترل‌های پیش از تأیید"]),
            "visual": ((378, 1490, 1022, 1750), ["گردش پرونده کسری", "Serial", "مرجع کسری", "ماده", "مقدار کسری", "اولویت", "آخرین وعده"]),
            "table": ((68, 1765, 1022, 1968), ["GAPهای مرتبط", "پرونده", "سریال", "ماده", "کسری", "مرحله", "اولویت", "عملیات"]),
            "tasks": ((68, 1980, 540, 2070), ["تسک‌ها و هشدارهای مرتبط"]),
            "process": ((550, 1980, 1022, 2070), ["مسیر فرآیند و مالکیت", "GAP", "تأمین", "دریافت انبار", "بستن"]),
        },
        "hidden": "nothing hidden (no side-menu overlay in this render)",
    },
    "20": {
        "title_fa": "نیازسنجی و تأمین تجمیعی",
        "route": "/supply/requirements",
        "ready_testid": "requirements-page",
        "frame": {"content": (1293, 1248, 984), "origin": (1293, 1193), "page_w": 1032},
        "where": "bottom-right panel; one desktop render scaled to 1032 sheet px (content x 1293, top y 1248, width 984; side rail 2275..2325)",
        "regions": {
            "page-header": ((2085, 1262, 2262, 1313), ["نیازسنجی و تأمین تجمیعی"]),
            "header-actions": ((1308, 1287, 1510, 1308), [*ACT, "بازمحاسبه نیاز"]),
            "page-chips": ((1360, 1327, 2262, 1346), CHIPS_13_20),
            "kpis": ((1308, 1362, 2262, 1432), ["برنامه انتخاب‌شده", "BOM پوشش‌دهنده", "مواد با کسری", "وعده‌های در خطر"]),
            "filters": ((1773, 1440, 2262, 1478), ["جستجو در جدول"]),
            "qa-gate": ((1308, 1490, 1608, 1750), ["کنترل‌های پیش از تأیید"]),
            "visual": ((1618, 1490, 2262, 1750), ["تحلیل مواد تجمیعی", "مشتری / برند", "برنامه", "دوره", "نوع تقاضا", "گرید کیفی", "اطلاعات موجودی"]),
            "table": ((1308, 1765, 2262, 1968), ["خالص‌سازی نیاز مواد", "ماده", "تقاضای ناخالص", "موجودی واجد شرایط", "رزروهای مرتبط", "نیاز خالص", "اقدام", "عملیات"]),
            "tasks": ((1308, 1980, 1780, 2070), ["تسک‌ها و هشدارهای مرتبط"]),
            "process": ((1790, 1980, 2262, 2070), ["مسیر فرآیند و مالکیت", "Forecast", "MRP", "خرید", "دریافت"]),
        },
        "hidden": "nothing hidden; the filter labels of the render other than the table search («شناسه محصول / سریال», «وضعیت اطلاعات») filter a run list that is PLANNED in 0.17.0-draft and are not required",
    },
}
T_STACK = [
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

# ------------------------------------------------------------------- page 24 (21_28 template)
# normalised content boxes (x, y, w, h) / content width, read off the 2x crop (content x 12, top 52, width 1115)
P24 = {
    "page-header": ((0.648, 0.0386, 0.3345, 0.0628), "header", "سربرگ و عنوان صفحه", ["ماژول مالک: تضمین کیفیت", "تضمین کیفیت مواد و قرنطینه (QA)"]),
    "header-actions": ((0.0143, 0.0547, 0.2215, 0.0287), "actions", "دکمه‌های اقدام صفحه", [*ACT, "ثبت نتیجه بازرسی"]),
    "page-chips": ((0.0143, 0.113, 0.9686, 0.0287), "tabs", "نوار صفحات ۲۱ تا ۲۸", CHIPS_21_28),
    "kpis": ((0.0143, 0.1552, 0.9686, 0.0834), "kpis", "کارت‌های شاخص (KPI)", ["کالا در انتظار بازرسی", "کالا قرنطینه", "قبول‌شده امروز", "استاندارد فعال"]),
    "flow": ((0.2852, 0.2511, 0.6978, 0.191), "chart", "چرخه و جریان عملیاتی", ["چرخه و جریان عملیاتی", "ثبت رسید", "نمونه‌برداری", "بازرسی ورودی", "تخصیص گرید", "آزاد / Hold / رد", "Traceability"]),
    "table": ((0.2852, 0.4538, 0.6978, 0.2637), "table", "بازرسی محموله‌ها", ["بازرسی محموله‌ها", "افزودن نمونه", "کنترل داده‌ها", "جستجو در جدول", "شناسه Lot", "ماده", "تأمین‌کننده", "گرید پیشنهادی", "نمونه", "نتیجه اولیه", "وضعیت"]),
    "standard": ((0.0161, 0.2511, 0.2601, 0.330), "panel", "استاندارد بازرسی", ["استاندارد بازرسی", "مشتری", "گرید لازم", "نسخه استاندارد", "شیوه نمونه‌برداری", "تخصیص مواد"]),
    "alerts": ((0.0161, 0.5919, 0.2601, 0.1238), "events", "هشدارها و تصمیم‌های لازم", ["هشدارها و تصمیم‌های لازم", "قابل پیگیری"]),
    "tasks": ((0.505, 0.730, 0.478, 0.1247), "events", "تسک‌ها و رویدادهای اخیر", ["تسک‌ها و رویدادهای اخیر", "مشاهده تاریخچه"]),
    "rules": ((0.0161, 0.730, 0.478, 0.1247), "events", "قواعد تخصصی این صفحه", ["قواعد تخصصی این صفحه"]),
}
P24_FORM = {
    "page-header": {"features": {}},
    "header-actions": {"features": {"buttons": 3, "row_controls": 3}},
    "page-chips": {"features": {"row_controls": 8}},
    "kpis": {"features": {"cards": 4, "big_px": 20}},
    "flow": {"features": {"circles": 5}},
    "table": {"features": {"tables": 1, "buttons": 2}, "data_rows": True},
    "standard": {"features": {"cards": 4}},
    "alerts": {"features": {"cards": 2}, "data_rows": True},
    "tasks": {"features": {"dots": 2}, "data_rows": True},
    "rules": {"features": {"icons": 3}, "data_rows": True},
}
P24_STACK = [
    ("page-header", 0.03, 0.2),
    ("header-actions", 0.27, 0.11),
    ("page-chips", 0.42, 0.11),
    ("kpis", 0.57, 0.64),
    ("flow", 1.25, 0.95),
    ("table", None, None),
    ("standard", None, 1.25),
    ("alerts", None, 0.55),
    ("tasks", None, 0.5),
    ("rules", None, 0.5),
]
# pixels of the 2x crop -> sheet: page left crop 12, top crop 12, rail right edge crop 1168
P24_FRAME = {"content": (866, 621, 557.5), "origin": (866, 601), "page_w": 578}


def stack_of(order: list, table_h: float) -> dict:
    y = 0.0
    out: dict[str, tuple[float, float]] = {}
    for rid, sy, sh in order:
        if sh is None:
            sh = r4(table_h * TABLE_390)
        if sy is None:
            sy = y
        out[rid] = (sy, sh)
        y = r4(sy + sh + 0.04)
    return out


def boxes_of(b: dict, sy: float, sh: float) -> dict:
    k = CW["1440"] / CW["1180"]
    return {
        "1440": b,
        "1180": {"x": b["x"], "y": r4(b["y"] * k), "w": b["w"], "h": r4(b["h"] * k)},
        "768": {"x": 0.033, "y": r4(sy * CW["390"] / CW["768"]), "w": 0.933, "h": r4(sh * CW["390"] / CW["768"])},
        "390": {"x": 0.033, "y": sy, "w": 0.933, "h": sh},
    }


def note(page: str, sheet: str, where: str, hidden: str, extra: str) -> str:
    return (
        "HAND-AUTHORED (PHASE_06 / 06.5; generated by e2e/fidelity/tools/p06_hand_specs.py): the catalogue html of this "
        "page has no assets/ in the handoff, so it does not render; the contact-sheet render is the target, as for "
        f"pages 13-17. Boxes read off {sheet.rsplit('/', 1)[1]} by eye ({where}). 1180 = the 1440 x / w with y / h x "
        "1376/1116; 390 = shell regions of page 17 (page-29.json copies), body stacked in one column in reading order "
        "(table x 3.78 of its 1440 height); 768 = page 17's shell, body = the 390 boxes with y / h x 390/704. "
        f"Assumptions: no laptop / tablet / phone render exists. Labels are the visible headings / labels, never numbers "
        f"or demo rows; {hidden}. {extra} STRUCTURE: the region's 1440 box in the sheet at every width (config.ts "
        "SHEET_FRAMES). Style refs (radius 12, border 1, shadow) as 13 / 17."
    )


def main() -> None:
    tpl = json.loads((SPECS / "page-17.json").read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in tpl["regions"]}
    shell = [copy.deepcopy(by_id[rid]) for rid in SHELL]
    sha = {s: hashlib.sha256((REPO / s).read_bytes()).hexdigest() for s in (SHEET_13_20, SHEET_21_28)}
    for page, p in T_PAGES.items():
        frame = p["frame"]
        th = (p["regions"]["table"][0][3] - p["regions"]["table"][0][1]) / frame["content"][2]
        st = stack_of(T_STACK, th)
        regions = copy.deepcopy(shell)
        for rid, ((x0, y0, x1, y1), labels) in p["regions"].items():
            reg = copy.deepcopy(by_id[rid])
            reg["children"] = labels
            if rid == "page-chips":
                reg["label_fa"] = "نوار صفحات ۱۳ تا ۲۰"
            bx = boxes_of(box(frame, x0, y0, x1, y1), *st[rid])
            for w, at in reg["widths"].items():
                if at:
                    at["box"] = bx[w]
            regions.append(reg)
        write(page, p["title_fa"], p["route"], p["ready_testid"], SHEET_13_20, sha[SHEET_13_20], tpl,
              note(page, SHEET_13_20, p["where"], p["hidden"], "FORM: the template's form (KPI cards with a big value, QA-gate bullets, styled buttons, table, task dots, process card)."), regions)
    # page 24
    st = stack_of(P24_STACK, P24["table"][0][3])
    regions = copy.deepcopy(shell)
    for rid, ((x, y, w, h), kind, label, labels) in P24.items():
        bx = boxes_of({"x": x, "y": y, "w": w, "h": h}, *st[rid])
        widths = {}
        for wd in ("1440", "1180", "768", "390"):
            at: dict = {"box": bx[wd]}
            if kind == "header":
                at["heading_px"] = 24 if wd != "390" else 20
            if kind in ("kpis", "chart", "table", "panel", "events"):
                at.update({"radius": 12, "border": 1, "shadow": True})
            if kind == "kpis":
                at["items"] = 4
            if kind == "tabs":
                at["items"] = 8 if wd != "390" else 3
            form = copy.deepcopy(P24_FORM[rid])
            if rid == "page-chips" and wd == "390":
                form["features"]["row_controls"] = 3
            form["hand"] = True
            at["form"] = form
            widths[wd] = at
        regions.append({"id": rid, "label_fa": label, "kind": kind, "frame": "content", "children": labels, "widths": widths})
    write("24", "تضمین کیفیت مواد و قرنطینه (QA)", "/qa/materials", "qa-page", SHEET_21_28, sha[SHEET_21_28], tpl,
          note("24", SHEET_21_28, "bottom-right panel of contact_21_24.jpg; a 2x crop of the sheet, content x 866, top y 621, width 557.5 sheet px", "the chip of page 28 is cut at the sheet edge (its label is not required)",
               "FORM: four KPI cards with a big value, a five-step cycle of circled icons, the lot table, four status cards in the standard panel, alert cards, dotted task rows and rule rows with a check badge. 08.5: labels of the whole page added from the same render; the boxes are those of 06.5. The pill «الزام طراحی» of the rules is a caption of the prototype."),
          regions)


def write(page: str, title: str, route: str, ready: str, sheet: str, sha: str, tpl: dict, source_note: str, regions: list) -> None:
    spec = {
        "schema": 1,
        "page": page,
        "title_fa": title,
        "route": route,
        "ready_testid": ready,
        "authored": "hand",
        "source_note": source_note,
        "mockup": {"files": [{"path": sheet, "sha256": sha}]},
        "excluded": tpl["excluded"],
        "widths": copy.deepcopy(tpl["widths"]),
        "regions": regions,
    }
    text = json.dumps(spec, indent=2, ensure_ascii=False) + "\n"
    (SPECS / f"page-{page}.json").write_text(text, encoding="utf-8", newline="\n")
    print(f"page-{page}.json: {len(regions)} regions")


if __name__ == "__main__":
    main()
