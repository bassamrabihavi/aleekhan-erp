// @vitest-environment node
// PHASE_11 / 11.8: the labels of a status in a form layout (backend params/form_fields.py) are those of the pages.
import { readFileSync } from "node:fs";

import { expect, it } from "vitest";

import { MASTER_STATUS, ORDER_STATUS, PARTY_STATUS, SERIAL_STATUS } from "./lib/labels02";

it("a status has one Persian label in the pages and in the layouts", () => {
  const src = readFileSync(new URL("../../backend/platform_core/params/form_fields.py", import.meta.url), "utf8");
  for (const [name, pages] of Object.entries({ PARTY_STATUS, MASTER_STATUS, ORDER_STATUS, SERIAL_STATUS })) {
    const from = src.slice(src.indexOf(`\n${name}: Final`));
    const server = [...from.slice(0, from.indexOf("}")).matchAll(/"([A-Z_]+)": "([^"]+)"/g)].map((m) => [m[1] ?? "", m[2] ?? ""] as const);
    expect(server.length).toBeGreaterThan(1);
    // the later states of a serial have no label in the pages yet
    const known = server.filter(([k]) => k in pages);
    expect(server.filter(([k]) => !(k in pages)).map(([k]) => k)).toEqual(name === "SERIAL_STATUS" ? ["IN_PRODUCTION", "PARTIALLY_DELIVERED", "DELIVERED", "CLOSED"] : []);
    expect(known).toEqual(known.map(([k]) => [k, pages[k]?.label]));
  }
});
