"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { formatWhen } from "@/lib/format";
import type { DeletedProject, Project, ProjectSummary } from "@/lib/types";
import { BuilderLine, EmptySlot, GameOver, LoadFailed, SaveSlotCard } from "@/components/game-ui";
import { LaunchStatus, useLaunch } from "@/components/launch";
import { keyLabel, useAction, usePrefs } from "@/components/Prefs";
import { LAST_PROJECT_KEY, forgetProject, forgetProjectList, rememberProject, useProfile } from "@/components/Shell";
import type { LastProject } from "@/components/Shell";
import { Button, ConfirmDialog, Dialog, Empty, ErrorState, Field, LinkButton, LoadingCards, focusPageHeading, moveFocusByArrows, useDebounced, useLoad, useToast } from "@/components/ui";

/** How many projects are asked for at a time. The API says how many there are in all (`total`). */
const PAGE = 60;
interface ProjectPage { projects: ProjectSummary[]; total?: number; offset?: number }

export default function ProjectsPage() {
  const toast = useToast();
  const router = useRouter();
  const prefs = usePrefs();
  const newGameKey = prefs.keyFor("new_game");
  const newKey = newGameKey ? keyLabel(newGameKey) : undefined;
  const launch = useLaunch();
  const profile = useProfile();
  const loaded = useLoad<ProjectPage>("projects", (signal) => api(`/projects?limit=${PAGE}`, { signal }));
  const deleted = useLoad<{ projects: DeletedProject[] }>("projects-deleted", (signal) => api("/projects/deleted", { signal }));
  // Pages after the first, added by "Show more". A reload starts again from the first page.
  const [more, setMore] = useState<ProjectSummary[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  useEffect(() => { setMore([]); }, [loaded.data]);
  const [playing, setPlaying] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<"modified" | "name">("modified");
  const [deleting, setDeleting] = useState<ProjectSummary | null>(null);
  const [renaming, setRenaming] = useState<ProjectSummary | null>(null);
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const needle = useDebounced(query.trim().toLowerCase(), 200);
  const grid = useRef<HTMLDivElement>(null);
  /** After a delete: the card that was removed, and the one that should get focus once the list is drawn without it. */
  const afterDelete = useRef<{ gone: string; next: string | null } | null>(null);

  const projects = useMemo(() => {
    const first = loaded.data?.projects ?? [];
    const seen = new Set(first.map((p) => p.id));
    return [...first, ...more.filter((p) => !seen.has(p.id))];
  }, [loaded.data, more]);
  const total = Math.max(loaded.data?.total ?? 0, projects.length);
  const visible = useMemo(() => {
    const list = projects.filter((p) => `${p.name} ${p.genre} ${p.biome}`.toLowerCase().includes(needle));
    return [...list].sort((a, b) => sort === "name" ? a.name.localeCompare(b.name) : b.updated_at.localeCompare(a.updated_at));
  }, [projects, needle, sort]);

  // Focus must not be left on a card that no longer exists: after a delete it goes to the next card, or to the heading.
  useEffect(() => {
    const pending = afterDelete.current;
    if (!pending || projects.some((p) => p.id === pending.gone)) return;      // still listed: the new list has not arrived
    afterDelete.current = null;
    const frame = window.requestAnimationFrame(() => {
      const active = document.activeElement;
      if (active && active !== document.body && active.isConnected) return;     // focus is already somewhere real
      const card = pending.next ? grid.current?.querySelector<HTMLElement>(`[data-project="${pending.next}"] .card-link`) : null;
      if (card) card.focus(); else focusPageHeading();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [projects]);

  const act = async (key: string, run: () => Promise<void>) => {
    setBusy(key);
    try { await run(); } catch (err) { toast("error", errorMessage(err), { error: err }); } finally { setBusy(null); }
  };
  const refresh = () => { forgetProjectList(); loaded.reload(); deleted.reload(); };
  const showMore = async () => {
    setLoadingMore(true);
    try {
      const next = await api<ProjectPage>(`/projects?limit=${PAGE}&offset=${projects.length}`);
      setMore((list) => [...list, ...next.projects]);
    } catch (err) { toast("error", errorMessage(err), { error: err }); } finally { setLoadingMore(false); }
  };
  const duplicate = (p: ProjectSummary) => act(`dup-${p.id}`, async () => {
    const copy = await api<Project>(`/projects/${p.id}/duplicate`, { method: "POST", idempotent: true });
    toast("success", `Duplicated as “${copy.name}”`);
    refresh();
  });
  const play = (p: ProjectSummary) => {
    if (!p.latest_build) return;
    setPlaying(p.id);
    void launch.start(`/releases/${p.latest_build.id}/launch`).finally(() => { setPlaying(null); loaded.reload(); });
  };
  const restore = (p: { id: string; name: string }) => act(`restore-${p.id}`, async () => {
    const back = await api<Project>(`/projects/${p.id}/restore`, { method: "POST" });
    toast("success", `“${back.name}” is back in your projects, with its revisions and builds.`, { title: "Project restored" });
    refresh();
  });
  const remove = () => deleting && act("delete", async () => {
    const gone = deleting;
    await api(`/projects/${gone.id}`, { method: "DELETE" });
    const at = visible.findIndex((p) => p.id === gone.id);
    afterDelete.current = { gone: gone.id, next: (visible[at + 1] ?? visible[at - 1])?.id ?? null };
    forgetProject(gone.id);
    toast("success", `“${gone.name}” was moved to Recently deleted. It can be restored from there.`,
      { title: "Project deleted", action: { label: "Restore", onClick: () => void restore(gone) } });
    setDeleting(null);
    refresh();
  });
  const rename = () => renaming && act("rename", async () => {
    const renamed = await api<Project>(`/projects/${renaming.id}`, { method: "PATCH", body: { name: newName.trim() } });
    // The new name is a new revision. Show it everywhere the old one was shown: this list, search and the project bar.
    try {
      const last = JSON.parse(window.localStorage.getItem(LAST_PROJECT_KEY) ?? "null") as LastProject | null;
      if (last?.id === renamed.id) rememberProject({ id: renamed.id, name: renamed.name });
    } catch { /* nothing remembered */ }
    toast("success", `Renamed to “${renamed.name}”. Saved as revision ${renamed.current_revision}.`);
    setRenaming(null);
    refresh();
  });

  // Continue (shortcut): the project at the top of the list, the same place its Continue button goes.
  const continueKey = useAction("continue", () => { if (visible[0]) router.push(`/projects/${visible[0].id}/game`); }, visible.length > 0);

  const gone = deleted.data?.projects ?? [];
  return (
    <div>
      <div className="page-head">
        <div><h1>Projects</h1><p>Every project is a versioned game specification kept on this computer. Changes create new revisions; nothing is overwritten.</p></div>
        <LinkButton href="/new" variant="primary" icon="create" shortcut={newKey}>New game</LinkButton>
      </div>
      {profile ? <BuilderLine profile={profile} action={<LinkButton href="/profile" variant="ghost" icon="player-card">Builder profile</LinkButton>} /> : null}
      {launch.launch || launch.error ? <div style={{ marginBottom: 20 }}><LaunchStatus state={launch} /></div> : null}
      {loaded.data === null && loaded.loading ? <LoadingCards label="Loading projects" /> : null}
      {loaded.data === null && loaded.error ? <LoadFailed error={loaded.failure ?? loaded.error} onRetry={loaded.reload} what="your projects" /> : null}
      {loaded.data && total === 0 ? (
        <GameOver scene="empty-projects" alert={false} title="Your first world starts here"
          action={<LinkButton href="/new" variant="primary" size="lg" icon="create" shortcut={newKey}>New game</LinkButton>}>
          Start from a gallery preset, or choose the camera, genre, look and world yourself.
        </GameOver>
      ) : null}
      {loaded.data && total > 0 ? (
        <>
          <div className="toolbar">
            <div className="field wide">
              <label htmlFor="project-search">Search projects</label>
              <input id="project-search" data-page-search="" className="input" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Name, game type or biome" />
            </div>
            <div className="field">
              <label htmlFor="project-sort">Sort by</label>
              <select id="project-sort" className="select" value={sort} onChange={(e) => setSort(e.target.value as "modified" | "name")}>
                <option value="modified">Last modified</option><option value="name">Name</option>
              </select>
            </div>
            <span className="small muted" role="status" style={{ paddingBottom: 8 }}>{visible.length} of {total} project{total === 1 ? "" : "s"}</span>
          </div>
          {visible.length === 0 ? (
            <Empty title="No projects match" action={<Button onClick={() => setQuery("")}>Clear search</Button>}>
              Nothing matches “{query}”{projects.length < total ? ` in the ${projects.length} projects loaded so far. Show more to search the rest` : ""}.
            </Empty>
          ) : (
            <div className="grid-wide" ref={grid} onKeyDown={(e) => moveFocusByArrows(e, ".card-link, .empty-slot")}>
              {visible.map((p, i) => (
                <SaveSlotCard key={p.id} project={p} busy={busy !== null || launch.active || launch.starting} playing={playing === p.id}
                  continueKey={i === 0 ? continueKey : undefined}
                  onPlay={play} onDuplicate={duplicate} onRename={(x) => { setRenaming(x); setNewName(x.name); }} onDelete={setDeleting} />
              ))}
              {needle === "" ? <EmptySlot shortcut={newKey} /> : null}
            </div>
          )}
          {projects.length < total ? (
            <div className="row" style={{ marginTop: 20 }}>
              <Button onClick={() => void showMore()} loading={loadingMore}>Show more projects</Button>
              <span className="small muted">Showing {projects.length} of {total}. Search and sorting cover the ones shown.</span>
            </div>
          ) : null}
        </>
      ) : null}
      {deleted.data === null && deleted.error && loaded.data ? <div style={{ marginTop: 24 }}><ErrorState error={deleted.error} onRetry={deleted.reload} /></div> : null}
      {gone.length > 0 ? (
        <details className="panel deleted-projects" style={{ marginTop: 24 }} data-testid="deleted-projects">
          <summary><h2 style={{ display: "inline" }}>Recently deleted</h2> <span className="small muted">{gone.length} project{gone.length === 1 ? "" : "s"}</span></summary>
          <p className="small muted" style={{ marginTop: 12 }}>Deleted projects are kept on this computer with every revision and build. Restore one to work on it again.</p>
          <ul className="list" aria-label="Recently deleted projects" style={{ marginTop: 8 }}>
            {gone.map((p) => (
              <li key={p.id} className="list-item">
                <div className="grow" style={{ minWidth: 0 }}>
                  <div className="truncate">{p.name}</div>
                  <div className="small muted">Deleted {formatWhen(p.deleted_at).toLowerCase()} · revision {p.current_revision}</div>
                </div>
                <Button icon="undo" loading={busy === `restore-${p.id}`} disabled={busy !== null} aria-label={`Restore ${p.name}`} onClick={() => void restore(p)}>Restore</Button>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      <ConfirmDialog open={deleting !== null} danger busy={busy === "delete"} title={`Delete ${deleting?.name ?? ""}?`} confirmLabel="Delete project"
        onClose={() => setDeleting(null)} onConfirm={remove}
        body={deleting && (deleting.builds ?? 0) > 0
          ? <>The project leaves your projects and moves to Recently deleted on this page, with its revision history. You can restore it from there. Its {deleting.builds} build{deleting.builds === 1 ? " stays" : "s stay"} installed and playable, with {deleting.builds === 1 ? "its" : "their"} saves.</>
          : <>The project leaves your projects and moves to Recently deleted on this page, with its revision history. You can restore it from there. It has no builds.</>} />
      <Dialog open={renaming !== null} onClose={() => setRenaming(null)} title="Rename project" busy={busy === "rename"}
        actions={<><Button onClick={() => setRenaming(null)} disabled={busy === "rename"}>Cancel</Button>
          <Button variant="primary" loading={busy === "rename"} disabled={newName.trim().length === 0} onClick={rename}>Save name</Button></>}>
        <Field label="Project name" hint="1 to 100 characters. Saving the name makes a new revision. The in-game title is edited in Game Studio.">
          {(id, describedBy) => <input id={id} aria-describedby={describedBy} className="input" maxLength={100} value={newName}
            onChange={(e) => setNewName(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && newName.trim() && busy === null) void rename(); }} />}
        </Field>
      </Dialog>
    </div>
  );
}
