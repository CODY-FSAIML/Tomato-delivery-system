import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
test("receipt, payment and rider replies use authorized data; tracking uses support", async ({
  page,
  request,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await page.goto("/demo");
  await click("Add Chicken & naan");
  await click("Increase Chicken & naan");
  await click("Increase Chicken & naan");
  const orderResponse = page.waitForResponse(
    (r) => r.url().endsWith("/api/orders") && r.status() === 201,
  );
  await click("Create order");
  const { id, total } = await (await orderResponse).json();
  expect(total).toBe(897);
  const other = await (
    await request.post("/_local/start", {
      headers: { Origin: "http://127.0.0.1:4180", "X-Demo": "1" },
    })
  ).json();
  const headers = { Authorization: "Bearer " + other.customers[0].token };
  expect((await request.get("/api/orders/" + id, { headers })).status()).toBe(
    403,
  );
  expect(
    (
      await request.post("/api/support/ask", {
        headers,
        data: { order_id: id, question: "what did i ordered" },
      })
    ).status(),
  ).toBe(403);
  const chat = page.getByRole("log");
  const input = page.getByLabel("Ask about this order");
  await input.fill("what did i ordered");
  await click("Send question");
  await expect(chat).toContainText("3 × Chicken & naan at ₹299 each");
  await expect(chat).toContainText("Total: ₹897");
  await click("How much was it?");
  await expect(chat).toContainText("Your order total is ₹897");
  await click("Did I pay?");
  await expect(chat).toContainText("No payment has been confirmed");
  await click("Simulate payment");
  await expect(page.getByText(/Paid · simulated/)).toBeVisible();
  await click("Did I pay?");
  await expect(chat).toContainText("payment of ₹897 was confirmed");
  await click("Is a rider assigned?");
  await expect(chat).toContainText("No rider has been assigned yet");
  await page.route(
    "**/api/support/ask",
    async (r) => {
      await new Promise((resolve) => setTimeout(resolve, 650));
      await r.fulfill({
        status: 429,
        headers: { "Retry-After": "1" },
        json: {},
      });
    },
    { times: 1 },
  );
  await click("What’s my ETA?");
  await expect(chat.getByRole("status")).toBeVisible();
  await expect(chat).toContainText("Rate limited");
  await click("Try again");
  await expect(chat).toContainText("A live ETA is not currently available");
  await expect(page.getByText(/deterministic_tool/)).toHaveCount(0);
  await input.fill("what did i ordered");
  await click("Send question");
  await expect(chat.locator(".reply").last()).toContainText("Chicken & naan");
  await page.locator(".chat").evaluate((el) => el.scrollIntoView());
  await page.screenshot({ path: ".qasupport.png" });
  const audit = await new AxeBuilder({ page }).include(".chat").analyze();
  expect(audit.violations.map((v) => v.id)).toEqual([]);
  await click("engineering");
  await expect(
    page.locator("code").filter({ hasText: "order_snapshot" }).first(),
  ).toBeVisible();
  await expect(
    page.locator("code").filter({ hasText: "deterministic_tool" }),
  ).toBeVisible();
});
