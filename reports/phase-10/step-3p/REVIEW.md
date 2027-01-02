VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3p (a pay deputy holds no approval stage himself; REV-1566, 1567). COMMIT: 6251afbb (parent 890b12c9); tests run on HEAD 95f4d2c5 with the same backend. Advisory: work ahead of the formal start.
No P0, P1 or P2. Two P3.

EARLIER ISSUES
- REV-1566 closed. Both cases of the finding (owner or production manager as deputy of the HR manager) are refused when the second role is given; with a third person the request about the HR manager goes through all stages (probe).
- REV-1567 closed as proposed: the jobs document asks for a backup before every way back and names what is lost. The late refusal at 1010 stays until the temporary numbers are replaced.

CHECKS (own runs, own databases, synthetic data)
- R01 ✔ Only the two findings. PHASE_01 `identity/roles.py` gets one question before an assignment.
- R02 ✔ The rule follows from "nobody decides two stages". Its two stricter cases stand in the packet under our own choices. The packet calls them "accepted"; that is our acceptance, not the employer's, see below.
- R03 ✔ Two sessions at once, both orders: one waits for the lock of the user and is refused (test).
- R04 ✔ 1015 down equals 1014, up again equals 1015; difference: two functions and one trigger. Forward refused while somebody is both, and the message names roles and no person (test). On the way back the question for a foreign role with a deputy right comes first again, nothing is undone (test).
- R05 ✔ ruff, ruff format, mypy (617 files), makemigrations --check: clean (own run).
- R06 ✔ The rule asks for the rights, so `owner_admin` and roles of our own making count. A role for one unit does not count, and it gives no stage in PHASE_10 either.
- R07 n/a No page in this step; see REV-1593.
- R08 ✔ Nine pairs in both orders, in engine and database; a waiting assignment counts; an ended one does not and cannot be extended behind the rule. Probe: a refused deputyship leaves the person free for a stage, and cannot be revived afterwards. The application role can neither switch off nor replace the rule (`roles_check`).
- R09 ✔ One definition in the database, asked by engine and trigger.
- R10 ✔ 54 (deputy apart, deputies, group time), 50 (DEC-055, roles, pay roles, matrix), 226 (pins, events, schema, style groups), 155 (costing) passed; `roles_check` 415/0, drill 32/0. The test "his own deputy by mistake" was removed because that state cannot be made any more. The two changed helpers only leave out the deputy rights for a person with every right. Not repeated: HR services and races, pay API, contracts, round trips of phases 03 to 06.
- R11 ✔ One query per assignment.
- R12 ✔ Contract, runtime, matrix, checklist, tables and jobs document match the code.
- R13 ✔ No name, amount or password in diff and logs.
- R14 n/a Owner acceptance at the Gate.

The combined tree: 1014 and 1015 do not touch each other. On a way back 1015 goes first without loss, then 1014 refuses if a group time is used.

ISSUES
- REV-1593 [P3] frontend/src/pages/SecurityPage.tsx:711 — the page explains the rule only when the role of a deputy is given. In the other order (a deputy gets the role HR manager) nothing is said before, and the page has no Persian text for `PAY_DEPUTY_HOLDS_STAGE`. Found by reading, not run. Fix: a text for this reason in both orders, with what to do: end the other role first. Regression test: page test with this refusal.
- REV-1594 [P3] docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, P10-D20 item 3 — "Stricter than needed in two cases, accepted" can be read as the employer's acceptance. Fix: "our own choice, to be told to the employer". Regression test: none.

EMPLOYER ATTENTION
- سامانه دیگر اجازه نمی‌دهد جانشینِ تأیید حقوق، خودش مالک، مدیر تولید یا مدیر منابع انسانی باشد. پس برای جانشینی باید کسی بیرون از این سه سمت معرفی کنید؛ یک نفر می‌تواند جانشین هر سه باشد.
- یک نفر برای هر سه، اگر دو سمت در دست یک شخص باشد، کافی نیست و نفر دوم لازم می‌شود.
- اگر جانشین موقتاً یکی از این سه سمت را بگیرد، اول باید جانشینی او پایان یابد و بعداً دوباره با تأیید نفر دوم برقرار شود.
