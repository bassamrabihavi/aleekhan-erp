// Small helpers of the PHASE_03 pages: the page head (fidelity regions page-header / header-actions), a help
// dialog button and a CSV export of the rows already on screen (real data only; UTF-8 with BOM for Excel).
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { g, get } from "../api/phase02";
import { Field } from "../components/Form";

import { Dialog } from "../components/Dialog";
import { Icon } from "../components/Icon";

export function P3Head({
  page,
  title,
  lead,
  actions,
}: {
  page: string;
  title: ReactNode;
  lead?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="p3head">
      <div className="p3head__intro" data-fid="page-header">
        <p className="p3head__eyebrow">{page}</p>
        <h1>{title}</h1>
        {lead ? (
          <p
            className="p3head__lead"
            title={typeof lead === "string" ? lead : undefined}
          >
            {lead}
          </p>
        ) : null}
      </div>
      {actions ? (
        <div className="actions p3head__actions" data-fid="header-actions">
          {actions}
        </div>
      ) : null}
    </div>
  );
}

export function HelpButton({
  label,
  text,
}: {
  label: string;
  text: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="btn btn--outline btn--compact"
        onClick={() => {
          setOpen(true);
        }}
        data-testid="page-help"
      >
        <Icon name="help" size={16} />
        {label}
      </button>
      {open ? (
        <Dialog
          title={label}
          onClose={() => {
            setOpen(false);
          }}
          testId="page-help-dialog"
        >
          <div className="lead">{text}</div>
          <div className="form__actions">
            <button
              type="button"
              className="btn btn--secondary"
              onClick={() => {
                setOpen(false);
              }}
            >
              بستن
            </button>
          </div>
        </Dialog>
      ) : null}
    </>
  );
}

/** A style revision (the current revision of a style), read through PHASE_02 (identity.product.read): product, then
 * its styles (GET /identity/products, /identity/products/{id}/styles). */
export function StyleRevisionField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const [product, setProduct] = useState("");
  const products = useQuery({
    queryKey: ["p2", "products", "for-p3"],
    queryFn: async ({ signal }) => (await get("/identity/products", g.productPage, { page_size: 100 }, signal)).data,
  });
  const styles = useQuery({
    queryKey: ["p2", "styles", "for-p3", product],
    enabled: !!product,
    queryFn: async ({ signal }) => (await get(`/identity/products/${product}/styles`, g.stylePage, { page_size: 100 }, signal)).data,
  });
  return (
    <>
      <Field label="محصول">
        {(id) => (
          <select id={id} className="input" value={product} onChange={(e) => { setProduct(e.target.value); onChange(""); }} data-testid="style-product">
            <option value="">{products.isError ? "— محصولات قابل خواندن نیست —" : "— انتخاب محصول —"}</option>
            {(products.data?.items ?? []).map((p) => (
              <option key={p.product_id} value={p.product_id}>{p.product_no} · {p.name_fa}</option>
            ))}
          </select>
        )}
      </Field>
      <Field label="استایل (نسخه جاری)">
        {(id) => (
          <select id={id} className="input" value={value} disabled={!product} onChange={(e) => { onChange(e.target.value); }} data-testid="style-revision">
            <option value="">— انتخاب استایل —</option>
            {(styles.data?.items ?? []).filter((s) => s.current_revision_id).map((s) => (
              <option key={s.style_id} value={s.current_revision_id ?? ""}>{s.style_no} · {s.name_fa}</option>
            ))}
          </select>
        )}
      </Field>
    </>
  );
}
