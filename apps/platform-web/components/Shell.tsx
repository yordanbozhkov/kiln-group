"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api } from "@/lib/api";
import { STUDIOS } from "@/lib/format";
import { playSound } from "@/lib/sound";
import type { Profile, ProjectSummary, Release } from "@/lib/types";
import { PrefsProvider, keyLabel, useAction, usePrefs } from "./Prefs";
import { Badge, Dialog, Icon, IconButton, Key, LinkButton, Logo, NotificationsList, ToastProvider, shortcutBlocked, useDebounced, useNotifications, useToast } from "./ui";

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
  { href: "/settings", label: "Options", icon: "settings" },
];
const LEGAL = [
  { href: "/legal/privacy", label: "Privacy" },
  { href: "/legal/terms", label: "Terms" },
  { href: "/legal/licences", label: "Licences" },
];

/** The project the hotbar points at outside a workspace: the last one opened in this browser. */
export const LAST_PROJECT_KEY = "kiln.last_project";
export interface LastProject { id: string; name: string }
export function rememberProject(project: LastProject) {
  try {
    window.localStorage.setItem(LAST_PROJECT_KEY, JSON.stringify(project));
    window.dispatchEvent(new CustomEvent<LastProject>("kiln:project", { detail: project }));
  } catch { /* storage unavailable: the hotbar falls back to the studio guide */ }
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

function GlobalSearch() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [results, setResults] = useState<{ projects: ProjectSummary[]; releases: Release[] } | null>(null);
  const [failed, setFailed] = useState(false);
  const debounced = useDebounced(query.trim(), 220);
  const box = useRef<HTMLDivElement>(null);
  const searchKey = usePrefs().keyFor("search");

  useEffect(() => {
    if (debounced.length === 0) { setResults(null); return; }
    let cancelled = false;
    Promise.all([
      api<{ projects: ProjectSummary[] }>("/projects"),
      api<{ releases: Release[] }>(`/releases?q=${encodeURIComponent(debounced)}`),
    ]).then(([p, r]) => {
      if (cancelled) return;
      const needle = debounced.toLowerCase();
      setFailed(false);
      setResults({ projects: p.projects.filter((x) => `${x.name} ${x.genre} ${x.biome}`.toLowerCase().includes(needle)).slice(0, 5), releases: r.releases.slice(0, 5) });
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
  return (
    <div className="search" ref={box} role="search">
      <Icon name="search" size={16} />
      <label className="sr-only" htmlFor="global-search">Search projects and games</label>
      <input id="global-search" className="input" type="search" placeholder="Search projects and games" autoComplete="off" value={query}
        aria-keyshortcuts={searchKey}
        onChange={(e) => { setQuery(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)}
        onKeyDown={(e) => { if (e.key === "Escape") { setOpen(false); (e.target as HTMLInputElement).blur(); } }} />
      {open && results && debounced.length > 0 ? (
        <div className="search-results" aria-live="polite">
          {failed ? <div className="group small muted">Search is unavailable while the local API is offline.</div> : null}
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

/** Studio hotbar: six numbered slots. Number keys 1–6 switch slots; locked slots say they are planned. */
function Hotbar({ pathname, onShortcuts }: { pathname: string; onShortcuts: () => void }) {
  const router = useRouter();
  const toast = useToast();
  const shortcutsKey = usePrefs().keyFor("shortcuts");
  const match = pathname.match(/^\/projects\/([^/]+)(?:\/([^/]+))?/);
  const inProject = match !== null && match[1] !== "";
  const [last, setLast] = useState<LastProject | null>(null);

  useEffect(() => {
    try { setLast(JSON.parse(window.localStorage.getItem(LAST_PROJECT_KEY) ?? "null") as LastProject | null); } catch { setLast(null); }
    const onProject = (e: Event) => setLast((e as CustomEvent<LastProject | null>).detail);
    window.addEventListener("kiln:project", onProject);
    return () => window.removeEventListener("kiln:project", onProject);
  }, []);

  const projectId = inProject ? match![1] : last?.id ?? null;
  const projectName = projectId && last?.id === projectId ? last.name : null;
  const activeStudio = inProject ? match![2] ?? "" : null;
  const hrefFor = useCallback((studio: string) => projectId ? `/projects/${projectId}/${studio}` : `/studios#${studio}`, [projectId]);

  const activate = useCallback((index: number) => {
    const studio = STUDIOS[index];
    if (!studio) return;
    if (studio.planned) { toast("locked", `${studio.name} is planned. It isn't available in this pre-alpha.`); return; }
    router.push(hrefFor(studio.id));
  }, [hrefFor, router, toast]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (shortcutBlocked(e) || e.repeat || e.shiftKey || pathname === "/new" || pathname.startsWith("/new/")) return;
      const n = Number(e.key);
      if (Number.isInteger(n) && n >= 1 && n <= 6) { e.preventDefault(); activate(n - 1); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [activate, pathname]);

  return (
    <div className="hotbar-strip">
      <div className="hotbar-inner">
        <div className="hotbar-label">
          <span className="caption muted">{projectId ? (inProject ? "Studios" : "Continue in") : "Studios"}</span>
          <strong title={projectName ?? undefined}>{projectId ? projectName ?? "This project" : "Open a project"}</strong>
        </div>
        <nav className="hotbar" aria-label="Studios">
          {STUDIOS.map((studio, i) => studio.planned ? (
            <button key={studio.id} type="button" className="slot" aria-disabled="true" aria-keyshortcuts={String(i + 1)}
              title={`${studio.name} is planned`} onClick={() => activate(i)}>
              <span className="slot-num" aria-hidden="true">{i + 1}</span>
              <span className="slot-lock" aria-hidden="true"><Icon name="lock" size={12} /></span>
              <span className="slot-icon" aria-hidden="true"><Icon name={studio.id} size={26} /></span>
              <span>{studio.short}</span><span className="sr-only">, planned, not available</span>
            </button>
          ) : (
            <Link key={studio.id} href={hrefFor(studio.id)} className="slot" aria-keyshortcuts={String(i + 1)}
              aria-current={activeStudio === studio.id ? "page" : undefined}>
              <span className="slot-num" aria-hidden="true">{i + 1}</span>
              <span className="slot-icon" aria-hidden="true"><Icon name={studio.id} size={26} /></span>
              <span>{studio.short}</span><span className="sr-only"> studio</span>
            </Link>
          ))}
        </nav>
        <div className="hotbar-extra">
          <button type="button" className="btn btn-ghost" onClick={onShortcuts} aria-keyshortcuts={shortcutsKey}>
            <Icon name="keyboard" />Shortcuts<kbd aria-hidden="true">{keyLabel(shortcutsKey)}</kbd>
          </button>
        </div>
      </div>
    </div>
  );
}

function ShortcutsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { keyFor } = usePrefs();
  const k = (action: Parameters<typeof keyFor>[0]) => <Key>{keyLabel(keyFor(action))}</Key>;
  return (
    <Dialog open={open} onClose={onClose} title="Keyboard shortcuts"
      actions={<LinkButton href="/settings#controls" icon="controls">Change shortcuts</LinkButton>}>
      <div className="shortcut-list">
        <span className="keys"><Key>1</Key>–<Key>6</Key></span><span>Switch studio (5 and 6 are planned). In New game, <Key>1</Key>–<Key>9</Key> pick a card</span>
        <span className="keys">{k("new_game")}</span><span>New game</span>
        <span className="keys">{k("search")}</span><span>Search projects and games</span>
        <span className="keys">{k("play")}</span><span>Play, on a game page or in a project</span>
        <span className="keys">{k("director")}</span><span>Open Kiln Director, in a project</span>
        <span className="keys">{k("notifications")}</span><span>Open notifications</span>
        <span className="keys"><Key>E</Key></span><span>Place the selected asset, in Asset Studio</span>
        <span className="keys"><Key>Enter</Key></span><span>Fire it, in the prompt console</span>
        <span className="keys"><Key>Esc</Key></span><span>Close a dialog or Kiln Director</span>
        <span className="keys">{k("shortcuts")}</span><span>Show this list</span>
      </div>
      <p className="small muted">Shortcuts don&apos;t fire while you are typing in a field.</p>
    </Dialog>
  );
}

function SiteFooter() {
  return (
    <footer className="footer">
      <div className="footer-inner">
        <div className="stack-sm" style={{ maxWidth: "60ch" }}>
          <Logo height={22} />
          <span>Local pre-alpha. Runs only on this computer: no accounts, payments, telemetry or public publishing. Kiln is a working name.</span>
        </div>
        <nav className="footer-links" aria-label="Footer">
          {MORE.map((item) => <Link key={item.href} href={item.href}>{item.label}</Link>)}
          {LEGAL.map((item) => <Link key={item.href} href={item.href}>{item.label}</Link>)}
        </nav>
      </div>
    </footer>
  );
}

function GlobalShortcuts({ onShortcuts, onNotifications }: { onShortcuts: () => void; onNotifications: () => void }) {
  const router = useRouter();
  useAction("new_game", () => router.push("/new"));
  useAction("search", () => {
    const input = document.getElementById("global-search");
    if (input && input.offsetParent !== null) input.focus();
  });
  useAction("shortcuts", onShortcuts);
  useAction("notifications", onNotifications);
  return null;
}

/** The builder's level in the header. Tells the builder when a level is reached; the number comes from GET /profile. */
function BuilderChip({ pathname }: { pathname: string }) {
  const toast = useToast();
  const [profile, setProfile] = useState<Profile | null>(null);
  const load = useCallback(() => {
    api<Profile>("/profile").then((next) => {
      setProfile(next);
      try {
        const seen = Number(window.localStorage.getItem("kiln.level_seen") ?? "-1");
        if (seen >= 0 && next.level > seen) {
          playSound("level_up");
          toast("success", `You are now a level ${next.level} ${next.title.toLowerCase()}.`, { title: `Level ${next.level}`, icon: "badge", action: { label: "Profile", href: "/profile" } });
        }
        window.localStorage.setItem("kiln.level_seen", String(next.level));
      } catch { /* private mode: no level notice */ }
    }, () => undefined);
  }, [toast]);
  useEffect(() => { load(); }, [load, pathname]);
  useEffect(() => {
    window.addEventListener("kiln:progress", load);
    return () => window.removeEventListener("kiln:progress", load);
  }, [load]);
  if (!profile) return null;
  const parts = profile.name.trim().split(/\s+/);
  const initials = ((parts[0]?.[0] ?? "K") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
  return (
    <Link href="/profile" className="chip-link builder-chip" title="Builder profile"
      aria-current={pathname === "/profile" ? "page" : undefined} data-testid="builder-chip">
      <span className="avatar" aria-hidden="true">{initials}</span>Level {profile.level}<span className="sr-only">, {profile.title}. Builder profile</span>
    </Link>
  );
}

function Bell({ onOpen }: { onOpen: () => void }) {
  const { unread } = useNotifications();
  const key = usePrefs().keyFor("notifications");
  return (
    <button type="button" className="btn btn-ghost btn-icon bell" aria-label={unread > 0 ? `Notifications, ${unread} new` : "Notifications"}
      title="Notifications" aria-keyshortcuts={key} onClick={onOpen}>
      <Icon name="notifications" />
      {unread > 0 ? <span className="bell-count" aria-hidden="true">{unread}</span> : null}
    </button>
  );
}

function HeaderNewGame() {
  const key = keyLabel(usePrefs().keyFor("new_game"));
  return <LinkButton href="/new" icon="create" shortcut={key} className="header-cta">New game</LinkButton>;
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const openShortcuts = useCallback(() => setShortcutsOpen(true), []);
  const openNotifications = useCallback(() => setNotificationsOpen(true), []);
  useMotionPreference();
  useEffect(() => setMenuOpen(false), [pathname]);
  const home = pathname === "/";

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
          <GlobalSearch />
          <span className="grow" />
          <span className="local-badge"><Badge>Local preview</Badge></span>
          <BuilderChip pathname={pathname} />
          <HeaderNewGame />
          <Bell onOpen={openNotifications} />
          <Link href="/settings" className="btn btn-ghost btn-icon" aria-label="Options" title="Options"
            aria-current={isCurrent(pathname, "/settings") ? "page" : undefined}><Icon name="settings" /></Link>
          <IconButton className="menu-button" label={menuOpen ? "Close navigation" : "Open navigation"} icon={menuOpen ? "x" : "menu"}
            aria-expanded={menuOpen} aria-controls="mobile-nav" onClick={() => setMenuOpen((v) => !v)} />
        </div>
        <nav id="mobile-nav" className="mobile-nav" data-open={menuOpen} aria-label="Primary">
          {[...NAV, ...MORE].map((item) => (
            <Link key={item.href} href={item.href} aria-current={isCurrent(pathname, item.href) ? "page" : undefined}><Icon name={item.icon} />{item.label}</Link>
          ))}
        </nav>
      </header>
      <Hotbar pathname={pathname} onShortcuts={openShortcuts} />
      <main id="main" className={home ? "main" : "main content"} tabIndex={-1}>{children}</main>
      <SiteFooter />
      <GlobalShortcuts onShortcuts={openShortcuts} onNotifications={openNotifications} />
      <ShortcutsDialog open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} />
      <NotificationsList open={notificationsOpen} onClose={() => setNotificationsOpen(false)} />
    </ToastProvider>
    </PrefsProvider>
  );
}
