// States of a PHASE_07 page that only the page itself has (REV-2161, REV-2162; 07.5 rework 7): a message about a record, the
// lost connection, a read that failed, the history that the person opened. Each is brought about the way it happens to a
// person, and stays on the page while the harness measures. Nothing here touches boxes, scoring or the limit. All off in the
// gate run.
//
// The answer to the write is given by the browser, not by the server: so all four widths are measured with the same data.
// What the page does with the answer (dialog closes, lists are read again, message) is its own code.
import { expect, type Page, type Route } from "@playwright/test";

export const MESSAGES = ["saved", "offline", "notsaved", "notsaved-offline", "history"] as const;
export const FAILS = ["main", "parts", "all"] as const;
export type Message = (typeof MESSAGES)[number];
export type Fail = (typeof FAILS)[number];

/** The reads of each page: the one it is built on, and all others of it. */
const READS: Record<string, { main: RegExp; parts: RegExp }> = {
  "22": { main: /\/production\/line-board/, parts: /\/production\/(?!line-board)|\/maintenance\// },
  "23": { main: /\/production\/terminal\/my-work/, parts: /\/production\/(?!terminal\/my-work)|\/maintenance\// },
  "28": { main: /\/production\/(shifts\/[^/]+\/(presence|operator-performance)|line-board)/, parts: /\/production\/(?!shifts|line-board)|\/maintenance\// },
  "48": { main: /\/production\/public-board/, parts: /\/production\/public-board/ },
  "51": { main: /\/maintenance\/machines/, parts: /\/maintenance\/(?!machines)|\/resources\// },
};
export const isPage7 = (page: string): boolean => page in READS;

/** [simulated] The chosen reads of the page are answered with 500. */
export async function failReads(p: Page, page: string, fail: Fail): Promise<void> {
  const r = READS[page];
  if (!r) return;
  const hit = (u: URL) => u.pathname.startsWith("/api/") && ((fail !== "parts" && r.main.test(u.pathname)) || (fail !== "main" && r.parts.test(u.pathname)));
  await p.route(hit, (route) => route.request().method() === "GET"
    ? route.fulfill({ status: 500, contentType: "application/problem+json", json: { type: "about:blank", title: "Internal error", status: 500, code: "INTERNAL", message_fa: "خطای ساختگی سرور", request_id: "00000000-0000-0000-0000-000000000000" } })
    : route.fallback());
}

const first = async (p: Page, path: string): Promise<unknown> => p.evaluate(async (at) => ((await (await fetch(at)).json()) as { items: unknown[] }).items[0], path);

/** One write of the page up to its last button; returns what the server would answer. */
async function fill(p: Page, page: string): Promise<unknown> {
  if (page === "23") {
    if (await p.getByTestId("do-output").isEnabled()) {
      await p.getByTestId("do-output").click();
      await p.getByTestId("pieces").fill("1");
      return { transaction_id: "5a1e0000-0000-4000-8000-000000000000", entries: [], batch_operation: {} };
    }
    await p.getByTestId("do-start").click(); // the work that is shown is paused: it goes on
    return await first(p, "/api/v1/production/activities?state=PAUSED");
  }
  if (page === "28") {
    await p.getByTestId("target-open").click();
    await p.getByTestId("target-minutes").fill("840");
    await p.getByTestId("target-reason").fill("دلیل ساختگی آزمون");
    return await first(p, "/api/v1/production/shifts");
  }
  await p.getByTestId("downtime-new").click();
  await p.getByTestId("dt-machine").selectOption({ index: 1 });
  await p.getByTestId("dt-reason").fill("خرابی ساختگی");
  await p.getByTestId("dt-start").fill("2026-01-01T08:00");
  return await first(p, "/api/v1/maintenance/downtimes");
}

/** Brings the message onto the loaded page. Pages 22 and 48 record nothing, so they have the connection only. */
export async function showMessage(p: Page, page: string, message: Message): Promise<void> {
  if (!isPage7(page)) return;
  if (message === "history") {
    if (await p.getByTestId("events-all").count()) {
      await p.getByTestId("events-all").click();
      await expect(p.getByTestId("events-box")).toBeVisible();
    }
    return;
  }
  const writes = page !== "22" && page !== "48";
  if (writes && message !== "offline") {
    const answer = await fill(p, page);
    const reply = async (route: Route) => {
      if (route.request().method() === "GET") return route.fallback();
      return message === "saved" ? route.fulfill({ status: 200, json: answer }) : route.abort("connectionreset");
    };
    const api = (u: URL) => u.pathname.startsWith("/api/v1/production/") || u.pathname.startsWith("/api/v1/maintenance/");
    await p.route(api, reply);
    await p.getByTestId(page === "51" ? "dt-submit" : "step-go").click();
    if (message !== "saved") {
      await expect(p.getByTestId("not-saved")).toBeVisible();
      await p.keyboard.press("Escape");
    }
    await expect(p.getByRole("dialog")).toHaveCount(0);
    await expect(p.getByTestId("message-bar").getByTestId(message === "saved" ? "saved" : "not-saved")).toBeVisible();
    await p.waitForLoadState("networkidle");
    await p.unroute(api, reply);
  }
  if (message === "offline" || message === "notsaved-offline") {
    await p.context().setOffline(true);
    await expect(p.getByTestId("offline-strip")).toBeVisible();
  }
}

/** Back to an ordinary page before the next load. An answer that is still unknown lives on in the tab, so it is dropped. */
export async function endMessage(p: Page): Promise<void> {
  await p.context().setOffline(false);
  await p.unrouteAll({ behavior: "ignoreErrors" });
  if ((await p.getByTestId("message-bar").getByTestId("not-saved").count()) > 0) {
    await p.getByTestId("abandon").click();
    await expect(p.getByTestId("not-saved")).toHaveCount(0);
  }
}
