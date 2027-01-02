# DEC-061 UI fidelity harness (PHASE_02 pages 1, 2, 4, 29, 33; PHASE_03 pages 7–14, 17; PHASE_04 pages 5, 6, 15, 16; PHASE_05 pages 3, 30, 31, 32, 51; PHASE_06 pages 18, 19, 20, 24, 43, 44, 49; PHASE_10 pages 34, 35, 37, 38)

DEC-061 is the employer's rule of 2026-11-17. A page is accepted only when this test shows **at least 95 %**
match with its design-catalogue mockup at **every** width: 1440, 1180, 768 and 390. The threshold is
`THRESHOLD` in `config.ts`, and that is the only place it is set.

This harness only measures the pages. It never changes a page layout. On the built pages it adds `data-fid="<region id>"`
attributes. Each attribute marks a region that already exists.

## Rerun (one command)

```bash
cd frontend && npm run fidelity
```

This command needs the same environment as `npm run e2e`:
- the libpq variables of the test database (`set -a; . <pg-test.env>; set +a`)
- `PG_BIN`
- `E2E_DB=test_…`
- `E2E_BROWSER_CHANNEL=msedge` on the work machine

`scripts/fidelity.sh` runs `scripts/e2e.sh` with `E2E_FIDELITY=1`. That script:
1. creates and migrates a throw-away database;
2. starts Django and Vite;
3. runs only the `@fidelity` tests (`playwright.config.ts` skips them in a normal e2e run);
4. drops the database.

The run writes these files to the current UI step's folder, `reports/phase-04/step-8/fidelity/` since 04.8
(`reports/phase-03/step-5/fidelity/` in 03.5, `reports/phase-02/step-8/fidelity/` before; `FIDELITY_OUT` overrides the
folder). One run scores every page (PHASE_02, PHASE_03 and PHASE_04):
- `baseline.json`
- `BASELINE.md`
- `shots/page-XX-<width>.jpg`: side-by-side mockup | built screenshots, at 1440 and 390.

Options:
- `FIDELITY_EXTRACT=1` re-extracts the specs of the HTML mockups (`specs/page-04|07|08|09|10|11|12|29|33.json`).
  `FIDELITY_EXTRACT_PAGES=07,08,...` limits the extraction to those pages (03.5 extracted only 07–12; the frozen PHASE_02
  specs were not rewritten). Without it, the stored specs are used, and the sha256 of every mockup file must still
  match. If a mockup changed, the test fails until the spec is re-extracted.
- `FIDELITY_PAGES=07,13` scores only those pages (a development aid; the gate run scores all 18 pages and checks that).
- `FIDELITY_ENFORCE=1` makes the run fail unless every page reaches the threshold at every width. Use it as the
  gate after the restyle (REV-0295).
- Mockup-only run (no backend, no database), to extract or verify the specs:
  `FIDELITY_EXTRACT=1 E2E_BROWSER_CHANNEL=msedge npx playwright test -c e2e/fidelity/extract.config.ts`

## Targets (specs)

| Page | Mockup | Spec |
|---|---|---|
| 4 | `04_product_style/product_style_360.html` (+ desktop/laptop/tablet/mobile.png) | extracted |
| 29 | `29_36_commercial_planning_admin/index.html?page=29` (+ previews/page29_*.png) | extracted |
| 33 | `29_36_commercial_planning_admin/index.html?page=33` (+ previews/page33_*.png) | extracted |
| 1, 2 | only the concept PNGs in `01_02_concepts/` | **hand-authored** |

**How a spec is extracted.** `config.ts` names each region (id, Persian label, kind) and gives the CSS selector
of that region in the mockup. It also lists which child labels the region requires. Regions include the header,
action buttons, KPI cards, filter bar, main panels, tables, side panels, events, charts, side menu and top bar
(search, date, user).

`fidelity.spec.ts` opens the mockup read-only from `handoff/` with Playwright, using the same browser channel as
the e2e suite. It renders the mockup at each width and records the following into `specs/page-XX.json`:
- each region's box, normalised to the content area (`<main>`; see Layout below);
- the texts of the required children (headings, column headers, field labels, button labels, KPI titles);
- item counts (KPI cards, nav links);
- the radius, border and shadow, and the heading size;
- the content padding;
- the sha256 of every mockup file used.

If a region is not visible at a width in the mockup (for example the side menu at 390, which is a drawer there),
that region is not required at that width. Parts that are deliberately not regions are listed in the spec under
`excluded`, for example the catalogue's page chips between pages 29 and 36 and the demo captions.

**Pages 1 and 2 (hand-authored).** No HTML mockup exists for these pages. Their boxes were read off the concept
PNGs by eye:
- The desktop concept (tab «خلاصه») gives the boxes for 1440 and 1180.
- The mobile concept gives the boxes for 390. It is also used for the page body at 768, which is an assumption:
  there is no tablet concept.
