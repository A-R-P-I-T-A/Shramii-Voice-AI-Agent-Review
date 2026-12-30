// is running? http://127.0.0.1:8792/
// Run only against the local demo. Creates one synthetic visit.
const { chromium } = require("playwright"),
  assert = require("node:assert/strict");
(async () => {
  require("node:fs").mkdirSync("../work", { recursive: true });
  const browser = await chromium.launch({
    channel: process.env.CHROME_CHANNEL || "msedge",
    headless: false,
    slowMo: 130,
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 1400, height: 940 },
    });
    page.setDefaultTimeout(7500);
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const go = async (hash) => {
      const publicView = /^(customer|book|track|visits)/.test(hash);
      await page.goto(base + (publicView ? "/" : "/admin") + "#" + hash);
      await page.waitForSelector("h1");
    };
    const click = (name) =>
      page.getByRole("button", { name, exact: true }).click();
    const expect = (text) =>
      page.getByText(text, { exact: true }).first().waitFor();
    const shot = (name) =>
      page.screenshot({ path: "../work/" + name + ".png" });
    const base = "http://127.0.0.1:8792";
    const other = await browser.newContext();
    const post = (path, data) =>
      other.request.post(base + path, { headers: { Origin: base }, data });
    assert.equal((await other.request.get(base + "/admin/api")).status(), 401);
    assert.equal((await post("/api", { op: "campaign" })).status(), 403);
    assert.equal(
      (
        await post("/admin/login", {
          email: "other@example.org",
          password: "invalid",
        })
      ).status(),
      401,
    );
    await go("overview");
    await expect("Admin sign in");
    const env = require("node:fs").readFileSync(".env", "utf8");
    const email = env.match(/^ADMIN_EMAIL=['"]?([^'"\r\n]+)/m)[1];
    const password = require("node:fs")
      .readFileSync(".local/admin-password.txt", "utf8")
      .trim();
    assert.equal(
      (
        await post("/admin/login", { email: "other@example.org", password })
      ).status(),
      401,
    );
    await page.fill("[name=email]", email);
    await page.fill("[name=password]", password);
    await click("Sign in");
    console.log("PASS private admin sign-in and restricted actions");
    await expect("Dispatch overview");
    await shot("overview");
    await go("customer");
    await expect("What needs fixing?");
    await shot("customer");
    await go("book/AC");
    await expect("Visit details");
    for (const [key, value] of Object.entries({
      name: "Demo Asha",
      address: "24 Sample Road",
      problem: "AC leaking",
      landmark: "Fire Station",
    }))
      await page.fill("[name=" + key + "]", value);
    await click("Review booking →");
    await click("Continue");
    await expect("Your repair");
    const cid = page.url().split("/").pop();
    await click("1 · Confirm");
    await expect("Confirmed");
    console.log("PASS customer booking and confirmation", cid);
    const hidden = await (await other.request.get(base + "/api")).json();
    assert.deepEqual(hidden.jobs, []);
    assert.deepEqual(hidden.history, {});
    assert.equal(
      (
        await post("/api", { op: "reply", customer: Number(cid), text: "2" })
      ).status(),
      403,
    );
    console.log("PASS independent visitor cannot read or cancel booking");
    await go("assistant/" + cid);
    await expect("AI call desk");
    await expect("Confirmed");
    const data = await (
      await page.request.get("http://127.0.0.1:8792/admin/api")
    ).json();
    const j = data.jobs.find((j) => j.customer == cid);
    assert.equal(j.status, "confirmed");
    console.log("PASS operations schedule and matching technician", j.tech);
    await go("field/" + j.tech);
    await expect("My service route");
    await page.locator('[data-act=next][data-id="' + cid + '"]').click();
    const next = page.locator('[data-act=next][data-id="' + cid + '"]');
    await next.filter({ hasText: "En route" }).waitFor();
    await shot("technician");
    await go("track/" + cid);
    await expect("Your repair");
    const tracked = page.locator(".steps li.done");
    assert.equal(await tracked.count(), 2);
    await go("field/" + j.tech);
    for (const phase of ["En route", "Arrived", "Repairing", "Completed"]) {
      await next.filter({ hasText: phase }).click();
      if (phase === "Completed") {
        await page.fill("textarea[name=note]", "Replaced seal");
        await click("Continue");
        await next.waitFor({ state: "detached" });
      }
    }
    await go("track/" + cid);
    await page
      .locator(".steps li.done")
      .filter({ hasText: "Completed" })
      .waitFor();
    assert.equal(await tracked.count(), 6);
    await shot("completed");
    console.log("PASS all six technician stages and customer completion");
    await page.setViewportSize({ width: 390, height: 844 });
    for (const view of [
      "overview",
      "customer",
      "field/" + j.tech,
      "book",
      "support",
      "schedule",
      "analytics",
      "tests",
      "waiting",
      "team",
      "knowledge",
    ]) {
      console.log("Checking", view);
      await go(view);
      await page.waitForTimeout(120);
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        view + " overflows",
      );
    }
    await click("Sign out");
    await expect("Admin sign in");
    assert.equal((await page.request.get(base + "/admin/api")).status(), 401);
    assert.deepEqual(errors, []);
    console.log("PASS mobile layout and no runtime errors");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
