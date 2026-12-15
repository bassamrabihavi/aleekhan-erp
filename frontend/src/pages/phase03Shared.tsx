// Small helpers of the PHASE_03 pages: the page head (fidelity regions page-header / header-actions), a help
// dialog button and the server-searched, paged pickers of PHASE_03 (product / style revision, approved DXF file).
import { useState, type ReactNode } from "react";

import { g, get } from "../api/phase02";
import { g3, get3 } from "../api/phase03";
import { Dialog } from "../components/Dialog";
import { Icon } from "../components/Icon";
import { SearchPicker } from "../components/SearchPicker";
import { PICK_PAGE } from "../lib/p3pickers";

export function P3Head({ page, title, lead, actions }: { page: string; title: ReactNode; lead?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="p3head">
      <div className="p3head__intro" data-fid="page-header">
        <p className="p3head__eyebrow">{page}</p>
        <h1>{title}</h1>
        {lead ? <p className="p3head__lead" title={typeof lead === "string" ? lead : undefined}>{lead}</p> : null}
      </div>
      {actions ? (
        <div className="actions p3head__actions" data-fid="header-actions">
          {actions}
        </div>
      ) : null}
    </div>
  );
}

export function HelpButton({ label, text }: { label: string; text: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="btn btn--outline btn--compact" onClick={() => { setOpen(true); }} data-testid="page-help">
        <Icon name="help" size={16} />
        {label}
      </button>
      {open ? (
        <Dialog title={label} onClose={() => { setOpen(false); }} testId="page-help-dialog">
          <div className="lead">{text}</div>
          <div className="form__actions">
            <button type="button" className="btn btn--secondary" onClick={() => { setOpen(false); }}>
              بستن
            </button>
          </div>
        </Dialog>
      ) : null}
    </>
  );
}

/** Honest-state note under a short history read as one page (REV-0344): shown only when the server has more rows. */
export function PartialNote({ next, text }: { next: string | null | undefined; text: string }) {
  return next ? <p className="field__hint" role="note" data-testid="partial-note">{text}</p> : null;
}

/** A style revision (the current revision of a style), read through PHASE_02 (identity.product.read): product, then
 * its styles (GET /identity/products, /identity/products/{id}/styles). REV-0344: the product picker searches on the
 * server (`q`) and pages with `next_cursor`; the styles of a product page too - any row is reachable. */
export function StyleRevisionField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const [product, setProduct] = useState("");
  return (
    <>
      <SearchPicker
        label="محصول"
        testId="style-product"
        value={product}
        onChange={(v) => { setProduct(v); onChange(""); }}
        queryKey={["p2", "products", "for-p3"]}
        emptyLabel="— انتخاب محصول —"
        placeholder="شماره یا نام محصول…"
        fetchPage={async (q, cursor, signal) => {
          const d = (await get("/identity/products", g.productPage, { q: q || undefined, cursor, page_size: PICK_PAGE }, signal)).data;
          return { options: d.items.map((p) => ({ id: p.product_id, label: `${p.product_no} · ${p.name_fa}` })), next: d.page.next_cursor };
        }}
      />
      <SearchPicker
        key={product}
        label="استایل (نسخه جاری)"
        testId="style-revision"
        value={value}
        onChange={onChange}
        disabled={!product}
        searchable={false}
        queryKey={["p2", "styles", "for-p3", product]}
        emptyLabel="— انتخاب استایل —"
        fetchPage={async (_q, cursor, signal) => {
          const d = (await get(`/identity/products/${product}/styles`, g.stylePage, { cursor, page_size: PICK_PAGE }, signal)).data;
          return {
            options: d.items.map((s) => ({ id: s.current_revision_id ?? `none:${s.style_id}`, label: s.current_revision_id ? `${s.style_no} · ${s.name_fa}` : `${s.style_no} · ${s.name_fa} (بدون نسخه جاری)`, disabled: !s.current_revision_id })),
            next: d.page.next_cursor,
          };
        }}
      />
    </>
  );
}

/** A CURRENT_APPROVED DXF file of one purpose, searched (`q` = file name) and paged on the server (REV-0344). */
export function ArtifactPicker({ label, purpose, value, onChange, testId, emptyLabel }: { label: string; purpose: string; value: string; onChange: (v: string) => void; testId: string; emptyLabel: string }) {
  return (
    <SearchPicker
      label={label}
      testId={testId}
      value={value}
      onChange={onChange}
      queryKey={["p3", "dxf", "artifacts", purpose, "CURRENT_APPROVED"]}
      emptyLabel={emptyLabel}
      placeholder="نام فایل…"
      fetchPage={async (q, cursor, signal) => {
        const page = (await get3("/engineering/dxf-artifacts", g3.artifactPage, { purpose, status: "CURRENT_APPROVED", q: q || undefined, cursor, page_size: PICK_PAGE }, signal)).data;
        return { options: page.items.map((a) => ({ id: a.dxf_artifact_id, label: a.original_name })), next: page.page.next_cursor };
      }}
    />
  );
}
