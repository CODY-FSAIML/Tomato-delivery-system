import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
const packaged=process.env.TEST_PACKAGED==="1"
if(packaged)test.afterEach(async({page})=>{
 await page.request.post('/demo-api/end',{headers:{Origin:'http://127.0.0.1:4195','X-Demo':'1'},data:{}})
})
for (const width of [1440, 390])
  test("delivery " + width, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text().slice(0, 100));
    });
    page.on("response", (r) => {
      if (r.status() >= 400) console.log(r.status(), new URL(r.url()).pathname);
    });
    await page.setViewportSize({ width, height: 900 });
    const click = (name: string) =>
      page.getByRole("button", { name, exact: true }).click();
    const shot = async (name: string) => {
      await page.waitForTimeout(420);
      await page.screenshot({
        path: (packaged?"test-results/screens/":"../docs/screens/") + name + "-" + width + ".jpg",
        quality: 82,
      });
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(width);
      const { violations } = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
        .analyze();
      expect(
        violations.map((v) => [v.id, v.nodes[0].target]),
        name,
      ).toEqual([]);
    };
    await page.goto("/");
    await shot("home");
    await page.getByText("Launch interactive demo").click();
    await page.getByText("Choose dishes and create your order").waitFor();
    await shot("customer");
    await click("Add Hyderabadi biryani");
    await shot("checkout")
    await click("Create order");
    if(packaged){
      await expect(page.getByText(/Connected/)).toBeVisible()
      await page.reload()
      await expect(page.getByText(/Connected/)).toBeVisible()
    }
    await click("Simulate payment");
    await click("Switch to restaurant");
    await click("Accept order");
    await shot("restaurant");
    await click("Mark ready");
    await page.getByRole("button", { name: /Switch to rider [12]/i }).click();
    await shot("rider");
    await click("Accept offer");
    await click("Confirm pickup");
    await click("Move rider");
    await click("Customer tracking");
    await click("Where is my order?");
    await expect(
      page.getByText(/Your order status is picked up/),
    ).toBeVisible();
    await expect(page.getByText(/deterministic_tool/)).toHaveCount(0);
    await page.evaluate(() => window.scrollTo(0, 0));
    await expect(page.getByText(/min .*estimated/)).toBeVisible();
    await shot("tracking");
    await page.getByRole("button", { name: /Switch to rider [12]/i }).click();
    await click("Confirm delivery");
    await expect(
      page.getByRole("heading", { name: "Delivered" }),
    ).toBeVisible();
    await click("customer")
    await expect(page.getByRole("heading", {name:"Delivered"})).toBeVisible()
    await shot("delivered")
    await click("engineering");
    await page.getByText("Request inspector").waitFor();
    await expect(
      page.locator("code").filter({ hasText: "deterministic_tool" }),
    ).toBeVisible();
    await shot("engineering");
    expect(errors).toEqual([]);
  });
test("responsive landing and roles", async ({ page }) => {
  for (const width of [360, 390, 768, 1024, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    for (const path of [
      "/",
      "/customer",
      "/restaurant",
      "/rider",
      "/engineering",
    ]) {
      await page.goto(path);
      await page.waitForSelector("h2,h3");
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
        path + width,
      ).toBeLessThanOrEqual(width);
      expect(
        await page.evaluate(
          () =>
            Array.from(document.images).filter(
              (i) => i.complete && !i.naturalWidth,
            ).length,
        ),
      ).toBe(0);
    }
  }
});
