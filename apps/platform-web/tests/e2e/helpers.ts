import { expect, type APIRequestContext, type Page } from "@playwright/test";
import path from "node:path";
import { mkdirSync } from "node:fs";

export const REPO = path.resolve(__dirname, "../../../..");
export const SHOTS = path.join(REPO, "artifacts", "evidence", "screenshots", "web");
export const API_PORT = Number(process.env.QUANTA_E2E_API_PORT ?? 8791);

/** The relay answers only the web app: every call carries this header (and a state change also an Origin). */
export const WEB = { "X-Quanta-Client": "web" } as const;

/** Gives a request context the per-start session cookie the relay requires, the way a browser gets it: by loading a
 *  page. Call it before relay calls from `request`, or from `page.request` before the page has been opened. */
export async function connect(request: APIRequestContext): Promise<void> {
  const res = await request.get("/");
  expect(res.status(), "loading a page hands out the session cookie").toBeLessThan(400);
}

/** Fails the test on uncaught page errors or console errors (network noise from deliberate offline tests excluded by the caller). */
export function watchConsole(page: Page): string[] {
  const problems: string[] = [];
  page.on("pageerror", (err) => problems.push(`pageerror: ${err.message}`));
  page.on("console", (msg) => { if (msg.type() === "error") problems.push(`console: ${msg.text()}`); });
  return problems;
}

export async function shot(page: Page, group: string, name: string): Promise<void> {
  const dir = path.join(SHOTS, group);
  mkdirSync(dir, { recursive: true });
  // Let fonts and lazily loaded captures settle so the image shows the page as a user sees it.
  await page.evaluate(() => document.fonts.ready);
  await page.waitForLoadState("networkidle").catch(() => undefined);
  await page.screenshot({ path: path.join(dir, `${name}.png`), animations: "disabled" });
}

export async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const { overflow, culprits } = await page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const culprits: string[] = [];
    for (const el of Array.from(document.querySelectorAll("body *"))) {
      const rect = el.getBoundingClientRect();
      // Elements inside their own horizontal scroller are allowed to be wider than the page.
      let scroller = el.parentElement;
      let contained = false;
      while (scroller && scroller !== document.body) {
        const ox = getComputedStyle(scroller).overflowX;
        if (ox === "auto" || ox === "scroll" || ox === "hidden") { contained = true; break; }
        scroller = scroller.parentElement;
      }
      if (!contained && rect.width > 0 && rect.right > width + 1 && culprits.length < 6) {
        culprits.push(`${el.tagName.toLowerCase()}.${String(el.className).replace(/\s+/g, ".")} right=${Math.round(rect.right)}`);
      }
    }
    return { overflow: document.documentElement.scrollWidth - width, culprits };
  });
  expect(overflow, `page should not scroll horizontally (${culprits.join("; ")})`).toBeLessThanOrEqual(1);
}
