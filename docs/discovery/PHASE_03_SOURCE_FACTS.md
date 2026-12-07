# PHASE_03 — facts read from the private engineering sources (counts only)

Read by the orchestrator on work-windows, 2026-12-07, from `ALEEKHAN_PRIVATE_DIR` (read-only, in memory, openpyxl /
plain-text DXF header reader). No macro or legacy script was executed. No code, description, customer or file content
is copied here: only structure, formula *shapes* (cell references replaced by `#`) and counts. Hashes are in
`control/SOURCE_INTAKE.csv`. Answers the questions of `PHASE_03_DECISION_INPUTS.md` §7.

Notation: the fixed 4-digit leading segment of die codes is written **P** (its literal value stays in the private
source until DEC-008 is decided); the 2-digit product-type segment is written **T**.

## A. Die tracker (`جدول پیگیری تیغه.xlsx`, newer than both registry versions — see intake)
1. Sheets (all visible): `Sheet1` (953 rows × 13), `Sheet2` (28 × 14), `Sheet3` (2677 × 21), `Code search` (43 × 11),
   `Print` (22 × 15), `خروجی تیغه راهکاران` (1515 × 7). Older trackers are not in the private dir, so A.10 (diff) is
   not possible; this file supersedes them (C-82 resolved in favour of the current file).
2. **Sheet1 = supply log** (header row 2): ردیف, کد, نوع محصول, تعداد, نوع تیغه, تامین کننده, نام فایل, تاریخ ارسال
   فایل, تاریخ دریافت تیغه, چک کننده, وضعیت, توضیحات, code(`=G#&H#`, file name & send date = join key). 597 data rows;
   status values: mostly «دریافت شد», some «ارسال شد», 12 distinct spellings (trailing spaces, dates glued to the
   word) → needs normalisation on import.
3. **Sheet3 = code register** (header row 1): تاریخ, نوع, کد محصول, نام فایل, نام تیغه, نوع محصول, Code1–4 (helpers),
   وضعیت تیغه, **M کد عالیخان**, **P شرح عالیخان**, Q/R lookup (product type → T; 1 row), S تعداد تیغه در کد.
   - `L` status is pulled from Sheet1 by (file name & date) → one tracker row is linked to one send/receive record.
   - `H` = count of rows with the same (product, die name[, type]); `I` = sequence; `J` = type&product&name key.
4. **Code rule as implemented by the live formula in `Sheet3!M`** (1254 rows carry it):
   `P & T(product type) & product code(4) & {01 wood | 02 metal} & seq(2)` = 14 characters.
   `seq` = number of distinct die names already used for that product (+1), zero-padded; a row whose (product, die
   name, type) already exists reuses its sequence (same die → same code).
5. Code cells: 2471 valid 14-digit **text** values; 12 invalid (8 of length 4, 4 of length 13 = lost leading zero).
6. Hypothesis check (all valid codes):
   - formula rows: 1049/1049 follow the rule above exactly (segment 11–12 = type, 7–10 = product column, P).
   - older static rows (1422, pasted values): 1298 follow segment 11–12 = type; **124 have `00`** in 11–12 (65 metal,
     59 wood); **122** have digits 7–10 ≠ product column; **2** have a different P.
   - digits 5–6 (T) take 4 distinct values in history; the live lookup has only 1 → older product types were coded
     differently.
   - sequences: 321 (T, product, type) groups, 149 with gaps or not starting at 01; max seq 62.
7. One row per (die name, product) with file name and date (no person column in Sheet3; Sheet1 has «چک کننده»).
   No path or revision column — only the file name.
8. Description: formula `="تیغه "&type&" "&die name&" کد محصول: "&product` (1316 rows); 2247/2676 non-empty
   descriptions follow that shape; 54 differ from the Rahkaran export description for the same code.
9. Duplicates: 69 codes appear on more than one row (146 rows).
10. Sheet `خروجی تیغه راهکاران`: static paste of a Rahkaran export (A title, B code with a leading LRM mark, 15
    characters), helper formulas C–G (`RIGHT(B,14)`, `MID(A,6,4)` …). 1463 codes: 1446 also in the tracker,
    17 only in Rahkaran; **948 tracker codes are not in the export** (not yet created in Rahkaran, or export is old).
11. `Code search!K` mismatch flag = `IF(MID(rahkaranTitle,11,len)<>name,1,0)` — a text comparison, not a rule.

## B. Cliche workbook (`جدول کلیشه2.xlsx`, newer than registry)
1. One sheet `Sheet1`, header row 1: ردیف, برند, علامت اختصاری, طول cm, عرض cm, تصویر, سایز, کد کلیشه, مدل, تعداد.
2. 303 data rows, 302 with a code, 290 distinct codes.
3. 12 codes on more than one row (24 rows): **all 12 differ in length and width**, 2 also in brand, 1 in size, none in
   model. No exact duplicates.
4. Dimensions are numbers in **cm** (0.34–60.43), no Persian digits; size and count numeric.
5. 186 embedded images (one drawing part) — pictures of the cliches; the «تصویر» column is empty text.
6. Code = alphabetic abbreviation + digits (e.g. shape `AAA99`, 79 distinct prefixes); every code starts with the
   «علامت اختصاری» column → the prefix is the brand/customer abbreviation. No product-code column.

## C. DXF samples
| File | DXF version | `$INSUNITS` | entities | entity types | layers in use | explicit colour 1 (red) |
|---|---|---|---|---|---|---|
| PRD279_V6_03.04.31 | AC1027 (2013) | **5 = cm** | 5010 | 10 | 9 | 30 |
| maghar279_v1_05.06.31 (jig) | AC1027 | 5 = cm | 1117 | 8 | 7 | 346 |
| livis279_05.06.31 _foloter_V9 (skiving) | AC1027 | 5 = cm | 613 | 10 | 6 | 13 |
- Units are **centimetres**, not mm: the parser must read `$INSUNITS` and convert; never assume mm.
- The jig and skiving samples are newer than the registry copies (different hash, same naming style).
- File-name tokens: `<kind><style>_V<n>_<yy.mm.dd>` and `<kind><style>_<yy.mm.dd> …_V<n>` — two orders exist, so a
  name convention is not uniform (input for DEC-029 B).

## D. Legacy code (text only)
1. `AutoJ-BoM.py` matches the registry hash. It reads DXF entities by colour (1,3,5,6,30,96) and texts, picks the
   **newest file by modification time** in `اندازه تولید/` or `تولید/`, and writes only BOM workbooks
   (`BOM-<code>.xlsx`). **It never opens or writes the die tracker.**
2. No `Pc.py` / `final Pc.py` in the private dir → no proven tracker writer exists (C-83 confirmed: entry is manual).
