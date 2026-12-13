"use client";

import { useMemo, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { Profile, Project, ProjectSummary } from "@/lib/types";
import { EmptySlot, GameOver, LoadFailed, PlayerCard, SaveSlotCard } from "@/components/game-ui";
import { LaunchStatus, useLaunch } from "@/components/launch";
import { keyLabel, usePrefs } from "@/components/Prefs";
import { Button, ConfirmDialog, Dialog, Empty, Field, LinkButton, Loading, useDebounced, useLoad, useToast } from "@/components/ui";

export default function ProjectsPage() {
  const toast = useToast();
  const prefs = usePrefs();
  const newKey = keyLabel(prefs.keyFor("new_game"));
  const launch = useLaunch();
  const loaded = useLoad<{ projects: ProjectSummary[] }>("projects", (signal) => api("/projects", { signal }));
  const profile = useLoad<Profile>("profile", (signal) => api("/profile", { signal }));
  const [playing, setPlaying] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<"modified" | "name">("modified");
  const [deleting, setDeleting] = useState<ProjectSummary | null>(null);
  const [renaming, setRenaming] = useState<ProjectSummary | null>(null);
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const needle = useDebounced(query.trim().toLowerCase(), 200);

  const visible = useMemo(() => {
    const list = (loaded.data?.projects ?? []).filter((p) => `${p.name} ${p.genre} ${p.biome}`.toLowerCase().includes(needle));
    return [...list].sort((a, b) => sort === "name" ? a.name.localeCompare(b.name) : b.updated_at.localeCompare(a.updated_at));
  }, [loaded.data, needle, sort]);

  const act = async (key: string, run: () => Promise<void>) => {
    setBusy(key);
    try { await run(); } catch (err) { toast("error", errorMessage(err)); } finally { setBusy(null); }
  };
  const duplicate = (p: ProjectSummary) => act(`dup-${p.id}`, async () => {
    const copy = await api<Project>(`/projects/${p.id}/duplicate`, { method: "POST", idempotent: true });
    toast("success", `Duplicated as “${copy.name}”`);
    loaded.reload();
  });
  const play = (p: ProjectSummary) => {
    if (!p.latest_build) return;
    setPlaying(p.id);
    void launch.start(`/releases/${p.latest_build.id}/launch`).finally(() => { setPlaying(null); loaded.reload(); });
  };
  const remove = () => deleting && act("delete", async () => {
    await api(`/projects/${deleting.id}`, { method: "DELETE" });
    toast("success", `“${deleting.name}” is no longer in your projects.`, { title: "Project deleted" });
    setDeleting(null);
    loaded.reload();
  });
  const rename = () => renaming && act("rename", async () => {
    await api(`/projects/${renaming.id}`, { method: "PATCH", body: { name: newName } });
    toast("success", "Project renamed");
    setRenaming(null);
    loaded.reload();
  });

  const total = loaded.data?.projects.length ?? 0;
  return (
    <div>
      <div className="page-head">
        <div><h1>Projects</h1><p>Every project is a versioned game specification. Changes create new revisions; nothing is overwritten.</p></div>
        <LinkButton href="/new" variant="primary" icon="create" shortcut={newKey}>New game</LinkButton>
      </div>
      {profile.data ? (
        <div style={{ marginBottom: 24 }}>
          <PlayerCard profile={profile.data} compact action={<LinkButton href="/profile" icon="player-card">Builder profile</LinkButton>} />
        </div>
      ) : null}
      {launch.launch || launch.error ? <div style={{ marginBottom: 20 }}><LaunchStatus state={launch} /></div> : null}
      {loaded.data === null && loaded.loading ? <Loading label="Loading projects" lines={4} /> : null}
      {loaded.data === null && loaded.error ? <LoadFailed error={loaded.error} onRetry={loaded.reload} what="your projects" /> : null}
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
              <input id="project-search" className="input" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Name, game type or biome" />
            </div>
            <div className="field">
              <label htmlFor="project-sort">Sort by</label>
              <select id="project-sort" className="select" value={sort} onChange={(e) => setSort(e.target.value as "modified" | "name")}>
                <option value="modified">Last modified</option><option value="name">Name</option>
              </select>
            </div>
            <span className="small muted" aria-live="polite" style={{ paddingBottom: 8 }}>{visible.length} of {total} project{total === 1 ? "" : "s"}</span>
          </div>
          {visible.length === 0 ? (
            <Empty title="No projects match" action={<Button onClick={() => setQuery("")}>Clear search</Button>}>Nothing matches “{query}”.</Empty>
          ) : (
            <div className="grid-wide">
              {visible.map((p) => (
                <SaveSlotCard key={p.id} project={p} busy={busy !== null || launch.active || launch.starting} playing={playing === p.id}
                  onPlay={play} onDuplicate={duplicate} onRename={(x) => { setRenaming(x); setNewName(x.name); }} onDelete={setDeleting} />
              ))}
              {needle === "" ? <EmptySlot shortcut={newKey} /> : null}
            </div>
          )}
        </>
      ) : null}
      <ConfirmDialog open={deleting !== null} danger busy={busy === "delete"} title={`Delete ${deleting?.name ?? ""}?`} confirmLabel="Delete project"
        onClose={() => setDeleting(null)} onConfirm={remove}
        body={deleting && (deleting.builds ?? 0) > 0
          ? <>The project and its revision history are removed from your projects. Its {deleting.builds} build{deleting.builds === 1 ? " stays" : "s stay"} installed and playable, with {deleting.builds === 1 ? "its" : "their"} saves.</>
          : <>The project and its revision history are removed from your projects. It has no builds.</>} />
      <Dialog open={renaming !== null} onClose={() => setRenaming(null)} title="Rename project" busy={busy === "rename"}
        actions={<><Button onClick={() => setRenaming(null)} disabled={busy === "rename"}>Cancel</Button>
          <Button variant="primary" loading={busy === "rename"} disabled={newName.trim().length === 0} onClick={rename}>Save name</Button></>}>
        <Field label="Project name" hint="1 to 100 characters. The in-game title is edited in Game Studio.">
          {(id, describedBy) => <input id={id} aria-describedby={describedBy} className="input" maxLength={100} value={newName} autoFocus
            onChange={(e) => setNewName(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && newName.trim()) void rename(); }} />}
        </Field>
      </Dialog>
    </div>
  );
}
