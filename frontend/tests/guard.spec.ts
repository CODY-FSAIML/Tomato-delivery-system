import { test, expect } from "@playwright/test";
test("fixture scope, replay and idempotency", async ({ request }) => {
  const headers = { Origin: "http://127.0.0.1:4180", "X-Demo": "1" };
  expect((await request.post("/_local/start")).status()).toBe(403);
  const session = await (
    await request.post("/_local/start", { headers })
  ).json();
  const customer = { Authorization: "Bearer " + session.customers[0].token };
  const create = () =>
    request.post("/api/orders", {
      headers: { ...customer, "Idempotency-Key": "stable" },
      data: { restaurant_id: session.restaurants[0].id, total: 100 },
    });
  const one = await create(),
    two = await create();
  expect([one.status(), two.status()]).toEqual([201, 200]);
  const { id } = await one.json();
  expect((await two.json()).id).toBe(id);
  const pay = (token: string) =>
    request.post("/_local/" + id, {
      headers: { ...headers, Authorization: "Bearer " + token },
    });
  expect((await pay(session.restaurants[0].token)).status()).toBe(403);
  expect((await pay(session.riders[1].token)).status()).toBe(403);
  expect((await pay(session.customers[0].token)).status()).toBe(200);
  expect((await pay(session.customers[0].token)).status()).toBe(409);
  expect(
    (
      await request.get("/api/orders/" + id, {
        headers: { Authorization: "Bearer expired" },
      })
    ).status(),
  ).toBe(401);
  expect((await request.get("/api/unknown")).status()).toBe(404);
  for (const path of ["/ready", "/health", "/openapi.json", "/docs"])
    expect((await request.get(path)).ok()).toBeTruthy();
});
test("disconnect resumes SSE with cursor", async ({ page }) => {
  let attempt = 0;
  let cursor = "";
  await page.route("**/track", async (route) => {
    attempt++;
    if (attempt === 1) {
      const order = await (
        await page.request.get(route.request().url().slice(0, -6), {
          headers: { Authorization: route.request().headers().authorization },
        })
      ).json();
      await route.fulfill({
        contentType: "text/event-stream",
        body: "id: 1\ndata: " + JSON.stringify(order) + "\n\n",
      });
    } else {
      cursor = route.request().headers()["last-event-id"];
      await route.continue();
    }
  });
  await page.goto("/demo");
  await page.getByRole("button", { name: "Add Hyderabadi biryani" }).click();
  await page.getByText("Create order", { exact: true }).click();
  await expect.poll(() => cursor).toBe("1");
  await page.getByText("Cancel order", { exact: true }).click();
  await expect(page.getByRole("heading", { name: "Cancelled" })).toBeVisible();
});
