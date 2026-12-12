import { expect, test } from "@playwright/test";
import { API_PORT, watchConsole } from "./helpers";

let scratch = "";

test.describe("empty, error and recovery states", () => {
  test.beforeAll(async ({ request, baseURL }) => {
    // A throwaway project for tests that change gameplay, so the showcase projects stay as seeded.
    const created = await request.post("/api/q/projects", {
      headers: { "X-Quanta-Client": "web", Origin: baseURL as string, "Idempotency-Key": `e2e-scratch-${Date.now()}` },
      data: { template_id: "forest-survival", name: "States scratch" },
    });
    expect(created.status()).toBe(201);
    scratch = (await created.json()).id;
  });

  test("unknown project, game and page explain themselves and offer a way back", async ({ page }) => {
    await page.goto("/projects/p-000000000000");
    await expect(page.getByRole("heading", { name: "This project doesn't exist" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Back to projects" })).toBeVisible();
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

  test("an unsupported-only description asks for an explicit choice instead of guessing", async ({ page }) => {
    await page.goto("/create");
    await page.getByLabel("Describe your game").fill("a multiplayer racing game with cars");
    await page.getByRole("button", { name: "Interpret description" }).click();
    await expect(page.getByText(/isn't supported yet/).first()).toBeVisible();
    await expect(page.getByRole("group", { name: /Choose a/ }).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Create blueprint" })).toHaveCount(0);   // nothing can be created until a choice is made
    await page.getByLabel("Describe your game").fill("");
  });

  test("losing the local API shows a retry that recovers without losing typed text", async ({ page }) => {
    await page.goto("/create");
    await page.getByLabel("Describe your game").fill("an island exploration game");
    await page.route("**/api/q/**", (route) => route.abort("connectionrefused"));
    await page.getByRole("button", { name: "Interpret description" }).click();
    await expect(page.getByText("That didn't work")).toBeVisible();
    await expect(page.getByText(/Quanta is not reachable/)).toBeVisible();
    await expect(page.getByLabel("Describe your game")).toHaveValue("an island exploration game");
    await page.unroute("**/api/q/**");
    await page.getByRole("button", { name: "Retry" }).click();
    await expect(page.getByText("matched “island”")).toBeVisible();
    await page.getByLabel("Describe your game").fill("");

    await page.route("**/api/q/projects", (route) => route.abort("connectionrefused"));
    await page.goto("/projects");
    await expect(page.getByText("This could not be loaded")).toBeVisible();
    await page.unroute("**/api/q/projects");
    await page.getByRole("button", { name: "Retry" }).click();
    await expect(page.locator("article.card").first()).toBeVisible();
  });

  test("project management: duplicate, rename and delete with confirmation", async ({ page }) => {
    const problems = watchConsole(page);
    await page.goto("/projects");
    const source = page.locator("article.card", { hasText: "Afterlight" }).first();
    await source.getByRole("button", { name: "Duplicate" }).click();
    const copy = page.locator("article.card", { hasText: "Afterlight copy" });
    await expect(copy).toBeVisible();
    await copy.getByRole("button", { name: "Rename" }).click();
    const rename = page.getByRole("dialog", { name: "Rename project" });
    await rename.getByLabel("Project name").fill("Scratch project");
    await rename.getByRole("button", { name: "Save name" }).click();
    const renamed = page.locator("article.card", { hasText: "Scratch project" });
    await expect(renamed).toBeVisible();
    await renamed.getByRole("button", { name: "Delete" }).click();
    const confirm = page.getByRole("dialog", { name: /Delete “Scratch project”/ });
    await confirm.getByRole("button", { name: "Cancel" }).click();              // cancelling keeps the project
    await expect(renamed).toBeVisible();
    await renamed.getByRole("button", { name: "Delete" }).click();
    await page.getByRole("dialog", { name: /Delete “Scratch project”/ }).getByRole("button", { name: "Delete project" }).click();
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

  test("settings persist across reloads and reset on confirmation", async ({ page }) => {
    await page.goto("/settings");
    await page.getByLabel("Reduced motion").selectOption("on");
    await expect(page.locator("html")).toHaveAttribute("data-motion", "reduce");
    await page.reload();
    await expect(page.getByLabel("Reduced motion")).toHaveValue("on");
    await expect(page.locator("html")).toHaveAttribute("data-motion", "reduce");
    await page.getByRole("button", { name: "Reset to defaults" }).click();
    await page.getByRole("dialog", { name: "Reset preferences?" }).getByRole("button", { name: "Reset preferences" }).click();
    await expect(page.getByLabel("Reduced motion")).toHaveValue("system");
    await expect(page.locator("html")).not.toHaveAttribute("data-motion", "reduce");
    await expect(page.getByText(/loopback only/i)).toBeVisible();
  });

  test("keyboard: dialogs trap focus, Escape closes them and focus returns", async ({ page }) => {
    await page.goto(`/projects/${scratch}`);
    const trigger = page.getByRole("button", { name: "Game Director" });
    await trigger.focus();
    await page.keyboard.press("Enter");
    const drawer = page.getByRole("dialog", { name: "Game Director" });
    await expect(drawer).toBeVisible();
    for (let i = 0; i < 12; i++) await page.keyboard.press("Tab");
    expect(await page.evaluate(() => document.activeElement?.closest("dialog") !== null)).toBe(true);
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();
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
    for (const path of ["/", "/create", "/projects", "/projects/afterlight/game", "/settings"]) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
    }
    expect(bodies.length).toBeGreaterThan(10);
    expect(bodies.some((b) => b.includes(token))).toBe(false);
    const stored = await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }, document.cookie]));
    expect(stored).not.toContain(token);
  });

  test("the relay refuses cross-site and unmarked state-changing requests", async ({ request, baseURL }) => {
    const body = { data: { template_id: "forest-survival" } };
    const unmarked = await request.post("/api/q/projects", { ...body, headers: { Origin: baseURL as string } });
    expect(unmarked.status()).toBe(403);
    const foreign = await request.post("/api/q/projects", { ...body, headers: { "X-Quanta-Client": "web", Origin: "http://evil.example" } });
    expect(foreign.status()).toBe(403);
    expect((await foreign.json()).code).toBe("forbidden.origin");
    const crossSiteRead = await request.get("/api/q/projects", { headers: { "Sec-Fetch-Site": "cross-site" } });
    expect(crossSiteRead.status()).toBe(403);
    const traversal = await request.get("/api/q/projects/..%2F..%2Fhealth");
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
