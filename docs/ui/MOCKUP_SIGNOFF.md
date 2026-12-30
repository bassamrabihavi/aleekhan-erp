# Mockup sign-off (DEC-061)

Each page's design-catalogue mockup (`handoff/08_UI_AND_UX/DESIGN_CATALOG_52`) is reviewed by the employer before the phase that builds it starts. An approved (or amended) mockup is the ≥95% fidelity target for that page. Rows are recorded by the orchestrator from the employer's own words in the Claude Code session.

| Page | Title | Mockup file | Phase | Decision | Amendments | Date | By |
|---|---|---|---|---|---|---|---|
| 7 | استخراج و شناسایی تیغه از DXF | 07_08_die_extract_registry/index.html (extract_desktop.png) | PHASE_03 | APPROVED (تأییده) | — | 2026-12-03 | بسام ربیهاوی |
| 8 | بانک تیغه‌ها و کدگذاری راهکاران | 07_08_die_extract_registry/index.html (registry_desktop.png) | PHASE_03 | APPROVED (تایید) | — (14-digit die code rule stays with DEC-008) | 2026-12-03 | بسام ربیهاوی |
| 9 | پرونده فنی و سوابق تیغه | 09_10_die_detail_supply/index.html?page=die (die_*.png) | PHASE_03 | APPROVED (تایید) | — (geometry from the real DXF, never the schematic) | 2026-12-03 | بسام ربیهاوی |
| 10 | درخواست ساخت و پیگیری تأمین تیغه | 09_10_die_detail_supply/index.html?page=supply (supply_*.png) | PHASE_03 | APPROVED (تایید) | 6-stage flow accepted as shown (need → request → follow-up → ready → physical receipt → ready for use) | 2026-12-03 | بسام ربیهاوی |
| 11 | بانک کلیشه‌ها و کنترل مشخصات | 11_12_cliche/index.html (registry_*.png) | PHASE_03 | APPROVED with amendment (تاییده) | Global rule (all pages): table headers + cells and KPI card titles/numbers are centre-aligned | 2026-12-03 | بسام ربیهاوی |
| 12 | پرونده فنی و گردش تأیید کلیشه | 11_12_cliche/index.html (detail_*.png) | PHASE_03 | APPROVED (تایید) | G-1 applies | 2026-12-03 | بسام ربیهاوی |
| 13 | مدیریت مقر و جیگ | 13_20_engineering_supply/previews/contact_engineering.jpg (top-left; HTML assets missing in handoff) | PHASE_03 | APPROVED (تاییده) | G-1 applies; sidebar overlap in the image is a capture flaw, not a target | 2026-12-03 | بسام ربیهاوی |
| 14 | نقشه و عملیات لیویس | 13_20_engineering_supply/previews/contact_engineering.jpg (top-right; HTML assets missing in handoff) | PHASE_03 | APPROVED (تاییده) | G-1 applies | 2026-12-03 | بسام ربیهاوی |
| 17 | بسته فنی و آزادسازی مهندسی | 13_20_engineering_supply/previews/contact_release_warehouse_supply.jpg (top-left; HTML assets missing in handoff) | PHASE_03 | APPROVED (تایید) | G-1 applies; BOM/OPC rows show «در دست ساخت — فاز ۴» until PHASE_04 | 2026-12-03 | بسام ربیهاوی |
| 5 | برگه تولید پویا PRD.Form | 05_06_prd_listgh/production_sheet.html (desktop.png) | PHASE_04 | APPROVED (تاییده) | G-1 applies; demo values are placeholders, real order/BOM data only | 2026-12-08 | بسام ربیهاوی |
| 6 | فهرست قطعات برش listGH | 05_06_prd_listgh/production_sheet.html (listGH_desktop.png) | PHASE_04 | APPROVED (اوکیه تاییده) | G-1 applies; column order/titles from listGH; rows link to part, pattern, material and approved PHASE_03 die | 2026-12-08 | بسام ربیهاوی |
| 15 | ویرایشگر BOM و کنترل معنایی | 13_20_engineering_supply/previews/contact_engineering.jpg (bottom-left; HTML assets missing in handoff) | PHASE_04 | APPROVED (تاییده) | G-1 applies; sidebar overlap in the image is a capture flaw; codes only from Rahkaran, never guessed | 2026-12-10 | بسام ربیهاوی |
| 16 | مسیر عملیات و OPC | 13_20_engineering_supply/previews/contact_engineering.jpg (bottom-right; HTML assets missing in handoff) | PHASE_04 | APPROVED (بله) | G-1 applies; times only from recorded time study, never demo values; OPC does not assign the line (Planning) | 2026-12-10 | بسام ربیهاوی |
| 24 | (PHASE_08 mockup) | PHASE_08 mockup set, branch of the PHASE_08 thread | PHASE_08 | APPROVED (DEC-163, employer card 2026-12-30 13:17 UTC) | G-1 applies; numbers are samples | 2026-12-30 | employer |
| 25 | (PHASE_08 mockup) | PHASE_08 mockup set, branch of the PHASE_08 thread | PHASE_08 | APPROVED (DEC-163, employer card 2026-12-30 13:17 UTC) | G-1 applies; numbers are samples | 2026-12-30 | employer |
| 50 | (PHASE_08 mockup) | PHASE_08 mockup set, branch of the PHASE_08 thread | PHASE_08 | APPROVED (DEC-163, employer card 2026-12-30 13:17 UTC) | G-1 applies; numbers are samples | 2026-12-30 | employer |

## Global amendments (apply to every page, also already-built PHASE_02 pages)
- **G-1 (2026-12-03, employer):** table header and cell text and KPI/summary card titles and numbers are always centre-aligned. Page titles, explanatory paragraphs and form fields stay right-aligned (RTL). Overrides the mockups' alignment; the fidelity harness must check it.

## Notes
- Pages 13–20: `13_20_engineering_supply/index.html` has no `assets/` in the handoff, so the interactive mockup does not render; the contact-sheet previews are the fidelity targets (hand-authored specs, like pages 1/2).
