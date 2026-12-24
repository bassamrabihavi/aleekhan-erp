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
import { OPEN10, outdatedName, REASON10 } from "../lib/labels10";

/** The server sends DEC-000 for an open rule that has no DEC number yet (PHASE_10): never shown as a decision. */
const UNNUMBERED = "DEC-000";

export function ActionError({ error }: { error: unknown }) {
  if (!error) return null;
  const e = error instanceof ApiError ? error : new ApiError({ kind: "network", status: null });
  if (e.code === "RULE_NOT_APPROVED") {
    const decision = e.decisionId === UNNUMBERED ? null : e.decisionId;
    const topic = decision ? (DECISION_FA[decision] ?? (decision === OPEN10.costing.id ? OPEN10.costing.text : undefined)) : undefined;
    return (
      <div className="notice notice--blocked" role="alert" data-testid="rule-blocked">
        <strong>این قاعده هنوز تصویب نشده است{decision ? ` (${decision})` : ""}.</strong>{" "}
        {topic ? <span data-testid="rule-blocked-topic">موضوع تصمیم: {topic}. </span> : null}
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
          {/* PHASE_10: the field of this reason names what has changed (outdated:RATE) */}
          {f.code === "ESTIMATE_OUTDATED" ? <strong>{outdatedName(f.field.replace("outdated:", ""))}</strong> : <code dir="ltr">{f.field || "—"}</code>}:{" "}
          {FIELD_ERROR_LABELS[f.code] ?? REASON_LABELS[f.code] ?? REASON4[f.code] ?? REASON6[f.code] ?? REASON10[f.code] ?? <code dir="ltr">{f.code}</code>}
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
