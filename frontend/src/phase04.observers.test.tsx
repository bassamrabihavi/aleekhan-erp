// DEC-152 UAT (time study plan): other observers are picked by NAME from an existing list the caller may read
// (/admin/users with platform.identity.user.read, else the org tree holders with platform.org.read). Without either
// permission (the matrix v4.0 planner roles hold neither) the user-id text field stays, with the reason.
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import type { Me } from "./api/phase01";
import { AuthCtx, type AuthState } from "./auth/context";
import { TimeStudyPage } from "./pages/TimeStudyPage";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const NOW = "2026-12-17T08:00:00Z";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const OTHER = "aaaaaaaa-0000-4000-8000-000000000002";
const OPERATOR = "aaaaaaaa-0000-4000-8000-000000000003";
const DISABLED = "aaaaaaaa-0000-4000-8000-000000000004";
const OP = "c1000000-0000-4000-8000-000000000001";

const user = (id: string, name: string, kind = "PERSON", status = "ACTIVE") => ({
  user_id: id, username: `syn.${id.slice(-1)}`, display_name: name, status, account_kind: kind, network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1,
});
const me = { user: user(ME, "کاربر ساختگی من"), roles: [], positions: [] } as unknown as Me;

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "X-Request-ID": RID } });
}
const unit = { unit_id: "d1000000-0000-4000-8000-000000000001", code: "ENG", name_fa: "مهندسی ساختگی", unit_type: "DEPARTMENT", parent_unit_id: null, status: "ACTIVE", row_version: 1 };
const position = { position_id: "d2000000-0000-4000-8000-000000000001", unit_id: unit.unit_id, code: "P1", title_fa: "کارشناس", reports_to_position_id: null, is_unit_head: false, status: "ACTIVE", row_version: 1 };
const tree = {
  as_of: NOW,
  roots: [{ unit, positions: [{ position, holders: [{ user_id: ME, display_name: "کاربر ساختگی من", kind: "PRIMARY" }, { user_id: OTHER, display_name: "ناظر ساختگی دوم", kind: "PRIMARY" }] }], children: [] }],
};

let calls: string[] = [];
let posted: unknown = null;
beforeEach(() => {
  calls = [];
  posted = null;
  document.cookie = "csrftoken=syn-csrf-token; path=/";
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const path = (url.split("?")[0] ?? url).replace("/api/v1", "");
      const method = init?.method ?? "GET";
      calls.push(`${method} ${path}`);
      if (method === "GET" && path === "/engineering/time-studies") return Promise.resolve(json({ items: [], page: { page_size: 25, next_cursor: null } }));
      if (method === "GET" && path === "/org/tree") return Promise.resolve(json(tree));
      if (method === "GET" && path === "/admin/users") return Promise.resolve(json({ items: [user(ME, "کاربر ساختگی من"), user(OTHER, "ناظر ساختگی دوم"), user(OPERATOR, "پایانه خط ساختگی", "OPERATOR"), user(DISABLED, "کاربر غیرفعال ساختگی", "PERSON", "DISABLED")], page: { page_size: 100, next_cursor: null } }));
      if (method === "POST" && path === "/engineering/time-studies") {
        posted = typeof init?.body === "string" ? JSON.parse(init.body) : null;
        return Promise.resolve(json({ time_study_id: "c2000000-0000-4000-8000-000000000001", study_no: "TS-SYN-1", opc_operation_id: OP, status: "PLANNED", observation_count: 0, observer_ids: [ME, OTHER], row_version: 1 }, 201));
      }
      return Promise.reject(new TypeError(`unrouted ${method} ${path}`));
    }),
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
});

function renderPlan(actions: string[]) {
  const perms = new Set(["engineering.time_study.read", "engineering.time_study.manage", ...actions]);
  const auth: AuthState = {
    status: "ready", me, permissions: perms, notice: null, bootError: null,
    can: (a) => perms.has(a), canAny: (as) => as.some((a) => perms.has(a)), rolesFor: () => new Set(),
    refresh: () => Promise.resolve(), logout: () => Promise.resolve(), requireStepUp: () => Promise.resolve(),
  };
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <AuthCtx.Provider value={auth}>
        <TimeStudyPage studyId={null} planRevision={null} planOperation={OP} />
      </AuthCtx.Provider>
    </QueryClientProvider>,
  );
}

describe("time-study plan: other observers by name (DEC-152 UAT)", () => {
  it("with platform.org.read the org tree holders are offered by name (not me); the chosen one is posted by id", async () => {
    const u = userEvent.setup();
    renderPlan(["platform.org.read"]);
    const dialog = await screen.findByTestId("ts-plan-dialog");
    const picker = within(dialog).getByTestId("ts-observers");
    const other = await within(picker).findByLabelText("ناظر ساختگی دوم");
    expect(within(picker).queryByLabelText("کاربر ساختگی من")).toBeNull();
    expect(picker).not.toHaveTextContent(OTHER);
    await u.click(other);
    expect(within(picker).getByTestId("ts-observers-count")).toHaveTextContent("۱");
    await u.type(within(dialog).getByTestId("ts-purpose"), "مطالعه ساختگی");
    await u.click(within(dialog).getByTestId("ts-plan-submit"));
    await waitFor(() => { expect(posted).not.toBeNull(); });
    expect((posted as { observer_ids: string[] }).observer_ids.sort()).toEqual([ME, OTHER].sort());
    expect(calls).not.toContain("GET /admin/users");
  });

  it("with platform.identity.user.read the user list is used; line-terminal and inactive accounts are not offered", async () => {
    renderPlan(["platform.identity.user.read", "platform.org.read"]);
    const picker = within(await screen.findByTestId("ts-plan-dialog")).getByTestId("ts-observers");
    await within(picker).findByLabelText("ناظر ساختگی دوم");
    expect(picker).not.toHaveTextContent("پایانه خط ساختگی");
    expect(picker).not.toHaveTextContent("کاربر غیرفعال ساختگی");
    expect(calls).not.toContain("GET /org/tree");
  });

  it("without a readable user list the user-id field stays, with the reason, and no list is requested", async () => {
    renderPlan([]);
    const dialog = await screen.findByTestId("ts-plan-dialog");
    const field = within(dialog).getByTestId("ts-observers");
    expect(field.tagName).toBe("INPUT");
    expect(dialog).toHaveTextContent("فهرست نام کاربران مجوز");
    expect(calls.filter((c) => c === "GET /org/tree" || c === "GET /admin/users")).toEqual([]);
  });
});
