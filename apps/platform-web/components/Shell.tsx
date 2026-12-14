"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { ReactNode } from "react";
import { api } from "@/lib/api";
import { STUDIOS } from "@/lib/format";
import { playSound } from "@/lib/sound";
import type { Profile, ProjectSummary, Release } from "@/lib/types";
import { PrefsProvider, SHORTCUT_ACTIONS, keyLabel, useAction, usePrefs } from "./Prefs";
import { Badge, Dialog, Icon, IconButton, Key, LinkButton, Logo, NotificationsList, ToastProvider, bindKey, moveFocusByArrows, useDebounced, useKeyHints, useNotifications, useToast, useTouchOnly } from "./ui";

const NAV = [
  { href: "/new", label: "Create", icon: "spark" },
  { href: "/projects", label: "Projects", icon: "projects" },
  { href: "/discover", label: "Discover", icon: "discover" },
  { href: "/library", label: "Play", icon: "library" },
  { href: "/docs", label: "Docs", icon: "docs" },
];
const MORE = [
  { href: "/studios", label: "Studios", icon: "studios" },
  { href: "/profile", label: "Profile", icon: "player-card" },
  { href: "/usage", label: "Usage", icon: "usage" },
  { href: "/download", label: "Download", icon: "download" },
  { href: "/community", label: "Community", icon: "characters" },
  { href: "/docs/parents", label: "For parents and teachers", icon: "info" },
  { href: "/settings", label: "Options", icon: "settings" },
];
const LEGAL = [
  { href: "/legal/privacy", label: "Privacy", icon: "info" },
  { href: "/legal/terms", label: "Terms", icon: "docs" },
  { href: "/legal/licences", label: "Licences", icon: "docs" },
];
/** The three project pages that are not studios. They sit on the project bar with the studio slots. */
const PROJECT_PAGES = [
  { slug: "playtest", label: "Playtest", icon: "playtest" },
  { slug: "publish", label: "Publish", icon: "publish" },
];

/** The project last opened in this browser. The project bar reads its name from here. */
export const LAST_PROJECT_KEY = "kiln.last_project";
export interface LastProject { id: string; name: string }
export function rememberProject(project: LastProject) {
  try {
    window.localStorage.setItem(LAST_PROJECT_KEY, JSON.stringify(project));
    window.dispatchEvent(new CustomEvent<LastProject>("kiln:project", { detail: project }));
  } catch { /* storage unavailable: the project bar shows "Project" */ }
}
export function forgetProject(id: string) {
  try {
    const saved = JSON.parse(window.localStorage.getItem(LAST_PROJECT_KEY) ?? "null") as LastProject | null;
    if (saved?.id === id) {
      window.localStorage.removeItem(LAST_PROJECT_KEY);
      window.dispatchEvent(new CustomEvent("kiln:project", { detail: null }));
    }
  } catch { /* ignore */ }
}

// ---- the builder profile: one copy for the header chip, Projects and Profile ------------------------------------------
// GET /profile is read once and shared. It is read again when progress may have changed (a build, a publish, a new
// name: the `kiln:progress` event) or when the copy is older than a minute, not on every page change.
const PROFILE_FRESH_MS = 60_000;
export interface ProfileState { profile: Profile | null; failure: unknown; loading: boolean }
const NO_PROFILE: ProfileState = { profile: null, failure: null, loading: false };
let profileState: ProfileState = NO_PROFILE;
let profileAt = 0;
let profileRequest: Promise<void> | null = null;
const profileWatchers = new Set<() => void>();
function setProfileState(next: ProfileState) {
  profileState = next;
  profileWatchers.forEach((notify) => notify());
}

export function refreshProfile(force = false): Promise<void> {
  if (profileRequest) return profileRequest;
  if (!force && profileState.profile !== null && Date.now() - profileAt < PROFILE_FRESH_MS) return Promise.resolve();
  setProfileState({ ...profileState, loading: true });
  profileRequest = api<Profile>("/profile").then((next) => {
    profileAt = Date.now();
    setProfileState({ profile: next, failure: null, loading: false });
  }, (err: unknown) => {
    setProfileState({ profile: profileState.profile, failure: err, loading: false });
  }).finally(() => { profileRequest = null; });
  return profileRequest;
}
function watchProfile(notify: () => void) {
  profileWatchers.add(notify);
  return () => { profileWatchers.delete(notify); };
}
/** The shared profile with its loading and failure state, for a page that shows them. */
export function useProfileState(): ProfileState {
  const value = useSyncExternalStore(watchProfile, () => profileState, () => NO_PROFILE);
  useEffect(() => { void refreshProfile(); }, []);
  return value;
}
/** The builder's profile, or null until it has loaded. Every caller shares one request. */
export function useProfile(): Profile | null {
  return useProfileState().profile;
}

