"""Hand specs of the PHASE_07 pages 22, 23 and 28 (07.5; README.md "PHASE_07 pages").

``21_28_production_quality/index.html`` has no ``assets/`` in the handoff (it does not render), so the contact sheets
are the targets, as for page 24 (``p06_hand_specs.py``, whose method is used unchanged):

* 23 bottom-left and 22 top-right of ``contact_21_24.jpg``, 28 bottom-right of ``contact_25_28.jpg``. Boxes are read
  off a 3x crop of the panel, in crop pixels (x0, y0, x1, y1); ``crop`` maps them to the sheet: sheet = origin + crop / 3.
* 1180 = the 1440 x / w with y / h x 1376 / 1116; 768 = the 390 boxes with y / h x 390 / 704 (as 13 - 20 and 24).
* 390: page 23 has a real phone render, ``page23_mobile.png`` (390 x 2509). Its boxes are used as measured there (first
  main pixel y 56), not the usual estimate from the desktop heights. It orders the body: KPIs 2 x 2, the side panel,
  cycle, table, events, rules - and it has NO alerts panel. 22 and 28 have no phone render of their own; they are the same
  template from the same html, so they take that order, that absence and the shared heights (header, chips, KPIs, events,
  rules); the side panel keeps its own desktop pixel height, the cycle is the one of 23 without its serial strip (68 px),
  the table is that of 23 plus one demo row (79 px).
* Judgement: the alerts panel is therefore no region at 768 / 390 (it is built and shown there, after the rules).
* Labels: the visible headings and labels of the picture, never a number or a demo row. Two texts of the picture say that
  the action is a sample («ثبت خروجی نمونه», «افزودن نمونه»); the header button is listed without the word «نمونه», the
  table buttons are not required. «OPC معتبر» and the other fact labels of 23 are required, their values are not.
* Structure: the region's 1440 box in the sheet at every width (config.ts SHEET_FRAMES), as for every hand page.

Run from frontend/: python3 e2e/fidelity/tools/p07_hand_specs.py (writes specs/page-22/23/28.json; deterministic).
"""

from __future__ import annotations

import copy
import hashlib
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SPECS = HERE.parent / "specs"
REPO = HERE.parents[3]
PREVIEWS = "handoff/08_UI_AND_UX/DESIGN_CATALOG_52/21_28_production_quality/previews"
CW = {"1440": 1376, "1180": 1116, "768": 704, "390": 390}
SHELL = ("side-menu", "topbar", "topbar-search", "topbar-date", "topbar-user", "menu-toggle")
CHIPS = [
    "مدیریت برش و تحویل دسته‌های تولید",
    "مدیریت اجرای خطوط تولید",
    "ترمینال اپراتور",
    "تضمین کیفیت مواد و قرنطینه (QA)",
    "کنترل کیفیت نهایی و درجه‌بندی (QC)",
    "انبار محصول نهایی و تحویل از تولید",
    "ارسال، حواله و تحویل مشتری",
]
ACT = ["منبع و مالک داده", "قواعد و کنترل‌ها"]
TASKS, RULES = "تسک‌ها و رویدادهای اخیر", "قواعد تخصصی این صفحه"
ALERTS, FLOW = "هشدارها و تصمیم‌های لازم", "چرخه و جریان عملیاتی"
BODY = ("flow", "table", "side", "alerts", "tasks", "rules")
CARD = {"radius": 12, "border": 1, "shadow": True}
KINDS = {
    "page-header": ("header", "سربرگ و عنوان صفحه"),
    "header-actions": ("actions", "دکمه‌های اقدام صفحه"),
    "page-chips": ("tabs", "نوار صفحات ۲۱ تا ۲۸"),
    "kpis": ("kpis", "کارت‌های شاخص (KPI)"),
    "flow": ("chart", FLOW),
    "table": ("table", "جدول اصلی"),
    "side": ("panel", "ستون کناری"),
    "alerts": ("events", ALERTS),
    "tasks": ("events", TASKS),
    "rules": ("events", RULES),
}
FORM = {
    "page-header": {},
    "header-actions": {"buttons": 3, "row_controls": 3},
    "page-chips": {"row_controls": 8},
    "kpis": {"cards": 4, "big_px": 20},
    "flow": {"circles": 5},
    "table": {"tables": 1, "buttons": 1},
    "alerts": {"cards": 2},
    "tasks": {"dots": 2},
    "rules": {"dots": 2},
}
# page23_mobile.png, first main pixel y 56, cards x 10..380 (y0, y1 in its pixels)
MAIN_TOP = 56
PHONE = {
    "page-header": (103, 210),
    "header-actions": (224, 261),
    "page-chips": (277, 316),
    "kpis": (336, 563),
    "side": (576, 1213),
    "flow": (1225, 1602),
    "table": (1614, 2012),
    "tasks": (2027, 2219),
    "rules": (2235, 2427),
}
ORDER = ("side", "flow", "table", "tasks", "rules")
GAP = 12

