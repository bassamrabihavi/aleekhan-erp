// «مبنای دیگر» of page 34: one searchable list of the active styles with their approved BOM and OPC revision, instead of
// the lists of BOM and OPC, which the cost officer may not open (10.3f, P10-D15 PROVISIONAL, REV-1371).
import { useInfiniteQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { g10, get10, K10 } from "../api/phase10";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { SEARCH_DEBOUNCE_MS } from "../components/SearchPicker";
import { asBasis, BASES, revisionNames, styleNames, type Basis } from "../lib/basis10";
import { toFaDigits } from "../lib/format";
import { ActionError10 } from "./phase10Shared";

export function BasisDialog({ onClose, onPick }: { onClose: () => void; onPick: (b: Basis) => void }) {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [chosen, setChosen] = useState("");
  useEffect(() => {
    const t = setTimeout(() => { setTerm(q.trim()); }, SEARCH_DEBOUNCE_MS);
    return () => { clearTimeout(t); };
  }, [q]);
  // nothing of an earlier opening or search is kept, so a row on the screen is an answer to this very question (REV-1417)
  const list = useInfiniteQuery({
    gcTime: 0,
    staleTime: 0,
    queryKey: [...K10.estimates, "bases", term],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam, signal }) => (await get10(BASES, g10.estimateBasisPage, { q: term || undefined, cursor: pageParam, page_size: 25 }, signal)).data,
    getNextPageParam: (last) => last.page.next_cursor ?? undefined,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const typing = q.trim() !== term;
  const nextFailed = list.isFetchNextPageError; // the rows before it are good answers
  const asking = typing || (list.isFetching && !list.isFetchingNextPage);
  const usable = !asking && (!list.isError || nextFailed);
  const pick = usable ? items.find((b) => b.id === chosen) : undefined; // only a row on the screen, after a good answer
  const again = () => void (nextFailed ? list.fetchNextPage() : list.refetch());
  return (
    <Dialog title="مبنای فنی دیگر" onClose={onClose} testId="basis-dialog">
      <form className="form" onSubmit={(ev) => { ev.preventDefault(); if (pick) onPick(asBasis(pick)); }}>
        <p className="lead">استایل‌های فعالی که BOM و OPC تأییدشده دارند، با نسخه جاری آن‌ها.</p>
        <Field label="جستجو" hint="یک یا چند واژه از نام نوع، دسته، محصول یا استایل، یا از شماره محصول، استایل، BOM یا OPC؛ رقم فارسی هم می‌شود.">
          {(id, h) => <input id={id} aria-describedby={h} type="search" className="input" autoComplete="off" maxLength={100} value={q} onChange={(ev) => { setQ(ev.target.value); }}
            onKeyDown={(ev) => { if (ev.key === "Enter") { ev.preventDefault(); setTerm(q.trim()); } }} /* searches at once and never uses a row (REV-1416) */ data-testid="basis-q" />}
        </Field>
        {list.isError ? (
          <div data-testid="basis-error"><ActionError10 error={list.error} /><button type="button" className="btn btn--outline btn--small" disabled={list.isFetching} onClick={again} data-testid="basis-retry">تلاش دوباره</button></div>
        ) : null}
        {list.isError && items.length === 0 ? null : (
          <fieldset className="pickset p10bases" aria-busy={list.isFetching}>
            <legend>استایل و مبنای جاری</legend>
            {items.map((b) => (
              <label key={b.id} className="check" data-testid="basis-row">
                <input type="radio" name="basis" checked={chosen === b.id} onChange={() => { setChosen(b.id); }} />
                <span>
                  {styleNames(b.names)}
                  <small>{b.names.product_type_name_fa} · {b.names.category_name_fa} · {b.names.product_name_fa} · محصول <bdi dir="ltr">{b.names.product_no}</bdi>، استایل <bdi dir="ltr">{b.names.style_no}</bdi></small>
                  <small>{revisionNames(b.names)}</small>
                </span>
              </label>
            ))}
            <p className="p10hint" role="status" data-testid="basis-status">
              {asking ? "در حال دریافت…" : !usable ? "این فهرست تازه نیست؛ تا پاسخ سامانه قابل استفاده نیست." : items.length > 0 ? `${toFaDigits(items.length)} مورد${list.hasNextPage ? "؛ بقیه با جستجو یا «موارد بیشتر»" : ""}` : term ? "موردی پیدا نشد." : "اکنون هیچ استایل فعالی BOM و OPC تأییدشده ندارد."}
            </p>
            {list.hasNextPage && usable && !nextFailed ? <button type="button" className="btn btn--link btn--small" disabled={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()} data-testid="basis-more">{list.isFetchingNextPage ? "در حال دریافت…" : "موارد بیشتر"}</button> : null}
          </fieldset>
        )}
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!pick} data-testid="basis-use">استفاده از این مبنا</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}
