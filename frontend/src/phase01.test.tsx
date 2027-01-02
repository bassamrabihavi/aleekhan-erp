// Unit tests of the PHASE_01 shell and pages (01.5). fetch is stubbed here only (MOCK_UI_BINDING §2 rule 1);
// bodies follow docs/api/openapi-draft.yaml 0.6.3-draft with synthetic values. The E2E suite runs the same
// flows against the real Django backend.
import { QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { ApiError } from "./api/client";
import { apiRequest } from "./api/http";
import { shape } from "./api/phase01";
import { ActionError } from "./components/ActionError";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME_ID = "aaaaaaaa-0000-4000-8000-000000000001";
const NOW = "2026-11-06T08:00:00Z";
// Synthetic test credential (not a secret), named SYN_PW_*.
const SYN_PW_OTP = "Syn-Otp-Pass-1";

type Route = (body: unknown, headers: Headers) => Response;
interface Call {
  method: string;
  path: string;
  headers: Headers;
  body: unknown;
}

function ok(body: unknown, status = 200, etag?: number): Response {
  const h: Record<string, string> = { "Content-Type": "application/json", "X-Request-ID": RID };
  if (etag !== undefined) h.ETag = `"${String(etag)}"`;
  return new Response(status === 204 ? null : JSON.stringify(body), { status, headers: h });
}
function prob(code: string, status: number, extra: Record<string, unknown> = {}): Response {
  return new Response(
    JSON.stringify({ type: "about:blank", title: code, status, code, message_fa: `پیام ساختگی ${code}`, request_id: RID, ...extra }),
    { status, headers: { "Content-Type": "application/problem+json", "X-Request-ID": RID } },
  );
}

function stub(routes: Record<string, Route>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const path = (url.split("?")[0] ?? url).replace("/api/v1", "");
      const method = init?.method ?? "GET";
      const headers = new Headers(init?.headers);
      const body = typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : init?.body;
      calls.push({ method, path, headers, body });
      const r = routes[`${method} ${path}`];
      if (!r) return Promise.reject(new TypeError(`unrouted ${method} ${path}`));
      return Promise.resolve(r(body, headers));
    }),
  );
  return calls;
}

const SESSION = {
  session_handle: "bbbbbbbb-0000-4000-8000-000000000001",
  state: "ACTIVE",
  user_id: ME_ID,
  created_at: NOW,
  last_seen_at: NOW,
  expires_at: "2026-11-06T10:00:00Z",
  mfa_verified_at: NOW,
  network_zone: "INTERNAL",
  is_current: true,
};
const USER = {
  user_id: ME_ID,
  username: "syn.owner",
  display_name: "مالک ساختگی",
  status: "ACTIVE",
  account_kind: "PERSON",
  network_policy: "ANY_WITH_MFA_OUTSIDE",
  mfa_enrolled: true,
  mfa_required: true,
  created_at: NOW,
  created_by: null,
  row_version: 3,
};
const VERSION = { api_version: "v1", contract_version: "0.6.3-draft", build_commit: "abcdef1234567", environment: "dev" };

function grants(actions: string[], viaRole = "owner_admin") {
  return {
    user_id: ME_ID,
    computed_at: NOW,
    grants: actions.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: viaRole })),
  };
}

function signedIn(actions: string[], extra: Record<string, Route> = {}): Record<string, Route> {
  return {
    "GET /version": () => ok(VERSION),
    "GET /auth/session": () => ok(SESSION),
    "GET /me": () => ok({ user: USER, roles: [], positions: [] }),
    "GET /me/permissions": () => ok(grants(actions)),
    ...extra,
  };
}

function renderAt(hash: string) {
  window.location.hash = hash;
  const client = createQueryClient();
  return render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  document.cookie = "csrftoken=syn-csrf-token; path=/";
});

describe("request core", () => {
  it("sends CSRF header, Idempotency-Key and If-Match; parses the ETag version", async () => {
    const calls = stub({ "POST /x": () => ok({ a: 1 }, 200, 7) });
    const r = await apiRequest("/x", shape<{ a: number }>("a"), {
      method: "POST",
      body: { reason: "synthetic" },
      idempotencyKey: "cccccccc-0000-4000-8000-000000000001",
      ifMatch: 6,
    });
    expect(r.version).toBe(7);
    const h = calls[0]?.headers;
    expect(h?.get("X-CSRFToken")).toBe("syn-csrf-token");
    expect(h?.get("Idempotency-Key")).toBe("cccccccc-0000-4000-8000-000000000001");
    expect(h?.get("If-Match")).toBe('"6"');
  });

  it("a body that misses contract keys is a contract error, never data", async () => {
    stub({ "GET /x": () => ok({ b: 1 }) });
    await expect(apiRequest("/x", shape<{ a: number }>("a"))).rejects.toMatchObject({ kind: "contract" });
  });
});

