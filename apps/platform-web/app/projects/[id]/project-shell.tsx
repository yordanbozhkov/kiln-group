"use client";

import { useParams, usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api, isNotFound } from "@/lib/api";
import type { Project } from "@/lib/types";
import { CompanionPanel, DIRECTOR_PANEL_ID } from "@/components/DirectorDrawer";
import { GameOver, LoadFailed } from "@/components/game-ui";
import { useAction } from "@/components/Prefs";
import { ProjectProvider, useProject } from "@/components/project";
import { rememberProject } from "@/components/Shell";
import { Badge, Button, Icon, IconButton, LinkButton, Loading, useLoad, usePageTitle, useShortcut } from "@/components/ui";

const PAGE_NAMES: Record<string, string> = {
  "": "Overview", game: "Game Studio", world: "World Studio", gameplay: "Gameplay Studio", assets: "Asset Studio",
  characters: "Character Studio", sound: "Sound Studio", playtest: "Playtest", publish: "Publish",
};

/**
 * The project's own row: its name, revision, whether the current revision is built, undo, redo and Kiln Director.
 * The way back to Projects, the studios, Playtest and Publish are on the project bar above (components/Shell.tsx).
 */
function WorkspaceHead() {
  const { project, mutate, busy } = useProject();
  const pathname = usePathname();
  const router = useRouter();
  const [directorOpen, setDirectorOpen] = useState(false);
  const directorButton = useRef<HTMLSpanElement>(null);
  const closeDirector = useCallback(() => {
    setDirectorOpen(false);
    // Focus goes back to the button that opens the panel, whichever way it was closed (button, Esc or the shortcut).
    window.requestAnimationFrame(() => directorButton.current?.querySelector("button")?.focus());
  }, []);
  const toggleDirector = () => { if (directorOpen) closeDirector(); else setDirectorOpen(true); };
  const directorKey = useAction("director", toggleDirector);
  const base = `/projects/${project.id}`;
  const section = pathname.slice(base.length + 1).split("/")[0] ?? "";
  const canUndo = project.history.can_undo && !busy;
  const canRedo = project.history.can_redo && !busy;
  const undo = () => { void mutate(`${base}/undo`, {}, "Undone. A new revision was saved."); };
  const redo = () => { void mutate(`${base}/redo`, {}, "Redone. A new revision was saved."); };

  useEffect(() => { rememberProject({ id: project.id, name: project.name }); }, [project.id, project.name]);
  usePageTitle(`${PAGE_NAMES[section] ?? "Project"} · ${project.name}`);

  // Ctrl+Z and Ctrl+Shift+Z (or Ctrl+Y) undo and redo project revisions, except while typing in a field or in a dialog.
  useShortcut("z", undo, canUndo, { ctrl: true });
  useShortcut("z", redo, canRedo, { ctrl: true, shift: true });
  useShortcut("y", redo, canRedo, { ctrl: true });
  // From anywhere in the project: go to the Fire step, and to Publish. Game Studio and Publish bind their own.
  useAction("fire", () => router.push(`${base}/game#fire`), section !== "game");
  useAction("publish", () => router.push(`${base}/publish`), section !== "publish");

  return (
    <div className="workspace-head">
      <div className="spread">
        <div className="row">
          <h1>{project.name}</h1>
          <Badge>Revision {project.current_revision}</Badge>
          {project.current_build
            ? <Badge kind="success"><Icon name="check" size={12} />Built</Badge>
            : <Badge kind="warning">Not built yet</Badge>}
        </div>
        <div className="row-tight">
          <IconButton label="Undo last change (Ctrl+Z)" icon="undo" disabled={!canUndo} aria-keyshortcuts="Control+Z" onClick={undo} />
          <IconButton label="Redo (Ctrl+Shift+Z)" icon="redo" disabled={!canRedo} aria-keyshortcuts="Control+Shift+Z" onClick={redo} />
          <span ref={directorButton}>
            <Button icon="spark" shortcut={directorKey} aria-expanded={directorOpen} aria-controls={directorOpen ? DIRECTOR_PANEL_ID : undefined}
              onClick={toggleDirector}>Kiln Director</Button>
          </span>
        </div>
      </div>
      <CompanionPanel open={directorOpen} onClose={closeDirector} />
    </div>
  );
}

/** The project workspace in the browser. The server layout beside it has already answered 404 for a project that
 *  does not exist; this still covers one deleted while the page is open, and a service that cannot be reached. */
export default function ProjectShell({ children }: { children: ReactNode }) {
  const { id } = useParams<{ id: string }>();
  const loaded = useLoad<Project>(id, (signal) => api<Project>(`/projects/${id}`, { signal }));
  usePageTitle(loaded.data === null ? (loaded.loading ? "Loading project" : "Project not available") : null);
  if (loaded.data === null) {
    if (loaded.loading) return <Loading label="Loading project" lines={5} minHeight={420} />;
    if (isNotFound(loaded.failure)) {
      return <GameOver scene="not-found" title="This project doesn't exist" action={<LinkButton href="/projects" variant="primary">Open another project</LinkButton>}>
        It may have been deleted, or the link is wrong. Deleted projects can be restored from the Projects page.</GameOver>;
    }
    // A wrong address (400) gets no "Try again": LoadFailed leaves it out when trying again cannot help.
    return <LoadFailed error={loaded.failure ?? loaded.error ?? "The project could not be loaded."} onRetry={loaded.reload} what="this project" />;
  }
  return (
    <ProjectProvider project={loaded.data} setProject={loaded.setData} reload={loaded.reload}>
      <WorkspaceHead />
      {children}
    </ProjectProvider>
  );
}
