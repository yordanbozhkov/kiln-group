"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api } from "@/lib/api";
import type { Project } from "@/lib/types";
import { CompanionPanel } from "@/components/DirectorDrawer";
import { GameOver, LoadFailed } from "@/components/game-ui";
import { useAction } from "@/components/Prefs";
import { ProjectProvider, useProject } from "@/components/project";
import { rememberProject } from "@/components/Shell";
import { Badge, Button, Icon, IconButton, LinkButton, Loading, useLoad } from "@/components/ui";

const SECTIONS = [
  { slug: "", label: "Overview", icon: "home" },
  { slug: "playtest", label: "Playtest", icon: "playtest" },
  { slug: "publish", label: "Publish", icon: "publish" },
];
const STUDIO_NAMES: Record<string, string> = {
  game: "Game Studio", world: "World Studio", gameplay: "Gameplay Studio", assets: "Asset Studio",
  characters: "Character Studio", sound: "Sound Studio", playtest: "Playtest", publish: "Publish",
};

function typing(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  return !!el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
}

function WorkspaceHead() {
  const { project, mutate, busy } = useProject();
  const pathname = usePathname();
  const [directorOpen, setDirectorOpen] = useState(false);
  const directorButton = useRef<HTMLSpanElement>(null);
  const directorKey = useAction("director", () => setDirectorOpen((v) => !v));
  const closeDirector = () => { setDirectorOpen(false); directorButton.current?.querySelector("button")?.focus(); };
  const base = `/projects/${project.id}`;
  const section = pathname.slice(base.length + 1).split("/")[0] ?? "";
  const canUndo = project.history.can_undo && !busy;
  const canRedo = project.history.can_redo && !busy;

  useEffect(() => { rememberProject({ id: project.id, name: project.name }); }, [project.id, project.name]);

  // Ctrl+Z / Ctrl+Shift+Z (or Ctrl+Y) undo and redo project revisions, except while typing in a field.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || typing(e.target) || document.querySelector("dialog[open]")) return;
      const key = e.key.toLowerCase();
      if (key === "z" && !e.shiftKey && canUndo) { e.preventDefault(); void mutate(`${base}/undo`, {}, "Undone. A new revision was saved."); }
      else if (((key === "z" && e.shiftKey) || key === "y") && canRedo) { e.preventDefault(); void mutate(`${base}/redo`, {}, "Redone. A new revision was saved."); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [base, canRedo, canUndo, mutate]);

  return (
    <div className="workspace-head">
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link href="/projects">Projects</Link><Icon name="chevron" size={12} />
        {section ? <><Link href={base}>{project.name}</Link><Icon name="chevron" size={12} /><span className="secondary">{STUDIO_NAMES[section] ?? section}</span></>
          : <span className="secondary">{project.name}</span>}
      </nav>
      <div className="spread">
        <div className="row">
          <h1>{project.name}</h1>
          <Badge>Revision {project.current_revision}</Badge>
          {project.current_build
            ? <Badge kind="success"><Icon name="check" size={12} />Fired</Badge>
            : <Badge kind="warning">Not fired yet</Badge>}
        </div>
        <div className="row-tight">
          <IconButton label="Undo last change (Ctrl+Z)" icon="undo" disabled={!canUndo} aria-keyshortcuts="Control+Z"
            onClick={() => mutate(`${base}/undo`, {}, "Undone. A new revision was saved.")} />
          <IconButton label="Redo (Ctrl+Shift+Z)" icon="redo" disabled={!canRedo} aria-keyshortcuts="Control+Shift+Z"
            onClick={() => mutate(`${base}/redo`, {}, "Redone. A new revision was saved.")} />
          <span ref={directorButton}><Button icon="spark" shortcut={directorKey} aria-expanded={directorOpen} onClick={() => setDirectorOpen((v) => !v)}>Kiln Director</Button></span>
        </div>
      </div>
      <nav className="tabs" aria-label="Project">
        {SECTIONS.map((tab) => {
          const href = tab.slug ? `${base}/${tab.slug}` : base;
          return (
            <Link key={tab.slug} href={href} aria-current={pathname === href ? "page" : undefined}>
              <Icon name={tab.icon} size={18} />{tab.label}
            </Link>
          );
        })}
      </nav>
      <CompanionPanel open={directorOpen} onClose={closeDirector} />
    </div>
  );
}

export default function ProjectLayout({ children }: { children: ReactNode }) {
  const { id } = useParams<{ id: string }>();
  const loaded = useLoad<Project>(id, (signal) => api<Project>(`/projects/${id}`, { signal }));
  if (loaded.data === null) {
    if (loaded.loading) return <Loading label="Loading project" lines={5} />;
    if (loaded.error?.startsWith("No such")) {
      return <GameOver scene="not-found" title="This project doesn't exist" action={<LinkButton href="/projects" variant="primary">Open another project</LinkButton>}>
        It may have been deleted, or the link is wrong.</GameOver>;
    }
    return <LoadFailed error={loaded.error ?? "Unknown error"} onRetry={loaded.reload} what="this project" />;
  }
  return (
    <ProjectProvider project={loaded.data} setProject={loaded.setData} reload={loaded.reload}>
      <WorkspaceHead />
      {children}
    </ProjectProvider>
  );
}