describe("ActionError", () => {
  it("RULE_NOT_APPROVED names the decision and says the action is blocked", () => {
    render(
      <ActionError
        error={new ApiError({ kind: "problem", status: 409, code: "RULE_NOT_APPROVED", decisionId: "DEC-018", requestId: RID })}
      />,
    );
    expect(screen.getByTestId("rule-blocked")).toHaveTextContent("این قاعده هنوز تصویب نشده است (DEC-018)");
    expect(screen.getByTestId("rule-blocked")).toHaveTextContent(RID);
  });
});

describe("shell and login", () => {
  it("no session -> login form; a failed login shows the server message with code and request id", async () => {
    stub({
      "GET /version": () => ok(VERSION),
      "GET /auth/session": () => prob("AUTHENTICATION_REQUIRED", 401),
      "GET /auth/login": () => ok({ status: "ok" }),
      "POST /auth/login": () => prob("INVALID_CREDENTIALS", 401),
    });
    renderAt("#/");
    expect(await screen.findByTestId("login")).toBeInTheDocument();
    await userEvent.type(screen.getByTestId("login-username"), "syn.user");
    await userEvent.type(screen.getByTestId("login-password"), "x");
    await userEvent.click(screen.getByTestId("login-submit"));
    expect(await screen.findByTestId("action-error")).toHaveTextContent("INVALID_CREDENTIALS");
    expect(screen.getByTestId("action-error")).toHaveTextContent(RID);
    expect(screen.queryByTestId("main-nav")).not.toBeInTheDocument();
  });

  it("MFA pending session -> code screen; forced password change -> password screen", async () => {
    stub({ "GET /version": () => ok(VERSION), "GET /auth/session": () => prob("MFA_REQUIRED", 401) });
    const first = renderAt("#/");
    expect(await screen.findByTestId("mfa")).toBeInTheDocument();
    first.unmount();
    stub({
      "GET /version": () => ok(VERSION),
      "GET /auth/session": () => ok(SESSION),
      "GET /me": () => prob("PASSWORD_CHANGE_REQUIRED", 403),
    });
    renderAt("#/");
    expect(await screen.findByTestId("password-change")).toBeInTheDocument();
  });

  it("role-sensitive navigation: only granted sections are listed; env banner says synthetic data", async () => {
    stub(signedIn(["platform.document.read", "platform.org.read"]));
    renderAt("#/");
    const nav = await screen.findByTestId("main-nav");
    expect(within(nav).getByText("اسناد")).toBeInTheDocument();
    expect(within(nav).getByText("درخت سازمانی")).toBeInTheDocument();
    expect(within(nav).queryByText("امنیت و کاربران")).not.toBeInTheDocument();
    expect(within(nav).queryByText("سلامت سامانه و Job")).not.toBeInTheDocument();
    expect(await screen.findByTestId("env-banner")).toHaveTextContent("محیط آزمایشی — داده ساختگی");
  });

  it("a 401 on a page call (session ended) returns to the login screen with a notice", async () => {
    let session = true;
    const routes = signedIn(["platform.document.read"], {
      "GET /documents": () => prob("AUTHENTICATION_REQUIRED", 401),
      "GET /auth/session": () => (session ? ok(SESSION) : prob("AUTHENTICATION_REQUIRED", 401)),
      "GET /auth/login": () => ok({ status: "ok" }),
    });
    stub(routes);
    renderAt("#/");
    await screen.findByTestId("main-nav");
    session = false;
    act(() => {
      window.location.hash = "#/documents";
    });
    expect(await screen.findByTestId("login-notice")).toHaveTextContent("جلسه شما پایان یافته است");
  });
});

