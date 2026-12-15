# DEC-069..DEC-073 — questions from PHASE_03 step 03.6 (Integration)

Asked: 2026-12-15 16:46 UTC (20:16 Tehran). DEC-068 default: if unanswered by 18:46 UTC (22:16 Tehran), the recommendation is applied as `PROVISIONAL (DEC-068 default)`.
Blocks: none of these blocks 03.6 review; DEC-071 and DEC-073 decide extra work in 03.6/03.7.

## DEC-069 (P0) — what "every formula-built code" means for the die-code golden run (DEC-008)
Real tracker: 1061 formula rows; 1049 give a valid 14-digit code, 12 give a 4- or 13-character result.
- (a) Golden run checks the 1049 valid codes; the 12 invalid rows keep their place in the sequence and are listed as conflict items (`tracker_code_invalid`) for engineering to fix. **Recommended** (current build; 1049/1049 matched).
- (b) Activation is blocked until the 12 rows are fixed in the source workbook.
Consequence of (a): the rule can be activated now; the 12 rows stay visible as open conflicts.

## DEC-070 (P1) — tracker product type → T digit
The tracker names the product type only by text.
- (a) Match by normalised label; if two catalogue types share a label the rows stay unmapped and activation is refused. **Recommended** (current build, safe: never guesses).
- (b) Add an explicit, audited mapping table maintained by engineering (more work, needs a small admin UI).

## DEC-071 (P0) — who runs rule create / golden run / activate in production
These actions need MFA; today there is no console path and no HTTP/UI path.
- (a) A rule-admin page (needs a mockup per DEC-061).
- (b) MFA-protected API endpoints for engineering_approver (two-person: creator ≠ activator), no new page; operated from the API docs page by the admin. **Recommended** for the pilot; page later in the polish phase.
- (c) Console path without MFA. Not recommended.

## DEC-072 (P1) — browser upload for the tracker and cliche workbooks
- (a) Keep import console-only by the system operator (one-off migration of legacy books); page 11 button stays disabled with the reason shown. **Recommended**.
- (b) Browser upload with preview on pages 8/11 (needs mockups).

## DEC-073 (P1) — retry of FAILED DXF extraction runs
Today a FAILED run cannot be re-queued until the parser version changes.
- (a) engineering_approver may re-queue a FAILED run (audited, new attempt number, max 3 attempts). **Recommended**.
- (b) Keep as is.
