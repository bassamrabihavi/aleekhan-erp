"""Hand specs of the PHASE_09 pages 26 and 27 (09.5; README.md "PHASE_09 pages").

``21_28_production_quality/index.html`` has no ``assets/`` in the handoff, so it does not render; the targets are the
top-right (26) and the bottom-left (27) render of ``previews/contact_25_28.jpg`` (1700 x 1160), as for page 24. The method is that of
``p06_hand_specs.py`` page 24 (same template): the boxes are read off a 4x crop of the sheet by eye and written here in
sheet pixels; 1180 = the 1440 x / w with y / h x 1376 / 1116; 390 = one column in reading order; 768 = the 390 boxes with
y / h x 390 / 704; shell = page 17's. There is no laptop, tablet or phone render of these pages: those three are assumptions.
The phone height of a region = page 24's phone height of the same place x (this region's 1440 height / page 24's).

Labels are the visible headings and labels. Also required, although they must not be built: «افزودن نمونه» (demo only, both
pages), and on page 27 the «فاکتور» half of the column «حواله / فاکتور» and the row «صدور فاکتور» (REJECTED in PHASE_09_DISCOVERY s.9).
They cost the pages some points; leaving them out would have hidden that. The six labels of the rail inside «کنترل پیش از
خروج» repeat those of the rail in «چرخه و جریان عملیاتی» and are required there; here its six circles are required.

Run from frontend/: python3 e2e/fidelity/tools/p09_hand_specs.py (writes specs/page-26.json and page-27.json; deterministic).
"""

import copy
import hashlib
import json

from p06_hand_specs import ACT, CHIPS_21_28, P24, P24_STACK, REPO, SHELL, SPECS, boxes_of, box, r4, stack_of, write

