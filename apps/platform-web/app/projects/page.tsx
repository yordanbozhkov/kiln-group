"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { formatWhen, titleCase } from "@/lib/format";
import type { Project, ProjectSummary } from "@/lib/types";
import { Badge, Button, ConfirmDialog, Dialog, Empty, ErrorState, Field, LinkButton, Loading, useDebounced, useLoad, useToast } from "@/components/ui";

export default function ProjectsPage() {
  const router = useRouter();
  const toast = useToast();
  const loaded = useLoad<{ projects: ProjectSummary[] }>("projects", (signal) => api("/projects", { signal }));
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
  const remove = () => deleting && act("delete", async () => {
    await api(`/projects/${deleting.id}`, { method: "DELETE" });
    toast("success", `Deleted “${deleting.name}”`);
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
        <LinkButton href="/new" variant="primary" icon="create" shortcut="N">New game</LinkButton>
      </div>
      {loaded.data === null && loaded.loading ? <Loading label="Loading projects" lines={4} /> : null}
      {loaded.data === null && loaded.error ? <ErrorState error={loaded.error} onRetry={loaded.reload} /> : null}
      {loaded.data && total === 0 ? (
        <Empty title="Your first world starts here" action={<LinkButton href="/new" variant="primary" size="lg" icon="create" shortcut="N">New game</LinkButton>}>
          Start from a gallery preset, or choose the camera, genre, look and world yourself.
        </Empty>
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
                <article key={p.id} className="card">
                  <div className="card-body">
                    <h3 className="truncate"><Link className="card-link" href={`/projects/${p.id}`}>{p.name}</Link></h3>
                    <div className="row-tight">
                      <Badge>{titleCase(p.genre)}</Badge><Badge>{titleCase(p.biome)}</Badge><Badge>Revision {p.current_revision}</Badge>
                      {p.origin.kind === "showcase" ? <Badge kind="accent">Showcase</Badge> : null}
                    </div>
                    <span className="small muted">Edited {formatWhen(p.updated_at)} · created {formatWhen(p.created_at)}</span>
                  </div>
                  <div className="card-actions">
                    <Button onClick={() => router.push(`/projects/${p.id}/game`)}>Open</Button>
                    <Button variant="ghost" icon="copy" loading={busy === `dup-${p.id}`} onClick={() => duplicate(p)}>Duplicate</Button>
                    <Button variant="ghost" icon="edit" onClick={() => { setRenaming(p); setNewName(p.name); }}>Rename</Button>
                    <Button variant="ghost" icon="trash" onClick={() => setDeleting(p)}>Delete</Button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      ) : null}
      <ConfirmDialog open={deleting !== null} danger busy={busy === "delete"} title={`Delete “${deleting?.name ?? ""}”?`} confirmLabel="Delete project"
        onClose={() => setDeleting(null)} onConfirm={remove}
        body={<>The project and its revision history will be removed from your project list. Releases already built from it stay installed and playable.</>} />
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