// ---- the project list behind header search: fetched once, kept for half a minute --------------------------------------
const PROJECT_LIST_FRESH_MS = 30_000;
let projectList: { at: number; request: Promise<ProjectSummary[]> } | null = null;
function searchableProjects(): Promise<ProjectSummary[]> {
  if (projectList && Date.now() - projectList.at < PROJECT_LIST_FRESH_MS) return projectList.request;
  const request = api<{ projects: ProjectSummary[] }>("/projects").then((res) => res.projects);
  const entry = { at: Date.now(), request };
  projectList = entry;
  request.catch(() => { if (projectList === entry) projectList = null; });
  return request;
}
/** Call after a project is created, renamed, deleted or restored, so search does not show the old list. */
export function forgetProjectList() {
  projectList = null;
}

function isCurrent(pathname: string, href: string): boolean {
  if (href === "/discover") return pathname.startsWith("/discover") || pathname.startsWith("/games");
  return pathname === href || pathname.startsWith(href + "/");
}

/** Applies the saved motion preference to <html>. "system" leaves the OS setting in charge. */
function useMotionPreference() {
  useEffect(() => {
    const apply = (value: string | null) => {
      const root = document.documentElement;
      if (value === "on") root.dataset.motion = "reduce";
      else if (value === "off") root.dataset.motion = "full";
      else delete root.dataset.motion;
    };
    apply(window.localStorage.getItem("quanta.reduced_motion"));
    const onChange = (e: Event) => apply((e as CustomEvent<string>).detail);
    window.addEventListener("quanta:motion", onChange);
    return () => window.removeEventListener("quanta:motion", onChange);
  }, []);
}

/**
 * After a move to another page inside the app, focus goes to that page's main heading, so a keyboard or screen reader
 * user starts at the top of the new page and not on a control that no longer exists. A page that has already put focus
 * on one of its own controls is left alone.
 */
function useHeadingFocus(pathname: string) {
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    if (pathname.startsWith("/new/")) return;      // the New game steps move focus to their own step heading
    const main = document.getElementById("main");
    if (!main) return;
    const settle = (): boolean => {
      const active = document.activeElement;
      if (document.querySelector("dialog[open]")) return true;
      if (active instanceof HTMLElement && active !== main && main.contains(active)) return true;
      const heading = main.querySelector<HTMLElement>("h1");
      if (!heading) return false;
      if (!heading.hasAttribute("tabindex")) heading.setAttribute("tabindex", "-1");
      heading.focus({ preventScroll: true });
      return true;
    };
    // Most pages load their data first and draw the heading afterwards: wait for it, but not for ever.
    const observer = new MutationObserver(() => { if (settle()) observer.disconnect(); });
    const frame = window.requestAnimationFrame(() => { if (!settle()) observer.observe(main, { childList: true, subtree: true }); });
    const timer = window.setTimeout(() => observer.disconnect(), 4000);
    return () => { window.cancelAnimationFrame(frame); window.clearTimeout(timer); observer.disconnect(); };
  }, [pathname]);
}

