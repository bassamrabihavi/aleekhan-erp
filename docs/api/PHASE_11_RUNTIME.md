# API runtime of PHASE_11 (11.4)

Contract: [planned/phase-11.yaml](planned/phase-11.yaml), version `0.20.0-unmerged`. Code: `backend/platform_core/api/phase11/`.
General behaviour (request id, errors, cursors, ETag, idempotency): [API_RUNTIME.md](API_RUNTIME.md). Engine:
[../engine/PHASE_11_ENGINE.md](../engine/PHASE_11_ENGINE.md).

**Status.** Preparatory work. The phase is not formally started. The operations are routed, but the contract is a separate
file and is **not** merged into `openapi-draft.yaml`; its `CONTRACT_VERSION` is unchanged. Each path says so
(`x-aleekhan-merged-into-main-contract: false`). The route parity test reads both files.

## 1. What works today

| Who | What |
|---|---|
| holder of `platform.ops.health.read` | `getSubsystemHealth`, `listHealthSamples` |
| holder of `platform.ops.job.read` | `listQueues`, `getQueue` |
| holder of `platform.config.field.read` / `.define` | read / set the options of an ENUM or REFERENCE field (DRAFT only) |
| everybody else, every other operation | 403 `ACCESS_DENIED` |

The other permissions are PROPOSED. DEC-134 (who may do what) is open, so no migration creates them. In the views they are only
strings; an action that is not in the permission catalogue is denied by the policy. No row and no grant is needed to
route an operation, and none was added. When the matrix is approved, a migration adds the keys, the MFA flags of the contract
and the grants; the views do not change.

The answer "only people the owner names" settles only who uses the assistant. How the owner names them is part of
DEC-134, so nothing is built for it.

## 2. Order of the checks

1. rate limits; 2. session (401); 3. permission (403); 4. fresh MFA (401 `MFA_REQUIRED`); 5. `Idempotency-Key` (428, 400), `If-Match`
(428, 400, weak 412), body (400); 6. engine: permission and MFA again, rule gate (409 `RULE_NOT_APPROVED` with
`decision_id`), record (404), version (412), state (409).

A few operations look up the record before the gate, for example `rollbackRule` (module rule or unknown rule first).
Some ask for more than the permission: `enableAiGateway`, `disableAiGateway`, `setAiBudget` and `discardDeadLetter` the
owner, `replayDeadLetter` and `retryJob` owner or IT, layouts and values also the right of the module that owns the record.

## 3. Closed gates

| Decision | Operations |
|---|---|
| DEC-140 | `createAiConversation`, `askAiQuestion`, `confirmAiQuestion`, `enableAiGateway`, `setAiBudget` |
| DEC-134 | `updateDynamicFieldValues` for a serial |

DEC-136 is open since 2026-12-23: fields, layouts and values wait only for the permissions (DEC-134).
DEC-135 is open: a default (DEC-068) since 2026-12-24, **APPROVED** by the employer the same day at 08:23 UTC: `rollbackRule`, `rollbackFormLayout`,
`retireDynamicField`, `approveDynamicFieldRetirement`, `rejectDynamicFieldRetirement`. The contract marks them with
`x-aleekhan-decided-by`.
DEC-144 is open: a default (DEC-068) since 2026-12-24 14:44 UTC, **APPROVED** by the employer on 2026-12-27 05:09 UTC: when two scopes of one rule fit, `getEffectiveRule`
answers the more specific one, style > product > line > unit > factory, and names it in `matched_scope`. The contract marks it with `x-aleekhan-decided-by`.
DEC-139 is open: a default (DEC-068) since 2026-12-28, **APPROVED** by the employer on 2026-12-30 13:17 UTC: `retryJob` and `replayDeadLetter` for owner or IT,
`discardDeadLetter` for the owner. The contract marks them with `x-aleekhan-decided-by`. The code asks for role and fresh MFA itself, whatever the flags of the permission say.
**Nobody holds the three permissions (DEC-134), so as delivered they still answer 403.** Way back: `PHASE_11_ENGINE.md` section 14.

DEC-138 is open, **APPROVED** by the employer on 2026-12-30 16:14 UTC: `createAiActionProposal` stores a note with an optional link. Nobody holds `ai.proposal.create` (DEC-134), and without the
assistant (DEC-140) there is no answered question to write a note about.
DEC-024, **APPROVED** on 2026-12-30 16:15 UTC (safe stop only): `requestJobForceCancel` is not waiting for anything. It refuses for good: `JOB_PROTECTED`, or for every other job 409
`STATE_TRANSITION_NOT_ALLOWED` with the reason `JOB_FORCE_CANCEL_NOT_AVAILABLE` and no `decision_id`. Both: `PHASE_11_ENGINE.md` section 15.

A test compares these markers with `rules/gates.py` and with the decision log.

## 4. Things a client must know

