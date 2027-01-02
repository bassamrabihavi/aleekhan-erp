// Recent quality events of pages 24 and 25 (08.5): what was recorded, the newest first.
import type { ReactNode } from "react";

import { formatJalaliDateTime } from "../lib/format";

export interface QaEvent { key: string; at: string; text: ReactNode }

/** `empty`: everything was read and there is nothing; `partial`: a part was not read, so the list says that it is not whole. */
export function Events({ items, empty, partial = false }: { items: QaEvent[]; empty: boolean; partial?: boolean }) {
  return (
    <ul className="p3tasks">
      {items.map((e) => (
        <li key={e.key} className="p3tasks__item">
          <span className="p3tasks__dot" aria-hidden="true" />
          <span className="p8event">{e.text}</span>
          <time className="muted p8small" dateTime={e.at}>{formatJalaliDateTime(e.at)}</time>
        </li>
      ))}
      {partial ? <li className="p3tasks__item" data-testid="events-partial"><span className="p3tasks__dot" aria-hidden="true" />بخشی از رویدادها دریافت نشد؛ این فهرست کامل نیست.</li> : null}
      {empty ? <li className="p3tasks__item"><span className="p3tasks__dot p3tasks__dot--ok" aria-hidden="true" />رویداد کیفی ثبت نشده است.</li> : null}
    </ul>
  );
}
