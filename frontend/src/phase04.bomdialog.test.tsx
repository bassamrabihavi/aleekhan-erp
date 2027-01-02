// DEC-152 UAT regression (page 15): the nodes query key carries the revision version, so after every added row the
// node list is briefly empty. A «افزودن مجموعه / قطعه» / «افزودن ردیف مواد» dialog opened in that gap used to keep ""
// as its parent / node for good (the select showed the product, «افزودن» stayed disabled with no reason). The value
// now follows the loaded nodes, and a disabled button says why.
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { vi } from "vitest";

import type { BomNode, MaterialRole } from "./api/phase04";
import { AuthCtx, type AuthState } from "./auth/context";
import { LineDialog, NodeDialog } from "./pages/BomPage";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const REV = "b2000000-0000-4000-8000-000000000001";
const PRODUCT = "b3000000-0000-4000-8000-000000000001";
const PART = "b3000000-0000-4000-8000-000000000002";
const BASE = `/engineering/boms/${REV}`;

const node = (id: string, kind: string, name: string, parent: string | null): BomNode => ({
  bom_node_id: id, bom_revision_id: REV, parent_node_id: parent, node_kind: kind, name_fa: name, qty_per_parent: kind === "PRODUCT" ? null : "1", qty_uom: kind === "PRODUCT" ? null : "PIECE",
  sort_order: 0, pattern_dxf_artifact_id: null, die_revision_id: null, skiving_plan_id: null, cut_qty_per_unit: null, mirror: "NONE", crop_direction: "", print_type_id: null, cut_mix_label: "", row_version: 1,
});
const NODES = [node(PRODUCT, "PRODUCT", "محصول ساختگی", null), node(PART, "PART", "قطعه ساختگی", PRODUCT)];
const ROLES: MaterialRole[] = [{ code: "MAIN", label_fa: "ماده اصلی", display_prefix_fa: "اصلی", sort_order: 1, status: "ACTIVE", row_version: 1 }];

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "X-Request-ID": RID, ETag: '"5"' } });
}

const posts: { path: string; body: unknown }[] = [];
beforeEach(() => {
  posts.length = 0;
  document.cookie = "csrftoken=syn-csrf-token; path=/";
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const path = (url.split("?")[0] ?? url).replace("/api/v1", "");
      const method = init?.method ?? "GET";
      if (method === "GET" && path === "/materials/uoms") return Promise.resolve(json({ items: [{ code: "PIECE", label_fa: "عدد", unit_group: "COUNT", status: "ACTIVE" }] }));
      if (method === "POST" && path === `${BASE}/nodes`) {
        posts.push({ path, body: typeof init?.body === "string" ? JSON.parse(init.body) : null });
        return Promise.resolve(json({ ...node("b3000000-0000-4000-8000-000000000009", "PART", "قطعه نو", PRODUCT) }, 201));
      }
      if (method === "POST" && path === `${BASE}/lines`) {
        posts.push({ path, body: typeof init?.body === "string" ? JSON.parse(init.body) : null });
        return Promise.resolve(json({ bom_line_id: "b4000000-0000-4000-8000-000000000001", node_id: PART, role_code: "MAIN", display_order: 1, display_label_fa: "اصلی ۱", net_qty: null, waste_source: "LINE", resolution: "UNRESOLVED", row_version: 1 }, 201));
      }
      return Promise.reject(new TypeError(`unrouted ${method} ${path}`));
    }),
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
});

const PERMS = new Set(["engineering.bom.read", "engineering.bom.manage"]);
const auth: AuthState = {
  status: "ready", me: null, permissions: PERMS, notice: null, bootError: null,
  can: (a) => PERMS.has(a), canAny: (as) => as.some((a) => PERMS.has(a)), rolesFor: () => new Set(),
  refresh: () => Promise.resolve(), logout: () => Promise.resolve(), requireStepUp: () => Promise.resolve(),
};
function wrap(children: ReactNode, qc = createQueryClient()) {
  return (
    <QueryClientProvider client={qc}>
      <AuthCtx.Provider value={auth}>{children}</AuthCtx.Provider>
    </QueryClientProvider>
  );
}

