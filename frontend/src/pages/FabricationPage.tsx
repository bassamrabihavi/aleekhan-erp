// Page 10 «درخواست ساخت و پیگیری تأمین تیغه» (PHASE_03, MOCK_UI_BINDING §8, ENG-05 / SUP-03 / SUP-05): the six
// stages of a tool fabrication request - engineering need (1), approval by a second engineering person (2), supply
// follow-up (3), ready announced (4, not a receipt), physical receipt by the toolroom keeper (5, quarantine kept
// apart) and the fit confirmation by engineering (6). Every action is role-bound and re-checked by the server.
// The at-risk rule is not decided (DEC-067): the page shows that, never a computed risk. Rahkaran documents are
// PHASE_06.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g3, get3, K3, PERM3, send3, type Fabrication, type FabricationSummary } from "../api/phase03";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Icon } from "../components/Icon";
import { JalaliDateField, LATER_TEXT } from "../components/Phase02";
import { Facts, IconKpi, NotDecided, Panel, StepRail, TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { countText } from "../lib/p3format";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { CONDITION, FAB_STAGES, FAB_STATUS, NEED_TYPE, TOOL_KIND } from "../lib/labels03";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { useCursor } from "../lib/queries";
import { SearchPicker } from "../components/SearchPicker";
import { PICK_PAGE } from "../lib/p3pickers";
import { P3Head } from "./phase03Shared";
import { Pager } from "./SecurityPage";

const OPEN = ["NEED_DRAFT", "NEED_APPROVED", "IN_SUPPLY", "IN_FABRICATION", "READY_ANNOUNCED", "PARTIALLY_RECEIVED", "RECEIVED"];

export function FabricationPage({ requestId }: { requestId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM3.supplyRead)) {
    return (
      <div className="page p3page p3page--wide" data-testid="fabrication-page">
        <P3Head page="صفحه ۱۰ · فاز ۳" title="درخواست ساخت و پیگیری تأمین تیغه" />
        <ForbiddenState />
      </div>
    );
  }
  return <FabricationView requestId={requestId} />;
}

