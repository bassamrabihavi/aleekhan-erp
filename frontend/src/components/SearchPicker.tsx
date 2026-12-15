// A select whose options come page by page from the server (REV-0344): any row is reachable. The search box
// sends `q` to the server (debounced) and «موارد بیشتر» follows `next_cursor`; nothing is filtered on the client
// over a truncated page. While everything fits in one page and nothing is searched, only the select is rendered
// (same layout as a plain select).
import { useInfiniteQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { Field } from "./Form";

export interface PickOption {
  id: string;
  label: string;
  disabled?: boolean;
}

export interface PickPage {
  options: PickOption[];
  next: string | null;
}

export type FetchPick = (q: string, cursor: string | undefined, signal: AbortSignal) => Promise<PickPage>;

export const SEARCH_DEBOUNCE_MS = 300;

export interface SearchPickerProps {
  label: string;
  testId: string;
  value: string;
  onChange: (id: string) => void;
  /** Query key prefix (the picker appends the search term). */
  queryKey: readonly unknown[];
  fetchPage: FetchPick;
  /** First option with value ""; `null` = no empty option (a page-level selector). */
  emptyLabel: string | null;
  /** The chosen row when it may not be on the loaded pages (e.g. opened by URL). */
  current?: PickOption | null;
  /** `false` when the endpoint has no server search: paging only. */
  searchable?: boolean;
  disabled?: boolean;
  placeholder?: string;
  /** Shown when the list is empty without a search (e.g. «no location defined»). */
  noneHint?: string;
}

export function SearchPicker({ label, testId, value, onChange, queryKey, fetchPage, emptyLabel, current, searchable = true, disabled, placeholder, noneHint }: SearchPickerProps) {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  // the option last chosen here: it stays visible (and selected) when a later search no longer returns it, so the
  // select never shows «— انتخاب —» while a hidden value would still be submitted
  const [chosen, setChosen] = useState<PickOption | null>(null);
  useEffect(() => {
    const t = setTimeout(() => { setTerm(q.trim()); }, SEARCH_DEBOUNCE_MS);
    return () => { clearTimeout(t); };
  }, [q]);
  const query = useInfiniteQuery({
    queryKey: [...queryKey, "pick", term],
    enabled: !disabled,
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => fetchPage(term, pageParam, signal),
    getNextPageParam: (last) => last.next ?? undefined,
  });
  const pages = query.data?.pages ?? [];
  const options = pages.flatMap((p) => p.options);
  const more = query.hasNextPage;
  const showSearch = searchable && (more || q !== "" || term !== "" || pages.length > 1);
  const known = current?.id === value ? current : chosen?.id === value ? chosen : null;
  const extra = known && value !== "" && !options.some((o) => o.id === value) ? known : null;
  const none = query.isSuccess && options.length === 0 && term === "";
  const partial = searchable
    ? "فقط بخشی از فهرست بارگذاری شده است؛ نام را جستجو کنید یا «موارد بیشتر» را بزنید."
    : "فقط بخشی از فهرست بارگذاری شده است؛ برای دیدن بقیه «موارد بیشتر» را بزنید.";
  const hint = more ? partial : none && noneHint ? noneHint : undefined;
  const pick = (id: string) => {
    setChosen(options.find((o) => o.id === id) ?? (extra?.id === id ? extra : null));
    onChange(id);
  };
  return (
    <Field label={label} {...(hint ? { hint } : {})}>
      {(id, hintId) => (
        <>
          {showSearch ? (
            <input
              type="search"
              className="input"
              aria-label={`جستجو در ${label}`}
              placeholder={placeholder ?? "جستجو…"}
              value={q}
              disabled={disabled}
              onChange={(e) => { setQ(e.target.value); }}
              data-testid={`${testId}-q`}
            />
          ) : null}
          <select id={id} className="input" value={value} disabled={disabled} aria-describedby={hintId} aria-busy={query.isFetching} onChange={(e) => { pick(e.target.value); }} data-testid={testId}>
            {emptyLabel !== null ? <option value="">{query.isError ? "— فهرست قابل خواندن نیست —" : emptyLabel}</option> : null}
            {extra ? <option value={extra.id}>{extra.label}</option> : null}
            {options.map((o) => (
              <option key={o.id} value={o.id} disabled={o.disabled}>
                {o.label}
              </option>
            ))}
            {emptyLabel === null && !extra && options.length === 0 ? <option value="">{query.isError ? "— فهرست قابل خواندن نیست —" : term ? "— موردی پیدا نشد —" : "—"}</option> : null}
          </select>
          {more ? (
            <button type="button" className="btn btn--link btn--small" disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()} data-testid={`${testId}-more`}>
              {query.isFetchingNextPage ? "در حال دریافت…" : "موارد بیشتر"}
            </button>
          ) : null}
        </>
      )}
    </Field>
  );
}