- **Shell at 768 (DEC-061 amendment, 2026-11-18).** At 768 the shell regions (`side-menu`, `topbar`,
  `topbar-search`, `topbar-date`, `topbar-user`, `menu-toggle`) are not the scaled phone concept. Their 768 targets
  are copied unchanged from the catalogue's shared shell in `specs/page-29.json` at 768 (the same targets as page 33;
  page 33 differs only in `topbar-search`, by less than 0.01 of the width). The body regions at 768 stay the phone
  concept scaled. `source_note` of both specs says this.
- The concepts do not show page 2's «سفارش» tab. Its frame is the same picture. The tab body sits where the summary
  cards and the events are in the picture, and its sections follow the DEC-027 structure.

Each of these specs says this in `source_note`. Its style references are estimates. The extractor never
overwrites a hand spec.

## PHASE_03 pages (03.5)

Mockups approved by the employer on 2026-12-03 (`docs/ui/MOCKUP_SIGNOFF.md` rows 7–14, 17; binding sheets in
`docs/discovery/MOCK_UI_BINDING.md` §8). The region map is `MOCKUPS_P03` in `config.ts`.

| Page | Mockup | Spec |
|---|---|---|
| 7 | `07_08_die_extract_registry/index.html` (+ extract_*.png) | extracted |
| 8 | `07_08_die_extract_registry/index.html?page=registry` (+ registry_*.png) | extracted |
| 9 | `09_10_die_detail_supply/index.html?page=die` (+ die_*.png) | extracted |
| 10 | `09_10_die_detail_supply/index.html?page=supply` (+ supply_*.png) | extracted |
| 11 | `11_12_cliche/index.html?page=registry` (+ registry_*.png) | extracted |
| 12 | `11_12_cliche/index.html?page=detail` (+ detail_*.png) | extracted |
| 13, 14 | `13_20_engineering_supply/previews/contact_engineering.jpg` (top-left, top-right) | **hand-authored** |
| 17 | `13_20_engineering_supply/previews/contact_release_warehouse_supply.jpg` (top-left) | **hand-authored** |

**Three catalogue shells.** Each family has its own top bar and side menu (`SHELL_07_08`, `SHELL_09_10`, `SHELL_11_12`).
07_08 and 11_12 have no date in the top bar, so no `topbar-date` region there. At 768 these mockups keep the icon rail
(side menu visible, no menu toggle); the extracted spec records that.