function GlobalSearch() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [results, setResults] = useState<{ projects: ProjectSummary[]; releases: Release[] } | null>(null);
  const [failed, setFailed] = useState(false);
  const debounced = useDebounced(query.trim(), 220);
  const box = useRef<HTMLDivElement>(null);
  const searchKey = usePrefs().keyFor("search");
  const hints = useKeyHints();

  useEffect(() => {
    if (debounced.length === 0) { setResults(null); return; }
    let cancelled = false;
    Promise.all([
      searchableProjects(),
      api<{ releases: Release[] }>(`/releases?q=${encodeURIComponent(debounced)}`),
    ]).then(([projects, r]) => {
      if (cancelled) return;
      const needle = debounced.toLowerCase();
      setFailed(false);
      setResults({ projects: projects.filter((x) => `${x.name} ${x.genre} ${x.biome}`.toLowerCase().includes(needle)).slice(0, 5), releases: r.releases.slice(0, 5) });
    }, () => { if (!cancelled) { setFailed(true); setResults({ projects: [], releases: [] }); } });
    return () => { cancelled = true; };
  }, [debounced]);

  useEffect(() => {
    const onDown = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, []);

  const go = (href: string) => { setOpen(false); setQuery(""); router.push(href); };
  const total = results ? results.projects.length + results.releases.length : 0;
  const shown = open && results !== null && debounced.length > 0;
  const summary = !shown ? "" : failed ? "Search is not working." : total === 0 ? "No results." : `${total} ${total === 1 ? "result" : "results"}. Press the down arrow to reach them.`;
  return (
    <div className="search" ref={box} role="search"
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) { setOpen(false); document.getElementById("global-search")?.focus(); }
        else if (e.key === "ArrowDown" && (e.target as HTMLElement).id === "global-search") {
          const firstResult = box.current?.querySelector<HTMLElement>(".search-results a");
          if (firstResult) { e.preventDefault(); firstResult.focus(); }
        }
      }}>
      <Icon name="search" size={16} />
      <label className="sr-only" htmlFor="global-search">Search projects and games</label>
      <input id="global-search" className="input" type="search" placeholder="Search projects and games" autoComplete="off" value={query}
        aria-keyshortcuts={hints && searchKey ? searchKey : undefined}
        onChange={(e) => { setQuery(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} />
      {/* One short status for screen readers. The list itself is not a live region, so it is not read out on every key. */}
      <span className="sr-only" role="status">{summary}</span>
      {shown && results ? (
        <div className="search-results" onKeyDown={(e) => moveFocusByArrows(e, "a")}>
          {failed ? <div className="group small muted">Search is not working because Kiln&apos;s local service is not answering. Check that Kiln is still running, then try again.</div> : null}
          {!failed && total === 0 ? <div className="group small muted">Nothing matches “{debounced}”.</div> : null}
          {results.projects.length > 0 ? <div className="group eyebrow">Projects</div> : null}
          {results.projects.map((p) => (
            <a key={p.id} href={`/projects/${p.id}`} onClick={(e) => { e.preventDefault(); go(`/projects/${p.id}`); }}>
              <span className="truncate">{p.name}</span><span className="small muted">{p.genre} · {p.biome}</span>
            </a>
          ))}
          {results.releases.length > 0 ? <div className="group eyebrow">Games</div> : null}
          {results.releases.map((r) => (
            <a key={r.id} href={`/games/${r.id}`} onClick={(e) => { e.preventDefault(); go(`/games/${r.id}`); }}>
              <span className="truncate">{r.summary.title}</span><span className="small muted">Revision {r.revision}</span>
            </a>
          ))}
        </div>
      ) : null}
    </div>
  );
}

/**
 * The project bar: one row with the way back to Projects, the project's name, the overview, the six studio slots and
 * Playtest and Publish. It is shown only inside a project. Number keys 1 to 6 open the studios; a locked slot says it
 * is planned.
 */