- **Texts are not in the answer of a write.** `createAiConversation`, `archiveAiConversation`, `createAiActionProposal`,
  `dismissAiActionProposal` and `updateDynamicFieldValues` answer ids, status and version. The stored answer of an
  idempotent request lives outside the encrypted tables and would survive the 90 days. Read the text with GET. The hash of
  these requests is keyed, so nobody can test a guessed text against it.
- **Every question is confirmed.** `askAiQuestion` stores and filters; the state is `NEEDS_CONFIRMATION`. The page shows
  `outbound_question` and `flagged_items`; `confirmAiQuestion` with the ETag of that text queues it. A runner of the server sends.
- **`answer_withheld`**: the reader lost a right of the data behind the answer. Text and sources are empty.
- **Notes of the assistant.** `target_page` is a number of the closed list `ai/pages.py` (map `ai_note_pages` in the contract) that the writer may open; anything else is 400 on the field
  `target_page`, the same for an unknown page and a closed one. No address is accepted. The list answers `target_link` (`page`, `label_fa`, `path`), made at display from that list; it is `null` without
  a page and for a page the reader may not open (any more). The page is then opened with the person's own rights. A note executes nothing.
  Its text is kept and shown as the person wrote it, line breaks included (at most 4000 characters, no other control characters): it is never sent, so no word is replaced or refused.
- **Force stop.** Never 2xx. Every attempt that reaches the engine is audited, also without the permission, without a fresh
  MFA, and with a body that is wrong or too large (it counts as an empty reason: 400, not 413). A repeated `Idempotency-Key`
  is a new attempt. Refused before the engine, without an audit row: no usable session (401), no CSRF token (403), the rate limit
  (429), and, for a person with the right, missing or broken headers (428, 400, 412 for a weak ETag).
- **Switch of the assistant.** Only the owner, for on and off. Everybody else gets 403, also with the permission, and also when his MFA
  is old. The refusal is audited (`platform.ai_gateway.enable` / `.disable`, outcome `DENIED`). The same requests are refused before
  that, without a row, as above. The stop needs no `If-Match` and no fresh MFA.
- **After an automatic stop** the status says `SUSPENDED` with `stopped_by = COST_REPORT`. No message is sent to the owner; he
  sees it on the status page and in the health of `ai_assistant` (`DOWN`, `AI_GATEWAY_COST_STOP`, 11.6; a stop by the owner stays `UNKNOWN`).
- **A refused `revokeAiToolPermission`** is audited like a refused switch (`platform.ai_tool_permission.revoke`, outcome `DENIED`).
- **`getEffectiveFormLayout`** gives for each field `label_fa`, `datatype`, `allowed_values`, `reference_scope`, `options`, `required` and `display_order`, sorted by
  zone and order. `options` (0.19.0) is the closed list of the field, each value with its Persian label: a status of the module, or a dynamic `ENUM` (label = value).
  A module field keeps type `STRING`, because conditions compare its text, and `allowed_values` null. What a module reads from its own records (customer, brand, class, order type)
  has `options` null: that list stays with the form and the permission of the module.
- **`retryJob`** answers the new run, with another id.
- **Health and queues (11.6).** New subsystem `ai_text_retention`; new values in `reason_codes`: `RUNNER_SLOW`, `RUN_SLOW`,
  `AI_GATEWAY_COST_STOP`, `AI_TEXTS_OVERDUE`. The schema is unchanged: subsystems and codes are open lists, so a client must show an
  unknown one as it is. "Slow" means that the process is alive; nothing stops it.
- **Keys of the texts (11.7).** The schema is unchanged. New `reason_codes` of `ai_text_retention`: `AI_KEYS_OVERDUE`, `AI_KEY_STORE_UNUSABLE` (`DOWN`).
  New `error_code` of a question: `AI_TEXT_KEY_MISSING`, `AI_KEY_STORE_UNUSABLE`. A text whose key was destroyed (only after a restore of an older backup) does
  not break a list (nor does one whose key file is damaged, until it is back): `title` and the `text` of a note are the sentence «متن باز نمی‌شود: کلید آن دیگر وجود ندارد», or for a damaged file «متن فعلاً باز نمی‌شود: فایل کلید آن خراب است»; `question`,
  `outbound_question` and `answer_text` are null and `sources` is empty, like a deleted text. A question that is still `QUEUED` because of a damaged key file shows
  `error_code` `AI_KEY_STORE_UNUSABLE` (computed, not stored; gone when the file is back). Without a usable key directory every operation that
  reads or stores a text, and `enableAiGateway`, answers 503 `DEPENDENCY_UNAVAILABLE`.
- **`changeRuleGoldenCases`** (PATCH) overwrites the numbers given and adds new ones. Cases are never deleted.
- **`listRuleGoldenCases`** (11.5) gives the cases of a revision with `passed`, computed at the time of the request. A restored revision
  shows the cases of the revision it repeats. `Rule.in_review_count` is null for a rule of another module.
- **`listRuleSimulations`** (0.12.0) gives the simulations of one revision, newest first, with `requested_at` (new, also in `getRuleSimulation`), so page 47
  shows the last one after a reload. Whoever may simulate reads the runs of other people too, as before by id.
