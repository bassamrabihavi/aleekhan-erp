// Inline result of a failed action: Persian message, machine code, request id; RULE_NOT_APPROVED names the
// decision (MOCK_UI_BINDING §2 rule 3) and field errors list the field paths. 02.5: 412 VERSION_CONFLICT is a
// clear "data changed - reload" state (the edit is NOT retried with the newer version automatically).
import { useQueryClient } from "@tanstack/react-query";

import { ApiError } from "../api/client";
import { fieldErrorLabel } from "../lib/errorLabels";
import { toFaDigits } from "../lib/format";
import { DECISION_FA } from "../lib/labels06";
import { DECISION7 } from "../lib/labels07";

type Names = Readonly<Record<string, string>>;

/** `fields`: Persian names of the fields of the page, instead of their machine names. `says`: a whole sentence of the page
 * for a refusal, by "field:CODE" or by "CODE" alone, where the general text would not tell the person what to do. `plain`: no
 * decision number (pages that people of the factory use). `reasons`: texts of the page that replace the shared text of the same
 * reason code, after the name of the field; `title` replaces the general message of the server where the page knows the case better. */
export function ActionError({ error, fields, says, reasons, title, plain = false }: { error: unknown; fields?: Names | undefined; says?: Names | undefined; reasons?: Names | undefined; title?: string | undefined; plain?: boolean }) {
  if (!error) return null;
  const e = error instanceof ApiError ? error : new ApiError({ kind: "network", status: null });
  if (e.code === "RULE_NOT_APPROVED") {
    const topic = e.decisionId ? (DECISION_FA[e.decisionId] ?? DECISION7[e.decisionId]) : undefined;
    return (
      <div className="notice notice--blocked" role="alert" data-testid="rule-blocked">
        <strong>این قاعده هنوز تصویب نشده است{e.decisionId && !plain ? ` (${e.decisionId})` : ""}.</strong>{" "}
        {topic ? <span data-testid="rule-blocked-topic">موضوع تصمیم: {topic}. </span> : null}
        <span>اقدام تا تصمیم کارفرما مسدود است؛ سامانه آن را حدس نمی‌زند.</span>
        <FieldList e={e} fields={fields} says={says} reasons={reasons} />
        <RequestRef e={e} />
      </div>
    );
  }
  if (e.code === "VERSION_CONFLICT") return <VersionConflict e={e} />;
  return (
    <div className="notice notice--error" role="alert" data-testid="action-error">
      <strong>{title ?? e.messageFa}</strong>
      <FieldList e={e} fields={fields} says={says} reasons={reasons} />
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

function FieldList({ e, fields, says, reasons }: { e: ApiError; fields?: Names | undefined; says?: Names | undefined; reasons?: Names | undefined }) {
  if (e.fieldErrors.length === 0) return null;
  return (
    <ul className="notice__list">
      {e.fieldErrors.map((f) => {
        const said = says?.[`${f.field}:${f.code}`] ?? says?.[f.code];
        return (
          <li key={`${f.field}:${f.code}`}>
            {said ?? (
              <>
                {fields?.[f.field] ?? <code dir="ltr">{f.field || "—"}</code>}:{" "}
                {reasons?.[f.code] ?? fieldErrorLabel(f.code, f.field) ?? <code dir="ltr">{f.code}</code>}
              </>
            )}
          </li>
        );
      })}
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
