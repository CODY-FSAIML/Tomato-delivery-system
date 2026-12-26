import { expect, it, vi, afterEach } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { parser } from "../src/sse";
import { api, call, fail, record, traces } from "../src/api";
import { z } from "zod";
afterEach(() => vi.unstubAllGlobals());
it("parses split frames, comments, CRLF and location changes with shared IDs", () => {
  const read = vi.fn(),
    push = parser(read);
  for (const c of ": heartbeat\r\n\r\nid: 8\r\ndata: a\r\ndata: b\r\n\r\nid: 8\ndata: c\n\n")
    push(c);
  expect(read.mock.calls).toEqual([
    ["8", "a\nb"],
    ["8", "c"],
  ]);
});
it("keeps secrets out of trace records", () => {
  record("POST /api/orders/" + crypto.randomUUID(), 201, performance.now(), {
    token: "secret",
    headers: { Authorization: "secret" },
    status: "PLACED",
  });
  expect(traces[0].result).toBe('{"status":"PLACED"}');
  expect(traces[0].path).toContain(":id");
});
it.each([
  [401, "expired"],
  [403, "role"],
  [409, "changed"],
  [429, "12 seconds"],
  [503, "unavailable"],
] as const)("explains %i", (n, text) =>
  expect(fail(n, "12").message).toContain(text),
);
it("denies nonlocal mutations before fetch", async () => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  await expect(api.start()).rejects.toThrow(/local runner/);
  expect(fetch).not.toHaveBeenCalled();
});
it("does not retry or echo failed requests", async () => {
  const fetch = vi.fn(
    async () =>
      new Response("secret", { status: 429, headers: { "Retry-After": "42" } }),
  );
  vi.stubGlobal("fetch", fetch);
  await expect(call(z.string(), "/health")).rejects.toThrow("42 seconds");
  expect(fetch).toHaveBeenCalledTimes(1);
});
it("renders filtered menu and empty bag", async () => {
  vi.stubGlobal("location", { search: "?category=0" });
  const { Shop } = await import("../src/Shop");
  const html = renderToStaticMarkup(<Shop checkout={() => {}} busy={false} />);
  expect(html).toContain("Add Hyderabadi biryani");
  expect(html).not.toContain("Add Butter chicken");
  expect(html).toContain("Your bag");
});
