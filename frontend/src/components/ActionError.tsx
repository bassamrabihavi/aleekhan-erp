// Inline result of a failed action: Persian message, machine code, request id; RULE_NOT_APPROVED names the
// decision (MOCK_UI_BINDING §2 rule 3) and field errors list the field paths. 02.5: 412 VERSION_CONFLICT is a
// clear "data changed - reload" state (the edit is NOT retried with the newer version automatically).
import { useQueryClient } from "@tanstack/react-query";

import { ApiError } from "../api/client";
import { toFaDigits } from "../lib/format";
import { FIELD_ERROR_LABELS } from "../lib/labels";
import { REASON_LABELS } from "../lib/labels02";
import { REASON4 } from "../lib/labels04";
import { DECISION_FA, REASON6 } from "../lib/labels06";
import { DECISION_FA11, REASON11 } from "../lib/labels11";

export function ActionError({ error }: { error: unknown }) {
  if (!error) return null;
  const e = error instanceof ApiError ? error : new ApiError({ kind: "network", status: null });
  if (e.code === "RULE_NOT_APPROVED") {
    const waits = e.decisionId && !DECISION_FA[e.decisionId] && (DECISION_FA11[e.decisionId] ?? (e.fieldErrors.some((f) => f.code === "RULE_DECISION_NOT_APPROVED") ? REASON11.RULE_DECISION_NOT_APPROVED : undefined));
    if (e.decisionId && waits) return <WaitsForDecision decision={e.decisionId} topic={waits} e={e} />;
    return (
      <div className="notice notice--blocked" role="alert" data-testid="rule-blocked">
        <strong>این قاعده هنوز تصویب نشده است{e.decisionId ? ` (${e.decisionId})` : ""}.</strong>{" "}
        {e.decisionId && DECISION_FA[e.decisionId] ? <span data-testid="rule-blocked-topic">موضوع تصمیم: {DECISION_FA[e.decisionId]}. </span> : null}
        <span>اقدام تا تصمیم کارفرما مسدود است؛ سامانه آن را حدس نمی‌زند.</span>
        <FieldList e={e} />
        <RequestRef e={e} />
      </div>
    );
  }
  if (e.code === "VERSION_CONFLICT") return <VersionConflict e={e} />;
  return (
    <div className="notice notice--error" role="alert" data-testid="action-error">
      <strong>{e.messageFa}</strong>
      <FieldList e={e} />
      <RequestRef e={e} />
    </div>
  );
}

/** 11.5: a PHASE_11 action whose decision is still open. It is a state, not a failure: nothing changed. */
function WaitsForDecision({ decision, topic, e }: { decision: string; topic: string; e: ApiError }) {
  return (
    <div className="notice notice--blocked" role="status" data-testid="rule-blocked">
      <strong>
        این اقدام منتظر تصمیم کارفرما است (<bdi dir="ltr">{decision}</bdi>).
      </strong>{" "}
      <span data-testid="rule-blocked-topic">موضوع تصمیم: {topic.replace(/\.$/, "")}. </span>
      <span>این خطا نیست؛ چیزی تغییر نکرد و پس از ثبت تصمیم دوباره می‌توانید انجامش دهید.</span>
      {e.requestId ? (
        <span className="notice__meta">
          شناسه درخواست <code dir="ltr">{e.requestId}</code>
        </span>
      ) : null}
    </div>
  );
}

function VersionConflict({ e }: { e: ApiError }) {
  const qc = useQueryClient();
  return (
    <div className="notice notice--warning" role="alert" data-testid="version-conflict">
      <strong>این داده در این فاصله تغییر کرده است.</strong>{" "}
      <span>کس دیگری آن را ویرایش کرده است؛ تغییر شما ثبت نشد. داده تازه را بارگذاری کنید و دوباره بررسی کنید.</span>
      <div className="actions">
        <button
          type="button"
          className="btn btn--secondary btn--small"
          onClick={() => void qc.invalidateQueries()}
          data-testid="version-conflict-reload"
        >
          بارگذاری دوباره داده
        </button>
      </div>
      <RequestRef e={e} />
    </div>
  );
}

function FieldList({ e }: { e: ApiError }) {
  if (e.fieldErrors.length === 0) return null;
  return (
    <ul className="notice__list">
      {e.fieldErrors.map((f) => (
        <li key={`${f.field}:${f.code}`}>
          <code dir="ltr">{f.field || "—"}</code>:{" "}
          {FIELD_ERROR_LABELS[f.code] ?? REASON_LABELS[f.code] ?? REASON4[f.code] ?? REASON6[f.code] ?? REASON11[f.code] ?? <code dir="ltr">{f.code}</code>}
        </li>
      ))}
    </ul>
  );
}

function RequestRef({ e }: { e: ApiError }) {
  return (
    <span className="notice__meta">
      کد خطا <code dir="ltr" data-testid="action-error-code">{e.code ?? (e.kind === "network" ? "NETWORK" : "CONTRACT")}</code>
      {e.status !== null ? <> · HTTP {toFaDigits(e.status)}</> : null}
      {e.requestId ? (
        <>
          {" "}
          · شناسه درخواست <code dir="ltr">{e.requestId}</code>
        </>
      ) : null}
    </span>
  );
}