SHEET = "handoff/08_UI_AND_UX/DESIGN_CATALOG_52/21_28_production_quality/previews/contact_25_28.jpg"
# sheet pixels: the page left of the side rail, below the top bar (= SHEET_FRAMES of config.ts)
FRAME26 = {"content": (866, 42.5, 558.5), "origin": (866, 20), "page_w": 581}
FRAME27 = {"content": (15.8, 622.8, 577.9), "origin": (15.8, 599.7), "page_w": 601.3}
FLOW = ["درخواست بازرگانی", "تأیید موجودی", "حواله راهکاران", "تحویل فروش", "ارسال", "تأیید مشتری"]
# id: (x0, y0, x1, y1 in sheet pixels), kind, label, required labels, form, page 24 region in the same place
P27: dict = {
    "page-header": ((388.4, 643.3, 585.3, 679.5), "header", "سربرگ و عنوان صفحه", ["ارسال، حواله و تحویل مشتری"], {}, "page-header"),
    "header-actions": ((24.4, 654.0, 152.5, 670.3), "actions", "دکمه‌های اقدام صفحه", [*ACT, "ایجاد برنامه ارسال"], {"buttons": 3, "row_controls": 3}, "header-actions"),
    "page-chips": ((23.7, 687.4, 584.8, 703.7), "tabs", "نوار صفحات ۲۱ تا ۲۸", CHIPS_21_28, {"row_controls": 8}, "page-chips"),
    "kpis": ((25.0, 711.0, 584.8, 760.1), "kpis", "کارت‌های شاخص (KPI)", ["درخواست‌های ارسال", "ارسال کامل", "ارسال جزئی", "مسدود کیفی"], {"cards": 4, "big_px": 28}, "kpis"),
    "flow": ((181.2, 766.2, 584.8, 878.2), "chart", "چرخه و جریان عملیاتی", ["چرخه و جریان عملیاتی", *FLOW], {"circles": 6, "cards": 1, "pills": 1}, "flow"),
    "table": ((181.2, 884.0, 584.8, 1018.4), "table", "ارسال‌ها و مدارک مرتبط", ["ارسال‌ها و مدارک مرتبط", "افزودن نمونه", "کنترل داده‌ها", "جستجو در جدول", "وضعیت", "ارسال", "مشتری", "سریال", "گرید", "تعداد", "حواله / فاکتور"], {"tables": 1, "buttons": 2, "pills": 3}, "table"),
    "precheck": ((25.0, 766.2, 175.9, 932.0), "panel", "کنترل پیش از خروج", ["کنترل پیش از خروج", "حواله رسمی", "تحویل فروش", "صدور فاکتور", "گرید قابل تحویل", "مانده سریال"], {"circles": 6}, "standard"),
    "alerts": ((25.0, 937.6, 175.9, 1009.2), "events", "هشدارها و تصمیم‌های لازم", ["هشدارها و تصمیم‌های لازم"], {"cards": 2}, "alerts"),
    "tasks": ((307.8, 1024.2, 584.8, 1096.6), "events", "تسک‌ها و رویدادهای اخیر", ["تسک‌ها و رویدادهای اخیر"], {"dots": 3}, "tasks"),
    "rules": ((25.0, 1024.2, 302.2, 1096.6), "events", "قواعد تخصصی این صفحه", ["قواعد تخصصی این صفحه"], {"circles": 3}, "rules"),
}
STEPS26 = ["QC بسته‌بندی", "اعلام به انبار", "شمارش فیزیکی", "تطبیق راهکاران", "موجودی قابل ارسال"]
P26: dict = {
    "page-header": ((1237.5, 62.5, 1416.5, 98.0), "header", "سربرگ و عنوان صفحه", ["انبار محصول نهایی و تحویل از پروژه"], {}, "page-header"),
    "header-actions": ((874.0, 72.0, 1001.0, 88.0), "actions", "دکمه‌های اقدام صفحه", [*ACT, "ثبت دریافت فیزیکی"], {"buttons": 3, "row_controls": 3}, "header-actions"),
    "page-chips": ((874.0, 104.5, 1416.5, 120.5), "tabs", "نوار صفحات ۲۱ تا ۲۸", CHIPS_21_28, {"row_controls": 8}, "page-chips"),
    "kpis": ((874.5, 128.0, 1416.5, 175.0), "kpis", "کارت‌های شاخص (KPI)", ["آماده دریافت", "موجودی قابل ارسال", "مغایرت دریافت", "رسیدهای امروز"], {"cards": 4, "big_px": 28}, "kpis"),
    "flow": ((1025.5, 181.0, 1416.5, 289.0), "chart", "چرخه و جریان عملیاتی", ["چرخه و جریان عملیاتی", *STEPS26], {"circles": 5, "cards": 1, "pills": 1}, "flow"),
    "table": ((1025.5, 294.5, 1416.5, 425.5), "table", "رسیدها و موجودی محصول نهایی", ["رسیدها و موجودی محصول نهایی", "افزودن نمونه", "کنترل داده‌ها", "جستجو در جدول", "وضعیت", "سریال", "بچ", "گرید", "تأیید QC", "شمارش انبار", "رسید راهکاران"], {"tables": 1, "buttons": 2, "pills": 3}, "table"),
    "matching": ((874.5, 181.0, 1020.5, 368.0), "panel", "تطبیق فیزیکی و اسنادی", ["تطبیق فیزیکی و اسنادی", "دریافت از پروژه", "شمارش فیزیکی", "درجه‌بندی", "مرجع رسمی اسناد", "ارسال جزئی"], {"big_px": 20}, "standard"),
    "alerts": ((874.5, 373.0, 1020.5, 442.0), "events", "هشدارها و تصمیم‌های لازم", ["هشدارها و تصمیم‌های لازم"], {"cards": 2}, "alerts"),
    "tasks": ((1148.0, 447.5, 1416.5, 518.0), "events", "تسک‌ها و رویدادهای اخیر", ["تسک‌ها و رویدادهای اخیر"], {"dots": 3}, "tasks"),
    "rules": ((874.5, 447.5, 1143.0, 518.0), "events", "قواعد تخصصی این صفحه", ["قواعد تخصصی این صفحه"], {"circles": 3}, "rules"),
}
DATA_ROWS = ("table", "alerts", "tasks")
WHERE26 = "top-right panel; a 4x crop of the sheet; content x 866, top y 42.5, width 558.5; page origin 866 / 20, width 581 with the side rail"
WHERE27 = "bottom-left panel; a 4x crop of the sheet; content x 15.8, top y 622.8, width 577.9; page origin 15.8 / 599.7, width 601.3 with the side rail"


