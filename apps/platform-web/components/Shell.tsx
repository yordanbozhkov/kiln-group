"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api } from "@/lib/api";
import type { ProjectSummary, Release } from "@/lib/types";
import { Badge, Icon, IconButton, LinkButton, Logo, ToastProvider, useDebounced } from "./ui";

const NAV = [
  { href: "/", label: "Home", icon: "home" },
  { href: "/create", label: "Create", icon: "spark" },
  { href: "/projects", label: "Projects", icon: "projects" },
  { href: "/studios", label: "Studios", icon: "studios" },
  { href: "/discover", label: "Discover", icon: "discover" },
  { href: "/library", label: "Library", icon: "library" },
];
const SECONDARY = [
  { href: "/usage", label: "Usage", icon: "usage" },
  { href: "/download", label: "Download", icon: "download" },
  { href: "/docs", label: "Docs", icon: "docs" },
  { href: "/settings", label: "Settings", icon: "settings" },
];

function isCurrent(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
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

function PublicHeader() {
  return (
    <header className="public-header">
      <Link href="/" aria-label="Quanta home"><Logo /></Link>
      <nav className="public-nav" aria-label="Primary">
        <Link href="/create">Create</Link>
        <Link href="/studios">Studios</Link>
        <Link href="/discover">Discover</Link>
        <Link href="/library">Play</Link>
        <Link href="/docs">Resources</Link>
      </nav>
      <span className="grow" />
      <Badge>Local preview</Badge>
      <LinkButton href="/projects" variant="primary">Open Studio</LinkButton>
    </header>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  useMotionPreference();
  useEffect(() => setMenuOpen(false), [pathname]);

  if (pathname === "/") {
    return <ToastProvider><PublicHeader /><main id="main">{children}</main></ToastProvider>;
  }
  return (
    <ToastProvider>
      <a className="sr-only" href="#main">Skip to content</a>
      <div className="shell">
        <aside className="sidebar" data-open={menuOpen} aria-label="Quanta">
          <Link href="/" className="logo" aria-label="Quanta home"><Logo height={24} /></Link>
          <nav className="nav" aria-label="Primary">
            {NAV.map((item) => (
              <Link key={item.href} href={item.href} aria-current={isCurrent(pathname, item.href) ? "page" : undefined}>
                <Icon name={item.icon} />{item.label}
              </Link>
            ))}
          </nav>
          <nav className="nav" aria-label="Resources">
            <div className="nav-label eyebrow">Resources</div>
            {SECONDARY.map((item) => (
              <Link key={item.href} href={item.href} aria-current={isCurrent(pathname, item.href) ? "page" : undefined}>
                <Icon name={item.icon} />{item.label}
              </Link>
            ))}
          </nav>
          <div className="sidebar-foot small muted">
            <div className="row-tight" style={{ marginBottom: 6 }}><Badge>Local preview</Badge></div>
            Pre-alpha. Runs only on this computer. No accounts, billing or public publishing.
          </div>
        </aside>
        <div className="main">
          <header className="topbar">
            <IconButton className="menu-button" label={menuOpen ? "Close navigation" : "Open navigation"} icon={menuOpen ? "x" : "menu"}
              aria-expanded={menuOpen} onClick={() => setMenuOpen((v) => !v)} />
            <GlobalSearch />
            <span className="grow" />
            <LinkButton href="/create" variant="primary" icon="create">New project</LinkButton>
          </header>
          <main id="main" className="content" onClick={() => { if (menuOpen) setMenuOpen(false); }}>{children}</main>
        </div>
      </div>
    </ToastProvider>
  );
}
