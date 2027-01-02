// Files of a quality record on pages 24 and 25 (08.5, DEC-169): who works on the record or decides on it brings photos and papers
// himself. The file goes through the same virus scan as every document; until it is clean nobody opens or uses it, and only who
// uploaded it sees where it stands. The server checks each time that the record is his and still open.
import { useState } from "react";

import { PERM8, uploadFile, type RecordFile } from "../api/phase08";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { Field } from "../components/Form";
import { StatusChip } from "../components/StatusChip";
import { SCAN_STATUS, toneLabel } from "../lib/labels";
import { FIELDS } from "../lib/labels08qa";
import { useAction } from "../lib/useAction";

const ACCEPT = ".pdf,.png,.jpg,.jpeg,.dxf,.xlsx";

/** `path`: the record; `after`: the query keys of its list of files. */
export function EvidenceUpload({ path, after }: { path: string; after: (readonly unknown[])[] }) {
  const { can } = useAuth();
  const action = useAction();
  const [file, setFile] = useState<File | null>(null);
  const [round, setRound] = useState(0); // a file input is emptied by making it anew
  if (!can(PERM8.evidenceUpload)) return null;
  return (
    <div className="p8upload" data-testid="evidence-upload">
      <Field label="فایل تازه" hint="عکس، PDF، DXF یا اکسل بدون ماکرو، تا ۲۵ مگابایت">
        {(id, hintId) => (
          // the words of the file input of the browser are in its own language: the input stays, unseen, and its button is ours
          <span className="p8file">
            <input key={round} id={id} aria-describedby={hintId} className="sr-only" type="file" accept={ACCEPT} onChange={(e) => { setFile(e.target.files?.[0] ?? null); }} data-testid="evidence-upload-file" />
            <label htmlFor={id} className="btn btn--outline" data-testid="evidence-upload-choose">انتخاب فایل</label>
            <span data-testid="evidence-upload-name">{file ? <bdi dir="ltr">{file.name}</bdi> : <span className="muted">فایلی انتخاب نشده است</span>}</span>
          </span>
        )}
      </Field>
      <button
        type="button"
        className="btn btn--outline"
        disabled={!file || action.pending}
        onClick={() => {
          if (!file) return;
          void action.run((key) => uploadFile(path, file, key), after).then((ok) => { if (ok) { setFile(null); setRound((n) => n + 1); } });
        }}
        data-testid="evidence-upload-submit"
      >{action.pending ? "در حال بارگذاری…" : "بارگذاری فایل"}</button>
      <ActionError error={action.error} fields={FIELDS} plain />
    </div>
  );
}

/** Where a file stands that is not clean yet; nothing for a clean one. */
export function ScanState({ f }: { f: RecordFile }) {
  if (f.scan_status === "CLEAN") return null;
  return <StatusChip {...toneLabel(SCAN_STATUS, f.scan_status)} testId="file-scan" />;
}

/** What to do about files that are not clean yet: wait and look again, or bring another one. */
export function ScanNote({ files, onAgain }: { files: readonly RecordFile[]; onAgain: () => void }) {
  const waits = files.some((f) => f.scan_status === "QUARANTINED" || f.scan_status === "SCANNING");
  const refused = files.some((f) => f.scan_status === "REJECTED");
  if (!waits && !refused) return null;
  return (
    <p className="field__hint" role="status" data-testid="scan-note">
      {waits ? <>فایل بعد از بررسی امنیتی قابل استفاده است. <button type="button" className="btn btn--link btn--small" onClick={onAgain} data-testid="scan-again">بررسی دوباره وضعیت</button> </> : null}
      {refused ? "فایل ردشده استفاده نمی‌شود؛ فایل سالم دیگری بارگذاری کنید." : null}
    </p>
  );
}
