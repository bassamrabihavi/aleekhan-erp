// The closed expression language of a rule (contract RuleExpression; backend rules/expression.py) as data for the editor:
// operators with their number of arguments, a readable one-line text and a local completeness check. The server checks
// types, units and cycles; nothing is computed here.
import type { Expression } from "../api/phase11";

export interface OpDef {
  label: string;
  min: number;
  max: number;
  /** Infix sign of the readable text; without it the operator is written like a function. */
  sign?: string;
}
export const OPS: Readonly<Record<string, OpDef>> = {
  LITERAL: { label: "مقدار ثابت", min: 0, max: 0 },
  VARIABLE: { label: "ورودی قاعده", min: 0, max: 0 },
  ADD: { label: "جمع", min: 2, max: 16, sign: "+" },
  SUBTRACT: { label: "تفریق", min: 2, max: 2, sign: "−" },
  MULTIPLY: { label: "ضرب", min: 2, max: 16, sign: "×" },
  DIVIDE: { label: "تقسیم", min: 2, max: 2, sign: "÷" },
  MIN: { label: "کمترین", min: 2, max: 16 },
  MAX: { label: "بیشترین", min: 2, max: 16 },
  ROUND: { label: "گرد کردن (مقدار، تعداد رقم)", min: 1, max: 2 },
  EQ: { label: "برابر است با", min: 2, max: 2, sign: "=" },
  NE: { label: "برابر نیست با", min: 2, max: 2, sign: "≠" },
  LT: { label: "کوچک‌تر از", min: 2, max: 2, sign: "<" },
  LTE: { label: "کوچک‌تر یا برابر", min: 2, max: 2, sign: "≤" },
  GT: { label: "بزرگ‌تر از", min: 2, max: 2, sign: ">" },
  GTE: { label: "بزرگ‌تر یا برابر", min: 2, max: 2, sign: "≥" },
  AND: { label: "و", min: 2, max: 16, sign: "AND" },
  OR: { label: "یا", min: 2, max: 16, sign: "OR" },
  NOT: { label: "نقیض", min: 1, max: 1 },
  IF: { label: "اگر (شرط، آنگاه، وگرنه)", min: 3, max: 3 },
};

export const emptyLiteral = (): Expression => ({ op: "LITERAL", literal: "" });

/** The node with another operator: it keeps the arguments that still fit and fills the missing ones. */
export function withOp(e: Expression, op: string): Expression {
  const def = OPS[op];
  if (!def) return e;
  if (op === "LITERAL") return { op, literal: "", ...(e.op === "LITERAL" && e.uom ? { uom: e.uom } : {}) };
  if (op === "VARIABLE") return { op, variable: "" };
  const kept = (e.args ?? [e]).slice(0, def.max);
  return { op, args: [...kept, ...Array.from({ length: Math.max(0, def.min - kept.length) }, emptyLiteral)] };
}

export function expressionText(e: Expression, top = true): string {
  if (e.op === "LITERAL") return `${e.literal === "" ? "…" : (e.literal ?? "…")}${e.uom ? ` ${e.uom}` : ""}`;
  if (e.op === "VARIABLE") return e.variable ? e.variable : "…";
  const parts = (e.args ?? []).map((a) => expressionText(a, false));
  const sign = OPS[e.op]?.sign;
  if (!sign) return `${e.op}(${parts.join(", ")})`;
  const text = parts.join(` ${sign} `);
  return top ? text : `(${text})`;
}

/** True when every variable is chosen and declared (an empty literal is a valid TEXT value: the server decides). */
export function isComplete(e: Expression, keys: readonly string[]): boolean {
  if (e.op === "VARIABLE") return !!e.variable && keys.includes(e.variable);
  return (e.args ?? []).every((a) => isComplete(a, keys));
}
