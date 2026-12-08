// Small helpers of the PHASE_03 pages: the page head (fidelity regions page-header / header-actions), a help
// dialog button and a CSV export of the rows already on screen (real data only; UTF-8 with BOM for Excel).
import { useState, type ReactNode } from "react";

import { Dialog } from "../components/Dialog";
import { Icon } from "../components/Icon";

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

