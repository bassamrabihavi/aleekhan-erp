// Page 45: where the shown answer comes from. Sources with revision and time, and the calls of the tools: names of tools,
// permissions and fields and counts, never a value that was sent.
import { useQuery } from "@tanstack/react-query";

import { g11, get11, K11, type AiRequest } from "../api/phase11";
import { DataView } from "../components/DataView";
import { ShortId } from "../components/Form";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { TOOL_OUTCOME } from "../lib/labels11";
import { Section } from "./phase05Shared";

const RECORD: Readonly<Record<string, readonly [string, string | null]>> = {
  "commercial.order": ["سفارش", null],
  "identity.serial": ["سریال", "#/serials/"],
  "planning.commitment": ["تعهد تحویل", null],
  "planning.schedule_version": ["نسخه برنامه", null],
  "material.item": ["ماده", null],
};
const TOOL: Readonly<Record<string, string>> = { order_lookup: "مشاهده سفارش", serial_lookup: "مشاهده سریال", serial_tracking: "ردیابی سریال", commitment_status: "وضعیت تعهد تحویل", planning_overview: "نمای کلی برنامه", stock_availability: "موجودی ماده" };

export function TracePanel({ request, off }: { request: AiRequest | null; off: string | null }) {
  const trace = useQuery({
    queryKey: [...K11.ai, "trace", request?.request_id],
    enabled: request !== null,
    queryFn: async ({ signal }) => (await get11(`/ai/requests/${request?.request_id ?? ""}/trace`, g11.trace, undefined, signal)).data,
  });
  const sources = request?.sources ?? [];
  return (
    <Section fid="trace" title="ثبت پاسخ و ردیابی محاسبه" titleId="p45-trace" testId="trace-panel">
      <TableWrap>
        <table className="table table--plain" data-testid="sources-table">
          <caption className="sr-only">منبع‌های پاسخ</caption>
          <thead><tr><th scope="col">خروجی</th><th scope="col">شماره نسخه یا منبع</th><th scope="col">وضعیت</th></tr></thead>
          <tbody>
            {sources.map((s) => {
              const [name, href] = RECORD[s.entity_type] ?? [s.entity_type, null];
              return (
                <tr key={s.source_no} data-testid="source-row">
                  <td>[{toFaDigits(s.source_no)}] {TOOL[s.tool_key] ?? s.tool_key}</td>
                  <td>{href ? <a className="linkbtn" href={`${href}${s.entity_id}`}>{name}</a> : name} <ShortId id={s.entity_id} />{s.revision ? ` · نسخه ${toFaDigits(s.revision)}` : ""} · {formatJalaliDateTime(s.as_of)}</td>
                  <td>{s.stale ? <StatusChip tone="warning" label="نیازمند تازه‌سازی" /> : <StatusChip tone="success" label="تازه در زمان پاسخ" />}</td>
                </tr>
              );
            })}
            {sources.length === 0 ? (
              <tr><td colSpan={3} className="table__empty" data-testid="no-sources">{request ? (request.answer_withheld ? "مجوز دیدن داده این پاسخ را دیگر ندارید؛ پاسخ و منبع‌ها نشان داده نمی‌شود." : "این پرسش پاسخی با منبع ندارد.") : off ? `پاسخی نیست که ردیابی شود. ${off}` : "هنوز پاسخی در این گفتگو نیست."}</td></tr>
            ) : null}
          </tbody>
        </table>
      </TableWrap>
      {request ? (
        <DataView query={trace} loading="در حال دریافت ردیابی…" errorTitle="ردیابی دریافت نشد">
          {(t) => (
            <details className="trace11" data-testid="trace-calls">
              <summary>ردیابی: {toFaDigits(t.tool_calls.length)} فراخوانی ابزار{t.provider_key ? <> · تأمین‌کننده <bdi dir="ltr">{t.provider_key}</bdi></> : null} · سیاست <bdi dir="ltr">{t.policy_version}</bdi></summary>
              <ul className="plain-list">
                {t.tool_calls.map((c) => (
                  <li key={c.call_no}>
                    {toFaDigits(c.call_no)}. {TOOL[c.tool_key] ?? c.tool_key}: {TOOL_OUTCOME[c.outcome] ?? c.outcome} · {toFaDigits(c.record_count)} رکورد · مجوز بررسی‌شده <bdi dir="ltr">{c.permission_checked}</bdi>
                    {c.fields_sent.length > 0 ? <> · فیلدهای فرستاده‌شده: <bdi dir="ltr">{c.fields_sent.join(", ")}</bdi></> : null}
                    {c.fields_withheld > 0 ? ` · ${toFaDigits(c.fields_withheld)} فیلد نگه داشته شد` : ""}
                    {c.pseudonym_count > 0 ? ` · ${toFaDigits(c.pseudonym_count)} نام با نشانه جایگزین شد` : ""}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </DataView>
      ) : null}
    </Section>
  );
}
