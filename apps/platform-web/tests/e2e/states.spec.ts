import { expect, test } from "@playwright/test";
import { API_PORT, WEB, connect, watchConsole } from "./helpers";

let scratch = "";

test.describe("empty, error and recovery states", () => {
  test.beforeAll(async ({ request, baseURL }) => {
    // A throwaway project for tests that change gameplay, so the showcase projects stay as seeded.
    await connect(request);
    const created = await request.post("/api/q/projects", {
      headers: { ...WEB, Origin: baseURL as string, "Idempotency-Key": `e2e-scratch-${Date.now()}` },
      data: { template_id: "forest-survival", name: "States scratch" },
    });
    expect(created.status()).toBe(201);
    scratch = (await created.json()).id;
  });

  test("unknown project, game and page explain themselves and offer a way back", async ({ page }) => {
    await page.goto("/projects/p-000000000000");
    await expect(page.getByRole("heading", { name: "This project doesn't exist" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Open another project" })).toBeVisible();
    await page.goto("/games/r-000000000000000000000000");
    await expect(page.getByRole("heading", { name: "This game isn't on this computer" })).toBeVisible();
    const missing = await page.goto("/no-such-page");
    expect(missing?.status()).toBe(404);
    await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  });

  test("search with no results can be reset", async ({ page }) => {
    await page.goto("/discover");
    await page.getByLabel("Search games").fill("zzzz-no-such-game");
    await expect(page.getByRole("heading", { name: "No games match these filters" })).toBeVisible();
    await page.getByRole("button", { name: "Reset search and filters" }).click();
    await expect(page.getByLabel("Search games")).toHaveValue("");
    await expect(page.locator("article.card").first()).toBeVisible();
    await page.goto("/projects");
    await page.getByLabel("Search projects", { exact: true }).fill("zzzz-no-such-project");
    await expect(page.getByRole("heading", { name: "No projects match" })).toBeVisible();
    await page.getByRole("button", { name: "Clear search" }).click();
    await expect(page.locator("article.card").first()).toBeVisible();
  });

  test("the old Create address goes to New game", async ({ page }) => {
    await page.goto("/create");
    await page.waitForURL(/\/new$/);
    await expect(page.getByRole("heading", { name: "New game", level: 1 })).toBeVisible();
  });

  test("losing the local API shows a retry that recovers", async ({ page }) => {
    await page.route("**/api/q/projects?*", (route) => route.abort("connectionrefused"));
    await page.goto("/projects");
    const over = page.getByRole("alert", { name: "Can't reach the Kiln service" });
    await expect(over).toBeVisible();
    await expect(over).toHaveAttribute("data-scene", "offline");                  // a picture, a plain title, one action
    await expect(over.getByRole("button")).toHaveCount(1);
    await page.unroute("**/api/q/projects?*");
    await over.getByRole("button", { name: "Try again" }).click();
    await expect(page.locator("article.card").first()).toBeVisible();
  });

  test("project management: duplicate, rename and delete with confirmation", async ({ page }) => {
    const problems = watchConsole(page);
    await page.goto("/projects");
    const source = page.locator("article.card", { hasText: "Afterlight" }).first();
    await source.getByRole("button", { name: /^More actions for/ }).click();
    await page.getByRole("menuitem", { name: "Duplicate" }).click();
    const copy = page.locator("article.card", { hasText: "Afterlight copy" });
    await expect(copy).toBeVisible();
    await copy.getByRole("button", { name: /^More actions for/ }).click();
    await page.getByRole("menuitem", { name: "Rename" }).click();
    const rename = page.getByRole("dialog", { name: "Rename project" });
    await rename.getByLabel("Project name").fill("Scratch project");
    await rename.getByRole("button", { name: "Save name" }).click();
    const renamed = page.locator("article.card", { hasText: "Scratch project" });
    await expect(renamed).toBeVisible();
    const more = renamed.getByRole("button", { name: /^More actions for/ });
    await more.click();
    await page.getByRole("menuitem", { name: "Delete" }).click();
    const confirm = page.getByRole("dialog", { name: "Delete Scratch project?" });
    await confirm.getByRole("button", { name: "Cancel" }).click();              // cancelling keeps the project
    await expect(renamed).toBeVisible();
    await more.click();
    await page.getByRole("menuitem", { name: "Delete" }).click();
    await page.getByRole("dialog", { name: "Delete Scratch project?" }).getByRole("button", { name: "Delete project" }).click();
    await expect(renamed).toHaveCount(0);
    expect(problems).toEqual([]);
  });

  test("gameplay rules: invalid references are refused, valid rules save and can be undone", async ({ page }) => {
    await page.goto(`/projects/${scratch}/gameplay`);
    const rules = page.locator("section[aria-labelledby='rules-title']");
    await expect(rules.getByRole("heading", { name: "Rules", level: 2 })).toBeVisible();
    const before = await rules.getByRole("listitem").count();
    await page.getByLabel("Message").fill("Night is coming.");
    await page.getByRole("button", { name: "Add rule" }).click();
    await expect(page.getByText("show “Night is coming.”")).toBeVisible();
    await expect(rules.getByRole("listitem")).toHaveCount(before + 1);
    // Disabling a module something depends on is refused with the reason, and nothing changes.
    const inventory = page.locator("article", { has: page.getByRole("heading", { name: "Inventory", exact: true }) });
    await inventory.getByRole("button", { name: "Disable" }).click();
    await page.getByRole("dialog", { name: "Disable Inventory?" }).getByRole("button", { name: "Disable module" }).click();
    await expect(page.getByText("The last change was not saved")).toBeVisible();
    await expect(inventory.getByText("Enabled", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Undo last change" }).click();
    await expect(page.getByText("show “Night is coming.”")).toHaveCount(0);
  });

  test("gameplay: a timer rule that ends the game as lost can be added (rules v2)", async ({ page }) => {
    await page.goto(`/projects/${scratch}/gameplay`);
    const rules = page.locator("section[aria-labelledby='rules-title']");
    await rules.getByLabel("When").selectOption("timer.completed");
    await rules.getByLabel("After seconds").fill("300");
    await rules.getByLabel("After seconds").press("Enter");
    await rules.getByLabel("Then").selectOption("fail_session");
    await expect(rules.getByRole("button", { name: "Add rule" })).toBeDisabled();       // a loss needs its words
    await rules.getByLabel("What the player is told").fill("The storm caught you.");
    await rules.getByRole("button", { name: "Add rule" }).click();
    await expect(rules.getByText("When a timer runs out after 300 s: the player loses: “The storm caught you.”", { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "Undo last change" }).click();
    await expect(rules.getByText("The storm caught you.", { exact: false })).toHaveCount(0);
  });

  test("gameplay: a time limit and a tool lock can be authored, and undone", async ({ page }) => {
    await page.goto(`/projects/${scratch}/gameplay`);
    // Time limit (3.5): set to 37 minutes, saved as a revision, still there after a reload.
    const time = page.locator("section[aria-labelledby='time-title']");
    const timed = time.getByLabel("This game has a time limit");
    const wasTimed = await timed.isChecked();
    if (!wasTimed) await timed.check();
    await time.getByLabel("Minutes").fill("37");
    await time.getByLabel("Minutes").press("Enter");
    await time.getByRole("button", { name: "Save time limit" }).click();
    await expect(time.getByRole("button", { name: "Save time limit" })).toBeDisabled();
    await page.reload();
    await expect(page.locator("section[aria-labelledby='time-title']").getByLabel("Minutes")).toHaveValue("37");
    // A lock on a cache: the first loot cache now needs a tool.
    const things = page.locator("section[aria-labelledby='things-title']");
    const thing = things.getByLabel("Thing");
    const cache = await thing.locator("option", { hasText: "crate or cache" }).first().getAttribute("value");
    await thing.selectOption(cache as string);
    const tool = things.getByLabel("Needs a tool");
    const choice = await tool.locator("option").nth(1).getAttribute("value");
    await tool.selectOption(choice as string);
    await things.getByRole("button", { name: `Save ${cache}` }).click();
    await expect(things.getByRole("button", { name: `Save ${cache}` })).toBeDisabled();
    await expect(tool).toHaveValue(choice as string);
    // Undo takes the lock off again, then the time limit.
    await page.getByRole("button", { name: "Undo last change" }).click();
    await expect(tool).toHaveValue("");
    await page.getByRole("button", { name: "Undo last change" }).click();
    await expect(page.locator("section[aria-labelledby='time-title']").getByLabel("This game has a time limit")).toBeChecked({ checked: wasTimed });
  });

  test("settings persist across reloads and reset on confirmation", async ({ page }) => {
    await page.goto("/settings");
    await page.getByLabel("Reduced motion").selectOption("on");
    await expect(page.locator("html")).toHaveAttribute("data-motion", "reduce");
    await page.reload();
    await expect(page.getByLabel("Reduced motion")).toHaveValue("on");
    await expect(page.locator("html")).toHaveAttribute("data-motion", "reduce");
    await page.getByRole("button", { name: "Reset to defaults" }).click();
    await page.getByRole("dialog", { name: "Reset every option?" }).getByRole("button", { name: "Reset options" }).click();
    await expect(page.getByLabel("Reduced motion")).toHaveValue("system");
    await expect(page.locator("html")).not.toHaveAttribute("data-motion", "reduce");
    await page.getByRole("tab", { name: "Storage and data" }).click();
    await expect(page.getByText(/loopback only/i)).toBeVisible();
  });

  test("keyboard: dialogs trap focus, Escape closes them and focus returns", async ({ page }) => {
    await page.goto(`/projects/${scratch}`);
    const trigger = page.getByRole("button", { name: "Shortcuts" });
    await trigger.focus();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", { name: "Keyboard shortcuts" });
    await expect(dialog).toBeVisible();
    for (let i = 0; i < 12; i++) await page.keyboard.press("Tab");
    expect(await page.evaluate(() => document.activeElement?.closest("dialog") !== null)).toBe(true);
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(trigger).toBeFocused();
  });
});

test.describe("local security boundary", () => {
  test("the browser never receives the API token", async ({ page }) => {
    const token = process.env.QUANTA_E2E_TOKEN as string;
    expect(token.length).toBeGreaterThanOrEqual(32);
    const bodies: string[] = [];
    page.on("response", async (response) => {
      const type = response.headers()["content-type"] ?? "";
      if (/javascript|html|json|text/.test(type)) bodies.push(await response.text().catch(() => ""));
    });
    for (const path of ["/", "/new", "/new/review", "/projects", "/projects/afterlight/game", "/settings"]) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
    }
    expect(bodies.length).toBeGreaterThan(10);
    expect(bodies.some((b) => b.includes(token))).toBe(false);
    const stored = await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }, document.cookie]));
    expect(stored).not.toContain(token);
  });

  test("pages are served with a per-request script nonce, not 'unsafe-inline' scripts", async ({ page }) => {
    const problems = watchConsole(page);
    const first = await page.goto("/projects");
    const csp = first?.headers()["content-security-policy"] ?? "";
    const scripts = csp.split(";").map((d) => d.trim()).find((d) => d.startsWith("script-src")) ?? "";
    expect(scripts).toMatch(/'nonce-[A-Za-z0-9+/=]+'/);
    expect(scripts).toContain("'strict-dynamic'");
    expect(scripts).not.toContain("'unsafe-inline'");
    await expect(page.getByRole("heading", { name: "Projects" }).first()).toBeVisible();      // the app still runs under it
    const second = await page.goto("/projects");
    expect(second?.headers()["content-security-policy"]).not.toBe(csp);                       // a fresh nonce each time
    expect(problems).toEqual([]);
  });

  test("the relay refuses callers without the session, cross-site and unmarked requests", async ({ request, baseURL }) => {
    // No session cookie (no page was loaded in this context): refused first, whatever else the request carries.
    const noSession = await request.get("/api/q/projects", { headers: WEB });
    expect(noSession.status()).toBe(403);
    expect((await noSession.json()).code).toBe("forbidden.session");
    await connect(request);
    expect((await request.get("/api/q/projects", { headers: WEB })).status()).toBe(200);    // with both: answered
    const unmarkedRead = await request.get("/api/q/projects");
    expect(unmarkedRead.status()).toBe(403);
    expect((await unmarkedRead.json()).code).toBe("forbidden.origin");
    const body = { data: { template_id: "forest-survival" } };
    const unmarked = await request.post("/api/q/projects", { ...body, headers: { Origin: baseURL as string } });
    expect(unmarked.status()).toBe(403);
    const foreign = await request.post("/api/q/projects", { ...body, headers: { "X-Quanta-Client": "web", Origin: "http://evil.example" } });
    expect(foreign.status()).toBe(403);
    expect((await foreign.json()).code).toBe("forbidden.origin");
    const crossSiteRead = await request.get("/api/q/projects", { headers: { ...WEB, "Sec-Fetch-Site": "cross-site" } });
    expect(crossSiteRead.status()).toBe(403);
    const traversal = await request.get("/api/q/projects/..%2F..%2Fhealth", { headers: WEB });
    expect([400, 404]).toContain(traversal.status());
  });

  test("the API itself rejects callers without the token or with a foreign origin", async ({ request }) => {
    const api = `http://127.0.0.1:${API_PORT}`;
    expect((await request.get(`${api}/health`)).status()).toBe(200);
    expect((await request.get(`${api}/projects`)).status()).toBe(401);
    expect((await request.get(`${api}/projects`, { headers: { Authorization: "Bearer " + "0".repeat(64) } })).status()).toBe(401);
    const foreign = await request.get(`${api}/projects`, { headers: { Authorization: `Bearer ${process.env.QUANTA_E2E_TOKEN}`, Origin: "http://evil.example" } });
    expect(foreign.status()).toBe(403);
  });

  test("security headers are set and the page cannot be framed", async ({ request }) => {
    const response = await request.get("/projects");
    const headers = response.headers();
    expect(headers["x-frame-options"]).toBe("DENY");
    expect(headers["x-content-type-options"]).toBe("nosniff");
    expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
    expect(headers["x-powered-by"]).toBeUndefined();
  });
});
