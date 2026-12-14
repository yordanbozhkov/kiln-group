import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { WEB, connect, watchConsole } from "./helpers";

// Keyboard and reduced-motion tests for the game-style components (docs/kiln/specs/03-game-ui-components.md).
// Most run on the component preview page, which shows every component on sample data; the rest use the real pages.
const PREVIEW = "/docs/components";

async function resetSettings(page: Page, baseURL: string | undefined) {
  await connect(page.request);
  const res = await page.request.delete("/api/q/settings", { headers: { ...WEB, Origin: baseURL as string } });
  expect(res.status()).toBe(200);
}

/** Under reduced motion nothing may animate or ease: every animation and transition is cut to (effectively) nothing. */
async function expectStill(page: Page, selector: string) {
  const moving = await page.evaluate((sel) => {
    const seconds = (value: string) => Math.max(...value.split(",").map((part) => (part.trim().endsWith("ms") ? parseFloat(part) / 1000 : parseFloat(part))));
    const out: string[] = [];
    for (const root of Array.from(document.querySelectorAll(sel))) {
      for (const el of [root, ...Array.from(root.querySelectorAll("*"))]) {
        const style = getComputedStyle(el);
        const animated = style.animationName !== "none" && seconds(style.animationDuration) > 0.001;
        const eased = seconds(style.transitionDuration) > 0.001;
        if ((animated || eased) && out.length < 5) out.push(`${el.tagName.toLowerCase()}.${el.className}`);
      }
    }
    return out;
  }, selector);
  expect(moving, `${selector} still animates under reduced motion`).toEqual([]);
}