function ProjectBar({ pathname }: { pathname: string }) {
  const router = useRouter();
  const toast = useToast();
  const hints = useKeyHints();
  const match = pathname.match(/^\/projects\/([^/]+)(?:\/([^/]+))?/);
  const projectId = match ? match[1] : null;
  const section = match ? match[2] ?? "" : null;
  const [last, setLast] = useState<LastProject | null>(null);

  useEffect(() => {
    try { setLast(JSON.parse(window.localStorage.getItem(LAST_PROJECT_KEY) ?? "null") as LastProject | null); } catch { setLast(null); }
    const onProject = (e: Event) => setLast((e as CustomEvent<LastProject | null>).detail);
    window.addEventListener("kiln:project", onProject);
    return () => window.removeEventListener("kiln:project", onProject);
  }, []);

  const base = projectId ? `/projects/${projectId}` : null;
  const activate = useCallback((index: number) => {
    const studio = STUDIOS[index];
    if (!studio || !base) return;
    if (studio.planned) { toast("locked", `${studio.name} is planned. It isn't available in this pre-alpha.`); return; }
    router.push(`${base}/${studio.id}`);
  }, [base, router, toast]);

  useEffect(() => {
    if (!base) return;
    const undo = STUDIOS.map((_, i) => bindKey({ key: String(i + 1), handler: () => activate(i) }));
    return () => undo.forEach((remove) => remove());
  }, [activate, base]);

  if (!base) return null;
  const name = last && last.id === projectId ? last.name : null;
  return (
    <div className="hotbar-strip">
      <div className="hotbar-inner">
        <nav className="hotbar-crumb" aria-label="Breadcrumb">
          <Link href="/projects">Projects</Link><Icon name="chevron" size={12} />
          {section ? <Link href={base} title={name ?? undefined}>{name ?? "Project"}</Link> : <strong title={name ?? undefined}>{name ?? "Project"}</strong>}
        </nav>
        <nav className="hotbar" aria-label="Project" onKeyDown={(e) => moveFocusByArrows(e, ".slot")}>
          <Link href={base} className="slot slot-plain" aria-current={section === "" ? "page" : undefined}>
            <span className="slot-icon" aria-hidden="true"><Icon name="home" size={22} /></span><span>Overview</span>
          </Link>
          {STUDIOS.map((studio, i) => studio.planned ? (
            <button key={studio.id} type="button" className="slot slot-locked" aria-disabled="true" aria-keyshortcuts={hints ? String(i + 1) : undefined}
              title={`${studio.name} is planned`} onClick={() => activate(i)}>
              <span className="slot-num" aria-hidden="true">{i + 1}</span>
              <span className="slot-lock" aria-hidden="true"><Icon name="lock" size={12} /></span>
              <span className="slot-icon" aria-hidden="true"><Icon name={studio.id} size={22} /></span>
              <span>{studio.short}</span><span className="sr-only">, planned, not available</span>
            </button>
          ) : (
            <Link key={studio.id} href={`${base}/${studio.id}`} className="slot" aria-keyshortcuts={hints ? String(i + 1) : undefined}
              aria-current={section === studio.id ? "page" : undefined}>
              <span className="slot-num" aria-hidden="true">{i + 1}</span>
              <span className="slot-icon" aria-hidden="true"><Icon name={studio.id} size={22} /></span>
              <span>{studio.short}</span><span className="sr-only"> studio</span>
            </Link>
          ))}
          {PROJECT_PAGES.map((page) => (
            <Link key={page.slug} href={`${base}/${page.slug}`} className="slot slot-plain" aria-current={section === page.slug ? "page" : undefined}>
              <span className="slot-icon" aria-hidden="true"><Icon name={page.icon} size={22} /></span><span>{page.label}</span>
            </Link>
          ))}
        </nav>
      </div>
    </div>
  );
}

function ShortcutsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { keyFor, singleKeys } = usePrefs();
  const touch = useTouchOnly();
  return (
    <Dialog open={open} onClose={onClose} title="Keyboard shortcuts"
      actions={<LinkButton href="/settings#controls" icon="controls">Change shortcuts</LinkButton>}>
      {!singleKeys ? <p className="small"><strong>Single-key shortcuts are off.</strong> The keys below that are one letter, digit or symbol do nothing until they are turned on again in Options, Controls. Shortcuts with Ctrl, and Esc, Enter and F6, still work.</p> : null}
      {touch ? <p className="small muted">These need a keyboard. On a touch screen every one of these actions is also a button on the page.</p> : null}
      <div className="shortcut-list">
        {SHORTCUT_ACTIONS.map((action) => {
          const key = keyFor(action.id);
          return [
            <span className="keys" key={`${action.id}-key`}>{key ? <Key>{keyLabel(key)}</Key> : <span className="small muted">No key</span>}</span>,
            <span key={`${action.id}-what`}>{action.label}<span className="small muted">. {action.where}</span></span>,
          ];
        })}
        <span className="keys"><Key>1</Key>–<Key>6</Key></span><span>Open a studio, in a project (5 and 6 are planned)</span>
        <span className="keys"><Key>E</Key></span><span>Place the selected asset, in Asset Studio</span>
        <span className="keys"><Key>Ctrl</Key><Key>Z</Key></span><span>Undo the last change, in a project. <Key>Ctrl</Key><Key>Shift</Key><Key>Z</Key> redoes it</span>
        <span className="keys"><Key>F6</Key></span><span>Go to the newest notification on screen</span>
        <span className="keys"><Key>Enter</Key></span><span>Fire it, in the prompt console</span>
        <span className="keys"><Key>Esc</Key></span><span>Close a dialog, a menu or Kiln Director</span>
        <span className="keys">Arrows</span><span>Move between cards, slots, tabs and menu items once one of them has focus</span>
      </div>
      <p className="small muted">Single-key shortcuts don&apos;t fire while you are typing in a field, while a dialog, a menu or Kiln Director is open, or with Ctrl, Alt or the Windows key held. They can be turned off in Options, Controls.</p>
    </Dialog>
  );
}

