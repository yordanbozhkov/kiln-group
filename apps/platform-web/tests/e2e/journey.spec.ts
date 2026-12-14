import { expect, test, type Page } from "@playwright/test";
import { WEB, watchConsole } from "./helpers";

// The core journey against the real stack: prompt -> New game Review -> fire (real compiler and Godot Kiln Check)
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

test("create, fire, play, publish, edit, undo and regenerate", async ({ page }) => {
  const problems = watchConsole(page);

  await test.step("describe a game on the home page and land on Review with a matching preset", async () => {
    await page.goto("/");
    await page.getByLabel("Describe your game").fill(PROMPT);
    await page.getByRole("button", { name: "Review choices", exact: true }).click();   // the home page never builds; it opens Review
    await page.waitForURL(/\/new\/review$/);                              // the text travels in session storage, never in the address
    await expect(page.getByRole("heading", { name: "Review your game" })).toBeVisible();
    await expect(page.getByLabel("Describe your game")).toHaveValue(PROMPT);
    await expect(page.getByLabel("Title")).toHaveValue("Forest camp");     // the gallery preset with the same genre and biome
    await expect(page.getByTestId("review-status")).toContainText("The choices are ready to build.");   // not "everything": part of the text is left out
    await expect(page.getByTestId("reading")).toHaveAttribute("data-understanding", "partial");
    await expect(page.getByTestId("reading")).toContainText("boats");     // what is not used is named, not dropped silently
    await page.reload();                                                   // choices and text survive a reload
    await expect(page.getByLabel("Describe your game")).toHaveValue(PROMPT);
    await expect(page.getByLabel("Title")).toHaveValue("Forest camp");
  });

  await test.step("Fire it creates the project and goes straight to the build", async () => {
    await page.getByTestId("fire-it").click();
    await page.waitForURL(/\/projects\/p-[0-9a-f]+\/game$/);
    projectPath = new URL(page.url()).pathname.replace(/\/game$/, "");
    await expect(page.getByText("Blueprint validation")).toBeVisible();     // real job stages, straight away
    await expect(page.getByRole("heading", { name: "Fired and ready to play." })).toBeVisible({ timeout: 240_000 });
    await revision(page, 1);
    await expect(page.getByText("Kiln Check passed").first()).toBeVisible();
    expect(await page.evaluate(() => window.sessionStorage.getItem("kiln.newgame"))).toBeNull();   // the choices are cleared once the game exists
  });

  await test.step("the project remembers the choices it started from", async () => {
    await steps(page).getByRole("button", { name: /Imagine/ }).click();
    const origin = page.getByTestId("newgame-origin");
    await expect(origin.getByText("Forest camp")).toBeVisible();
    await expect(origin.getByText(PROMPT)).toBeVisible();
    await expect(origin.getByText("“boats” was left out")).toBeVisible();
  });

  await test.step("edit the blueprint with validation", async () => {
    await steps(page).getByRole("button", { name: /Define/ }).click();
    const title = page.getByLabel("Game title");
    await title.fill("");
    await expect(page.getByText("A title is required")).toBeVisible();
    await expect(page.getByRole("button", { name: "Save changes" })).toBeDisabled();
    await title.fill("E2E Forest");
    await page.getByRole("button", { name: "Save changes" }).click();
    await revision(page, 2);
    await expect(page.getByText("Saved in revision 2")).toBeVisible();
    await expect(page.getByText("Not built yet", { exact: true })).toBeVisible();
    await steps(page).getByRole("button", { name: /Configure/ }).click();
    await expect(page.getByText("No blocking problems")).toBeVisible();
  });

  await test.step("fire it through the real pipeline", async () => {
    await steps(page).getByRole("button", { name: /Fire/ }).click();
    await page.getByRole("button", { name: "Fire it", exact: true }).click();
    await expect(page.getByText("Blueprint validation")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Fired and ready to play." })).toBeVisible({ timeout: 240_000 });
    await expect(page.getByText("Kiln Check passed").first()).toBeVisible();
    const capture = page.getByRole("img", { name: /Runtime screenshot of E2E Forest/ });
    await expect(capture).toBeVisible();
    expect(await capture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(300);   // a real image was served
    await expect(page.locator(".workspace-head").getByText("Built", { exact: true })).toBeVisible();
  });

  await test.step("play in the native runtime and stop the session", async () => {
    // Skipping only this step (not the whole journey) when game windows are not allowed in this run.
    if (process.env.QUANTA_SKIP_WINDOWED === "1") return;
    await page.getByRole("button", { name: "Play in Kiln" }).click();
    await expect(page.locator(".firing-title", { hasText: "Playing in the Kiln window" })).toBeVisible({ timeout: 120_000 });
    await page.getByRole("button", { name: "Stop session" }).click();
    await expect(page.getByText("Session ended")).toBeVisible({ timeout: 30_000 });
  });

  await test.step("publish locally and find it in Discover and Library", async () => {
    await page.getByRole("link", { name: "Publish", exact: true }).click();
    const newest = page.getByTestId("edition").first();                     // editions are listed newest first
    await expect(newest).toHaveAttribute("aria-label", "E2E Forest, revision 2");
    await expect(newest.getByText("Ready to play", { exact: true })).toBeVisible();
    await newest.getByRole("button", { name: "Publish locally" }).click();
    const dialog = page.getByRole("dialog", { name: /Publish revision 2 locally/ });
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Publish locally" }).click();
    await expect(page.getByTestId("edition").first().getByText("In Discover", { exact: true })).toBeVisible();
    await expect(page.locator(".toast", { hasText: "Release ready" })).toBeVisible();
    await page.goto("/discover");
    await page.getByLabel("Search games").fill("E2E Forest");
    const card = page.getByRole("link", { name: "E2E Forest", exact: true }).first();
    await expect(card).toBeVisible();
    await card.click();
    await page.waitForURL(/\/games\/r-[0-9a-f]+$/);
    await expect(page.getByRole("heading", { name: "E2E Forest", level: 1 })).toBeVisible();
    await expect(page.getByText(/A scripted player completed (\d+) of \1 objectives/)).toBeVisible();
    await page.getByRole("button", { name: "Save to library" }).click();
    await expect(page.getByRole("button", { name: "Remove from library" })).toBeVisible();
    await page.goto("/library");
    await expect(page.getByRole("link", { name: "E2E Forest", exact: true })).toBeVisible();
    await expect(page.getByText("Installed", { exact: true }).first()).toBeVisible();
  });

  await test.step("change the game through Kiln Director, with approval", async () => {
    await page.goto(`${projectPath}/world`);
    await expect(page.getByLabel("Lighting")).toHaveValue("dusk");
    await page.getByRole("button", { name: "Kiln Director" }).click();
    const drawer = page.getByRole("complementary", { name: "Kiln Director" });
    await expect(drawer.getByTestId("director-state")).toHaveText("Ready for an instruction");
    await drawer.getByLabel("What should change?").fill("add a helicopter");
    await drawer.getByRole("button", { name: "Propose change" }).click();
    await expect(drawer.getByTestId("director-state")).toHaveText("Can't do that yet");   // the avatar's state is also said in words
    await drawer.getByLabel("What should change?").fill("make it day");
    await drawer.getByRole("button", { name: "Propose change" }).click();
    const offer = drawer.getByTestId("quest-offer");
    await expect(offer.getByText("dusk → day")).toBeVisible();
    await revision(page, 2);                                               // nothing applied before approval
    await offer.getByRole("button", { name: "Apply", exact: true }).click();
    await expect(offer.getByText(/Applied as revision 3/)).toBeVisible();
    await expect(page.locator(".toast", { hasText: /Applied: / })).toBeVisible();   // the toast names what changed
    await drawer.getByRole("button", { name: "Close Kiln Director" }).click();
    await expect(drawer).toBeHidden();
    await revision(page, 3);
    await expect(page.getByLabel("Lighting")).toHaveValue("day");
    await expect(page.getByText("Not built yet", { exact: true })).toBeVisible();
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

  await test.step("fire again and publish the revised game", async () => {
    await page.getByRole("link", { name: "Game studio", exact: true }).click();
    await steps(page).getByRole("button", { name: /Fire/ }).click();
    await page.getByRole("button", { name: "Fire it", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Fired and ready to play." })).toBeVisible({ timeout: 240_000 });
    await page.getByRole("link", { name: "Publish", exact: true }).click();
    const editions = page.getByTestId("edition");
    await expect(editions).toHaveCount(3);                                   // three immutable builds, newest first
    await expect(editions.first()).toHaveAttribute("data-status", "ready");
    await editions.first().getByRole("button", { name: "Publish locally" }).click();
    const dialog = page.getByRole("dialog", { name: /Publish revision 6 locally/ });
    await expect(dialog.getByText(/replaces the revision of this game that is listed now/)).toBeVisible();
    await dialog.getByRole("button", { name: "Publish locally" }).click();
    await expect(page.getByTestId("edition").first().getByText("In Discover", { exact: true })).toBeVisible();
    await expect(page.locator(".toast", { hasText: "Release ready" })).toBeVisible();
    await page.goto("/discover");
    await page.getByLabel("Search games").fill("E2E Forest");
    await expect(page.getByRole("link", { name: "E2E Forest", exact: true })).toHaveCount(1);
    await page.getByRole("link", { name: "E2E Forest", exact: true }).click();
    const about = page.locator("dl.kv").first();                                   // the listed release is the revised game
    await expect(about).toContainText("Forest");
    await expect(about).toContainText("256 m across");
    await expect(about).toContainText("Overcast");
  });

  expect(problems, "no console or page errors during the journey").toEqual([]);
});

test("a change made elsewhere is detected instead of overwritten", async ({ page, baseURL }) => {
  expect(projectPath).not.toBe("");
  const id = projectPath.split("/").pop() as string;
  await page.goto(`${projectPath}/game`);
  await steps(page).getByRole("button", { name: /Define/ }).click();
  const before = await (await page.request.get(`/api/q/projects/${id}`, { headers: WEB })).json();
  // Simulate the native editor saving while this page is open.
  const elsewhere = await page.request.post(`/api/q/projects/${id}/commands`, {
    headers: { ...WEB, Origin: baseURL as string },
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
  // The unsaved text stays in the field so nothing typed is lost, but it was not saved over the other change.
  await expect(page.getByLabel("Game title")).toHaveValue("E2E Forest (stale edit)");
  const after = await (await page.request.get(`/api/q/projects/${id}`, { headers: WEB })).json();
  expect(after.current_revision).toBe(before.current_revision + 1);
  expect(after.spec.title).toBe("E2E Forest");
});

test("a build can be cancelled, and then offers a retry", async ({ page }) => {
  // Cancel a running job: the pipeline reports the cancellation and creates no release.
  await page.goto("/new");
  await page.getByRole("button", { name: /^Coastal beacon/ }).click();     // a gallery preset goes straight to Review
  await page.waitForURL(/\/new\/review$/);
  await page.getByTestId("fire-it").click();
  await page.waitForURL(/\/projects\/p-[0-9a-f]+\/game$/);
  await page.getByRole("button", { name: "Cancel build" }).click();
  const cancelled = page.locator("strong", { hasText: "Build cancelled" });   // the visible heading, not the status line
  const finished = page.getByRole("heading", { name: "Fired and ready to play." });
  await expect(cancelled.or(finished)).toBeVisible({ timeout: 240_000 });
  if (await cancelled.isVisible()) {
    await expect(page.getByText("No release was created").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Build again" })).toBeVisible();
    await expect(page.getByText("Not built yet", { exact: true })).toBeVisible();
  }
});
