# DEC-010, DEC-011, DEC-031, DEC-074..DEC-080 — questions from PHASE_04 step 04.1 (Discovery & Contract)

Asked: 2026-12-17 05:30 UTC (09:00 Tehran). DEC-068 default: if unanswered by 07:30 UTC (11:00 Tehran), each
recommendation is applied as `PROVISIONAL (DEC-068 default)`. Every recommendation approves no route, no time and no
waste value by itself; it only decides **how** such values may later be approved, and it can be reversed without data
loss. Background: `docs/discovery/PHASE_04_DECISION_INPUTS.md`; conflicts `docs/discovery/PHASE_04_DISCOVERY.md` §3.
Blocks: 04.2–04.4 can be built with all open (blocked operations answer 409 `RULE_NOT_APPROVED`); DEC-074 is needed
before 04.2 seeds any PHASE_04 permission; the PHASE_04 Gate cannot pass while DEC-010, DEC-011, DEC-074 or DEC-075 is
open.

## DEC-010 (P0) — who confirms the operation route (OPC) and its order, incl. shoes
Today: the handoff has reference routes for bag, belt and pocket items and only a **proposed** shoe route; no route is
approved. A route (OPC) is a list of operations with "comes after" links; a loop is never allowed (OPC-01).
- (a) Each style's route is approved on its own: engineering builds it (copying the reference operations if useful),
  the system checks there is no loop, and the head of engineering (not the person who built it) approves it. For a
  shoe style the approver also confirms «مسیر کفش این مدل تأیید شد». Reference routes stay labelled "proposed" /
  "legacy" and are never a standard by themselves. **Recommended.**
- (b) First approve one standard route per family (bag, belt, pocket, shoe); every style route must start from an
  approved family route.
- (c) Approve no route until a full site survey of every family and shoe model is finished.
Consequence of (a): routes can be approved style by style from now on; nothing generic is approved; family routes can
still be approved later as in (b). Consequence of (b): no style route can be approved before the family routes (shoe
likely late). Consequence of (c): no technical package can be released → PHASE_04 Gate and the pilot slip.
What is blocked while open: approving any OPC and any operation template; therefore every package release.

## DEC-011 (P0) — how times are measured and who approves / publishes a standard time
Today: there is no time-study file in the factory sources; the system must never invent a time. Open points: how many
measurements are enough, median or mean, performance rating or not, the rest allowance (basis and %), who approves and
who publishes.
- (a) Build recording now, publish later: engineering plans studies, observers record raw times (person, machine,
  setup and waiting kept separate), corrections keep the original; the system shows count, median, min, max and spread.
  **Approving and publishing a standard time stay closed** until Engineering + Production sign a one-page method sheet
  (number of measurements, median or mean, rating used or not, allowance basis and values, impact rules). Proposed
  authority already built in: head of engineering approves (not the study owner), production manager publishes (not
  the approver), both with a fresh MFA check. No estimate is stored as a standard; a standard applies only to the exact
  style revision it was measured for. **Recommended.**
- (b) Start with a minimal method now: median of at least N valid measurements, no rating, allowance X % of the basic
  time, same authority as (a). N and X must be given by the employer (the system has no default).
- (c) Engineering types standard times from experience and approves them without measurements. Not recommended (the
  handoff forbids times without a source; page 16 sign-off: "times only from recorded time study").
Consequence of (a): time data collection can start in the pilot; capacity planning (PHASE_05) shows «زمان استاندارد
تأییدشده ندارد» until the method sheet is signed. Consequence of (b): standards sooner, re-study needed when the full
method is signed.
What is blocked while open: approving and publishing standard times and the time policy; nothing else.

## DEC-031 (P1) — many materials per product, colours, «خرجکار», waste
Today: the Excel forms have fixed columns (main leather, «خرجکار 1/2/3», second upper, lining …); the system must allow
any number of material lines (BOM-01). Where waste values come from is not defined.
- (a) Every material is one line (role + order: «خرجکار ۱»، «خرجکار ۲» … are only display numbers), each line with its
  own material, colour, finish, print, unit, quantity and waste. Waste is stored per line and must say where it comes
  from (an approved waste rule or an engineer's value with a reason); a line without a waste source cannot be
  approved; there is no default waste. Colour, finish and print come from short controlled lists (the old text is
  kept). Old Excel columns are mapped to lines only after engineering confirms the column map on a dry run.
  **Recommended.**
- (b) As (a) plus a waste-rule table (by role / material kind / material) that lines inherit unless overridden with a
  reason. Needs a signed waste table from engineering; can be added later on top of (a).
- (c) Keep fixed columns like Excel. Not possible (violates the P0 case BOM-01).
Consequence of (a): no limit on material lines, every waste value has an owner and a reason; engineering enters or
confirms waste per line until a rule table exists.
What is blocked while open: the import of old BOM workbooks (column map) and approval of waste rules; manual BOM entry
is not blocked.

## New decisions registered from 04.1 proposals (details in `docs/discovery/PHASE_04_DECISION_INPUTS.md` §5)
- DEC-074 (N-1, P0) permission matrix v4.0 — recommended: PERMISSION_MATRIX_DRAFT §12 (two new roles: time-study observer,
  production manager).
- DEC-075 (N-2, P0) release rules — recommended: approved BOM (all lines resolved, waste with approved source) + approved OPC
  (no loop); an operation may have no standard time but never an unapproved one; later also the BOM/DXF check (N-4).
- DEC-076 (N-3, P1) minimal material master in PHASE_04 — recommended: read-only import of the Rahkaran item list by the system
  operator; steward approves aliases and unit conversions.
- DEC-077 (N-4, P1) BOM ↔ DXF reconciliation — recommended: parts ↔ pattern pieces (count + labels) and one approved die per
  cut part; area check later.
- DEC-078 (N-5, P1) BOM per style revision, created by copying a product base with lineage — recommended.
- DEC-079 (N-6, P1) PRD.Form / listGH read-only, issued by Planning as an immutable snapshot + PDF; print parity in UAT —
  recommended.
- DEC-080 (N-7, P1) operator identity in time observations — recommended: store no operator identity (count only) until HR
  rules exist.

## Open cell inside DEC-074
- Should `owner_admin` hold `engineering.time_standard.publish`? **Recommended: no** (DEC-003: admin rights are not
  business approval; the owner can assign himself `production_manager` explicitly, audited).