test.describe("game-style components", () => {
  test.beforeEach(async ({ page, baseURL }) => { await resetSettings(page, baseURL); });
  test.afterAll(async ({ browser, baseURL }) => {
    const page = await browser.newPage({ baseURL });
    await resetSettings(page, baseURL);
    await page.close();
  });

  test("the preview page shows every component, has no serious accessibility problem, and is still under reduced motion", async ({ page }) => {
    const problems = watchConsole(page);
    await page.goto(PREVIEW);
    for (const name of ["SaveSlotCard", "CompanionPanel: Kiln Director states", "QuestToast", "InventoryGrid and InventorySlot", "QuestLog", "EditionCard",
      "PlayerCard and badges", "FiringLoader sizes", "GameOverScreen", "OptionsMenu", "Interface sound hooks"]) {
      await expect(page.getByRole("heading", { name, level: 2 })).toBeVisible();
    }
    await expect(page.getByText("Everything on this page is sample data")).toBeVisible();
    const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect(axe.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => `${v.id}: ${v.nodes[0]?.target.join(" ")}`)).toEqual([]);
    await page.emulateMedia({ reducedMotion: "reduce" });
    for (const selector of [".save-slot", ".empty-slot", ".inventory", ".quest-log", ".edition", ".player-card", ".badge-grid", ".game-over", ".firing", ".companion-avatar"]) {
      await expectStill(page, selector);
    }
    expect(problems).toEqual([]);
  });

  test("SaveSlotCard: the more menu works by keyboard and gives focus back", async ({ page }) => {
    await page.goto(PREVIEW);
    const slot = page.getByTestId("save-slot").first();
    await expect(slot.getByRole("link", { name: "Continue" })).toBeVisible();
    await expect(slot.getByText("3 of 5 setup quests")).toBeVisible();
    const more = slot.getByRole("button", { name: "More actions for Sunberry Bay" });
    await more.focus();
    await page.keyboard.press("Enter");
    const menu = page.getByRole("menu", { name: "More actions for Sunberry Bay" });
    await expect(menu.getByRole("menuitem", { name: "Rename" })).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(menu.getByRole("menuitem", { name: "Duplicate" })).toBeFocused();
    await page.keyboard.press("End");
    await expect(menu.getByRole("menuitem", { name: "Delete" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(menu).toBeHidden();
    await expect(more).toBeFocused();
    await page.keyboard.press("Enter");
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Enter");
    await expect(page.getByTestId("last-action")).toHaveText("Last action: Duplicate Sunberry Bay");
    await expect(more).toBeFocused();
    // A project with no build has no Play button, and the empty slot shows the key that really opens New game.
    await expect(page.getByTestId("save-slot").nth(1).getByRole("button", { name: /^Play/ })).toHaveCount(0);
    await expect(page.getByTestId("empty-slot")).toContainText("New game");
  });

  test("InventoryGrid: tabs, arrow keys, select and E to place, locked slots say why", async ({ page }) => {
    await page.goto(PREVIEW);
    const inv = page.getByTestId("inventory");
    await inv.getByRole("tab", { name: /^All/ }).focus();
    await page.keyboard.press("ArrowRight");
    await expect(inv.getByRole("tab", { name: /^Props/ })).toHaveAttribute("aria-selected", "true");
    await expect(inv.locator(".inv-slot")).toHaveCount(2);
    await page.keyboard.press("Home");
    await expect(inv.locator(".inv-slot")).toHaveCount(8);
    await inv.locator(".inv-slot").first().focus();
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    await expect(inv.getByRole("option", { name: "Cabin, Buildings" })).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(inv.getByRole("option", { name: "Cabin, Buildings" })).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("e");
    await expect(page.getByTestId("inventory-used")).toHaveText("Placed: Cabin");
    // The frame colour is never the only signal: each slot names its type, and a locked one gives the reason.
    const locked = inv.getByRole("option", { name: /Sound packs, Audio, locked: Coming/ });
    await page.keyboard.press("End");
    await expect(locked).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(inv.locator(".inv-detail")).toContainText("Locked: Coming. The runtime has no audio yet.");
    await page.keyboard.press("e");
    await expect(page.getByTestId("inventory-used")).toHaveText("Placed: Cabin");            // a locked slot can't be placed
    // E is not taken while typing in the search field.
    await inv.getByLabel("Search assets").fill("tree");
    await expect(inv.locator(".inv-slot")).toHaveCount(1);
    await inv.getByRole("button", { name: "List view" }).click();
    await expect(inv.getByRole("button", { name: "List view" })).toHaveAttribute("aria-pressed", "true");
    await expect(inv.locator(".inv-list .inv-meta")).toContainText("Nature");
    await inv.getByLabel("Search assets").fill("zzz");
    await expect(inv.getByRole("heading", { name: "Nothing in this tab" })).toBeVisible();
  });

  test("QuestLog: objectives, Fix, and put away for good by keyboard", async ({ page }) => {
    await page.goto(PREVIEW);
    const log = page.getByTestId("quest-log").first();
    await expect(log.getByText("3 of 5 setup quests")).toBeVisible();
    const check = log.getByTestId("quest-check");
    await expect(check).toContainText("Failed");
    await expect(check.getByRole("link", { name: "Fix", exact: true })).toBeVisible();
    await expect(check.getByText("Build the signal fire")).toBeVisible();
    await expect(log.getByText("Quests never block anything.")).toBeVisible();
    const done = log.locator("details");
    expect(await done.evaluate((el) => (el as HTMLDetailsElement).open)).toBe(false);        // Done is collapsed until asked for
    await done.locator("summary").focus();
    await page.keyboard.press("Enter");
    await expect(done.getByText("Fire your first world")).toBeVisible();
    const away = log.getByRole("button", { name: "Put setup quests away" });
    await away.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByTestId("last-action")).toHaveText("Last action: Quests put away");
    await expect(log.getByText("Play it")).toHaveCount(0);
    await expect(log.getByTestId("quest-check")).toBeVisible();                              // Kiln Check results stay
    await log.getByRole("button", { name: "Show setup quests" }).click();
    await expect(log.getByText("Play it")).toBeVisible();
  });

  test("QuestToast: at most three stacked, older ones in the bell list, actions and Escape work", async ({ page }) => {
    await page.goto(PREVIEW);
    await page.getByRole("button", { name: "Send five" }).click();
    const toasts = page.locator(".toast");
    await expect(toasts).toHaveCount(3);
    await expect(toasts.last()).toContainText("Notice 5");
    const bell = page.getByRole("button", { name: /^Notifications, \d+ new$/ });
    await expect(bell).toBeVisible();
    await bell.focus();
    await page.keyboard.press("Enter");
    const list = page.getByRole("dialog", { name: "Notifications" });
    await expect(list.locator(".notification")).toHaveCount(5);
    await expect(list.locator(".notification").first()).toContainText("Notice 5");           // newest first
    await page.keyboard.press("Escape");
    await expect(list).toBeHidden();
    await expect(page.getByRole("button", { name: "Notifications", exact: true })).toBeFocused();   // read now, and focus is back
    await page.getByRole("button", { name: "Success with action" }).click();
    const ready = page.locator(".toast", { hasText: "Release ready" });
    await expect(ready).toHaveAttribute("data-kind", "success");
    await ready.getByRole("button", { name: "Play" }).click();
    await expect(page.getByTestId("last-action")).toHaveText("Last action: Toast action: Play");
    await expect(ready).toHaveCount(0);
    await page.getByRole("button", { name: "Error", exact: true }).click();
    const failed = page.locator(".toast", { hasText: "Build failed" });
    await expect(failed).toBeVisible();
    await expect(page.getByRole("alert").filter({ hasText: "Build failed" })).toHaveCount(1);   // read out at once
    await failed.getByRole("button", { name: "Dismiss notification" }).click();
    await expect(failed).toHaveCount(0);
    // The bound key opens the list too.
    await page.locator("h1").click();
    await page.keyboard.press("b");
    await expect(list).toBeVisible();
    await list.getByRole("button", { name: "Clear list" }).click();
    await expect(list.getByText("Nothing yet.")).toBeVisible();
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Info", exact: true }).click();
    await expect(page.locator(".toast")).toHaveCount(1);
    await expectStill(page, ".toast");
  });

  test("interface sound hooks fire for each event, are silent under reduced motion, and can be turned off", async ({ page }) => {
    await page.goto(PREVIEW);
    await page.emulateMedia({ reducedMotion: "no-preference" });
    const log = page.getByTestId("sound-log");
    await expect(log).toHaveText("No hooks fired yet.");
    for (const event of ["confirm", "error", "level_up", "fire_start", "fire_ready"]) {
      await page.getByRole("button", { name: event, exact: true }).click();
      await expect(page.getByTestId("last-action")).toHaveText(`Last action: ${event}: hook fired`);
    }
    await expect(log).toContainText("fire_ready · press");                                   // pressing a button is a hook too
    const audio = await page.evaluate(() => performance.getEntriesByType("resource").filter((r) => /\.(ogg|mp3|wav)(\?|$)/.test(r.name)).length);
    expect(audio).toBe(0);                                                                   // the sound set doesn't exist: nothing is fetched or played
    await page.reload();
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.getByRole("button", { name: "confirm", exact: true }).click();
    await expect(page.getByTestId("last-action")).toHaveText("Last action: confirm: off (reduced_motion)");
    await expect(page.getByTestId("sound-log")).toHaveText("No hooks fired yet.");
    // Options, Audio turns them off whatever the motion setting is, and says why they are off.
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await page.goto("/settings#audio");
    await expect(page.getByTestId("sound-status")).toContainText("the sound hooks are on");
    await expect(page.getByLabel("Volume")).toHaveValue("40");
    await page.getByRole("group", { name: "Interface sounds" }).getByRole("button", { name: "Off" }).click();
    await expect(page.getByTestId("saved-setting-ui_sounds")).toHaveText("Saved");
    await expect(page.getByTestId("sound-status")).toContainText("interface sounds are turned off");
    await expect(page.getByLabel("Volume")).toBeDisabled();
    await page.goto(PREVIEW);
    await page.waitForLoadState("networkidle");                                              // the saved options have loaded
    await page.getByRole("button", { name: "confirm", exact: true }).click();
    await expect(page.getByTestId("last-action")).toHaveText("Last action: confirm: off (setting)");
  });

  test("OptionsMenu: tabs by keyboard, each change says Saved, and density and volume persist", async ({ page }) => {
    const problems = watchConsole(page);
    await page.goto("/settings");
    await expect(page.getByRole("heading", { name: "Options", level: 1 })).toBeVisible();
    const tabs = page.getByRole("tablist", { name: "Options" });
    await tabs.getByRole("tab", { name: "Video" }).focus();
    await page.keyboard.press("ArrowDown");
    await expect(tabs.getByRole("tab", { name: "Audio" })).toHaveAttribute("aria-selected", "true");
    await expect(tabs.getByRole("tab", { name: "Audio" })).toBeFocused();
    await expect(page.getByRole("heading", { name: "Audio", level: 2 })).toBeVisible();
    await expect(page.getByText("Kiln is silent for now")).toBeVisible();
    await page.getByLabel("Volume").focus();
    await page.keyboard.press("ArrowRight");
    await expect(page.getByTestId("saved-setting-ui_volume")).toHaveText("Saved");
    await page.keyboard.press("Home");                                                        // Home on a slider is its minimum
    await expect(page.getByTestId("sound-status")).toContainText("the volume is 0");
    await tabs.getByRole("tab", { name: "Audio" }).focus();
    await page.keyboard.press("Home");
    await expect(tabs.getByRole("tab", { name: "Video" })).toHaveAttribute("aria-selected", "true");
    await page.getByRole("group", { name: "Density" }).getByRole("button", { name: "Compact" }).click();
    await expect(page.getByTestId("saved-setting-density")).toHaveText("Saved");
    await expect(page.locator("html")).toHaveAttribute("data-density", "compact");
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-density", "compact");
    await expect(page.getByRole("group", { name: "Density" }).getByRole("button", { name: "Compact" })).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("tab", { name: "Audio" }).click();
    await expect(page.getByLabel("Volume")).toHaveValue("0");
    // Account: a builder name, and nothing that pretends there is an account.
    await page.getByRole("tab", { name: "Account" }).click();
    await expect(page.getByText("There is no account")).toBeVisible();
    await page.getByLabel("Builder name").fill("Ada Kilnwright");
    await page.keyboard.press("Enter");
    await expect(page.getByTestId("saved-setting-display_name")).toHaveText("Saved");
    await expect(page.getByTestId("builder-chip")).toBeVisible();
    await page.goto("/profile");
    await expect(page.getByTestId("player-card")).toContainText("Ada Kilnwright");
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/settings");
    await expectStill(page, ".options");
    expect(problems).toEqual([]);
  });

  test("OptionsMenu, Controls: rebinding really changes the shortcut, refuses clashes, and resets", async ({ page }) => {
    await page.goto("/settings#controls");
    await expect(page.getByRole("heading", { name: "Controls", level: 2 })).toBeVisible();
    const row = page.getByRole("group", { name: "New game" });
    await row.getByRole("button", { name: /^Change the key for New game, now N$/ }).click();
    await page.keyboard.press("g");
    await expect(page.getByTestId("saved-bind-new_game")).toHaveText("Saved");
    await expect(row.locator("kbd")).toHaveText("G");
    await expect(page).toHaveURL(/\/settings#controls$/);                                     // choosing a key never fires a shortcut
    await expect(page.getByRole("banner").getByRole("link", { name: /New game/ }).locator("kbd")).toHaveText("G");   // keycaps show the key that works
    // A key that is already taken, or reserved for studios, is refused and nothing changes.
    await row.getByRole("button", { name: /^Change the key for New game/ }).click();
    await page.keyboard.press("p");
    await expect(page.getByRole("alert").filter({ hasText: "P is already used for" })).toBeVisible();
    await row.getByRole("button", { name: /^Change the key for New game/ }).click();
    await page.keyboard.press("3");
    await expect(page.getByRole("alert").filter({ hasText: "can't be rebound" })).toBeVisible();
    await row.getByRole("button", { name: /^Change the key for New game/ }).click();
    await page.keyboard.press("Escape");                                                      // Esc cancels
    await expect(row.locator("kbd")).toHaveText("G");
    // The old key does nothing now; the new one opens New game.
    await page.locator("h1").click();
    await page.keyboard.press("n");
    await page.waitForTimeout(300);
    await expect(page).toHaveURL(/\/settings#controls$/);
    await page.keyboard.press("g");
    await page.waitForURL(/\/new$/);
    await page.goto("/settings#controls");
    await page.getByRole("button", { name: "Reset to default", exact: true }).click();
    await expect(page.getByRole("group", { name: "New game" }).locator("kbd")).toHaveText("N");
    await page.locator("h1").click();
    await page.keyboard.press("n");
    await page.waitForURL(/\/new$/);
  });

  test("CompanionPanel: opens with its key, is not modal, shows its state in words, and Esc gives focus back", async ({ page }) => {
    const res = await page.request.get("/api/q/projects", { headers: WEB });
    const { projects } = await res.json() as { projects: { id: string; origin: { kind: string } }[] };
    const project = projects.find((p) => p.origin.kind !== "showcase") ?? projects[0];
    await page.goto(`/projects/${project.id}`);
    const trigger = page.getByRole("button", { name: "Kiln Director", exact: true });
    await expect(trigger).toBeVisible();
    await page.locator("h1").click();
    await page.keyboard.press("d");
    const panel = page.getByRole("complementary", { name: "Kiln Director" });
    await expect(panel).toBeVisible();
    await expect(panel.getByTestId("director-state")).toHaveText("Ready for an instruction");
    await expect(trigger).toHaveAttribute("aria-expanded", "true");
    // Docked, not modal: the page behind it still takes clicks.
    await page.getByRole("link", { name: "World studio", exact: true }).click();
    await page.waitForURL(/\/world$/);
    await expect(panel).toBeVisible();
    await panel.getByLabel("What should change?").fill("add a submarine");
    await page.keyboard.press("Enter");
    await expect(panel.getByTestId("director-state")).toHaveText("Can't do that yet");
    await expect(panel.getByText("What Kiln Director can read")).toBeVisible();            // the note says what does work
    await panel.getByLabel("What should change?").fill("set walk speed to 5");
    await page.keyboard.press("Enter");
    const offer = panel.getByTestId("quest-offer").last();
    await expect(offer.getByRole("button", { name: "Apply", exact: true })).toBeVisible();
    await offer.getByRole("button", { name: "Decline" }).click();
    await expect(offer).toContainText("Declined");
    await page.emulateMedia({ reducedMotion: "reduce" });
    await expectStill(page, ".companion");
    await panel.getByLabel("What should change?").focus();
    await page.keyboard.press("Escape");
    await expect(panel).toBeHidden();
    await expect(trigger).toBeFocused();
  });

  test("the project overview shows real setup quests and remembers that they were put away", async ({ page }) => {
    const res = await page.request.get("/api/q/projects", { headers: WEB });
    const { projects } = await res.json() as { projects: { id: string; name: string; origin: { kind: string }; quests: { done: number; total: number } }[] };
    const mine = projects.find((p) => p.origin.kind !== "showcase");                         // the game the journey made
    expect(mine, "the journey's project").toBeTruthy();
    const project = mine as (typeof projects)[number];
    expect(project.quests.total).toBe(5);
    await page.goto(`/projects/${project.id}`);
    const log = page.getByTestId("quest-log");
    await expect(log.getByText(`${project.quests.done} of 5 setup quests`)).toBeVisible();   // the same count the API gives
    await log.getByRole("button", { name: "Put setup quests away" }).click();
    await expect(log.getByRole("button", { name: "Show setup quests" })).toBeVisible();
    await page.reload();
    await expect(page.getByTestId("quest-log").getByRole("button", { name: "Show setup quests" })).toBeVisible();   // put away for good
    await page.getByTestId("quest-log").getByRole("button", { name: "Show setup quests" }).click();
    await expect(page.getByTestId("quest-log").getByText(/of 5 setup quests/)).toBeVisible();
    // A game installed with Kiln has no setup quests: Kiln built and published it, not the builder.
    const showcase = projects.find((p) => p.origin.kind === "showcase");
    if (showcase) {
      expect(showcase.quests.total).toBe(0);
      await page.goto(`/projects/${showcase.id}`);
      await expect(page.getByTestId("quest-log")).toContainText("installed with Kiln");
    }
  });

  test("Projects are save slots, the builder card shows counted numbers only, and N opens New game", async ({ page }) => {
    const problems = watchConsole(page);
    const profile = await (await page.request.get("/api/q/profile", { headers: WEB })).json() as { level: number; xp: number; counts: { worlds_fired: number; plays_received: number | null } };
    await page.goto("/projects");
    const card = page.getByTestId("player-card");
    await expect(card.getByTestId("player-level")).toContainText(`Builder level ${profile.level}`);
    await expect(card).toContainText(`${profile.xp} XP`);
    await expect(card.getByText("Plays", { exact: false })).toHaveCount(0);                   // not tracked, so not shown
    expect(profile.counts.plays_received).toBeNull();
    await expect(page.getByTestId("save-slot").first()).toBeVisible();
    await expect(page.getByTestId("empty-slot")).toBeVisible();
    await page.getByTestId("empty-slot").focus();
    await page.keyboard.press("Enter");
    await page.waitForURL(/\/new$/);
    await page.goto("/profile");
    await expect(page.getByRole("heading", { name: "Builder profile", level: 1 })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Badges" })).toBeVisible();
    await expect(page.locator(".badge-grid .badge-tile")).toHaveCount(5);
    await expect(page.getByText("Plays by other people are not counted")).toBeVisible();
    await page.emulateMedia({ reducedMotion: "reduce" });
    await expectStill(page, ".player-card");
    await expectStill(page, ".badge-grid");
    expect(problems).toEqual([]);
  });

  test("EditionCard: every status is said in words, and a failed check gives its reason", async ({ page }) => {
    await page.goto(PREVIEW);
    const editions = page.getByTestId("edition");
    await expect(editions).toHaveCount(5);
    for (const [status, text] of [["draft", "Draft"], ["checking", "Checking"], ["ready", "Ready to play"], ["unchecked", "Built, not checked"], ["failed", "Failed check"]] as const) {
      await expect(page.locator(`[data-testid='edition'][data-status='${status}']`).first()).toContainText(text);
    }
    await expect(page.locator("[data-testid='edition'][data-status='failed']")).toContainText("the scripted player could not complete every objective");
    const ready = page.locator("[data-testid='edition'][data-status='ready']");
    await expect(ready.getByRole("heading")).toHaveText("Sunberry Bay, revision 3");
    await ready.getByRole("button", { name: "More actions for revision 3" }).focus();
    await page.keyboard.press("Enter");
    await page.keyboard.press("Enter");
    await expect(page.getByTestId("last-action")).toHaveText("Last action: Open game page");
    await expect(ready.getByRole("button", { name: /Download|Share/ })).toHaveCount(0);        // neither exists yet, so neither is offered
  });

  test("GameOverScreen: a plain title, one sentence, one action, reachable by keyboard", async ({ page }) => {
    await page.goto(PREVIEW);
    const screens = page.locator(".game-over[data-scene]");
    for (const scene of ["offline", "service-down", "not-found", "generic-error"]) {
      const screen = page.locator(`.game-over[data-scene='${scene}']`);
      await expect(screen.getByRole("heading")).toHaveCount(1);
      await expect(screen.getByRole("button")).toHaveCount(1);
      await expect(screen.locator("p")).toHaveCount(1);
    }
    await expect(screens.first()).toBeVisible();
    const offline = page.locator(".game-over[data-scene='offline']");
    await expect(offline.getByRole("heading")).toHaveText("Can't reach the Kiln service");
    await offline.getByRole("button", { name: "Try again" }).focus();
    await page.keyboard.press("Enter");
    await expect(page.getByTestId("last-action")).toHaveText("Last action: Try again: offline");
    // A real one: an address that doesn't exist.
    const missing = await page.goto("/projects/p-000000000000");
    expect(missing?.status()).toBe(404);                                      // answered by the server, not only drawn
    await expect(page.locator(".game-over")).toBeVisible();
    await expect(page.locator(".game-over").getByRole("link").or(page.locator(".game-over").getByRole("button"))).toHaveCount(1);
  });
});
