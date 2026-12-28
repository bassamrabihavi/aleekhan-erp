// One lookup for the Persian text of a `Problem.errors[].code` (generic validation codes first, then the refusal
// reasons of each phase). An unknown code returns null: the caller shows the code itself (never a guessed text).
import { FIELD_ERROR_LABELS } from "./labels";
import { REASON_LABELS } from "./labels02";
import { REASON4 } from "./labels04";
import { REASON5 } from "./labels05";
import { REASON6 } from "./labels06";
import { REASON7 } from "./labels07";
import { REASON8 } from "./labels08";

export function fieldErrorLabel(code: string): string | null {
  return FIELD_ERROR_LABELS[code] ?? REASON_LABELS[code] ?? REASON4[code] ?? REASON5[code] ?? REASON6[code] ?? REASON7[code] ?? REASON8[code] ?? null;
}