function SiteFooter({ onShortcuts }: { onShortcuts: () => void }) {
  const hints = useKeyHints();
  const shortcutsKey = usePrefs().keyFor("shortcuts");
  return (
    <footer className="footer">
      <div className="footer-inner">
        <div className="stack-sm" style={{ maxWidth: "60ch" }}>
          <Logo height={22} />
          <span>Local pre-alpha. Runs only on this computer: no accounts, payments, telemetry or public publishing. Kiln is a working name.</span>
          <span>Made for a desktop browser on a Windows PC. The pages fit a phone screen, but projects and games stay on the computer that runs Kiln.</span>
        </div>
        <div className="stack-sm footer-side">
          <nav className="footer-links" aria-label="Footer">
            {MORE.map((item) => <Link key={item.href} href={item.href}>{item.label}</Link>)}
            {LEGAL.map((item) => <Link key={item.href} href={item.href}>{item.label}</Link>)}
          </nav>
          <button type="button" className="btn btn-ghost footer-shortcuts" onClick={onShortcuts} aria-keyshortcuts={hints && shortcutsKey ? shortcutsKey : undefined}>
            <Icon name="keyboard" />Keyboard shortcuts{hints && shortcutsKey ? <kbd aria-hidden="true">{keyLabel(shortcutsKey)}</kbd> : null}
          </button>
        </div>
      </div>
    </footer>
  );
}

function GlobalShortcuts({ onShortcuts, onNotifications }: { onShortcuts: () => void; onNotifications: () => void }) {
  const router = useRouter();
  useAction("new_game", () => router.push("/new"));
  useAction("search", () => {
    // The header box when it is on screen; otherwise the page's own search box (Projects has one and hides the header's).
    const header = document.getElementById("global-search");
    const target = header && header.offsetParent !== null ? header : document.querySelector<HTMLElement>("[data-page-search]");
    if (target && target.offsetParent !== null) target.focus();
  });
  useAction("shortcuts", onShortcuts);
  useAction("notifications", onNotifications);
  return null;
}

/**
 * The builder's level in the header. It counts what has been made with Kiln on this computer; the wording says
 * "Builder level" so nobody reads it as a score in a game. The number comes from GET /profile.
 */