**Not regions** (each spec's `excluded`): the catalogue's prototype labels («نمونه طراحی», «محیط آزمایشی طراحی UI», demo
tags), the prototype captions, demo rows, the phone page-switch bars between two mockup pages (09_10 `.mobileActions`,
11_12 `.mobileFooter`, the same kind of catalogue navigation as 29_36's `nav.pagechips`), the schematic drawings
(sign-off rows 9 and 12: geometry and artwork only from the real file), page 7's §5 text (it describes the
prototype script; its box is the run warnings region without a mockup label) and page 11's per-brand KPI titles (C-97).
Later-phase regions: page 10 «تطبیق با اسناد رسمی راهکاران» (PHASE_06).

**Mockup overflow.** At 768 and 390 the page-8 mockup overflows its content area (the die list and the selected-die
panel are wider than the content: negative `x`, `w` > 1 in `page-08.json`), as page 4 does at 768. The spec records
what the mockup renders.

**PHASE_03 hand pages 13, 14, 17.** `13_20_engineering_supply/index.html` has no `assets/` in the handoff, so it does
not render. The contact sheets hold one desktop render per page (1440 CSS px, scaled down). The method of pages 1 / 2,
with these differences (`source_note` of each spec says this):
- Boxes are read off the sheet by eye. `SHEET_FRAMES` in `config.ts` gives, per page, the content area (x, top y,
  width) and the page origin and width in sheet pixels. 13, 14 and 17 share one template (header, page chips,
  four KPI cards, filters, QA gate | drawing / manifest, table, tasks | process path). On 13 / 14 an expanded side
  menu hides the right edge in the capture (sign-off row 13: a capture flaw); the hidden right edges follow the
  visible padding of 17.
- 1180: the 1440 boxes (no laptop render). 768: the shell regions are copied from `page-29.json` at 768 (the shared
  shell, as pages 1 / 2); the body is the desktop picture scaled to the content width (no tablet render). 390: the
  shell regions from `page-29.json` at 390; the body is the 1440 sections stacked in one column in reading order,
  heights estimated (no phone render). Both are assumptions.
- **Structure image:** the region's 1440 box in the sheet, at every width (`mockupCrops` in `fidelity.spec.ts`).
- The specs are generated from one table of measurements (sheet pixels) so that the three pages stay consistent;
  the numbers are in `source_note` terms, never mockup values.
- **Amendment (03.5, orchestrator-authorised, `tools/p03_rescale.py`, run once).** The first version reused the
  1440 fractions at 1180 and scaled the desktop picture to 768; that demanded controls about 14 px high at 768 (below
  `FORM_TOL.buttonMinPx`) and text around half size. Now:
  - 1180: content boxes keep the 1440 x / w; y / h x cw1440 / cw1180 = 1376 / 1116, so pixel heights equal those at
    1440.
  - 768: shell regions unchanged (the `page-29.json` copies). Content boxes follow the 390 stacked one-column layout
    (the shared-shell rule for pages without a tablet mockup): x / w of 390, y / h x cw390 / cw768 = 390 / 704, so
    pixel heights equal those at 390.
  - cw is the built content width (`main#main`) by which content boxes are normalised in the shared shell:
    1376 / 1116 / 704 / 390 at 1440 / 1180 / 768 / 390 (viewport minus the 64 px side menu at >= 601 px; no classic
    scrollbar in the run). The structure image is unchanged (the 1440 sheet box at every width).

**Page 08 overflow clamp (03.5, orchestrator-authorised, `tools/p03_rescale.py`).** At 768 and 390 the mockup's
die-list / selected-die tables are wider than the screen, so their extracted boxes started left of the content area
(x < 0, w > 1) and could never reach IoU 0.5. They are clamped to the content area: x' = max(0, x),
w' = min(1, x + w) - x'. The structure crop of a rendered mockup region is its rectangle intersected with the
visible viewport (`mockupCrops`, `clampToView`; see "Structure", RTL crop fix); for every region inside the viewport this
changes nothing.

**Seed.** The fidelity seed adds synthetic PHASE_03 data through the 03.3 engine and the PHASE_03 builders: a generated
three-shape DXF (ezdxf) registered and extracted, three dies plus one approved die with its revision, one fabrication
request at stage 3, 70 synthetic cliches (the mockup lists 70 rows of its reference sheet) plus one disputed code pair
with an OPEN conflict, three jigs (one approved), one skiving plan with three regions and one technical package. The
viewer also holds `engineering_officer` and `supply_officer` (read + the role-sensitive actions of these pages).

## PHASE_04 pages (04.8, REV-0452)

Mockups signed off in `docs/ui/MOCKUP_SIGNOFF.md` rows 5, 6, 15, 16. The region map is `MOCKUPS_P04` (5, 6) and
`HAND_PAGES` / `SHEET_FRAMES` (15, 16) in `config.ts`.

| Page | Mockup | Spec |
|---|---|---|
| 5 | `05_06_prd_listgh/production_sheet.html` (view «برگه تولید (Prd.Form)») | extracted |
| 6 | the same file after a click on its tab «لیست قطعات برش (listGH)» (`mockup_click`) | extracted |
| 15, 16 | `13_20_engineering_supply/previews/contact_engineering.jpg` (bottom-left, bottom-right) | **hand-authored** (`tools/p04_hand_specs.py`) |

- **One file, two pages.** Pages 5 and 6 are two views of one mockup file. `mockup_click` (a `MockupDef` field) clicks
  the listGH tab before every mockup measurement or screenshot of page 6; the mockup scrolls smoothly to the top after
  that click, so `openMockup` waits and pins the origin. The built page 6 is the same route with its tab «لیست قطعات
  برش (listGH)» opened (`after_load: "open-cut-tab"`).
- **Shell** `SHELL_05_06` (its own top bar with a date chip; at 768 the side menu is hidden behind a menu toggle).
- **Not regions** (`excluded` of both specs): the breadcrumb and the «نمونه طراحی» badge, the `.smallnote` prototype
  caption, the demo buttons «خروجی JSON نمونه» / «ثبت نسخه پیشنهادی» and the add / move / remove row controls and input
  cells of the demo tables (the built sheet is generated read-only, DEC-079 (a), C-106; edits happen in BOM page 15),
  the `.foot` / `.hint` captions and the WH / die views. The demo row controls are therefore also skipped as form
  features of the two tables (`form_skip: ["buttons", "icons", "icon_cards"]`), as the add-row buttons of the section
  bars are.
- **Pages 15 / 16** follow the PHASE_03 hand-page method (the 13_20 contact sheet; `SHEET_FRAMES` "15" / "16"). They use
  the engineering template of pages 13 / 14 / 17 (`pages/engTemplate.tsx`): `tools/p04_hand_specs.py` writes their
  specs from the sheet measurements (page 16 reuses page 17's shell boxes), and `tools/p04_fit_css.py` writes
  `src/styles/phase04-fit.css` from the 13 / 17 fit rules plus the page-15 / 16 visual rules.
- **Production sheet layout** (pages 5 / 6) is fitted in `src/styles/phase04.css` (block «REV-0452»): px heights of the
  mockup regions x the built content width (1376 / 1116 / 704 / 390 px).
- **Seed.** PHASE_04 data through the PHASE_04 engine: synthetic SYN-* materials and units, an approved pattern DXF and
  die, a released technical package, an APPROVED BOM with 10 lines (1 main leather, 5 extra leathers, 2 linings - the
  mockup's row mix - plus a backing and a hardware row), an APPROVED OPC with six operations, and one production sheet
  issued for a fresh confirmed-order serial (form code `PRD-SYN-FID`).

## PHASE_05 pages (05.5)

Mockups of `handoff/08_UI_AND_UX/DESIGN_CATALOG_52` (MOCK_UI_BINDING §10). The region map is `MOCKUPS_P05` in
`config.ts`; the specs are extracted (`specs/page-03/30/31/32/51.json`).

| Page | Mockup | Built route |
|---|---|---|
| 3 | `03_planning/planning_control_tower.html` (shell `SHELL_03`) | `/planning` |
| 30 | `29_36_commercial_planning_admin/index.html?page=30` | `/planning/programs/{program_id}` |
| 31 | `…?page=31` | `/planning/schedule` |
| 32 | `…?page=32` | `/planning/scenarios/{scenario_id}` (the seeded WHAT_IF scenario) |
| 51 | `45_52_ai_security_pilot/index.html?page=51` (PHASE_05 part: machines and downtimes) | `/maintenance/machines` |

- **Shell of page 3.** Its mockup has a fixed full-width top bar and the content starts under it; the built shell variant
  `shell--p5t` (`src/styles/phase05-shell.css`, only on `/planning`) does the same.
- **Not regions** (`excluded`): the prototype labels («داده نمایشی», role caption, «آخرین محاسبه نمایشی»), demo
  records of Gantt / tables / decisions (only headings and labels are required), the catalogue page chips, the staff
  slider of page 32 (REJECTED, C-155) and every SWU figure (DEC-012: minutes only).
- **Fit.** `src/styles/phase05-fit.css` is generated by `tools/p05_fit_css.py` (`--check` compares): spec heights x
  content / page width in `cqw` of the page container, as min heights; long tables of 30 / 31 / 32 / 51 scroll inside
  their own keyboard-reachable wrap.
- **Seed.** `e2e/phase05-seed.ts` (`worldPy`, the 05.3 / 05.4 world builder): a released order of three serials with
  published synthetic standards, four lines with an APPROVED synthetic calendar, members, machines, a month program
  with a DRAFT version, a committed schedule (COMMIT_CANDIDATE solved by the engine, approved by another person,
  applied: TENTATIVE commitments only), an open FastTrack request, a solved WHAT_IF transfer scenario, an open
  breakdown and a planned service.

## PHASE_06 pages (06.5)

Mockups of `handoff/08_UI_AND_UX/DESIGN_CATALOG_52` (MOCK_UI_BINDING §11). Weights, threshold and tolerances are
unchanged (DEC-061).

| Page | Mockup | Built route | Spec |
|---|---|---|---|
| 18 | `13_20_engineering_supply/previews/contact_release_warehouse_supply.jpg` (top-right render) | `/warehouse/separations/{separation_id}` | hand |
| 19 | same sheet, bottom-left render | `/warehouse/gaps/{gap_case_id}` | hand |
| 20 | same sheet, bottom-right render | `/supply/requirements` | hand |
| 24 | `21_28_production_quality/previews/contact_21_24.jpg` (bottom-right render; PHASE_06 part: quarantine / hold / release / reject / lot grade) | `/qa/materials` | hand |
| 43 | `37_44_hr_workflow_docs_data/index.html?page=43` (`MOCKUPS_P06`) | `/integration/imports` | extracted |
| 44 | `37_44_hr_workflow_docs_data/index.html?page=44` | `/integration/reconciliation` | extracted |
| 49 | `45_52_ai_security_pilot/index.html?page=49` | `/warehouse/stock` | extracted |

- **Hand pages 18 / 19 / 20 / 24.** `tools/p06_hand_specs.py` writes the four specs. 13_20 has no `assets/` in the
  handoff (as PHASE_03 pages 13 / 14 / 17), 21_28 likewise: the region boxes are read off the contact-sheet renders by
  eye (one desktop render each; `SHEET_FRAMES` in `config.ts` holds each render's content / page frame on its sheet).
  1180 = the 1440 boxes; 768 / 390 shell regions from page 29, body = the desktop sections stacked in reading order
  (no tablet / phone render: an assumption, heights estimated). The render of page 18 has an expanded side menu over
  its right edge (a capture flaw, not a target: as sign-off row 13 / 14). Structure crops come from the 1440 box at
  every width (README "PHASE_03 hand pages").
- **Extracted pages 43 / 44 / 49.** `FIDELITY_EXTRACT=1 FIDELITY_EXTRACT_PAGES=43,44,49` (`extract.config.ts`); the
  committed specs are verified against the mockup sha256 on every run.
- **Shell.** 18 / 19 / 20 / 24 use the 13_20 top bar (`shell--p3t`, `AppShell.p3ShellGroup`).
- **Fit.** `src/styles/phase06-fit.css` is generated by `tools/p06_fit_css.py` (`--check` compares): 18 / 19 / 20 copy
  page 17's template rules (body heights scaled per region, the title block sized by the page's own title); 24 the
  21_28 proportions; 43 / 44 / 49 the PHASE_05 shell proportions (as page 51); long tables scroll inside their wrap.
  Hand layout touches per page (chip row, KPI alignment, phone stacking) are in `src/styles/phase06.css`.
- **Not regions / honest gaps.** No price / tax anywhere. Page 44's «نیازمند QA» toggle has no resolution type in the
  contract and is not built. Page 20 shows an empty run table: a requirement run cannot be created
  (`supply.requirement.run` WITHHELD in matrix v6.0) and the run list is PLANNED.
- **Seed.** `e2e/phase06-seed.ts` (`world6Py`, after `worldPy`): a separation of a released serial, SYN lots (one
  quarantined, one held), two GAPs, an open cycle count, an approved import profile, a synthetic workbook import, an
  ACCOUNTED snapshot and an open reconciliation. TEST-ONLY: the two DEC-016 calls (account the snapshot, open the
  reconciliation) open their gate in the seed process only; the server keeps every gate closed.

## Score

Score per width = **0.30 × presence + 0.25 × layout + 0.30 × form + 0.15 × style**, where
**form = 0.20 × form checks + 0.10 × structure**. The weights are `WEIGHTS` in `config.ts`.

History: until 2026-11-18 the score was 0.5 × presence + 0.3 × layout + 0.2 × style. That only checked that a region
exists in roughly the right box, not what it looks like inside, so pages that did not look like the mockups reached
95 %. The orchestrator tightened the metric (never loosened it): the form and structure parts were added and the
other weights reduced. The threshold stays 95 % per page per width.

- **Presence.** The score is the mean over the regions required at that width. A region scores
  `(visible + required child labels found + min(items/required, 1)) / (1 + children + 1 if items)`.
  - A region that is missing or not visible scores 0.
  - A label counts as found when at least 60 % of its words (2+ letters) occur in the region's visible text. Text is
    normalised first: ZWNJ is removed, Arabic ي/ك become ی/ک, digits become Latin and punctuation is dropped.
  - Only labels are required, never values. **Mock numbers in a mockup are never required.**
  - A region whose data belongs to a later phase (`later_phase` in the spec) counts as fully present when it is in
    place with an honest «در دست ساخت» placeholder (DEC-027 / DEC-061).
- **Layout.** This is the share of required regions whose built box has IoU ≥ 0.5 with the mockup box.
  - Content regions are normalised to the content area (`<main>`): x and width are divided by the content width;
    y (from the content top) and height are also divided by the content **width**, so the aspect ratio is kept.
  - Viewport regions (side menu, top bar) are normalised to the page width.
  - Note: at 768 the page-4 mockup itself overflows its content area (negative x in `page-04.json`). The spec
    records what the mockup renders.
  - **Extra sections (DEC-061 amendment, 2026-11-18).** The layout part also carries a penalty for sections that
    the mockup does not have but that sit above or between its regions (see "Extra sections" below).
- **Form checks** (0.20) and **structure** (0.10): see "Form" and "Structure" below.
- **Style.** This is the mean of the checks that apply:
  1. the side menu is visible with ≥ 3 icons (where the mockup hides it, a menu toggle is required instead);
  2. the median radius of cards and panels is within ±4 px of the mockup's;
  3. built panels have a border or a shadow;
  4. the font family is Vazirmatn;
  5. the page-header heading size is within ±25 % of the mockup's;
  6. the content padding is within ±8 px of the mockup's;
  7. the brand colours are right: the page background is `--color-bg` and the primary button is `--color-primary`.

**Colours and font come from the approved brand, not from the mockup.** The employer approved the brand in 00.6
(docs/ui/DESIGN_TOKENS.md, frontend/src/styles/tokens.css: logo green `--color-primary`, Vazirmatn). It takes
precedence over the mockup's colours and its Tahoma/Noto fonts. So the colour check compares the built page with
the tokens read at runtime from `:root`, and never with the mockup's hex values.

## Form (harness tightening, 2026-11-18)

Every region has a **visual form**: what its inside looks like. `measure.ts` (`formOf`) measures the same features
on the mockup and on the built page, counting visible elements inside the region:

| Feature | What is counted |
|---|---|
| `circles` | circular elements 18–72 px (radius ≥ 45 %, filled or bordered) **with an icon inside** — stage / status circles |
| `dots` | status dots 5–14 px, round, filled (the element itself or its `::before` / `::after`) |
| `pills` | pills / badges: 14–34 px high, fully rounded, filled, with text, not a control |
| `bars` | progress bars / rails (`role=progressbar`, `progress`, `meter`, or 3–14 px high, ≥ 40 px and ≥ 5 × high, rounded, filled); outermost only |
| `buttons` | `button`, `role=button`, `role=tab`, `.btn`, input buttons **styled as buttons** (border or background) and ≥ 28 px high |
| `cards` | framed boxes (border, shadow or own background) with a radius ≥ 4 px, ≥ 80 × 44 px, not a control or table part |
| `icon_cards` | cards with an icon in their top 56 px (icon header, leading status icon) |
| `icons` | `svg`, `img`, `[data-icon]` or a 1–2 character glyph, ≤ 64 px |
| `tables` | `table`, `role=table`, `role=grid` |
| `row_controls` | the largest number of sibling controls on one line (tabs, step buttons) |
| `big_px` | the largest font size of a short text (≤ 16 chars) with a digit or a dash value — the "big number" |
| `image` | the largest image slot ≥ 40 × 40 px (`img`, large `svg`, `picture`, `canvas`, `video`, `role=img`, background image), normalised like the region box |

**Where the target form comes from.**
- Pages 4, 29, 33: extracted automatically from the rendered HTML mockup at each width (`FIDELITY_EXTRACT=1`), into
  `widths.<w>.form` of `specs/page-XX.json`. Boxes, labels and styles of those specs did not change (verified by
  re-extraction: every non-form value is identical). `form_skip` in `config.ts` removes a feature from one region with
  the reason written next to it (page 4 product card: its buttons are the style chips, which are the nested data-row
  region `product-styles`).
- Pages 1, 2: **hand-authored** from the concept PNGs by eye (`hand: true`; only the listed features are checked).
  Desktop concept for 1440 / 1180, mobile concept for 390 and for the 768 body; the 768 shell form is copied from
  `page-29.json`'s extracted 768 shell (as the 768 shell boxes are). Big numbers are scaled to the target width; the
  image slot is normalised to the content width. Page 2's «سفارش» tab is not in the concepts: its form (six cards
  with icon headers) is the card language of the summary area — an assumption, written in `source_note`.

**Checks** (`formChecks` in `score.ts`; tolerances `FORM_TOL` in `config.ts`). Only features the mockup **has** are
checked (count > 0, a big number ≥ 16 px, an image slot); `tables` is checked both ways (a table where the mockup
shows cards fails too):
- counts: built ≥ max(1, round(0.75 × mockup)); for `dots`, `pills`, `bars` also ≤ ceil(1.5 × mockup) + 2;
- `big_px`: built ≥ 0.8 × mockup;
- `image`: built width and height ≥ 0.6 × the mockup's;
- `row_controls`: for kind `tabs` (and wherever a hand spec lists it);
- **data rows:** in regions that repeat records (kinds `table`, `events`, or `data_rows` in the spec / config), the
  per-row counts (circles, dots, pills, bars, buttons, cards, icon cards, icons) only need to exist (≥ 1). The demo
  records of a mockup are never required — as with labels, mock numbers are never required.
- A later-phase region still has to show the mockup's form (e.g. stage circles in a neutral state, cards with icon
  headers showing «—»); the honest «در دست ساخت» text only covers presence.
- A region that is missing or hidden fails all its checks.

A region's form score is the share of its checks met; **form checks** is the mean over the regions that have checks.

## Structure (harness tightening, 2026-11-18)

A blurred-grayscale structural similarity per region (`structure.ts`, no new dependency):
1. The mockup and the built page are rendered at the width with a viewport as tall as the page (≤ 6000 px, so nothing
   is scrolled or stitched), the region rectangles are measured and the viewport is screenshotted. Hand pages use the
   concept PNG; a spec box is mapped into it with `HAND_FRAMES` (`config.ts`: desktop content x 20, y 90, width 1490,
   page width 1586; mobile content x 90, y 150, width 760, no viewport mapping). At 768 the hand-page shell regions
   have no image (their targets are not from the concept) and are left out of the structure mean.
   **Horizontal overflow (fix of 2026-11-19, superseded 2026-12-18).** Chromium captures a page that overflows
   sideways from the document's left origin, while an RTL page starts scrolled to its right edge: the capture was
   offset by `scrollWidth − clientWidth` against the measured rectangles (page-4 mockup at 768: 942 − 768 = 174 px,
   every crop misregistered). The 2026-11-19 fix scrolled the page to its left origin before measuring; that aligned
   the origins but moved the viewport to the far (left) end of the document, so every region of the visible (right)
   part was measured as off-screen and had no crop.
   **RTL crop fix (2026-12-18).** Found on page 6 at 390: the mockup's listGH table has an inline `min-width:1200px`,
   the document is 1200 px wide in a 390 px viewport, and at the left origin all of its regions were outside the
   capture (structure null for every region, the cell capped at about 90). Now (`tallShot` in `fidelity.spec.ts`,
   `capturePlan` / `clampToView` in `structure.ts`, unit tests in `score.vitest.ts`):
   - the page is measured and captured at its **start scroll position** (scrollX 0), the position at which the spec
     boxes were extracted and at which the page is scored;
   - if the document overflows sideways (`scrollWidth − clientWidth` ≥ 1 px after rounding), the **whole scroll
     width** is captured (Playwright `fullPage` with a clip of scroll width × the tall viewport height, which uses the
     document's left-origin coordinates) and every measured rectangle is translated into those coordinates:
     screenshot x = page x − minScrollX, minScrollX = −(scrollWidth − clientWidth) in RTL, 0 in LTR;
   - the clamp of a mockup region wider than the screen (page 8 tables) is the **visible viewport** in screenshot
     coordinates (x = scrollX − minScrollX, width = the viewport width), no longer the document's left end;
   - without overflow nothing changes: the plain viewport capture, translation 0, clamp window [0, width], i.e. the
     same pixels and crops as before;
   - the same code runs for the mockup and the built page, at every page and width (no per-page case). Every
     full-width capture is logged in `run.log` as `fidelity capture: full width …`.
   Pages whose mockup overflows (4 at 768, 6 at 390, 8 at 768 / 390) are now cropped from what the user sees; their
   scores changed accordingly (`reports/phase-04/fidelity-rework/RESULT.md`, "Harness RTL crop fix").
2. In a blank browser page each region crop is drawn (canvas) at 4 × a grid 64 wide (height from the **mockup** box
   aspect, 6..192), converted to grayscale; both crops use the mockup's grid.
3. Area-average to the grid, Gaussian blur σ = 1.5 grid px (text becomes grey bands: text content does not matter,
   blocks, lines, icons and fills do), contrast stretch to 0..1 (the brand colours beat the mockup colours), mean SSIM
   over 7 × 7 windows.
4. Region score = min(1, SSIM / 0.6). A built region that is missing scores 0. **structure** = the mean over the
   regions with a mockup image; if no region could be measured it is 0, never a free pass.

## Extra sections (DEC-061 amendment, 2026-11-18)

The employer allows a section that the work needs but the mockup lacks (for example page 4's style detail, code
issue and revisions) only **below all mockup content**, or in a separate tab or dialog. The scorer enforces this:

1. **Scan** (`measure.ts`, built page only). Starting at `<main>`, each element child is classified:
   - it carries the `data-fid` of a spec region of this page: skipped (its inside belongs to that region);
   - it only *contains* spec regions (page container, grid, tab panel): it is a wrapper and is scanned the same way;
   - otherwise, when it is visible and is, or contains, a section / panel (`EXTRA_SECTION_SELECTOR` in `config.ts`:
     `section, aside, article, form, table, .panel, .card, [role=region], [role=tabpanel]`): it is one **extra
     section**. Small elements that are not sections (a notice line, the page tabs `nav`) are not counted.
   - Dialogs, their backdrops and fixed overlays (`EXTRA_IGNORE_SELECTOR`, `position: fixed`) are never counted. A tab
     that is not the default view is not rendered or not visible at measurement time, so it is not counted either.
2. **Rule** (`score.ts`, `extraAbove`). The reference line is the bottom edge of the lowest **content** region of the
   spec that is required at that width and visible on the built page (built position). An extra section whose top
   edge lies above that line (above or between mockup regions, or overlapping the last one) is an offence. A section
   whose top is at or below the line is free. With no content region present there is no line and no offence.
3. **Penalty.** Each offence removes `EXTRA_PENALTY` = **0.05 of the total score**, taken from the layout part
   (`layout = max(0, in-place share − n × 0.05 / 0.3)`). The cap is therefore the whole layout weight (0.30). One
   offence alone takes a page that is otherwise at 100 % down to 95.0 %; any other loss then fails the page.
4. **Report.** Per width: `layout` (after the penalty), `in place` (before it), `extra_above` (count) and the labels
   of the offending sections (`tag.class[testid] «heading»`) in `BASELINE.md` / `baseline.json`. The free extra
   sections (below all mockup regions) are listed too (`extra_free`), so that a reader can see the scan found them.

## PHASE_10 pages (10.5)

Pages 34, 35 (sheet `29_36_commercial_planning_admin`) and 37, 38 (`37_44_hr_workflow_docs_data`) have HTML mockups;
their specs are extracted (`MOCKUPS_P10` in `config.ts`). Weights, threshold and tolerances are unchanged. The full run
has 34 pages (page 34 in twenty states, page 38 in eight); its run-time limit is 2700 s.

- **Seed and page 03.** The skill groups for labour rate runs are seeded for the e2e run only: each of their people gets a
  production line, and the line list of page 03 grows with the number of lines (with 11 lines instead of 4 it scored 95.0 /
  91.6 / 87.2 / 85.6). That is a property of page 03 (PHASE_05), found in 10.5b and still open.
- **Own viewers.** The PHASE_10 pages are opened by a separate synthetic person (`seedFidelity10`: cost officer,
  commercial manager, HR officer, management viewer), so the menu of the earlier pages' viewer does not change. Some
  states are opened by a person with ONE role: finance manager, commercial officer, production manager, HR manager, owner, deputy of the production manager.
- **Page 34 states (REV-1221, 10.3c).** Every full run, and `FIDELITY_PAGES=34`, scores page 34 in twenty states against the
  same mockup; the threshold holds for each. A full run therefore has 34 pages and 60 result rows (with page 38 below).
  All seeded estimates come from the engine with the shipped cost policy; no policy is changed anywhere.

  | Row | State | Data |
  |---|---|---|
  | `34` | COMPLETE and reviewed, compared at 100 / 250 / 500 / 1000 / 2000 pieces | seeded |
  | `34-new` | COMPLETE, not reviewed | made through the UI by the running server |
  | `34-toman` | the estimate of `34`, amounts shown in toman (P10-D2); its column head says «تومان / واحد», the mockup «ریال / واحد» | seeded; chosen in the UI |
  | `34-labour` | INCOMPLETE: no labour rate | seeded |
  | `34-overhead` | INCOMPLETE: no overhead rate on that day; also outdated, the rate exists since | seeded |
  | `34-inputs` | INCOMPLETE: no labour, machine and overhead rate and no material price | seeded |
  | `34-waiting` | INCOMPLETE: work minutes on a waiting operation, which has no rule | seeded |
  | `34-hidden` | a hidden labour rate, no line and no amount; five quantities | seeded; a real finance manager |
  | `34-owner` | the estimate of `34-hidden`, the owner reviews it, amounts not shown yet (P10-D16) | seeded; a real owner, his last MFA made twenty minutes old |
  | `34-owner-open` | the same after a fresh MFA; measured, no picture kept | seeded; step-up in the UI |
  | `34-owner-finance` | the owner reads an estimate that Finance reviews | seeded; a real owner |
  | `34-commercial` | no breakdown | the estimate of `34`; a real commercial officer |
  | `34-outdated` | outdated (P10-D13): a price and a rate were replaced; «calculate again» open | seeded; the replacement is an approved revision from today |
  | `34-outdated-fin` | the same seen by Finance: review closed | seeded; a real finance manager |
  | `34-replaced` | outdated: a newer BOM revision; «calculate again» on the present basis, by name (P10-D15) | seeded |
  | `34-estimated` | COMPLETE, on an estimated time standard (DEC-011): the badge at the estimate and in its rows | seeded |
  | `34-nobasis` | the same estimate, the style has no approved basis now | `[simulated]` empty answer of `/costing/estimate-bases` |
  | `34-empty` | no estimate and no quote yet | `[simulated]` empty lists |
  | `34-all` | INCOMPLETE with every reason of the contract | `[simulated]` rewritten answer |
  | `34-old` | an estimate of the older rule `p10-standard-cost-3`, outdated by its rule | `[simulated]` rewritten answer |

  The finance manager's menu has 4 entries and the mockup's has 8, which costs `34-hidden` and
  `34-outdated-fin` about 1.5 points at 1440 and 1180. That is what the role sees, so nothing is added to it; these rows have the
  smallest reserve of page 34.
  The line of the outdated warning is taken from the scrolling cost table (`--p10-strip`), so the panels below keep their place.
- **Page 38 states (10.5b).** The same rule, one row per role and per state of the request list: `38` HR officer before the
  list is asked for, `38-list` after it, `38-pm` / `38-pm-list` a real production manager, `38-hrm-list` a real HR manager,
  `38-owner-list` a real owner, `38-deputy-list` a real deputy of the production manager (P10-D18), `38-run` `[simulated]` only `hr.labour_rate.run`. The lists hold an open cancellation (P10-D11)
  and requests about the production manager and the owner. No state shows a pay value; every
  row of a list names its person. The page is scrolled back to its top after the click that loads the list, as for every
  other page. «محاسبه نرخ گروه مهارت» is below all mockup regions, so it is a free extra section.
- **Page 37** is `later_phase: PHASE_07` in its four panels: an honest note, no figure.
- **Pages 35 and 37** show «—» where the prototype has demo figures (`excluded` in the specs).
- `tools/p10_fit_css.py` writes `src/styles/phase10-fit.css` (`--check` compares it).

## Reproducibility (04.8 rework, REV-0481)

Two causes made the same commit score differently between runs:
1. **Layout transition.** The shell animates its content padding for 230 ms when the width class changes (for
   example 768 -> 390). A measurement taken inside that transition gave different region boxes (page 29 at 390:
   93.5 % and 97.6 % in two runs of the same tree; the screenshots were identical). The built page is now scored
   with `prefers-reduced-motion: reduce` (the app's own switch, `tokens.css`, durations 0), and every width waits
   until the content box and page height are equal in two samples 100 ms apart.
2. **Brand font not loaded.** If `frontend/node_modules` is a symlink to a folder outside the Vite root (a git
   worktree sharing another checkout's packages), Vite answers the Vazirmatn file with 403 (outside the serving
   allow list) and the page falls back to a system font. Pages 05 / 06 at 768 then drop by 9-12 points. The run
   now fails with «Vazirmatn font not loaded» instead of scoring that page. Use a real `node_modules` (npm ci).

`BASELINE.md` records the measured tree (`clean`, or the modified files; `reports/` excluded) and the runtime
(node, browser version). A Gate baseline must say `Working tree: clean`.

## Built-page markers

The scorer finds a built region by `data-fid="<region id>"`, using the first visible match. Repeated items are
counted by `data-fid-item`, or by the direct children of the region when no item is marked.

A marker is added only where the matching region already exists on the page, and it changes nothing else. A
region that has no marker is reported as MISSING. That missing region is on the restyle to-do list in
`BASELINE.md`.

## Files

- `config.ts`: threshold, weights, widths and the mockup region map.
- `measure.ts`: the browser-side measurement, used for both the mockup and the built page (plus the extra-section
  scan on the built page, the form features and the grayscale crops).
- `score.ts`: the pure scoring (including the form checks) and the Markdown report. Its unit tests are in
  `score.vitest.ts` (vitest), together with those of `structure.ts`.
- `structure.ts`: the blurred-grayscale SSIM (pure functions).
- `fidelity.spec.ts`: the seed (synthetic data: one viewer, one product with one style, seven confirmed orders of that
  style - seven serials, the sample size of the page-4 mockup - and one HOLD change request; REV-0295; PHASE_03 data,
  see "PHASE_03 pages"), extraction or
  verification, the scoring run, and the
  screenshots.
- `extract.config.ts`: the mockup-only Playwright config.
- `specs/page-XX.json`: the targets.