function FabricationView({ requestId }: { requestId: string | null }) {
  const [filter, setFilter] = useState<"all" | "open">("all");
  const cursor = useCursor();
  const list = useQuery({
    queryKey: [...K3.fab, "list", filter, cursor.cursor],
    queryFn: async ({ signal }) => (await get3("/supply/tool-fabrication-requests", g3.fabPage, { open: filter === "open" ? true : undefined, cursor: cursor.cursor, page_size: 50 }, signal)).data,
  });
  const counts = useQuery({
    queryKey: [...K3.fab, "counts"],
    queryFn: async ({ signal }) => (await get3("/supply/tool-fabrication-requests/counts", g3.fabCounts, undefined, signal)).data,
  });
  const items = list.data?.items ?? [];
  const selId = requestId ?? items[0]?.fabrication_request_id ?? null;
  const detail = useQuery({
    queryKey: [...K3.fab, "one", selId],
    enabled: !!selId,
    queryFn: ({ signal }) => get3(`/supply/tool-fabrication-requests/${selId ?? ""}`, g3.fab, undefined, signal),
  });
  const r = detail.data?.data ?? null;
  const c = counts.data;
  return (
    <div className="page p3page p3page--wide p3page--p10" data-testid="fabrication-page">
      <P3Head
        page="صفحه ۱۰ · فاز ۳"
        title="درخواست ساخت و پیگیری تأمین تیغه"
        lead="نیاز را مهندسی ثبت و نفر دوم تأیید می‌کند؛ تأمین پیگیری و اعلام آماده‌بودن می‌کند؛ انبارک دریافت فیزیکی و قرنطینه را ثبت می‌کند و مهندسی تناسب را تأیید می‌کند."
        actions={
          <>
            <a className="btn btn--outline btn--compact" href={r && r.tool_kind === "DIE" ? `#/engineering/dies/${r.tool_id}` : "#/engineering/dies"} data-testid="fab-die-link">
              مشاهده پرونده فنی تیغه
            </a>
            <a className="btn btn--primary btn--compact" href="#/engineering/dies" title="درخواست ساخت از پرونده تیغه (نسخه تأییدشده) ثبت می‌شود" data-testid="fab-new">
              <Icon name="plus" size={16} />
              ثبت درخواست ساخت
            </a>
          </>
        }
      />
      <ul className="p3kpis" data-fid="kpis" aria-label="شمارش درخواست‌های ساخت">
        <IconKpi icon="inbox" label="درخواست‌های منتظر بررسی" value={countText(c?.awaiting_review, counts.isError)} note="پیش‌نویس نیاز مهندسی" testId="kpi-awaiting" />
        <IconKpi icon="truck" label="در حال ساخت" value={countText(c?.in_fabrication, counts.isError)} note="پذیرفته یا در حال ساخت در تأمین" testId="kpi-in-fab" />
        <IconKpi icon="location" label="منتظر دریافت انبارک" value={countText(c?.awaiting_receipt, counts.isError)} note="اعلام آماده یا دریافت ناقص" testId="kpi-receipt" />
        <IconKpi icon="alertCircle" label="ریسک تأخیر" value={c ? <NotDecided decision={c.at_risk.decision_id} /> : countText(undefined, counts.isError)} note="قاعده ریسک تأخیر هنوز تصویب نشده است" tone="warn" testId="kpi-risk" />
      </ul>
      <section className="panel p3panel p3flowpanel" aria-labelledby="p10-flow" data-fid="stage-flow" data-testid="fab-stages">
        <div className="p3panel__head">
          <h2 id="p10-flow">جریان درخواست ساخت تیغه تا آماده‌بودن برای تولید</h2>
          {r ? <StatusChip {...toneLabel(FAB_STATUS, r.status)} testId="fab-status" /> : null}
        </div>
        <StepRail steps={FAB_STAGES} current={r ? (r.status === "READY_FOR_USE" ? FAB_STAGES.length + 1 : r.stage) : null} label="مراحل درخواست ساخت" testId="fab-steprail" />
      </section>
      <div className="p3grid p3grid--p10">
        <div className="p3stack p3stack--main">
          <Panel
            fid="requests"
            title="لیست درخواست‌های ساخت و تعمیر تیغه"
            titleId="p10-list"
            testId="fab-list"
            actions={
              <div className="p3seg" role="group" aria-label="فیلتر درخواست‌ها">
                <button type="button" className="p3seg__item" aria-pressed={filter === "all"} onClick={() => { cursor.reset(); setFilter("all"); }} data-testid="fab-filter-all">همه</button>
                <button type="button" className="p3seg__item" aria-pressed={filter === "open"} onClick={() => { cursor.reset(); setFilter("open"); }} data-testid="fab-filter-open">در جریان</button>
                <button type="button" className="p3seg__item" disabled title="قاعده ریسک تأخیر تصویب نشده است (DEC-067)" data-testid="fab-filter-risk">دارای ریسک</button>
              </div>
            }
          >
            <DataView query={list} loading="در حال دریافت درخواست‌ها…" errorTitle="درخواست‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "درخواست ساختی ثبت نشده است.", hint: "درخواست ساخت از پرونده تیغه ثبت می‌شود." }}>
              {(d) => (
                <TableWrap>
                  <table className="p3table p3table--select" data-testid="fab-table">
                    <thead>
                      <tr>
                        <th scope="col">شماره درخواست</th>
                        <th scope="col">کد تیغه / پرونده</th>
                        <th scope="col">کد محصول</th>
                        <th scope="col">نوع درخواست</th>
                        <th scope="col">تأمین‌کننده</th>
                        <th scope="col">تاریخ وعده</th>
                        <th scope="col">وضعیت</th>
                        <th scope="col">اقدام</th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.items.map((x) => (
                        <tr key={x.fabrication_request_id} aria-selected={x.fabrication_request_id === selId} data-testid="fab-row">
                          <td><bdi dir="ltr" className="code14">{x.request_no}</bdi></td>
                          <td>
                            {TOOL_KIND[x.tool_kind] ?? x.tool_kind} ·{" "}
                            {x.tool_kind === "DIE" ? <a href={`#/engineering/dies/${x.tool_id}`}>پرونده</a> : x.tool_kind === "CLICHE" ? <a href={`#/engineering/cliches/${x.tool_id}`}>پرونده</a> : "—"}
                          </td>
                          <td>—</td>
                          <td>{NEED_TYPE[x.need_type] ?? x.need_type} · {toFaDigits(x.quantity)}</td>
                          <td>{x.supplier_ref ?? <span className="muted">—</span>}</td>
                          <td>{x.needed_by ? formatJalaliDate(x.needed_by) : "—"}</td>
                          <td><StatusChip {...toneLabel(FAB_STATUS, x.status)} /></td>
                          <td>
                            <button type="button" className="btn btn--outline btn--small" onClick={() => { navigate(`/supply/fabrication/${x.fabrication_request_id}`); }} aria-pressed={x.fabrication_request_id === selId} data-testid="fab-open">
                              جزئیات
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </TableWrap>
              )}
            </DataView>
            {list.data ? <Pager depth={cursor.depth} next={list.data.page.next_cursor} onNext={cursor.next} onPrev={cursor.prev} /> : null}
          </Panel>
          <section className="later p3later-panel" data-testid="later-section" aria-label="تطبیق با اسناد رسمی راهکاران" data-fid="rahkaran-docs">
            <h3 className="later__title">
              <Icon name="documents" size={18} className="later__icon" />
              تطبیق با اسناد رسمی راهکاران
            </h3>
            <p className="later__detail">سفارش خرید و رسید رسمی راهکاران با درخواست ساخت تطبیق داده می‌شود (فقط خواندنی، ورود Excel).</p>
            <ul className="p3cards p3cards--2">
              <li className="p3card"><span><Icon name="clipboard" size={14} /> سفارش خرید راهکاران</span><strong>—</strong></li>
              <li className="p3card"><span><Icon name="inbox" size={14} /> رسید رسمی انبار</span><strong>—</strong></li>
            </ul>
            <p className="later__text">{LATER_TEXT}</p>
            <p className="later__meta">فاز مالک: <bdi dir="ltr">PHASE_06</bdi></p>
          </section>
        </div>
        <div className="p3stack p3stack--side">
          <Panel fid="request-detail" as="aside" title="جزئیات درخواست انتخاب‌شده" titleId="p10-detail" testId="fab-detail" className="p3side">
            {!selId ? (
              <p className="field__hint">درخواستی انتخاب نشده است.</p>
            ) : (
              <DataView query={detail} loading="در حال دریافت درخواست…" errorTitle="درخواست دریافت نشد">
                {(resp) => <RequestDetail r={resp.data} version={resp.version ?? resp.data.row_version} />}
              </DataView>
            )}
          </Panel>
          <section className="panel p3panel" aria-labelledby="p10-hist" data-fid="promise-history" data-testid="fab-history">
            <div className="p3panel__head">
              <h2 id="p10-hist">تاریخچه وعده و تحویل</h2>
            </div>
            <PromiseHistory r={r} />
          </section>
        </div>
      </div>
    </div>
  );
}

function PromiseHistory({ r }: { r: Fabrication | null }) {
  if (!r) return <p className="field__hint">—</p>;
  const ev = [
    ...r.promises.map((p) => ({ at: p.recorded_at, text: `وعده تأمین‌کننده: ${formatJalaliDate(p.promised_date)}${p.supplier_ref ? ` · ${p.supplier_ref}` : ""}` })),
    ...r.follow_ups.map((f) => ({ at: f.recorded_at, text: `پیگیری: ${f.note ?? f.kind}` })),
    ...r.receipts.map((x) => ({ at: x.received_at, text: `دریافت انبارک: ${toFaDigits(x.received_quantity)} نسخه (قرنطینه ${toFaDigits(x.quarantined_quantity)})` })),
  ].sort((a, b) => b.at.localeCompare(a.at));
  if (ev.length === 0) return <p className="field__hint">هنوز وعده یا تحویلی ثبت نشده است.</p>;
  return (
    <ul className="p3timeline" data-testid="fab-events">
      {ev.map((e, i) => (
        <li key={`${e.at}-${String(i)}`} className="p3timeline__item">
          <span className="p3timeline__dot" aria-hidden="true" />
          <span>{e.text}</span>
          <time className="p3timeline__at" dateTime={e.at}>{formatJalaliDateTime(e.at)}</time>
        </li>
      ))}
    </ul>
  );
}

type Op = "approve" | "cancel" | "accept" | "start" | "follow" | "promise" | "ready" | "receive" | "fit";

function RequestDetail({ r, version }: { r: Fabrication; version: number }) {
  const { can, me } = useAuth();
  const action = useAction();
  const [op, setOp] = useState<Op | null>(null);
  const eng = `/engineering/tool-fabrication-requests/${r.fabrication_request_id}`;
  const sup = `/supply/tool-fabrication-requests/${r.fabrication_request_id}`;
  const inv = [K3.fab, K3.dies, K3.toolroom];
  const post = (path: string, body: unknown) => action.run((key) => send3(path, g3.fab, body, key, version), inv);
  const last = r.promises[r.promises.length - 1];
  const mine = r.requested_by === me?.user.user_id;
  return (
    <div data-testid="fab-detail-body">
      <h3 className="p3sub">شناسنامه درخواست</h3>
      <Facts
        rows={[
          { label: "شماره", value: <bdi dir="ltr" className="code14" data-testid="fab-no">{r.request_no}</bdi> },
          { label: "ثبت‌کننده نیاز", value: mine ? "شما" : "مهندسی (در ممیزی)" },
          { label: "مالک پیگیری", value: r.accepted_by ? "تأمین (پذیرفته)" : "هنوز به تأمین نرسیده" },
          { label: "کد تیغه مرجع", value: TOOL_KIND[r.tool_kind] ?? r.tool_kind },
          { label: "کد محصول", value: "—" },
          { label: "کمبود نسخه فیزیکی", value: `${toFaDigits(Math.max(0, r.quantity - r.received_quantity))} از ${toFaDigits(r.quantity)}` },
          { label: "وضعیت کد جدید", value: NEED_TYPE[r.need_type] ?? r.need_type },
          { label: "وضعیت پیگیری", value: <StatusChip {...toneLabel(FAB_STATUS, r.status)} testId="fab-detail-status" /> },
          { label: "موعد اعلام‌شده تأمین‌کننده", value: last ? formatJalaliDate(last.promised_date) : "—" },
          { label: "توضیح پیگیری", value: r.follow_ups[r.follow_ups.length - 1]?.note ?? "—" },
        ]}
      />
      <h3 className="p3sub">ثبت پیگیری تأمین</h3>
      <div className="actions p3actions" role="group" aria-label="اقدام‌های درخواست ساخت">
        {r.status === "NEED_DRAFT" && can(PERM3.fabApprove) && !mine ? <button type="button" className="btn btn--primary btn--compact" onClick={() => void post(`${eng}/approve`, {})} data-testid="fab-approve">تأیید نیاز</button> : null}
        {r.status === "NEED_DRAFT" && mine ? <span className="field__hint" data-testid="fab-own">تأیید نیاز با نفر دوم مهندسی است.</span> : null}
        {r.status === "NEED_APPROVED" && can(PERM3.supplyManage) ? <button type="button" className="btn btn--primary btn--compact" onClick={() => { setOp("accept"); }} data-testid="fab-accept">پذیرش در تأمین</button> : null}
        {r.status === "IN_SUPPLY" && can(PERM3.supplyManage) ? <button type="button" className="btn btn--primary btn--compact" onClick={() => void post(`${sup}/start`, {})} data-testid="fab-start">شروع ساخت</button> : null}
        {(r.status === "IN_SUPPLY" || r.status === "IN_FABRICATION") && can(PERM3.supplyManage) ? (
          <>
            <button type="button" className="btn btn--outline btn--compact" onClick={() => { setOp("follow"); }} data-testid="fab-follow">ثبت پیگیری</button>
            <button type="button" className="btn btn--outline btn--compact" onClick={() => { setOp("promise"); }} data-testid="fab-promise">ثبت وعده</button>
          </>
        ) : null}
        {r.status === "IN_FABRICATION" && can(PERM3.supplyManage) ? <button type="button" className="btn btn--primary btn--compact" onClick={() => void post(`${sup}/announce-ready`, {})} data-testid="fab-ready">اعلام آماده‌تحویل</button> : null}
        {(r.status === "READY_ANNOUNCED" || r.status === "PARTIALLY_RECEIVED") && can(PERM3.receiptPost) ? <button type="button" className="btn btn--primary btn--compact" onClick={() => { setOp("receive"); }} data-testid="fab-receive">دریافت فیزیکی</button> : null}
        {r.status === "RECEIVED" && can(PERM3.fit) ? <button type="button" className="btn btn--primary btn--compact" onClick={() => { setOp("fit"); }} data-testid="fab-fit">تأیید تناسب</button> : null}
        {OPEN.slice(0, 4).includes(r.status) && can(PERM3.fabRequest) ? <button type="button" className="btn btn--danger-outline btn--compact" onClick={() => { setOp("cancel"); }} data-testid="fab-cancel">لغو</button> : null}
      </div>
      {r.status === "READY_ANNOUNCED" ? <p className="p3note" role="status">«آماده‌تحویل» دریافت نیست؛ موجودی فقط با ثبت انبارک ساخته می‌شود.</p> : null}
      {!op ? <ActionError error={action.error} /> : null}
      <Instances r={r} />
      {op === "cancel" ? <ReasonDialog title="لغو درخواست ساخت" submitLabel="لغو" danger action={action} onClose={() => { setOp(null); }} onSubmit={async (reason) => !!(await post(`${eng}/cancel`, { reason }))} /> : null}
      {op === "follow" ? <ReasonDialog title="ثبت پیگیری تأمین" label="شرح پیگیری" submitLabel="ثبت" action={action} testId="fab-follow-dialog" onClose={() => { setOp(null); }} onSubmit={async (note) => !!(await post(`${sup}/follow-ups`, { note }))} /> : null}
      {op === "accept" ? <AcceptDialog onClose={() => { setOp(null); }} action={action} onSubmit={(body) => post(`${sup}/accept`, body)} /> : null}
      {op === "promise" ? <PromiseDialog onClose={() => { setOp(null); }} action={action} onSubmit={(body) => post(`${sup}/supplier-promises`, body)} /> : null}
      {op === "receive" ? <ReceiveDialog r={r} onClose={() => { setOp(null); }} /> : null}
      {op === "fit" ? <FitDialog onClose={() => { setOp(null); }} action={action} onSubmit={(id) => post(`${eng}/confirm-fit`, { tool_instance_id: id })} /> : null}
    </div>
  );
}

function AcceptDialog({ onClose, action, onSubmit }: { onClose: () => void; action: ReturnType<typeof useAction>; onSubmit: (body: unknown) => Promise<unknown> }) {
  const [supplier, setSupplier] = useState("");
  return (
    <Dialog title="پذیرش درخواست در تأمین" onClose={onClose} testId="fab-accept-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void onSubmit(supplier.trim() ? { supplier_ref: supplier.trim() } : {}).then((r) => { if (r) onClose(); }); }}>
        <Field label="تأمین‌کننده / سازنده (اختیاری)">{(id) => <input id={id} className="input" maxLength={200} value={supplier} onChange={(e) => { setSupplier(e.target.value); }} data-testid="fab-supplier" />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={action.pending} data-testid="fab-accept-submit">پذیرش</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function PromiseDialog({ onClose, action, onSubmit }: { onClose: () => void; action: ReturnType<typeof useAction>; onSubmit: (body: unknown) => Promise<unknown> }) {
  const [date, setDate] = useState<string | null>(null);
  return (
    <Dialog title="ثبت وعده تأمین‌کننده" onClose={onClose} testId="fab-promise-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (date) void onSubmit({ promised_date: date }).then((r) => { if (r) onClose(); }); }}>
        <JalaliDateField label="تاریخ وعده" value={date} onChange={setDate} required testId="fab-promise-date" />
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!date || action.pending} data-testid="fab-promise-submit">ثبت</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** Stage 5: the toolroom keeper receives copies; quarantined copies are counted apart (SUP-05). */
function ReceiveDialog({ r, onClose }: { r: Fabrication; onClose: () => void }) {
  const action = useAction();
  const open = Math.max(0, r.quantity - r.received_quantity - r.quarantined_quantity);
  const [qty, setQty] = useState(String(Math.max(1, open)));
  const [quar, setQuar] = useState("0");
  const [loc, setLoc] = useState("");
  const [tags, setTags] = useState("");
  const n = Number(qty);
  const qn = Number(quar);
  const tagList = tags.split(/[\n,،]/).map((t) => t.trim()).filter(Boolean);
  const valid = Number.isInteger(n) && n >= 1 && Number.isInteger(qn) && qn >= 0 && qn <= n && !!loc && (tagList.length === 0 || tagList.length === n);
  return (
    <Dialog title="دریافت فیزیکی در انبارک" onClose={onClose} testId="fab-receive-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          const body = { fabrication_request_id: r.fabrication_request_id, received_quantity: n, quarantined_quantity: qn, location_id: loc, ...(tagList.length ? { physical_tags: tagList } : {}) };
          void action.run((key) => send3("/toolroom/tool-receipts", g3.receipt, body, key), [K3.fab, K3.toolroom, K3.dies]).then((x) => {
            if (x) onClose();
          });
        }}
      >
        <p className="lead">باقی‌مانده درخواست: {toFaDigits(open)} نسخه. نسخه قرنطینه آماده مصرف شمرده نمی‌شود.</p>
        <div className="formgrid formgrid--2">
          <Field label="تعداد دریافتی">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={qty} onChange={(e) => { setQty(e.target.value.trim()); }} data-testid="rcv-qty" />}</Field>
          <Field label="از آن، قرنطینه">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={quar} onChange={(e) => { setQuar(e.target.value.trim()); }} data-testid="rcv-quar" />}</Field>
        </div>
        <LocationPicker label="محل انبارک" testId="rcv-location" value={loc} onChange={setLoc} />
        <Field label="برچسب فیزیکی هر نسخه (اختیاری، یکی در هر خط)">{(id) => <textarea id={id} className="input" dir="ltr" rows={2} value={tags} onChange={(e) => { setTags(e.target.value); }} data-testid="rcv-tags" />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!valid || action.pending} data-testid="rcv-submit">ثبت دریافت</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** Stage 6: engineering confirms that one available copy fits (the copy id comes from the toolroom list). */
function FitDialog({ onClose, action, onSubmit }: { onClose: () => void; action: ReturnType<typeof useAction>; onSubmit: (id: string) => Promise<unknown> }) {
  const [id, setId] = useState("");
  const ok = /^[0-9a-f-]{36}$/i.test(id.trim());
  return (
    <Dialog title="تأیید تناسب نسخه فیزیکی" onClose={onClose} testId="fab-fit-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void onSubmit(id.trim()).then((r) => { if (r) onClose(); }); }}>
        <p className="lead">شناسه نسخه سالم (از فهرست نسخه‌های انبارک در همین صفحه) را وارد کنید؛ نسخه قرنطینه پذیرفته نمی‌شود.</p>
        <Field label="شناسه نسخه فیزیکی">{(fid) => <input id={fid} className="input" dir="ltr" value={id} onChange={(e) => { setId(e.target.value); }} data-testid="fit-instance" />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ok || action.pending} data-testid="fit-submit">تأیید تناسب</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** Physical copies of this request (toolroom readers): condition, place; the keeper moves / inspects them. */
function Instances({ r }: { r: FabricationSummary }) {
  const { can } = useAuth();
  const cursor = useCursor();
  // the copies of this request, filtered on the server (REV-0344: no client filter over one page)
  const list = useQuery({
    queryKey: [...K3.toolroom, "instances", r.fabrication_request_id, r.row_version, cursor.cursor],
    enabled: can(PERM3.instanceRead) && r.received_quantity + r.quarantined_quantity > 0,
    queryFn: async ({ signal }) => (await get3("/toolroom/tool-instances", g3.instancePage, { fabrication_request_id: r.fabrication_request_id, cursor: cursor.cursor, page_size: 50 }, signal)).data,
  });
  if (!can(PERM3.instanceRead) || r.received_quantity + r.quarantined_quantity === 0) return null;
  const items = list.data?.items ?? [];
  return (
    <div className="p3instances" data-testid="fab-instances">
      <h3 className="p3sub">نسخه‌های انبارک</h3>
      <ul className="p3codebox__list">
        {items.map((i) => (
          <InstanceRow key={i.tool_instance_id} i={i} />
        ))}
      </ul>
      {list.data ? <Pager depth={cursor.depth} next={list.data.page.next_cursor} onNext={cursor.next} onPrev={cursor.prev} /> : null}
    </div>
  );
}

function InstanceRow({ i }: { i: { tool_instance_id: string; physical_tag: string; condition: string; location_code: string | null; row_version: number } }) {
  const { can } = useAuth();
  const action = useAction();
  const [moving, setMoving] = useState(false);
  return (
    <li className="p3codebox__item" data-testid="instance-row">
      <bdi dir="ltr">{i.physical_tag || "—"}</bdi>
      <StatusChip {...toneLabel(CONDITION, i.condition)} testId="instance-condition" />
      <span>{i.location_code ?? "—"}</span>
      <code dir="ltr" className="code-id" data-testid="instance-id">{i.tool_instance_id}</code>
      {can(PERM3.instanceMove) ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setMoving(true); }} data-testid="instance-move">جابه‌جایی</button> : null}
      {moving ? <MoveDialog id={i.tool_instance_id} version={i.row_version} action={action} onClose={() => { setMoving(false); }} /> : null}
    </li>
  );
}

function MoveDialog({ id, version, action, onClose }: { id: string; version: number; action: ReturnType<typeof useAction>; onClose: () => void }) {
  const [loc, setLoc] = useState("");
  const [reason, setReason] = useState("");
  return (
    <Dialog title="جابه‌جایی نسخه فیزیکی" onClose={onClose} testId="move-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void action.run((key) => send3(`/toolroom/tool-instances/${id}/move`, g3.instance, { movement_kind: "MOVE", to_location_id: loc, ...(reason.trim() ? { reason: reason.trim() } : {}) }, key, version), [K3.toolroom, K3.fab, K3.dies]).then((r) => {
            if (r) onClose();
          });
        }}
      >
        <LocationPicker label="محل جدید" testId="move-location" value={loc} onChange={setLoc} />
        <Field label="دلیل (اختیاری)">{(fid) => <input id={fid} className="input" maxLength={500} value={reason} onChange={(e) => { setReason(e.target.value); }} />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!loc || action.pending} data-testid="move-submit">ثبت جابه‌جایی</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** An ACTIVE toolroom location, paged from the server (every location reachable, REV-0344). */
function LocationPicker({ label, testId, value, onChange }: { label: string; testId: string; value: string; onChange: (v: string) => void }) {
  return (
    <SearchPicker
      label={label}
      testId={testId}
      value={value}
      onChange={onChange}
      queryKey={[...K3.toolroom, "locations"]}
      emptyLabel="— انتخاب محل —"
      searchable={false}
      noneHint="محلی برای انبارک تعریف نشده است."
      fetchPage={async (_q, c, signal) => {
        const page = (await get3("/toolroom/locations", g3.locationPage, { status: "ACTIVE", cursor: c, page_size: PICK_PAGE }, signal)).data;
        return { options: page.items.map((l) => ({ id: l.location_id, label: `${l.code} · ${l.name_fa}` })), next: page.page.next_cursor };
      }}
    />
  );
}
