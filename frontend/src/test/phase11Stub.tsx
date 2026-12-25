// Shared by the PHASE_11 page tests: fetch is stubbed at the HTTP boundary only; every value is SYNTHETIC.
import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { vi } from "vitest";

import { App } from "../App";
import { createQueryClient } from "../queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
export const ME = "aaaaaaaa-0000-4000-8000-000000000001";
export const OTHER = "aaaaaaaa-0000-4000-8000-000000000002";
export const NOW = "2026-11-06T08:00:00Z";
export const LATER = "2030-01-01T20:30:00Z";

export interface Call { method: string; path: string; headers: Headers; body: unknown }
export type Route = (query: URLSearchParams) => Response;

export function ok(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "X-Request-ID": RID } });
}
export function prob(code: string, status: number, decision_id?: string, reason?: string): Response {
  const errors = reason ? [{ field: "", code: reason, message_fa: "پیام ساختگی" }] : undefined;
  return new Response(JSON.stringify({ type: "about:blank", title: code, status, code, message_fa: `پیام ساختگی ${code}`, request_id: RID, ...(decision_id ? { decision_id } : {}), ...(errors ? { errors } : {}) }), {
    status,
    headers: { "Content-Type": "application/problem+json", "X-Request-ID": RID },
  });
}
export const page = (items: unknown[], next: string | null = null) => ok({ items, page: { page_size: 100, next_cursor: next } });
/** A list of three pages with one item each; `down` = the older ones answer 503. */
export function threePages(items: readonly unknown[], down: () => boolean = () => false): Route {
  return (q) => {
    const at = Number(q.get("cursor") ?? "0");
    return at > 0 && down() ? prob("DEPENDENCY_UNAVAILABLE", 503) : page([items[at]], at < 2 ? String(at + 1) : null);
  };
}

export function stub(actions: string[], routes: Record<string, Route>, role = "syn_role"): Call[] {
  const calls: Call[] = [];
  const all: Record<string, Route> = {
    "GET /version": () => ok({ api_version: "v1", contract_version: "0.0.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => ok({ session_handle: RID, state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: LATER, mfa_verified_at: NOW, network_zone: "INTERNAL", is_current: true }),
    "GET /me": () => ok({ user: { user_id: ME, username: "syn.me", display_name: "کاربر ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, mfa_required: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => ok({ user_id: ME, computed_at: NOW, grants: actions.map((action) => ({ action, scope: { kind: "GLOBAL" }, via_role: role })) }),
    ...routes,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const path = (url.split("?")[0] ?? url).replace("/api/v1", "");
      const method = init?.method ?? "GET";
      calls.push({ method, path, headers: new Headers(init?.headers), body: typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined });
      const r = all[`${method} ${path}`];
      return r ? Promise.resolve(r(new URLSearchParams(url.split("?")[1]))) : Promise.reject(new TypeError(`unrouted ${method} ${path}`));
    }),
  );
  return calls;
}

export function open(hash: string) {
  window.location.hash = hash;
  return render(<QueryClientProvider client={createQueryClient()}><App /></QueryClientProvider>);
}