function BuilderChip({ pathname }: { pathname: string }) {
  const toast = useToast();
  const current = useProfile();
  useEffect(() => {
    const onProgress = () => { void refreshProfile(true); };
    window.addEventListener("kiln:progress", onProgress);
    return () => window.removeEventListener("kiln:progress", onProgress);
  }, []);
  const level = current?.level ?? null;
  const title = current?.title ?? "";
  useEffect(() => {
    if (level === null) return;
    try {
      const seen = Number(window.localStorage.getItem("kiln.level_seen") ?? "-1");
      if (seen >= 0 && level > seen) {
        playSound("level_up");
        toast("success", `You are now a level ${level} ${title.toLowerCase()}.`, { title: `Builder level ${level}`, icon: "badge", action: { label: "Profile", href: "/profile" } });
      }
      window.localStorage.setItem("kiln.level_seen", String(level));
    } catch { /* private mode: no level notice */ }
  }, [level, title, toast]);
  if (!current) return null;
  const parts = current.name.trim().split(/\s+/);
  const initials = ((parts[0]?.[0] ?? "K") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
  return (
    <Link href="/profile" className="chip-link builder-chip" title="Builder level: it goes up as you make and finish games in Kiln on this computer. It is not a score in a game."
      aria-label={`Builder level ${current.level}, ${current.title}. Open the builder profile`}
      aria-current={pathname === "/profile" ? "page" : undefined} data-testid="builder-chip">
      <span className="avatar" aria-hidden="true">{initials}</span>
      <span className="chip-text">Builder level {current.level}</span>
    </Link>
  );
}

function Bell({ onOpen }: { onOpen: () => void }) {
  const { unread } = useNotifications();
  const key = usePrefs().keyFor("notifications");
  const hints = useKeyHints();
  return (
    <button type="button" className="btn btn-ghost btn-icon bell" aria-label={unread > 0 ? `Notifications, ${unread} new` : "Notifications"}
      title="Notifications" aria-keyshortcuts={hints && key ? key : undefined} onClick={onOpen}>
      <Icon name="notifications" />
      {unread > 0 ? <span className="bell-count" aria-hidden="true">{unread}</span> : null}
    </button>
  );
}

function HeaderNewGame() {
  const key = usePrefs().keyFor("new_game");
  return <LinkButton href="/new" icon="create" shortcut={key ? keyLabel(key) : undefined} className="header-cta">New game</LinkButton>;
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const openShortcuts = useCallback(() => setShortcutsOpen(true), []);
  const openNotifications = useCallback(() => setNotificationsOpen(true), []);
  const menu = useRef<HTMLElement>(null);
  const menuButton = useRef<HTMLSpanElement>(null);
  useMotionPreference();
  useHeadingFocus(pathname);
  useEffect(() => setMenuOpen(false), [pathname]);
  useEffect(() => {
    if (!menuOpen) return;
    const onDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (!menu.current?.contains(target) && !menuButton.current?.contains(target)) setMenuOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setMenuOpen(false);
      menuButton.current?.querySelector("button")?.focus();
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [menuOpen]);
  const home = pathname === "/";
  // Projects has its own search box, so the header's is left out there: one search box per page.
  const headerSearch = pathname !== "/projects";

  return (
    <PrefsProvider>
    <ToastProvider>
      <a className="skip-link" href="#main">Skip to content</a>
      <header className="site-header">
        <div className="site-header-inner">
          <Link href="/" aria-label="Kiln home"><Logo height={30} /></Link>
          <nav className="site-nav" aria-label="Primary">
            {NAV.map((item) => (
              <Link key={item.href} href={item.href} aria-current={isCurrent(pathname, item.href) ? "page" : undefined}>{item.label}</Link>
            ))}
          </nav>
          {headerSearch ? <GlobalSearch /> : null}
          <span className="grow" />
          <span className="local-badge"><Badge>Local preview</Badge></span>
          <BuilderChip pathname={pathname} />
          <HeaderNewGame />
          <Bell onOpen={openNotifications} />
          <Link href="/settings" className="btn btn-ghost btn-icon header-options" aria-label="Options" title="Options"
            aria-current={isCurrent(pathname, "/settings") ? "page" : undefined}><Icon name="settings" /></Link>
          <span ref={menuButton} className="menu-button">
            <IconButton label={menuOpen ? "Close navigation" : "Open navigation"} icon={menuOpen ? "x" : "menu"}
              aria-expanded={menuOpen} aria-controls="mobile-nav" onClick={() => setMenuOpen((v) => !v)} />
          </span>
        </div>
        {/* The menu: on a narrow screen every page; on a wide one the pages that are not in the bar above, with Privacy and Terms. */}
        <nav id="mobile-nav" className="mobile-nav" data-open={menuOpen} aria-label="All pages" ref={menu}
          onKeyDown={(e) => moveFocusByArrows(e, "a")}>
          {NAV.map((item) => (
            <Link key={item.href} href={item.href} className="nav-primary" aria-current={isCurrent(pathname, item.href) ? "page" : undefined}><Icon name={item.icon} />{item.label}</Link>
          ))}
          {[...MORE, ...LEGAL].map((item) => (
            <Link key={item.href} href={item.href} aria-current={isCurrent(pathname, item.href) ? "page" : undefined}><Icon name={item.icon} />{item.label}</Link>
          ))}
        </nav>
      </header>
      <ProjectBar pathname={pathname} />
      <main id="main" className={home ? "main" : "main content"} tabIndex={-1}>{children}</main>
      <SiteFooter onShortcuts={openShortcuts} />
      <GlobalShortcuts onShortcuts={openShortcuts} onNotifications={openNotifications} />
      <ShortcutsDialog open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} />
      <NotificationsList open={notificationsOpen} onClose={() => setNotificationsOpen(false)} />
    </ToastProvider>
    </PrefsProvider>
  );
}