def page(no: str, regions_px: dict, frame: dict, where: str, title: str, route: str, testid: str, step: str, not_built: str) -> None:
    tpl = json.loads((SPECS / "page-17.json").read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in tpl["regions"]}
    boxes = {rid: box(frame, *p[0]) for rid, p in regions_px.items()}
    order = []
    for (rid, y, h), (mine, p) in zip(P24_STACK, regions_px.items(), strict=True):
        # page 24 stacks main column, then side column; so does this page (same order of places)
        assert p[5] == rid, (rid, mine)
        order.append((mine, y, None if h is None else r4(h * boxes[mine]["h"] / P24[rid][0][3]) if rid not in ("page-header", "header-actions", "page-chips", "kpis") else h))
    stack = stack_of(order, boxes["table"]["h"])
    regions = [copy.deepcopy(by_id[rid]) for rid in SHELL]
    for rid, (_px, kind, label, labels, features, _p24) in regions_px.items():
        bx = boxes_of(boxes[rid], *stack[rid])
        widths = {}
        for w in ("1440", "1180", "768", "390"):
            at: dict = {"box": bx[w]}
            if kind == "header":
                at["heading_px"] = 24 if w != "390" else 20
            if kind in ("kpis", "chart", "table", "panel", "events"):
                at.update({"radius": 12, "border": 1, "shadow": True})
            if kind == "kpis":
                at["items"] = 4
            if kind == "tabs":
                at["items"] = 8 if w != "390" else 3
            f = dict(features)
            if rid == "page-chips" and w == "390":
                f["row_controls"] = 3
            if rid == "kpis" and w in ("768", "390"):
                f["big_px"] = 20
            at["form"] = {"features": f, "hand": True, **({"data_rows": True} if rid in DATA_ROWS else {})}
            widths[w] = at
        regions.append({"id": rid, "label_fa": label, "kind": kind, "frame": "content", "children": labels, "widths": widths})
    source_note = (
        f"HAND-AUTHORED (PHASE_09 / {step}; generated by e2e/fidelity/tools/p09_hand_specs.py): the catalogue html has no "
        f"assets/ in the handoff, so it does not render; the target is the render in contact_25_28.jpg ({where}), read by eye. "
        "1180 / 768 / 390 are assumptions (no such render): 1180 = the 1440 x / w with y / h x 1376/1116; 390 = one column in "
        "reading order; 768 = the 390 boxes with y / h x 390/704; shell = page 17's. Labels: visible headings and labels, never "
        f"numbers or demo rows; {not_built} although {'they' if 'and' in not_built else 'it'} must not be built. "
        "STRUCTURE: the region's 1440 box in the sheet at every width (config.ts SHEET_FRAMES)."
    )
    write(no, title, route, testid, SHEET, hashlib.sha256((REPO / SHEET).read_bytes()).hexdigest(), tpl, source_note, regions)


def main() -> None:
    page("26", P26, FRAME26, WHERE26, "انبار محصول نهایی و تحویل از پروژه", "/fg/store", "fg-page", "09.5 part B", "«افزودن نمونه» stays required")
    page("27", P27, FRAME27, WHERE27, "ارسال، حواله و تحویل مشتری", "/dispatch/shipments", "dispatch-page", "09.5 part A", "«افزودن نمونه», «فاکتور» and «صدور فاکتور» stay required")


if __name__ == "__main__":
    main()
