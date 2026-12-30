const { chromium } = require("playwright"),
  assert = require("node:assert/strict"),
  fs = require("node:fs");
(async () => {
  const b = await chromium.launch({
    channel: "msedge",
    headless: false,
    slowMo: 100,
  });
  try {
    const p = await b.newPage({ viewport: { width: 1280, height: 880 } });
    p.setDefaultTimeout(5000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    const base = "http://127.0.0.1:8792";
    await p.goto(base + "/#overview");
    await p.waitForSelector(".mosaic");
    await p.evaluate(() => document.fonts.ready);
    await p.screenshot({ path: "../work/new-home.png" });
    assert.equal(await p.locator("#region option").count(), 36);
    assert.equal(await p.inputValue("#region"), "Assam");
    await p.selectOption("#region", "Tamil Nadu");
    await p.fill("#search input", "fridge");
    await p.click(".result");
    assert.equal(await p.inputValue("[name=area]"), "Tamil Nadu");
    assert.equal(await p.inputValue("[name=appliance]"), "fridge");
    console.log("PASS search, area and service selection");
    await p.click(".signin");
    await p.waitForSelector("#login");
    await p.screenshot({ path: "../work/new-login.png" });
    for (const width of [360, 390, 768]) {
      await p.setViewportSize({ width, height: 840 });
      for (const path of ["/admin", "/", "/#book/AC", "/#visits"]) {
        await p.goto(base + path);
        await p.waitForSelector("h1");
        await p.waitForTimeout(160);
        assert(
          await p.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
          path + " at " + width,
        );
        if (path === "/" && width === 390)
          await p.screenshot({ path: "../work/new-mobile.png" });
      }
    }
    console.log("PASS mobile home, login, booking and visits");
    await p.goto(base + "/admin");
    const email = fs
      .readFileSync(".env", "utf8")
      .match(/^ADMIN_EMAIL=['"]?([^'"\r\n]+)/m)[1];
    await p.fill("[name=email]", email);
    await p.fill(
      "[name=password]",
      fs.readFileSync(".local/admin-password.txt", "utf8").trim(),
    );
    await p.click("#login button");
    await p.waitForSelector("aside");
    await p.click("[data-act=logout]");
    await p.waitForSelector("#login");
    assert.deepEqual(errors, []);
    console.log("PASS original admin and logout");
  } finally {
    await b.close();
  }
})();
