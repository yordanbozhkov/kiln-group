import { expect, test, type Page } from "@playwright/test";
import { watchConsole } from "./helpers";

// New game: every step, by keyboard, with the statuses the capability registry gives. Nothing here starts a build
// except the recovery test, which cancels it straight away.
const REGISTRY = "**/api/q/capabilities/registry**";

async function durations(page: Page) {
  return page.evaluate(() => {
    const seconds = (value: string) => Math.max(...value.split(",").map((v) => parseFloat(v) * (v.trim().endsWith("ms") ? 0.001 : 1)));
    const card = document.querySelector(".option") as HTMLElement;
    const body = document.querySelector(".step-body") as HTMLElement;
    return { card: seconds(getComputedStyle(card).transitionDuration), body: seconds(getComputedStyle(body).animationDuration) };
  });
}

test.describe("New game", () => {
  test("works by keyboard alone, and a choice marked Coming blocks Fire it with the reason", async ({ page }) => {
    const problems = watchConsole(page);
    await page.goto("/new");
    await expect(page.getByRole("heading", { name: "Start from a preset, or build your own" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Kiln gallery" })).toBeVisible();
    await page.keyboard.press("1");                                               // number keys jump to a card; they never start a game by themselves
    await expect(page.getByRole("button", { name: "Blank game" })).toBeFocused();
    await expect(page).toHaveURL(/\/new$/);
    await page.keyboard.press("Enter");
    await page.waitForURL(/\/new\/camera$/);
    await expect(page.getByRole("heading", { name: "How will players see the world?" })).toBeFocused();   // focus moves to the new step's heading

    const first = page.getByRole("radio", { name: "First person", exact: true });
    const third = page.getByRole("radio", { name: "Third person, coming", exact: true });      // the status is part of the name
    await expect(first).toHaveAttribute("aria-checked", "true");                  // the default
    await page.keyboard.press("2");                                               // number keys pick the n-th card
    await expect(third).toHaveAttribute("aria-checked", "true");
    await expect(page.getByText("Not built yet. We'll note you want it.")).toBeVisible();
    await expect(page.getByText("Third person isn't built yet")).toBeVisible();     // said on the step, not only on Review
    await expect(third).toBeFocused();
    await page.keyboard.press("ArrowLeft");                                       // in a one-choice group the choice follows the focus
    await expect(first).toBeFocused();
    await expect(first).toHaveAttribute("aria-checked", "true");
    await expect(third).toHaveAttribute("aria-checked", "false");
    await page.keyboard.press("ArrowRight");
    await expect(third).toBeFocused();
    await expect(third).toHaveAttribute("aria-checked", "true");

    await page.keyboard.press("Enter");                                           // Enter goes to the next step
    await page.waitForURL(/\/new\/genre$/);
    await expect(page.getByText("3 of 6 loops")).toBeVisible();
    const building = page.getByRole("checkbox", { name: "Building, coming", exact: true });
    await building.focus();
    await page.keyboard.press("Space");
    await expect(building).toHaveAttribute("aria-checked", "true");
    await expect(page.getByText("4 of 6 loops")).toBeVisible();
    await page.keyboard.press("Space");
    await expect(building).toHaveAttribute("aria-checked", "false");
    await page.keyboard.press("ArrowRight");                                      // in a pick-several group arrows only move
    await expect(building).toHaveAttribute("aria-checked", "false");
    await page.keyboard.press("Escape");                                          // Esc never leaves the step
    await expect(page).toHaveURL(/\/new\/genre$/);
    await page.getByRole("button", { name: "Back", exact: true }).click();
    await page.waitForURL(/\/new\/camera$/);

    await page.getByRole("navigation", { name: "New game steps" }).getByRole("link", { name: /Review/ }).click();
    await page.waitForURL(/\/new\/review$/);
    await expect(page.getByText("1 choice isn't built yet.")).toBeVisible();
    const strip = page.getByRole("navigation", { name: "New game steps" });
    await expect(strip.getByRole("link", { name: /Genre\s*, opened/ })).toBeVisible();         // a step is ticked once it was opened
    await expect(strip.getByRole("link", { name: /World/ })).toHaveAttribute("data-state", "todo");   // never for a step nobody opened
    const fire = page.getByTestId("fire-it");
    await expect(fire).toHaveAttribute("aria-disabled", "true");
    await expect(page.getByText("Remove or change the choices marked Coming to build this game.")).toBeVisible();
    await fire.click({ force: true });
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/new\/review$/);                                // nothing was created
    await page.getByRole("button", { name: "Use what's ready instead" }).click();
    await expect(page.getByText("Everything here is ready to build.")).toBeVisible();
    await expect(page.getByTestId("wishes")).toContainText("Third person");       // kept as a wish, never built
    await expect(fire).not.toHaveAttribute("aria-disabled", "true");
    await page.getByRole("button", { name: "Start over" }).click();
    expect(problems).toEqual([]);
  });

  test("an option this engine can't build is shown but can't be picked", async ({ page }) => {
    await page.goto("/new/platform");
    const consoles = page.getByRole("checkbox", { name: "Consoles, not in this engine" });
    await expect(consoles).toHaveAttribute("aria-disabled", "true");
    await consoles.focus();                                                        // still reachable, so the note can be read
    await expect(consoles).toBeFocused();
    await page.keyboard.press("Space");
    await consoles.click({ force: true });
    await expect(consoles).toHaveAttribute("aria-checked", "false");
    await expect(page.getByRole("checkbox", { name: "Windows", exact: true })).toHaveAttribute("aria-checked", "true");
  });

  test("co-op asks how many players, single player doesn't", async ({ page }) => {
    await page.goto("/new/players");
    await expect(page.getByRole("heading", { name: "Who plays it?" })).toBeVisible();
    await expect(page.getByLabel("Players at once")).toHaveCount(0);
    await page.getByRole("radio", { name: /^Online co-op/ }).click();
    await expect(page.getByLabel("Players at once")).toBeVisible();
    await page.getByLabel("Players at once").focus();
    await page.keyboard.press("1");                                               // a number typed in a field is not a card shortcut
    await expect(page.getByRole("radio", { name: /^Online co-op/ })).toHaveAttribute("aria-checked", "true");
    await expect(page.getByLabel("Players at once")).toBeVisible();
    await page.getByRole("radio", { name: "Single player", exact: true }).click();
    await expect(page.getByLabel("Players at once")).toHaveCount(0);
    await page.goto("/new/review");
    await page.getByRole("button", { name: "Start over" }).click();
  });

  test("reduced motion removes the card and step transitions", async ({ page }) => {
    await page.goto("/new/camera");
    await expect(page.getByRole("radio", { name: "First person", exact: true })).toBeVisible();
    const full = await durations(page);
    expect(full.card).toBeGreaterThan(0.05);                                       // the transitions exist without the preference
    expect(full.body).toBeGreaterThan(0.05);
    await page.emulateMedia({ reducedMotion: "reduce" });
    const reduced = await durations(page);
    expect(reduced.card).toBeLessThan(0.001);
    expect(reduced.body).toBeLessThan(0.001);
    const moved = await page.evaluate(() => {
      const sheet = Array.from(document.styleSheets).flatMap((s) => Array.from(s.cssRules)).map((r) => r.cssText).join("\n");
      return /prefers-reduced-motion: reduce[\s\S]*\.option:active[\s\S]*transform: none/.test(sheet);
    });
    expect(moved).toBe(true);                                                      // the press movement is skipped too
  });

  test("a registry that can't be loaded says so; a cached one is marked offline", async ({ page }) => {
    await page.goto("/new");
    await expect(page.getByRole("heading", { name: "Kiln gallery" })).toBeVisible();
    await page.evaluate(() => window.localStorage.removeItem("kiln.registry.godot"));
    await page.route(REGISTRY, (route) => route.abort("connectionrefused"));
    await page.goto("/new/camera");
    await expect(page.getByText("Couldn't load the game options", { exact: true })).toBeVisible();
    await expect(page.getByText("Check that the local service is running, then try again.")).toBeVisible();
    await expect(page.getByRole("radio")).toHaveCount(0);                          // nothing selectable
    await page.unroute(REGISTRY);
    await page.getByRole("button", { name: "Try again" }).click();
    await expect(page.getByRole("radio", { name: "First person", exact: true })).toBeVisible();
    await page.route(REGISTRY, (route) => route.abort("connectionrefused"));      // now a copy is cached
    await page.reload();
    await expect(page.getByText("Offline: options may be out of date")).toBeVisible();
    await expect(page.getByRole("radio", { name: "First person", exact: true })).toBeVisible();
    await page.unroute(REGISTRY);
  });

  test("leaving with choices made asks first", async ({ page }) => {
    await page.goto("/new/look");
    await page.getByRole("radio", { name: "Day", exact: true }).click();
    await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Projects" }).click();
    const dialog = page.getByRole("dialog", { name: "Leave without starting this game?" });
    await expect(dialog.getByText("Your choices will be lost.")).toBeVisible();
    await dialog.getByRole("button", { name: "Keep choosing" }).click();
    await expect(page).toHaveURL(/\/new\/look$/);
    await expect(page.getByRole("radio", { name: "Day", exact: true })).toHaveAttribute("aria-checked", "true");
    await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Projects" }).click();
    await page.getByRole("dialog", { name: "Leave without starting this game?" }).getByRole("button", { name: "Leave" }).click();
    await page.waitForURL(/\/projects$/);
    await page.goto("/new");
    await expect(page.getByText("You have choices in progress")).toHaveCount(0);  // leaving cleared them
  });

  test("choices can be saved as a preset, used again and removed", async ({ page }) => {
    await page.goto("/new");
    await page.getByRole("button", { name: /^Island rescue/ }).click();
    await page.waitForURL(/\/new\/review$/);
    await expect(page.getByLabel("Title")).toHaveValue("Island rescue");
    await page.getByRole("button", { name: "Randomise" }).click();
    await expect(page.getByText("Everything here is ready to build.")).toBeVisible();   // Randomise picks Ready options only
    await page.getByRole("button", { name: "Save these choices as a preset" }).click();
    const dialog = page.getByRole("dialog", { name: /Save/ });
    await dialog.getByLabel("Preset name").fill("E2E saved preset");
    await dialog.getByRole("button", { name: "Save preset" }).click();
    await expect(dialog).toBeHidden();
    await page.getByRole("button", { name: "Start over" }).click();
    await page.waitForURL(/\/new$/);
    const card = page.locator("article.preset-card", { hasText: "E2E saved preset" });
    await expect(card).toBeVisible();
    await card.getByRole("button", { name: /Remove/ }).click();
    await page.getByRole("dialog", { name: /Remove “E2E saved preset”/ }).getByRole("button", { name: "Remove preset" }).click();
    await expect(card).toHaveCount(0);
  });

  test("Remix on a Discover card opens Review with that game's choices", async ({ page }) => {
    await page.goto("/discover");
    const card = page.locator("article.card", { hasText: "Afterlight" }).first();
    await card.getByRole("link", { name: /Remix/ }).click();
    await page.waitForURL(/\/new\/review\?remix=r-[0-9a-f]+$/);
    await expect(page.getByRole("heading", { name: "Review your game" })).toBeVisible();
    await expect(page.getByText("Starting from the choices behind “Afterlight”.")).toBeVisible();
    await expect(page.getByLabel("Title")).toHaveValue("Afterlight remix");
    await expect(page.getByText("Gallery preset: Forest camp.")).toBeVisible();
    await expect(page.getByTestId("fire-it")).not.toHaveAttribute("aria-disabled", "true");
    await page.getByRole("button", { name: "Start over" }).click();
  });

  test("a failed request keeps the choices and the text, and Try again recovers", async ({ page }) => {
    await page.goto("/new");
    await page.getByRole("button", { name: /^Salvage island/ }).click();
    await page.waitForURL(/\/new\/review$/);
    await page.getByLabel("Describe your game").fill("an island with a locked gate");
    await page.route("**/api/q/projects", (route) => (route.request().method() === "POST" ? route.abort("connectionrefused") : route.continue()));
    await page.getByTestId("fire-it").click();
    await expect(page.getByText("The game wasn't created")).toBeVisible();
    await expect(page.getByText(/Your choices are still here\./)).toBeVisible();
    await expect(page.getByLabel("Describe your game")).toHaveValue("an island with a locked gate");
    await expect(page.getByLabel("Title")).toHaveValue("Salvage island");
    await page.unroute("**/api/q/projects");
    await page.getByRole("button", { name: "Try again" }).click();
    await page.waitForURL(/\/projects\/p-[0-9a-f]+\/game$/);
    const cancel = page.getByRole("button", { name: "Cancel build" });            // this test is about the request, not the build
    if (await cancel.isVisible().catch(() => false)) await cancel.click();
  });

  test("Review says what it read from the description: all of it, part of it, or none", async ({ page }) => {
    await page.goto("/new");
    await page.getByRole("button", { name: /^Forest camp/ }).click();
    await page.waitForURL(/\/new\/review$/);
    const status = page.getByTestId("review-status");
    const reading = page.getByTestId("reading");
    const prompt = page.getByLabel("Describe your game");
    await expect(status).toContainText("Everything here is ready to build.");
    await expect(reading).toHaveCount(0);                                          // no description, nothing claimed about one
    await expect(page.getByText("Your own selection")).toHaveCount(0);            // a preset's choices are never called the builder's own

    await prompt.fill("Hilly, with lots of trees");                               // read in full
    await expect(reading).toHaveAttribute("data-understanding", "full");
    await expect(page.getByTestId("reading-understood")).toContainText("hilly");
    await expect(status).toContainText("Everything here is ready to build.");

    await prompt.fill("a forest with dragons");                                   // partly: what is left out is named
    await expect(reading).toHaveAttribute("data-understanding", "partial");
    await expect(page.getByTestId("reading-unsupported")).toContainText("dragons");
    await expect(status).toContainText("The choices are ready to build.");       // never "everything" above a warning
    await expect(page.getByTestId("description-status")).toContainText("of your description will be left out");

    await prompt.fill("zxqv plorf");                                              // not understood: said plainly, with what to do next
    await expect(reading).toHaveAttribute("data-understanding", "none");
    await expect(reading).toContainText("Nothing in the description matched");
    await expect(page.getByTestId("reading-unrecognised")).toContainText("zxqv");
    await expect(reading.getByRole("button", { name: "Choose a preset" })).toBeVisible();
    await expect(page.getByTestId("fire-it")).not.toHaveAttribute("aria-disabled", "true");   // the choices can still be built

    await prompt.fill("an island");                                               // differs from a choice: one click switches it
    await expect(page.getByTestId("reading-conflicts")).toContainText("island");
    await page.getByTestId("reading-conflicts").getByRole("button", { name: "Switch to island" }).click();
    await expect(page.getByTestId("reading-conflicts")).toHaveCount(0);
    await expect(reading).toHaveAttribute("data-understanding", "full");

    await prompt.press("Enter");                                                  // Enter adds a line; it never starts a build
    await expect(page).toHaveURL(/\/new\/review$/);
    await page.getByRole("button", { name: "Start over" }).click();
  });

  test("a preset that can't be built says why on its card", async ({ page }) => {
    await page.goto("/new");
    await expect(page.getByRole("heading", { name: "Kiln gallery" })).toBeVisible();
    const reasons = page.getByTestId("preset-reason");
    await expect(reasons.first()).toContainText(/Remove or change the choices marked .+ to build this game\./);
  });
});