PAGES = {
    "23": {
        "title_fa": "ترمینال اپراتور — ثبت سریع عملیات",
        "route": "/production/terminal",
        "ready_testid": "recent-table",
        "sheet": "contact_21_24.jpg",
        "files": ["contact_21_24.jpg", "page23_mobile.png"],
        "where": "bottom-left panel",
        "main": (6, 67, 1547),  # crop px: left edge of main, bottom of the top bar, left edge of the side rail
        "side_id": "work",
        "side_form": {"cards": 2, "buttons": 4, "big_px": 20},
        "regions": {
            "page-header": ((1077, 122, 1523, 220), ["ترمینال اپراتور — ثبت سریع عملیات"]),
            "header-actions": ((30, 150, 366, 192), [*ACT, "ثبت خروجی"]),
            "page-chips": ((30, 241, 1523, 282), CHIPS),
            "kpis": ((30, 303, 1523, 433), ["سریال جاری", "هدف این شیفت", "خروجی پذیرفته‌شده", "مانده عملیات"]),
            "flow": ((447, 449, 1523, 786), [FLOW, "اسکن کارت", "انتخاب کار", "شروع عملیات", "ثبت خروجی", "تحویل مرحله بعد"]),
            "table": ((447, 802, 1523, 1160), ["ریز ثبت‌های اخیر اپراتور", "جستجو در جدول", "زمان", "سریال", "عملیات", "خروجی سالم", "ضایعات", "توقف (دقیقه)", "وضعیت"]),
            "side": ((30, 449, 432, 1091), ["کار فعلی اپراتور", "انجام‌شده", "مانده", "شروع", "ثبت خروجی", "توقف", "ضایعات", "اپراتور", "خط / ایستگاه", "OPC معتبر", "ابزار لازم", "وضعیت اتصال"]),
            "alerts": ((30, 1107, 432, 1295), [ALERTS]),
            "tasks": ((785, 1311, 1523, 1503), [TASKS]),
            "rules": ((30, 1311, 769, 1503), [RULES]),
        },
    },
    "28": {
        "title_fa": "داشبورد سرپرست خط و تحویل شیفت",
        "route": "/production/supervisor",
        "ready_testid": "people-table",
        "sheet": "contact_25_28.jpg",
        "files": ["contact_25_28.jpg", "page23_mobile.png"],
        "where": "bottom-right panel",
        "main": (6, 72, 1677),
        "side_id": "oversight",
        "side_form": {"bars": 4},
        "regions": {
            "page-header": ((1047, 132, 1650, 238), ["داشبورد سرپرست خط و تحویل شیفت"]),
            "header-actions": ((31, 162, 402, 209), [*ACT, "ثبت تحویل شیفت"]),
            "page-chips": ((31, 261, 1650, 304), CHIPS),
            "kpis": ((31, 327, 1650, 469), ["نفرات حاضر", "خروجی استاندارد", "تحقق هدف", "توقف خارج از کنترل"]),
            "flow": ((484, 486, 1650, 811), [FLOW, "حضور و غیاب", "تخصیص اپراتور", "اجرای عملیات", "کنترل کیفیت", "تحویل شیفت"]),
            "table": ((484, 827, 1650, 1273), ["عملکرد و وضعیت اپراتورهای شیفت", "جستجو در جدول", "اپراتور", "ایستگاه", "سریال", "هدف اولیه", "هدف اصلاح‌شده", "SWU واقعی", "وضعیت"]),
            "side": ((31, 486, 468, 1018), ["نظارت بر شیفت", "خط", "هدف اولیه", "هدف اصلاح‌شده", "خروجی واقعی", "شیفت بعد"]),
            "alerts": ((31, 1035, 468, 1240), [ALERTS]),
            "tasks": ((849, 1290, 1650, 1498), [TASKS]),
            "rules": ((31, 1290, 833, 1498), [RULES]),
        },
    },
    "22": {
        "title_fa": "مدیریت اجرای خطوط تولید",
        "route": "/production/lines",
        "ready_testid": "lines-table",
        "sheet": "contact_21_24.jpg",
        "files": ["contact_21_24.jpg", "page23_mobile.png"],
        "where": "top-right panel",
        "main": (6, 72, 1677),
        "side_id": "resources",
        "side_form": {"bars": 4},
        "regions": {
            "page-header": ((1075, 132, 1650, 238), ["مدیریت اجرای خطوط تولید"]),
            "header-actions": ((31, 162, 433, 209), [*ACT, "درخواست جابه‌جایی منبع"]),
            "page-chips": ((31, 261, 1650, 304), CHIPS),
            "kpis": ((31, 327, 1650, 469), ["خطوط فعال", "خروجی معادل امروز", "ایستگاه‌های متوقف", "تحقق برنامه"]),
            "flow": ((484, 486, 1650, 811), [FLOW, "برنامه شیفت", "تخصیص منابع", "اجرای عملیات", "کنترل خروجی", "تحویل به QC"]),
            "table": ((484, 827, 1650, 1273), ["خط‌ها و عملیات جاری", "جستجو در جدول", "خط", "سریال", "ایستگاه فعال", "منبع اصلی", "هدف SWU", "واقعی SWU", "وضعیت"]),
            "side": ((31, 486, 468, 968), ["بار منابع مشترک"]),
            "alerts": ((31, 986, 468, 1190), [ALERTS]),
            "tasks": ((849, 1290, 1650, 1498), [TASKS]),
            "rules": ((31, 1290, 833, 1498), [RULES]),
        },
    },
}


