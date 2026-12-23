// Page 37 «عملکرد کارکنان و خطوط»: the data comes with PHASE_07 (production execution). The page has the form of the
// prototype, says so in every section, asks the server for nothing and shows no figure (P10-D5 is open as well).
import { PERM10 } from "../api/phase10";
import { useAuth } from "../auth/context";
import { DisabledAction, Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { LaterNote, TableWrap } from "../components/Phase03";
import { Section } from "./phase05Shared";
import { DeniedPage, P10Tabs } from "./phase10Shared";

const PAGE = "منابع انسانی و عملکرد · صفحه ۳۷";
const TITLE = "عملکرد کارکنان و خطوط";
const WAIT = "با داده فاز ۷ می‌آید";
const HEADS = ["کارمند", "ایستگاه", "سطح مهارت", "هدف اولیه SWU", "هدف اصلاحی", "تحقق", "دلیل تغییر"];
const RAILS = ["زمان استاندارد کسب‌شده", "زمان مولد", "کیفیت قابل قبول", "بازکاری ثبت‌شده"];

export function PerformancePage() {
  const { canAny } = useAuth();
  if (!canAny([PERM10.performanceRead, PERM10.skillRead])) return <DeniedPage page={PAGE} title={TITLE} text="دسترسی به عملکرد کارکنان برای نقش شما تعریف نشده است." testId="page-performance" />;
  return (
    <div className="page p5page p5fit p10fit p10fit--p37" data-testid="page-performance">
      <PageHead
        page={PAGE}
        title={TITLE}
        lead="داده این صفحه با اجرای تولید (فاز ۷) ثبت می‌شود؛ اکنون عددی ندارد."
        actions={
          <>
            <PageInfoButtons help={<p>عملکرد از ثبت تولید، توقف و کیفیت در فاز ۷ به دست می‌آید. تا آن زمان این صفحه فقط شکل گزارش را نشان می‌دهد و هیچ عددی ندارد. نمایش فردی هم تصمیم کارفرما می‌خواهد (P10-D5).</p>} owner="تولید و منابع انسانی" sources={[{ label: "زمان و تعداد", detail: "ثبت تولید فاز ۷ (هنوز وجود ندارد)" }, { label: "کیفیت", detail: "کنترل کیفیت فازهای ۷ و ۸ (هنوز وجود ندارد)" }]} />
            <DisabledAction primary label="ساخت گزارش عملکرد" reason="داده عملکرد با فاز ۷ می‌آید؛ اکنون گزارشی ساخته نمی‌شود." testId="performance-report-disabled" />
          </>
        }
      />
      <P10Tabs group="hr" current="performance" />
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های عملکرد">
        {["پرسنل فعال شیفت", "تحقق برنامه", "زمان مؤثر ثبت‌شده", "مورد نیازمند بازبینی"].map((l) => <Kpi key={l} label={l} value="—" note={WAIT} testId="kpi-later" />)}
      </ul>
      <div className="grid-main grid-main--p51">
        <Section fid="individual" title="عملکرد فردی و هدف نسخه‌دار" titleId="p37-individual" testId="individual">
          <div className="p10bar">
            <div className="togglebar5" role="group" aria-label="دوره">{["روز", "هفته", "ماه"].map((t) => <button key={t} type="button" className="btn btn--outline btn--small" disabled title={WAIT}>{t}</button>)}</div>
            <span className="p10hint">دوره‌ای برای نمایش نیست</span>
          </div>
          <TableWrap>
            <table className="table table--plain" data-testid="performance-table">
              <thead><tr>{HEADS.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
              <tbody><tr><td colSpan={HEADS.length} className="table__empty"><LaterNote phase="PHASE_07" detail="ثبت تولید هر نفر و ایستگاه هنوز وجود ندارد." /></td></tr></tbody>
            </table>
          </TableWrap>
          <p className="ruleline ruleline--tight">هدف اولیه هیچ‌وقت حذف نمی‌شود؛ هر هدف اصلاحی زمان، علت و تأیید خود را دارد.</p>
        </Section>
        <Section fid="time-quality" title="توزیع زمان و کیفیت کار" titleId="p37-time" testId="time-quality">
          <div className="p10donut" role="img" aria-label="تحقق وزنی: بدون داده"><strong>—</strong><small>تحقق وزنی</small></div>
          <ul className="p10rails p10rails--wide">
            {RAILS.map((r) => <li key={r}><span>{r}</span><span className="p10rails__rail" aria-hidden="true" /><b>—<span className="sr-only"> بدون داده</span></b></li>)}
          </ul>
          <LaterNote phase="PHASE_07" />
        </Section>
      </div>
      <div className="grid-half">
        <Section fid="deviation" title="دلیل انحراف از برنامه" titleId="p37-deviation" testId="deviation">
          <ul className="bullets bullets--tight">
            <li className="bullet"><strong>خرابی و توقف خارج از کنترل</strong><p>از زمان مؤثر کم می‌شود، با دلیل قابل ممیزی و ارتباط با ماشین.</p></li>
            <li className="bullet"><strong>تغییر برنامه در میانه شیفت</strong><p>نسخه تازه هدف ثبت می‌شود و هدف اولیه بازنویسی نمی‌شود.</p></li>
            <li className="bullet"><strong>ترکیب متفاوت محصولات</strong><p>مقایسه بر پایه زمان استاندارد عملیات و کیفیت، نه تعداد خام محصول.</p></li>
          </ul>
          <LaterNote phase="PHASE_07" />
        </Section>
        <Section fid="line-trend" title="روند خروجی خطوط" titleId="p37-lines" testId="line-trend">
          <div className="p10chart p10chart--empty"><div className="p10chart__empty"><LaterNote phase="PHASE_07" /></div></div>
          <p className="p10legend"><span>هدف</span><span>واقعی</span></p>
        </Section>
      </div>
    </div>
  );
}