- **`listFormLayoutFields`** (11.5) gives the designer the fields a layout may name: those of the module, then the published dynamic ones.
  Since 0.19.0 a preview no longer needs it: `previewFormLayout` describes each field itself, with the same properties as `getEffectiveFormLayout`, and only fields the caller may see.
- **`listMyAiTools`** (11.5) also gives `state`, `stopped_by` and `blockers`, so a user without `ai.gateway.read` sees that the assistant
  is off or stopped, and why.
- **A note on a question whose key does not open** (0.20.0): `createAiActionProposal` answers 409 `STATE_TRANSITION_NOT_ALLOWED` / `STATE_NOT_ALLOWED` when the key was destroyed or declared lost,
  because a later attempt cannot work either. A damaged file, a file that is only absent and an unusable directory stay 503: the same `Idempotency-Key` works when the file is back.
- **`getMyAiLimits`** (0.19.0, `GET /ai/limits`, `ai.assistant.use`) gives a user the limits the program enforces for him: questions in the last hour and open now, each with what **he** has used,
  counted by the function that refuses; the configured `assistant_ask` rate (without what is used of it); lengths, rows, steps, times and days. `state` says plainly that the assistant is off.
  `budget_state` (`NOT_SET`, `WITHIN`, `REACHED`) only for a holder of `ai.gateway.read`, else null. Never an amount, a price, a currency, a provider or another person. Reading it does not use the narrow rate.
- **`author_ids`** (11.5) on a rule revision, a layout revision and the options of a field: who wrote on it and may therefore not decide.
  The page needs it, because `created_by` alone misses a later editor or submitter. The server decides again.
- **Names of people (0.16.0).** Next to `created_by`, `approved_by`, `published_by` of a rule or layout revision and `requested_by`, `decided_by` of a
  retirement, a GET gives `<column>_name` (display name only) to a reader who holds `platform.identity.user.read` for the whole factory, the check of
  `GET /admin/users`. For everybody else the property is absent, not null. It is null when there is no person, or none this reader finds in the user directory.
  Answers of a write never have it: they are stored for the `Idempotency-Key` and shown again. A layout revision now also has `published_by`.
- **Going back (0.9.0).** `rollbackRule` and `rollbackFormLayout` answer 201 with a revision that is `IN_REVIEW`, no longer `PUBLISHED`. A second
  person approves and publishes it. `author_ids` of it holds who put it back and the authors of the version it repeats.
- **Retiring a field (0.9.0).** `retireDynamicField` answers 201 with a `DynamicFieldRetirement` (`PENDING`), no longer with the field; the field stays
  `PUBLISHED`. `approve...` and `reject...` need another person: `barred_ids` names who may not, and he gets 403
  `SELF_APPROVAL_FORBIDDEN`. `withdraw...` is only for the person who asked. One waiting request per field; a second one gets 409.
  `listDynamicFieldRetirements` shows requests and decisions, newest first.
  The approval answers 409 while a layout in force now or later demands the field (`FIELD_MANDATORY_IN_USE`) or reads it in the
  condition of another field (`FIELD_CONDITION_IN_USE`, 0.10.0). `errors[].field` names the place, for example
  `customer.revisions.3.syn_key.required_if`; the request stays `PENDING`.
- **`previewFormLayout`** stores nothing and takes no `Idempotency-Key`.
- **A body that JSON in UTF-8 cannot carry** (half of a surrogate pair, `1e999`, thousands of nested lists) is 400, and a key in the
  path that no record can have (NUL, too long) is 404. Both are refused before the `Idempotency-Key` is used.
- **A figure is text**: amounts, literals and golden cases as JSON numbers are 400.
- Messages of a problem never repeat a submitted text. An unknown record and a foreign one give the same 404.

## 5. Limits

| Limit | Default | Variable | For |
|---|---|---|---|
| `principal` | 600/min | `ALEEKHAN_RATE_PRINCIPAL` | every request of a person |
| `assistant` | 120/min | `ALEEKHAN_RATE_ASSISTANT` | every assistant path of a user |
| `assistant_ask` | 10/min | `ALEEKHAN_RATE_ASSISTANT_ASK` | create a conversation, ask, confirm, keep a note |
| `costly` | 30/min | `ALEEKHAN_RATE_COSTLY` | subsystem health, simulation, preview, force stop |

These are TECHNICAL DEFAULTS. The counters live in the cache, per person. `disableAiGateway` has only the general limit. The engine
also counts questions per hour and open questions; that 429 carries `Retry-After: 60`, a fixed value.
Pages: `page_size` 1 to 100, else 400.

## 6. Opening the operations later

1. DEC-134: migration with the permission keys and grants. 2. One reviewed line per decision in `engine/rules.py`; move the
marker in the contract from `x-aleekhan-blocked-by` to `x-aleekhan-decided-by` (or `x-aleekhan-provisional-by` for a default of DEC-068). 3. At the formal start: merge the paths into
`openapi-draft.yaml`, raise `CONTRACT_VERSION`, and simplify `test_route_parity_with_openapi`.
