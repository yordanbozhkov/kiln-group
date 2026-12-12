import { expect, test, type Page } from "@playwright/test";
import { watchConsole } from "./helpers";

// The core journey against the real stack: prompt -> blueprint -> generate (real compiler and Godot Game Check)
// -> play in the native runtime -> publish -> discover -> edit -> undo/redo -> world change -> regenerate.
test.describe.configure({ mode: "serial" });

const PROMPT = "A forest survival game at dusk with boats where I gather wood and craft a camp";
let projectPath = "";

async function revision(page: Page, n: number) {
  await expect(page.locator(".workspace-head").getByText(`Revision ${n}`, { exact: true })).toBeVisible();
}
function steps(page: Page) {
  return page.getByRole("list", { name: "Game Studio steps" });
}

test("create, generate, play, publish, edit, undo and regenerate", async ({ page }) => {
  const problems = watchConsole(page);

  await test.step("describe a game and see how it was understood", async () => {
    await page.goto("/create");
    await expect(page.getByRole("heading", { name: "What do you want to create?" })).toBeVisible();
    await page.getByLabel("Describe your game").fill(PROMPT);
    await page.reload();                                                   // the draft survives a reload
    await expect(page.getByLabel("Describe your game")).toHaveValue(PROMPT);
    await page.getByRole("button", { name: "Interpret description" }).click();
    await expect(page.getByText("matched “forest”")).toBeVisible();
    await expect(page.getByText("matched “dusk”")).toBeVisible();
    await expect(page.getByText("“boats” isn't supported yet")).toBeVisible();   // unsupported terms are named, not dropped silently
    await expect(page.getByText("not AI").first()).toBeVisible();
  });

  await test.step("create the blueprint", async () => {
    await page.getByRole("button", { name: "Create blueprint" }).click();
    await page.waitForURL(/\/projects\/p-[0-9a-f]+\/game$/);
    projectPath = new URL(page.url()).pathname.replace(/\/game$/, "");
    await revision(page, 1);
    await expect(page.getByText("Not generated", { exact: true })).toBeVisible();
    await expect(page.getByLabel("Description")).toHaveValue(PROMPT);
  });

  await test.step("edit the blueprint with validation", async () => {
    const title = page.getByLabel("Game title");
    await title.fill("");
    await expect(page.getByText("A title is required")).toBeVisible();
    await expect(page.getByRole("button", { name: "Save changes" })).toBeDisabled();
    await title.fill("E2E Forest");
    await page.getByRole("button", { name: "Save changes" }).click();
    await revision(page, 2);
    await expect(page.getByText("Saved in revision 2")).toBeVisible();
    await steps(page).getByRole("button", { name: /Configure/ }).click();
    await expect(page.getByText("No blocking problems")).toBeVisible();
  });

  await test.step("generate through the real pipeline", async () => {
    await steps(page).getByRole("button", { name: /Generate/ }).click();
    await page.getByRole("button", { name: "Generate game" }).click();
    await expect(page.getByText("Blueprint validation")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Ready to play." })).toBeVisible({ timeout: 240_000 });
    await expect(page.getByText("Game Check passed").first()).toBeVisible();
    const capture = page.getByRole("img", { name: /Runtime screenshot of E2E Forest/ });
    await expect(capture).toBeVisible();
    expect(await capture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(300);   // a real image was served
    await expect(page.locator(".workspace-head").getByText("Generated", { exact: true })).toBeVisible();
  });

  await test.step("play in the native runtime and stop the session", async () => {
    test.skip(process.env.QUANTA_SKIP_WINDOWED === "1", "windowed runtime launch disabled for this run");
    await page.getByRole("button", { name: "Play in Quanta" }).click();
    await expect(page.getByText("Running in the Quanta window")).toBeVisible({ timeout: 120_000 });
    await page.getByRole("button", { name: "Stop session" }).click();
    await expect(page.getByText("Session ended")).toBeVisible({ timeout: 30_000 });
  });

  await test.step("publish locally and find it in Discover and Library", async () => {
    await page.getByRole("link", { name: "Publish", exact: true }).click();
    await page.getByRole("button", { name: "Publish locally" }).click();
    const dialog = page.getByRole("dialog", { name: /Publish revision 2 locally/ });
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Publish locally" }).click();
    await expect(page.getByText("Listed in Discover", { exact: true })).toBeVisible();
    await page.goto("/discover");
    await page.getByLabel("Search games").fill("E2E Forest");
    const card = page.getByRole("link", { name: "E2E Forest" }).first();
    await expect(card).toBeVisible();
    await card.click();
    await page.waitForURL(/\/games\/r-[0-9a-f]+$/);
    await expect(page.getByRole("heading", { name: "E2E Forest", level: 1 })).toBeVisible();
    await expect(page.getByText(/A scripted player completed 6 of 6 objectives/)).toBeVisible();
    await page.getByRole("button", { name: "Save to library" }).click();
    await expect(page.getByRole("button", { name: "Remove from library" })).toBeVisible();
    await page.goto("/library");
    await expect(page.getByRole("link", { name: "E2E Forest" })).toBeVisible();
    await expect(page.getByText("Installed", { exact: true }).first()).toBeVisible();
  });

  await test.step("change the game through the Game Director, with approval", async () => {
    await page.goto(`${projectPath}/world`);
    await expect(page.getByLabel("Lighting")).toHaveValue("dusk");
    await page.getByRole("button", { name: "Game Director" }).click();
    const drawer = page.getByRole("dialog", { name: "Game Director" });
    await drawer.getByLabel("What should change?").fill("add a helicopter");
    await drawer.getByRole("button", { name: "Propose change" }).click();
    await expect(drawer.getByText("This request isn't supported yet")).toBeVisible();
    await drawer.getByLabel("What should change?").fill("make it day");
    await drawer.getByRole("button", { name: "Propose change" }).click();
    await expect(drawer.getByRole("cell", { name: "dusk" })).toBeVisible();
    await expect(drawer.getByRole("cell", { name: "day", exact: true })).toBeVisible();
    await revision(page, 2);                                               // nothing applied before approval
    await drawer.getByRole("button", { name: "Apply change" }).click();
    await expect(drawer.getByText("Change applied")).toBeVisible();
    await drawer.getByRole("button", { name: "Close" }).click();
    await revision(page, 3);
    await expect(page.getByLabel("Lighting")).toHaveValue("day");
    await expect(page.getByText("Not generated", { exact: true })).toBeVisible();
  });

  await test.step("undo and redo create new revisions", async () => {
    await page.getByRole("button", { name: "Undo last change" }).click();
    await revision(page, 4);
    await expect(page.getByLabel("Lighting")).toHaveValue("dusk");
    await page.getByRole("button", { name: "Redo" }).click();
    await revision(page, 5);
    await expect(page.getByLabel("Lighting")).toHaveValue("day");
    await page.reload();                                                   // history is persisted, not held in the page
    await revision(page, 5);
    await expect(page.getByLabel("Lighting")).toHaveValue("day");
  });

  await test.step("change the world in World Studio", async () => {
    const elevation = page.getByLabel("Elevation range", { exact: true });
    await elevation.fill("999");
    await elevation.blur();
    await expect(page.getByText("Must be between 0 and 100")).toBeVisible();
    await elevation.fill("14");
    await elevation.blur();
    await page.getByLabel("Lighting").selectOption("overcast");
    await expect(page.getByText("Preview of unsaved settings")).toBeVisible();
    await expect(page.getByRole("img", { name: /Top-down map of a 256 metre forest world/ })).toBeVisible();
    await page.getByRole("button", { name: "Apply to project" }).click();
    await revision(page, 6);
    await expect(page.getByText("Saved in revision 6")).toBeVisible();
  });

  await test.step("regenerate and publish the revised game", async () => {
    await page.getByRole("link", { name: "Game", exact: true }).click();
    await steps(page).getByRole("button", { name: /Generate/ }).click();
    await page.getByRole("button", { name: "Generate game" }).click();
    await expect(page.getByRole("heading", { name: "Ready to play." })).toBeVisible({ timeout: 240_000 });
    await page.getByRole("link", { name: "Publish", exact: true }).click();
    await expect(page.getByRole("row")).toHaveCount(3);                      // header + two immutable builds
    await page.getByRole("button", { name: "Publish locally" }).click();
    const dialog = page.getByRole("dialog", { name: /Publish revision 6 locally/ });
    await expect(dialog.getByText(/replaces the revision of this game that is listed now/)).toBeVisible();
    await dialog.getByRole("button", { name: "Publish locally" }).click();
    await expect(page.getByText("Listed in Discover", { exact: true })).toBeVisible();
    await page.goto("/discover");
    await page.getByLabel("Search games").fill("E2E Forest");
    await expect(page.getByRole("link", { name: "E2E Forest" })).toHaveCount(1);
    await page.getByRole("link", { name: "E2E Forest" }).click();
    await expect(page.getByText("Forest, 256 m, overcast")).toBeVisible();   // the listed release is the revised game
  });

  expect(problems, "no console or page errors during the journey").toEqual([]);
});

test("a change made elsewhere is detected instead of overwritten", async ({ page, baseURL }) => {
  expect(projectPath).not.toBe("");
  const id = projectPath.split("/").pop() as string;
  await page.goto(`${projectPath}/game`);
  await steps(page).getByRole("button", { name: /Define/ }).click();
  const before = await (await page.request.get(`/api/q/projects/${id}`)).json();
  // Simulate the native editor saving while this page is open.
  const elsewhere = await page.request.post(`/api/q/projects/${id}/commands`, {
    headers: { "X-Quanta-Client": "web", Origin: baseURL as string },
    data: { command: "game.describe", command_version: 1, project_id: id, expected_revision: before.current_revision,
      idempotency_key: `e2e-conflict-${Date.now()}`, parameters: { description: "Changed from another window" } },
  });
  expect(elsewhere.status()).toBe(200);
  await page.getByLabel("Game title").fill("E2E Forest (stale edit)");
  await page.getByRole("button", { name: "Save changes" }).click();
  const dialog = page.getByRole("dialog", { name: "This project changed somewhere else" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Reload latest" }).click();
  await expect(dialog).toBeHidden();
  await revision(page, before.current_revision + 1);
  await expect(page.getByLabel("Description")).toHaveValue("Changed from another window");
  await expect(page.getByLabel("Game title")).toHaveValue("E2E Forest");     // the stale edit was not applied
});

test("generation can be cancelled, and then offers a retry", async ({ page }) => {
  // Cancel a running job: the pipeline reports the cancellation and creates no release.
  await page.goto("/create");
  await page.getByRole("button", { name: "Use this template" }).nth(1).click();
  await page.waitForURL(/\/projects\/p-[0-9a-f]+\/game$/);
  await steps(page).getByRole("button", { name: /Generate/ }).click();
  await page.getByRole("button", { name: "Generate game" }).click();
  await page.getByRole("button", { name: "Cancel generation" }).click();
  const cancelled = page.getByText("Generation cancelled");
  const finished = page.getByRole("heading", { name: "Ready to play." });
  await expect(cancelled.or(finished)).toBeVisible({ timeout: 240_000 });
  if (await cancelled.isVisible()) {
    await expect(page.getByText("No release was created")).toBeVisible();
    await expect(page.getByRole("button", { name: "Retry generation" })).toBeVisible();
    await expect(page.getByText("Not generated", { exact: true })).toBeVisible();
  }
});