describe("BOM dialogs follow the nodes that arrive after they opened (DEC-152 UAT)", () => {
  it("NodeDialog: opened with no nodes, the parent becomes the product once the nodes load and «افزودن» enables", async () => {
    const user = userEvent.setup();
    const qc = createQueryClient();
    const onClose = vi.fn();
    const view = render(wrap(<NodeDialog base={BASE} nodes={[]} defaultParent={null} onClose={onClose} />, qc));
    expect(screen.getByTestId("node-submit")).toBeDisabled();
    expect(screen.getByTestId("node-submit-why")).toHaveTextContent("ساختار BOM هنوز بارگذاری نشده است");
    expect(screen.getByTestId("node-submit")).toHaveAttribute("aria-describedby", "node-submit-why");

    view.rerender(wrap(<NodeDialog base={BASE} nodes={NODES} defaultParent={null} onClose={onClose} />, qc));
    expect(screen.getByTestId("node-parent")).toHaveValue(PRODUCT);
    // the remaining reasons are named one at a time, never a silent disabled button
    expect(screen.getByTestId("node-submit-why")).toHaveTextContent("نام را وارد کنید");
    await user.type(screen.getByTestId("node-name"), "قطعه نو");
    expect(screen.getByTestId("node-submit-why")).toHaveTextContent("واحد را انتخاب کنید");
    await waitFor(() => { expect(screen.getByTestId("node-uom")).toContainHTML("PIECE"); });
    await user.selectOptions(screen.getByTestId("node-uom"), "PIECE");
    expect(screen.queryByTestId("node-submit-why")).toBeNull();
    expect(screen.getByTestId("node-submit")).toBeEnabled();
    await user.click(screen.getByTestId("node-submit"));
    await waitFor(() => { expect(onClose).toHaveBeenCalled(); });
    expect(posts[0]?.body).toMatchObject({ parent_node_id: PRODUCT, node_kind: "PART", name_fa: "قطعه نو", qty_uom: "PIECE" });
  });

  it("NodeDialog: a chosen parent that disappears from the list falls back to a valid one", () => {
    const qc = createQueryClient();
    const asm = node("b3000000-0000-4000-8000-000000000003", "ASSEMBLY", "مجموعه ساختگی", PRODUCT);
    const view = render(wrap(<NodeDialog base={BASE} nodes={[...NODES, asm]} defaultParent={asm.bom_node_id} onClose={() => undefined} />, qc));
    expect(screen.getByTestId("node-parent")).toHaveValue(asm.bom_node_id);
    view.rerender(wrap(<NodeDialog base={BASE} nodes={[]} defaultParent={asm.bom_node_id} onClose={() => undefined} />, qc));
    expect(screen.getByTestId("node-submit")).toBeDisabled();
    view.rerender(wrap(<NodeDialog base={BASE} nodes={NODES} defaultParent={asm.bom_node_id} onClose={() => undefined} />, qc));
    expect(screen.getByTestId("node-parent")).toHaveValue(PRODUCT);
  });

  it("LineDialog: opened with no nodes, the node becomes the first part once the nodes load and «افزودن ردیف» enables", async () => {
    const user = userEvent.setup();
    const qc = createQueryClient();
    const onClose = vi.fn();
    const view = render(wrap(<LineDialog base={BASE} version={5} nodes={[]} roles={ROLES} line={null} defaultNode={null} onClose={onClose} />, qc));
    expect(screen.getByTestId("line-submit")).toBeDisabled();
    expect(screen.getByTestId("line-submit-why")).toHaveTextContent("ساختار BOM هنوز بارگذاری نشده است");

    view.rerender(wrap(<LineDialog base={BASE} version={5} nodes={NODES} roles={ROLES} line={null} defaultNode={null} onClose={onClose} />, qc));
    expect(screen.getByTestId("line-node")).toHaveValue(PART);
    expect(screen.queryByTestId("line-submit-why")).toBeNull();
    expect(screen.getByTestId("line-submit")).toBeEnabled();
    await user.click(screen.getByTestId("line-submit"));
    await waitFor(() => { expect(onClose).toHaveBeenCalled(); });
    expect(posts[0]?.body).toMatchObject({ node_id: PART, role_code: "MAIN" });
  });

  it("LineDialog: roles that arrive late are picked up as well", () => {
    const qc = createQueryClient();
    const view = render(wrap(<LineDialog base={BASE} version={5} nodes={NODES} roles={[]} line={null} defaultNode={null} onClose={() => undefined} />, qc));
    expect(screen.getByTestId("line-submit")).toBeDisabled();
    expect(screen.getByTestId("line-submit-why")).toHaveTextContent("نقش‌های ماده");
    view.rerender(wrap(<LineDialog base={BASE} version={5} nodes={NODES} roles={ROLES} line={null} defaultNode={null} onClose={() => undefined} />, qc));
    expect(screen.getByTestId("line-role")).toHaveValue("MAIN");
    expect(screen.getByTestId("line-submit")).toBeEnabled();
  });
});