describe("MFA step-up", () => {
  it("401 MFA_REQUIRED opens the step-up dialog, then the action is re-sent once with a new key", async () => {
    let attempts = 0;
    const calls = stub(
      signedIn(["platform.ops.job.read", "platform.ops.job.cancel"], {
        "GET /admin/job-definitions": () =>
          ok({ items: [{ job_type: "audit_integrity_check", name_fa: "بررسی ساختگی", cancellable: true, protected: false }], page: { page_size: 100, next_cursor: null } }),
        "GET /admin/jobs": () =>
          ok({
            items: [{ job_id: "dddddddd-0000-4000-8000-000000000001", job_type: "audit_integrity_check", state: "QUEUED", queued_at: NOW, started_at: null, finished_at: null, progress: null, row_version: 1 }],
            page: { page_size: 25, next_cursor: null },
          }),
        "POST /admin/jobs/dddddddd-0000-4000-8000-000000000001/request-cancel": () => {
          attempts += 1;
          return attempts === 1
            ? prob("MFA_REQUIRED", 401)
            : ok({ job_id: "dddddddd-0000-4000-8000-000000000001", job_type: "audit_integrity_check", state: "CANCELLED", queued_at: NOW, started_at: null, finished_at: NOW, progress: null, row_version: 2 });
        },
        "POST /auth/mfa/step-up": () => ok(SESSION),
      }),
    );
    renderAt("#/ops");
    await userEvent.click(await screen.findByTestId("job-cancel"));
    await userEvent.type(screen.getByTestId("reason-input"), "پایان ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    const dialog = await screen.findByTestId("step-up-dialog");
    await userEvent.type(within(dialog).getByTestId("step-up-code"), "123456");
    await userEvent.click(within(dialog).getByTestId("step-up-submit"));
    await waitFor(() => {
      expect(attempts).toBe(2);
    });
    const cancels = calls.filter((c) => c.path.endsWith("/request-cancel"));
    expect(cancels[0]?.headers.get("If-Match")).toBe('"1"');
    expect(cancels[0]?.headers.get("Idempotency-Key")).not.toBe(cancels[1]?.headers.get("Idempotency-Key"));
    await waitFor(() => {
      expect(screen.queryByTestId("job-cancel-dialog")).not.toBeInTheDocument();
    });
  });

  it("protected job types are shown as not cancellable", async () => {
    stub(
      signedIn(["platform.ops.job.read", "platform.ops.job.cancel"], {
        "GET /admin/job-definitions": () =>
          ok({ items: [{ job_type: "db_backup", name_fa: "پشتیبان‌گیری", cancellable: false, protected: true }], page: { page_size: 100, next_cursor: null } }),
        "GET /admin/jobs": () =>
          ok({
            items: [{ job_id: "dddddddd-0000-4000-8000-000000000002", job_type: "db_backup", state: "RUNNING", queued_at: NOW, started_at: NOW, finished_at: null, progress: null, row_version: 1 }],
            page: { page_size: 25, next_cursor: null },
          }),
      }),
    );
    renderAt("#/ops");
    expect(await screen.findByTestId("job-not-cancellable")).toHaveTextContent("محافظت‌شده");
    expect(screen.queryByTestId("job-cancel")).not.toBeInTheDocument();
  });
});

describe("page 36: event delivery freshness (01.6)", () => {
  const HEALTH = {
    checked_at: NOW,
    components: [{ name: "database", status: "up" }],
    outbox: { pending: 2, failed: 0, dead_letter: 1, oldest_pending_at: NOW },
    jobs: { running: 0, queued: 0, failed_24h: 0 },
  };
  it("shows lag, stale flag and the aggregates blocked behind a dead letter from the server counts", async () => {
    stub(
      signedIn(["platform.ops.health.read"], {
        "GET /admin/health": () =>
          ok({
            ...HEALTH,
            integration: { lag_seconds: 1260, stale: true, stale_after_seconds: 900, blocked_aggregates: 1, held_events: 3, open_conflicts: 0, compensation_open: 2, last_acked_at: NOW },
          }),
      }),
    );
    renderAt("#/ops");
    const block = await screen.findByTestId("integration-health");
    expect(within(block).getByTestId("integration-stale")).toHaveTextContent("جریان متوقف");
    expect(within(block).getByTestId("integration-stale")).toHaveAttribute("data-tone", "danger");
    expect(block).toHaveTextContent("۲۱ دقیقه");
    expect(within(block).getByTestId("c-int-blocked")).toHaveTextContent("۱");
    expect(within(block).getByTestId("c-int-held")).toHaveTextContent("۳");
    expect(within(block).getByTestId("c-int-compensation")).toHaveTextContent("۲");
  });
  it("events waiting under the threshold are 'waiting', never 'up to date'; stale is a warning", async () => {
    const base = { lag_seconds: 30, stale: false, stale_after_seconds: 900, blocked_aggregates: 0, held_events: 0, open_conflicts: 0, compensation_open: 0, last_acked_at: null };
    stub(signedIn(["platform.ops.health.read"], { "GET /admin/health": () => ok({ ...HEALTH, integration: base }) }));
    renderAt("#/ops");
    const chip = await screen.findByTestId("integration-stale");
    expect(chip).toHaveTextContent("در انتظار تحویل");
    expect(chip).toHaveAttribute("data-tone", "info");
  });
  it("an older server without the optional block shows no invented freshness", async () => {
    stub(signedIn(["platform.ops.health.read"], { "GET /admin/health": () => ok(HEALTH) }));
    renderAt("#/ops");
    expect(await screen.findByTestId("c-outbox-dead")).toHaveTextContent("۱");
    expect(screen.queryByTestId("integration-health")).not.toBeInTheDocument();
  });
});

describe("page 36: Farsi wording and housekeeping jobs (01.7, REV-0131)", () => {
  const HEALTH = {
    checked_at: NOW,
    components: [{ name: "database", status: "up" }],
    outbox: { pending: 0, failed: 0, dead_letter: 1, oldest_pending_at: null },
    jobs: {
      running: 0,
      queued: 0,
      failed_24h: 1,
      housekeeping_alerts: 2,
      housekeeping: [
        { job_type: "audit_integrity_check", last_state: "SUCCEEDED", last_succeeded_at: NOW, last_failed_at: null, last_error_code: null, max_age_seconds: 93600, overdue: false, failing: false },
        { job_type: "session_expiry_sweep", last_state: "FAILED", last_succeeded_at: null, last_failed_at: NOW, last_error_code: "JOB_FAILED", max_age_seconds: 93600, overdue: true, failing: true },
        { job_type: "document_orphan_cleanup", last_state: null, last_succeeded_at: null, last_failed_at: null, last_error_code: null, max_age_seconds: 93600, overdue: true, failing: false },
      ],
    },
    integration: { lag_seconds: 1260, stale: true, stale_after_seconds: 900, blocked_aggregates: 1, held_events: 3, open_conflicts: 0, compensation_open: 0, last_acked_at: null },
  };
  it("never shows the English 'dead letter' as text (only as a tooltip)", async () => {
    stub(signedIn(["platform.ops.health.read"], { "GET /admin/health": () => ok(HEALTH) }));
    renderAt("#/ops");
    const panel = await screen.findByTestId("health-panel");
    await within(panel).findByTestId("integration-health");
    expect(panel.textContent).not.toMatch(/dead letter/i);
    expect(within(panel).getByTestId("c-outbox-dead")).toHaveTextContent("رویداد شکست‌خورده نهایی");
    expect(within(panel).getByTestId("c-outbox-dead")).toHaveAttribute("title", "اصطلاح فنی: dead letter");
    expect(within(panel).getByTestId("integration-stale")).toHaveTextContent("جریان متوقف پشت رویداد شکست‌خورده نهایی");
  });
  it("lists every housekeeping job with on time / failed / never run from the server flags", async () => {
    stub(signedIn(["platform.ops.health.read"], { "GET /admin/health": () => ok(HEALTH) }));
    renderAt("#/ops");
    const block = await screen.findByTestId("housekeeping-health");
    expect(within(block).getByTestId("housekeeping-alerts")).toHaveTextContent("۲ مورد نیازمند بررسی");
    expect(within(block).getByTestId("hk-audit_integrity_check")).toHaveTextContent("به‌موقع");
    expect(within(block).getByTestId("hk-session_expiry_sweep")).toHaveTextContent("ناموفق");
    expect(within(block).getByTestId("hk-session_expiry_sweep")).toHaveTextContent("JOB_FAILED");
    expect(within(block).getByTestId("hk-document_orphan_cleanup")).toHaveTextContent("هنوز اجرا نشده");
    expect(block).toHaveTextContent("۲۶ ساعت");
  });
  it("an older server without the housekeeping list shows no invented job health", async () => {
    stub(signedIn(["platform.ops.health.read"], { "GET /admin/health": () => ok({ ...HEALTH, jobs: { running: 0, queued: 0, failed_24h: 0 } }) }));
    renderAt("#/ops");
    await screen.findByTestId("health-panel");
    await screen.findByTestId("c-jobs-failed");
    expect(screen.queryByTestId("housekeeping-health")).not.toBeInTheDocument();
  });
});

describe("page 42: publish button follows the server rule (DEC-056 v1.2)", () => {
  const PENDING = { value_revision_id: "eeeeeeee-0000-4000-8000-000000000001", value: { datatype: "INTEGER", value: "7" }, status: "PENDING_APPROVAL", effective_from: NOW, proposed_by: "aaaaaaaa-0000-4000-8000-000000000009", proposed_at: NOW, row_version: 1 };
  function param(classification: string) {
    return { parameter_key: "syn_param", label_fa: "پارامتر ساختگی", datatype: "INTEGER", owner_module: "ops", classification, decision_id: classification === "BUSINESS_RULE" ? "DEC-016" : null, active_value: null, row_version: 1 };
  }
  function routes(classification: string, viaRole: string): Record<string, Route> {
    const actions = ["platform.config.parameter.read", "platform.config.parameter.publish"];
    return {
      ...signedIn(actions, {
        "GET /admin/parameters": () => ok({ items: [param(classification)], page: { page_size: 100, next_cursor: null } }),
        "GET /admin/parameters/syn_param": () => ok(param(classification), 200, 1),
        "GET /admin/parameters/syn_param/values": () => ok({ items: [PENDING], page: { page_size: 50, next_cursor: null } }),
      }),
      "GET /me/permissions": () => ok(grants(actions, viaRole)),
    };
  }
  async function open(): Promise<HTMLElement> {
    renderAt("#/parameters");
    await userEvent.click(await screen.findByTestId("param-open-syn_param"));
    const dlg = await screen.findByTestId("parameter-detail");
    await within(dlg).findByTestId("param-values");
    await within(dlg).findByTestId("param-class-hint");
    return dlg;
  }
  it("the owner sees no publish button on a TECHNICAL value (the server answers 403)", async () => {
    stub(routes("TECHNICAL", "owner_admin"));
    const dlg = await open();
    expect(within(dlg).queryByTestId("param-publish")).not.toBeInTheDocument();
  });
  it("the owner keeps the publish button on a BUSINESS_RULE value", async () => {
    stub(routes("BUSINESS_RULE", "owner_admin"));
    const dlg = await open();
    expect(await within(dlg).findByTestId("param-publish")).toBeInTheDocument();
  });
  it("a config approver sees the publish button on a TECHNICAL value", async () => {
    stub(routes("TECHNICAL", "config_approver"));
    const dlg = await open();
    expect(await within(dlg).findByTestId("param-publish")).toBeInTheDocument();
  });
});

describe("page 46: DEC-056 wording (REV-0126)", () => {
  it("says the owner decides directly but never his own request, other technical roles do not", async () => {
    stub(signedIn(["platform.identity.user.read"], { "GET /admin/users": () => ok({ items: [USER], page: { page_size: 25, next_cursor: null } }) }));
    renderAt("#/security");
    const page = await screen.findByTestId("page-security");
    expect(page).toHaveTextContent("مستقیم تصمیم می‌گیرد");
    expect(page).toHaveTextContent("DEC-056");
    expect(page).toHaveTextContent("حق تأیید کسب‌وکار ندارند");
  });
});

describe("page 46: one-time password", () => {
  it("is shown once after create and the dialog closes only after acknowledgement", async () => {
    const calls = stub(
      signedIn(["platform.identity.user.read", "platform.identity.user.create"], {
        "GET /admin/users": () => ok({ items: [USER], page: { page_size: 25, next_cursor: null } }),
        "POST /admin/users": () =>
          ok({ user: { ...USER, user_id: "aaaaaaaa-0000-4000-8000-000000000002", username: "syn.new", status: "CREATED" }, one_time_credential: { user_id: "aaaaaaaa-0000-4000-8000-000000000002", one_time_password: SYN_PW_OTP, expires_at: NOW } }, 201),
      }),
    );
    renderAt("#/security");
    await userEvent.click(await screen.findByTestId("user-create-open"));
    await userEvent.type(screen.getByTestId("new-username"), "syn.new");
    await userEvent.type(screen.getByTestId("new-display-name"), "کاربر ساختگی");
    await userEvent.type(screen.getByTestId("new-reason"), "آزمون ساختگی");
    await userEvent.click(screen.getByTestId("user-create-submit"));
    expect(await screen.findByTestId("otp-value")).toHaveTextContent(SYN_PW_OTP);
    expect(screen.getByTestId("otp-close")).toBeDisabled();
    await userEvent.keyboard("{Escape}");
    expect(screen.getByTestId("otp-dialog")).toBeInTheDocument(); // Escape does not dismiss it
    await userEvent.click(screen.getByTestId("otp-ack"));
    await userEvent.click(screen.getByTestId("otp-close"));
    await waitFor(() => {
      expect(screen.queryByText(SYN_PW_OTP)).not.toBeInTheDocument();
    });
    expect(calls.find((c) => c.method === "POST" && c.path === "/admin/users")?.headers.get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/);
  });
});

describe("org tree", () => {
  it("is a keyboard tree: arrows move focus, ArrowRight collapses (RTL), aria-expanded follows", async () => {
    const unit = (id: string, name: string, parent: string | null) => ({
      unit_id: id, code: `syn_${id.slice(0, 4)}`, name_fa: name, unit_type: parent ? "DEPARTMENT" : "COMPANY",
      parent_unit_id: parent, valid_from: NOW, valid_to: null, status: "ACTIVE", row_version: 1,
    });
    const root = "eeeeeeee-0000-4000-8000-000000000001";
    const child = "eeeeeeee-0000-4000-8000-000000000002";
    stub(
      signedIn(["platform.org.read"], {
        "GET /org/tree": () =>
          ok({
            as_of: NOW,
            roots: [{ unit: unit(root, "شرکت ساختگی", null), positions: [], children: [{ unit: unit(child, "اداره ساختگی", root), positions: [], children: [] }] }],
          }),
      }),
    );
    renderAt("#/org");
    const tree = await screen.findByTestId("org-tree");
    const items = within(tree).getAllByRole("treeitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveAttribute("aria-expanded", "true");
    expect(items[0]).toHaveAttribute("tabindex", "0");
    items[0]?.focus();
    await userEvent.keyboard("{ArrowDown}");
    expect(document.activeElement).toBe(within(tree).getAllByRole("treeitem")[1]);
    await userEvent.keyboard("{ArrowRight}"); // leaf -> parent
    expect(document.activeElement).toBe(within(tree).getAllByRole("treeitem")[0]);
    await userEvent.keyboard("{ArrowRight}"); // collapse
    expect(within(tree).getAllByRole("treeitem")).toHaveLength(1);
    expect(within(tree).getAllByRole("treeitem")[0]).toHaveAttribute("aria-expanded", "false");
  });
});

describe("10.5h an assignment that waits for a second person (P10-D17, REV-1479)", () => {
  const role = (n: number, code: string, permissions: string[]) => ({ role_id: `dddddddd-0000-4000-8000-00000000000${String(n)}`, code, name_fa: code, kind: "BUSINESS", status: "ACTIVE", permissions, row_version: 1 });
  const ROLES = [role(1, "hr_officer", ["hr.payroll.read", "hr.skill.read"]), role(2, "both", ["hr.payroll.read", "syn.approve"]), role(3, "approver", ["syn.approve"]), role(4, "plain", ["hr.skill.read"]), role(5, "deputy", ["hr.payroll_request.decide", "hr.payroll_hr.deputise"])];
  const list = (items: unknown[]) => () => ok({ items, page: { page_size: 100, next_cursor: null } });
  it.each([[0, "این نقش حقوق افراد را می‌بیند"], [1, "این نقش حق تأیید کسب‌وکار دارد و حقوق افراد را می‌بیند"], [2, "این نقش حق تأیید کسب‌وکار دارد"], [3, null], [4, "این نقش حق تأیید کسب‌وکار دارد"]] as const)("role %i: the reason before and after", async (n, reason) => {
    const user = userEvent.setup();
    const r = ROLES[n];
    if (!r) throw new Error("role");
    const A = "platform.identity.";
    stub(signedIn([`${A}user.read`, `${A}role.read`, `${A}assignment.read`, `${A}assignment.grant`], {
      "GET /admin/users": list([USER, { ...USER, user_id: "aaaaaaaa-0000-4000-8000-000000000002", username: "syn.two", display_name: "دوم ساختگی" }]),
      "GET /admin/roles": list(ROLES),
      "GET /admin/permissions": list([{ action: "syn.approve", business_approval: true, mfa_step_up: false, description_fa: "x" }, { action: "hr.payroll.read", business_approval: false, mfa_step_up: true, description_fa: "y" }, { action: "hr.payroll_hr.deputise", business_approval: true, mfa_step_up: true, description_fa: "z" }]),
      "GET /admin/role-assignments": list([]),
      "POST /admin/role-assignments": () => ok({ assignment_id: "eeeeeeee-0000-4000-8000-000000000001", user_id: "aaaaaaaa-0000-4000-8000-000000000002", role_id: r.role_id, scope: { kind: "GLOBAL" }, status: reason ? "PENDING_APPROVAL" : "ACTIVE", valid_from: NOW, valid_to: null, reason: "ساختگی", self_assignment: false, granted_by: ME_ID, row_version: 1 }, 201),
    }));
    renderAt("#/security");
    await user.click(await screen.findByTestId("tab-assignments"));
    await user.click(await screen.findByTestId("grant-open"));
    await within(screen.getByTestId("grant-dialog")).findByRole("option", { name: /syn\.two/ });
    await within(screen.getByTestId("grant-dialog")).findByRole("option", { name: /hr_officer/ });
    await user.selectOptions(screen.getByTestId("grant-user"), "aaaaaaaa-0000-4000-8000-000000000002");
    await user.selectOptions(screen.getByTestId("grant-role"), r.role_id);
    if (reason) expect(await screen.findByTestId("grant-needs-second")).toHaveTextContent(`${reason}: انتساب تا تأیید نفر دوم`);
    else expect(screen.queryByTestId("grant-needs-second")).toBeNull();
    // REV-1566: said for the role of a deputy and for no other
    if (n === 4) expect(screen.getByTestId("grant-deputy-stage")).toHaveTextContent(/مدیر تولید، مدیر منابع انسانی، مالک.*فقط در یک مرحله/);
    else expect(screen.queryByTestId("grant-deputy-stage")).toBeNull();
    await user.type(screen.getByTestId("grant-reason"), "ساختگی");
    await user.click(screen.getByTestId("grant-submit"));
    await screen.findByTestId("grant-result");
    if (reason) expect(screen.getByTestId("grant-waits")).toHaveTextContent(`${reason}؛ انتساب تا تصمیم نفر دوم`);
    else expect(screen.queryByTestId("grant-waits")).toBeNull();
  });
});

describe("10.5k a deputy who holds a stage himself is refused (10.3p, REV-1566)", () => {
  it.each([
    ["the deputy role second", "pay_deputy_hr", "hr.payroll_hr.deputise", "grant-deputy-stage", /^قاعده: جانشین تأیید حقوق هیچ‌یک از سه مرحله.*نمی‌پذیرد.*شخص دیگری/],
    ["the stage role second", "hr_manager", "hr.payroll_hr.decide", "grant-stage-deputy", /^قاعده: کسی که جانشین تأیید حقوق است این نقش را نمی‌گیرد.*نمی‌پذیرد.*اول نقش جانشینی/],
  ] as const)("page 46, %s: the rule before sending; the refusal says why, that nothing was stored and what to do", async (_, code, permission, notice, rule) => {
    const user = userEvent.setup();
    const A = "platform.identity.";
    const list = (items: unknown[]) => () => ok({ items, page: { page_size: 100, next_cursor: null } });
    const role = { role_id: "dddddddd-0000-4000-8000-000000000005", code, name_fa: "نقش", kind: "BUSINESS", status: "ACTIVE", permissions: [permission], row_version: 1 };
    stub(signedIn([`${A}user.read`, `${A}role.read`, `${A}assignment.read`, `${A}assignment.grant`], {
      "GET /admin/users": list([USER, { ...USER, user_id: "aaaaaaaa-0000-4000-8000-000000000002", username: "syn.two" }]), "GET /admin/roles": list([role]), "GET /admin/permissions": list([]), "GET /admin/role-assignments": list([]),
      "POST /admin/role-assignments": () => prob("STATE_TRANSITION_NOT_ALLOWED", 409, { errors: [{ field: "role_code", code: "PAY_DEPUTY_HOLDS_STAGE" }] }),
    }));
    renderAt("#/security");
    await user.click(await screen.findByTestId("tab-assignments"));
    await user.click(await screen.findByTestId("grant-open"));
    await within(screen.getByTestId("grant-dialog")).findByRole("option", { name: /syn\.two/ });
    await within(screen.getByTestId("grant-dialog")).findByRole("option", { name: new RegExp(code) });
    await user.selectOptions(screen.getByTestId("grant-user"), "aaaaaaaa-0000-4000-8000-000000000002"); // not himself
    await user.selectOptions(screen.getByTestId("grant-role"), role.role_id);
    expect(screen.getByTestId(notice)).toHaveTextContent(rule);
    expect(screen.getAllByText(/^قاعده:/)).toHaveLength(1);
    await user.selectOptions(screen.getByTestId("grant-scope"), "ORG_UNIT");
    expect(screen.queryByText(/^قاعده:/)).toBeNull(); // the server looks at roles for the whole factory only
    await user.selectOptions(screen.getByTestId("grant-scope"), "GLOBAL");
    await user.type(screen.getByTestId("grant-reason"), "ساختگی");
    await user.click(screen.getByTestId("grant-submit"));
    const error = await screen.findByTestId("action-error");
    expect(error).toHaveTextContent(/هم جانشین تأیید حقوق باشد و هم یکی از سه مرحله.*چیزی ثبت نشد.*شخص دیگری/);
    expect(error).not.toHaveTextContent("PAY_DEPUTY_HOLDS_STAGE");
    expect(screen.queryByTestId("grant-result")).toBeNull();
  });
});

describe("10.5i the first deputy for pay is approved by a second person (P10-D18)", () => {
  const A = "platform.identity.";
  const roleId = "dddddddd-0000-4000-8000-000000000009";
  const assignment = { assignment_id: "eeeeeeee-0000-4000-8000-000000000001", user_id: ME_ID, role_id: roleId, scope: { kind: "GLOBAL" }, status: "PENDING_APPROVAL", valid_from: NOW, valid_to: null, reason: "ساختگی", self_assignment: false, granted_by: ME_ID, row_version: 1 };
  const approval = { approval_id: "cccccccc-0000-4000-8000-000000000001", action: `${A}assignment.grant`, resource: { entity_type: "role_assignment", entity_id: assignment.assignment_id, revision: 1 }, status: "PENDING", requested_by: ME_ID, requested_at: NOW, decided_by: null, decided_at: null, row_version: 1 };
  const list = (items: unknown[]) => () => ok({ items, page: { page_size: 100, next_cursor: null } });
  const open = async (permissions: string[], more: Parameters<typeof signedIn>[1] = {}) => {
    const user = userEvent.setup();
    stub(signedIn(["platform.workflow.approval.read", `${A}assignment.grant`, `${A}assignment.read`, `${A}role.read`], {
      "GET /workflow/approvals": list([approval]),
      [`GET /workflow/approvals/${approval.approval_id}`]: () => ok(approval),
      [`GET /admin/role-assignments/${assignment.assignment_id}`]: () => ok(assignment),
      "GET /admin/roles": list([{ role_id: roleId, code: "x", name_fa: "x", kind: "BUSINESS", status: "ACTIVE", permissions, row_version: 1 }]),
      ...more,
    }));
    renderAt("#/work");
    await user.click(await screen.findByTestId("approval-open"));
    await screen.findByTestId("approval-own-hint");
  };
  it.each(["hr.payroll_performance.deputise", "hr.payroll_hr.deputise", "hr.payroll_management.deputise"])("%s: no approval by the owner alone, with the reason", async (p) => {
    await open(["hr.payroll_request.decide", p]);
    await waitFor(() => { expect(screen.getByTestId("approval-own-hint")).toHaveTextContent("همیشه نفر دوم تأیید می‌کند"); });
    expect(screen.queryByTestId("approval-bootstrap")).toBeNull();
  });
  it("every other role keeps it, also when the role cannot be read", async () => {
    await open(["hr.payroll_hr.decide"]);
    expect(await screen.findByTestId("approval-bootstrap")).toBeInTheDocument();
    cleanup();
    await open([], { [`GET /admin/role-assignments/${assignment.assignment_id}`]: () => new Response("{}", { status: 404 }) });
    expect(await screen.findByTestId("approval-bootstrap")).toBeInTheDocument();
  });
});
