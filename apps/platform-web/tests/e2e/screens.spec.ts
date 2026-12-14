import AxeBuilder from "@axe-core/playwright";
import { type Page, expect, test } from "@playwright/test";
import { WEB, connect, expectNoHorizontalOverflow, shot, watchConsole } from "./helpers";

// Visits every route at this project's viewport, asserts it rendered real content without errors,
// runs an automated accessibility scan, and saves an actual screenshot as review evidence.
interface Target { name: string; path: string; ready: RegExp | string; fullPage?: boolean; tab?: string }

async function targets(page: import("@playwright/test").Page): Promise<Target[]> {
  await connect(page.request);
  const projects = (await (await page.request.get("/api/q/projects", { headers: WEB })).json()).projects as { id: string; name: string }[];
  const releases = (await (await page.request.get("/api/q/releases", { headers: WEB })).json()).releases as { id: string; summary: { title: string } }[];
  const project = projects.find((p) => p.name === "Forest survival" || p.name === "E2E Forest") ?? projects[0];
  const showcase = releases.find((r) => r.summary.title === "Afterlight") ?? releases[0];
  const base = `/projects/${project.id}`;
  return [
    { name: "01-home", path: "/", ready: "Build a small game and play it on this PC." },
    { name: "02-new-game-start", path: "/new", ready: "Start from a preset, or build your own" },
    { name: "02b-new-game-camera", path: "/new/camera", ready: "How will players see the world?" },
    { name: "02c-new-game-genre", path: "/new/genre", ready: "What kind of game is it?" },
    { name: "02d-new-game-look", path: "/new/look", ready: "How should it look and feel?" },
    { name: "02e-new-game-world", path: "/new/world", ready: "Where does it take place?" },
    { name: "02f-new-game-review", path: "/new/review", ready: "Review your game" },
    { name: "03-projects", path: "/projects", ready: "Projects" },
    { name: "04-studios", path: "/studios", ready: "Studios" },
    { name: "05-discover", path: "/discover", ready: "Discover" },
    { name: "06-game-detail", path: `/games/${showcase.id}`, ready: showcase.summary.title },
    { name: "07-library", path: "/library", ready: "Library" },
    { name: "08-project-overview", path: base, ready: "Revision history" },
    { name: "09-game-studio", path: `${base}/game`, ready: /Fired and ready to play\.|Define/ },
    { name: "10-world-studio", path: `${base}/world`, ready: "Map preview" },
    { name: "11-gameplay-studio", path: `${base}/gameplay`, ready: "Objectives" },
    { name: "12-asset-studio", path: `${base}/assets`, ready: "Inventory" },
    { name: "13-character-studio", path: `${base}/characters`, ready: "Character Studio" },
    { name: "14-sound-studio", path: `${base}/sound`, ready: "Sound Studio" },
    { name: "15-playtest", path: `${base}/playtest`, ready: /Playtest revision/ },
    { name: "16-publish", path: `${base}/publish`, ready: "Editions" },
    { name: "17-settings", path: "/settings", ready: "Options" },
    { name: "17b-options-audio", path: "/settings", tab: "Audio", ready: "Audio" },
    { name: "17c-options-controls", path: "/settings", tab: "Controls", ready: "Controls" },
    { name: "17d-options-storage", path: "/settings", tab: "Storage and data", ready: "Storage and data" },
    { name: "18-usage", path: "/usage", ready: "Usage" },
    { name: "19-download", path: "/download", ready: "The Kiln player" },
    { name: "20-docs", path: "/docs", ready: "Known limitations" },
    { name: "20b-docs-parents", path: "/docs/parents", ready: "For parents and teachers" },
    { name: "21-community", path: "/community", ready: "Community" },
    { name: "24-profile", path: "/profile", ready: "Builder profile" },
    { name: "25-component-preview", path: "/docs/components", ready: "Component preview" },
  ];
}

/** Waits for one-off entry animations (a step fading in, a drawer sliding in) to end, so contrast is measured on the
 *  page as it is read, not halfway through a fade. Endless ones (spinners) are left running. */
async function settled(page: Page): Promise<void> {
  await page.evaluate(() => Promise.all(document.getAnimations()
    .filter((a) => Number.isFinite(Number(a.effect?.getComputedTiming().endTime)))
    .map((a) => a.finished.catch(() => undefined))));
}

test("every route renders, is accessible, and is captured", async ({ page }, testInfo) => {
  const group = testInfo.project.name.replace("screens-", "");
  const problems = watchConsole(page);
  const violations: string[] = [];
  for (const target of await targets(page)) {
    await test.step(target.name, async () => {
      const response = await page.goto(target.path);
      expect(response?.status(), `${target.path} status`).toBe(200);
      if (target.tab) await page.getByRole("tab", { name: target.tab }).click();
      await expect(page.getByRole("heading", { name: target.ready }).first()).toBeVisible();
      await expect(page.locator(".skeleton")).toHaveCount(0);             // real data has replaced every loading placeholder
      await expectNoHorizontalOverflow(page);
      await settled(page);
      const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
      for (const v of axe.violations.filter((x) => x.impact === "serious" || x.impact === "critical")) {
        violations.push(`${target.path}: ${v.id} (${v.nodes.length}) ${v.nodes[0]?.target.join(" ")}`);
      }
      await shot(page, group, target.name);
    });
  }
  await test.step("overlays", async () => {
    const list = await targets(page);
    await page.goto((list.find((t) => t.name === "08-project-overview") as Target).path);
    await page.getByRole("button", { name: "Kiln Director" }).click();
    // A side panel on a wide screen, a dialog on a phone.
    const drawer = page.getByRole("complementary", { name: "Kiln Director" }).or(page.getByRole("dialog", { name: "Kiln Director" }));
    await drawer.getByLabel("What should change?").fill("set walk speed to 6");
    await drawer.getByRole("button", { name: "Propose change" }).click();
    await expect(drawer.getByTestId("quest-offer")).toBeVisible();
    await settled(page);
    const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    for (const v of axe.violations.filter((x) => x.impact === "serious" || x.impact === "critical")) {
      violations.push(`kiln-director: ${v.id} (${v.nodes.length}) ${v.nodes[0]?.target.join(" ")}`);
    }
    await shot(page, group, "22-kiln-director-proposal");
    await drawer.getByRole("button", { name: "Decline" }).click();
    await drawer.getByLabel("What should change?").focus();
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();
    if (testInfo.project.name === "screens-mobile" || testInfo.project.name === "screens-320") {
      await page.getByRole("button", { name: "Open navigation" }).click();
      await expect(page.getByRole("navigation", { name: "All pages" })).toBeVisible();
      await shot(page, group, "23-mobile-navigation");
    }
  });
  expect(violations, "serious or critical accessibility violations").toEqual([]);
  expect(problems, "console or page errors").toEqual([]);
});