def r4(v: float) -> float:
    return round(v, 4)


def phone(page: str, p: dict) -> dict[str, tuple[float, float]]:
    """(y, h) / 390 of every region on the phone."""
    px = {k: (a - MAIN_TOP, b - a) for k, (a, b) in PHONE.items()}
    if page != "23":
        x0, y0, _x1, y1 = p["regions"]["side"][0]
        left, _top, right = p["main"]
        heights = {
            "side": (y1 - y0) / (right - left) * CW["1440"],
            "flow": px["flow"][1] - 68,
            "table": px["table"][1] + 79,
            "tasks": px["tasks"][1],
            "rules": px["rules"][1],
        }
        y = px["side"][0]
        for rid in ORDER:
            px[rid] = (y, heights[rid])
            y += heights[rid] + GAP
    return {k: (r4(y / 390), r4(h / 390)) for k, (y, h) in px.items()}


def boxes(p: dict, rid: str, at: tuple[float, float] | None) -> dict:
    left, top, right = p["main"]
    w = right - left
    x0, y0, x1, y1 = p["regions"][rid][0]
    b = {"x": r4((x0 - left) / w), "y": r4((y0 - top) / w), "w": r4((x1 - x0) / w), "h": r4((y1 - y0) / w)}
    k = CW["1440"] / CW["1180"]
    out = {"1440": b, "1180": {**b, "y": r4(b["y"] * k), "h": r4(b["h"] * k)}, "768": None, "390": None}
    if at is not None:
        y, h = at
        out["390"] = {"x": 0.0256, "y": y, "w": 0.9487, "h": h}
        out["768"] = {"x": 0.0256, "y": r4(y * 390 / 704), "w": 0.9487, "h": r4(h * 390 / 704)}
    return out


def region(page: str, p: dict, rid: str, at: tuple[float, float] | None) -> dict:
    kind, label = KINDS[rid]
    bx = boxes(p, rid, at)
    labels = p["regions"][rid][1]
    widths: dict[str, dict | None] = {}
    for w in CW:
        if bx[w] is None:
            widths[w] = None
            continue
        a: dict = {"box": bx[w]}
        if kind == "header":
            a["heading_px"] = 24 if w != "390" else 20
        if kind in ("kpis", "chart", "table", "panel", "events"):
            a |= CARD
        if kind == "kpis":
            a["items"] = 4
        if kind == "tabs":
            a["items"] = 8 if w != "390" else 3
        features = dict(p["side_form"] if rid == "side" else FORM[rid])
        if rid == "page-chips" and w == "390":
            features["row_controls"] = 3
        a["form"] = {"features": features, **({"data_rows": True} if kind in ("table", "events") else {}), "hand": True}
        widths[w] = a
    return {"id": p["side_id"] if rid == "side" else rid, "label_fa": labels[0] if rid in BODY else label, "kind": kind, "frame": "content", "children": labels, "widths": widths}


def main() -> None:
    tpl = json.loads((SPECS / "page-17.json").read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in tpl["regions"]}
    for page, p in PAGES.items():
        at = phone(page, p)
        regions = [copy.deepcopy(by_id[rid]) for rid in SHELL]
        regions += [region(page, p, rid, at.get(rid)) for rid in p["regions"]]
        spec = {
            "schema": 1,
            "page": page,
            "title_fa": p["title_fa"],
            "route": p["route"],
            "ready_testid": p["ready_testid"],
            "authored": "hand",
            "source_note": (
                "HAND-AUTHORED (PHASE_07 / 07.5; generated by e2e/fidelity/tools/p07_hand_specs.py, which states every "
                f"judgement): the catalogue html has no assets/, so the contact sheet {p['sheet']} ({p['where']}, read off a "
                "3x crop) is the target at 1440 / 1180 and the phone render page23_mobile.png at 390 / 768. Shell regions of "
                "page 17. The alerts panel is not in the phone render: no region at 768 / 390. Labels are headings and "
                "labels, never numbers or demo rows. STRUCTURE: the region's 1440 box in the sheet (config.ts SHEET_FRAMES)."
            ),
            "mockup": {"files": [{"path": f"{PREVIEWS}/{f}", "sha256": hashlib.sha256((REPO / PREVIEWS / f).read_bytes()).hexdigest()} for f in p["files"]]},
            "excluded": tpl["excluded"],
            "widths": copy.deepcopy(tpl["widths"]),
            "regions": regions,
        }
        (SPECS / f"page-{page}.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"page-{page}.json: {len(regions)} regions")


if __name__ == "__main__":
    main()
