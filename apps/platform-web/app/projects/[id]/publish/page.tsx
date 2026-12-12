"use client";

import Link from "next/link";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { formatWhen } from "@/lib/format";
import type { Release } from "@/lib/types";
import { Capture } from "@/components/GameCard";
import { useProject } from "@/components/project";
import { Badge, Button, ConfirmDialog, Empty, ErrorState, Icon, LinkButton, Loading, Notice, useLoad, useToast } from "@/components/ui";

export default function PublishPage() {
  const { project, reload } = useProject();
  const toast = useToast();
  const base = `/projects/${project.id}`;
  const builds = useLoad<{ builds: Release[] }>(`builds:${project.id}:${project.current_revision}:${project.builds}`, (signal) => api(`${base}/builds`, { signal }));
  const [publishing, setPublishing] = useState<Release | null>(null);
  const [unlisting, setUnlisting] = useState<Release | null>(null);
  const [busy, setBusy] = useState(false);
  const list = builds.data?.builds ?? [];
  const current = project.current_build;

  const publish = async () => {
    if (!publishing) return;
    setBusy(true);
    try {
      await api<Release>(`${base}/releases`, { method: "POST", body: { revision: publishing.revision, confirm: true }, idempotent: true });
      toast("success", `Revision ${publishing.revision} is now listed in Discover on this computer`);
      setPublishing(null); builds.reload(); reload();
    } catch (err) { toast("error", errorMessage(err)); } finally { setBusy(false); }
  };
  const unlist = async () => {
    if (!unlisting) return;
    setBusy(true);
    try {
      await api(`/releases/${unlisting.id}`, { method: "DELETE" });
      toast("success", "Removed from Discover. The build and its saves are kept.");
      setUnlisting(null); builds.reload(); reload();
    } catch (err) { toast("error", errorMessage(err)); } finally { setBusy(false); }
  };

  return (
    <div className="stack">
      <Notice kind="info" title="Publishing is local only">
        A local release appears in Discover and Library on this computer. Nothing is uploaded, shared or made public, and public publishing is not part of this pre-alpha.
      </Notice>
      <section className="panel stack" aria-labelledby="current-title">
        <div className="panel-head"><h2 id="current-title">Current revision</h2><Badge>Revision {project.current_revision}</Badge></div>
        {current ? (
          <div className="row" style={{ alignItems: "flex-start" }}>
            <div className="card-media" style={{ width: 280, borderRadius: 10, overflow: "hidden", flex: "none" }}><Capture release={current} /></div>
            <div className="stack-sm grow">
              <div className="row-tight">
                {current.runtime_validated ? <Badge kind="success"><Icon name="check" size={12} />Game Check passed</Badge> : <Badge kind="warning">Not runtime-checked</Badge>}
                {current.listed ? <Badge kind="accent">Listed in Discover</Badge> : <Badge>Not listed</Badge>}
              </div>
              <p className="secondary">{current.summary.title}: {current.summary.objectives.length} objectives, {current.summary.counts.entities} placed objects, {current.files ?? 9} data files.</p>
              {!current.runtime_validated ? <Notice kind="warning">This build was not checked in the runtime, so it may not be completable. You can still list it locally.</Notice> : null}
              <div className="row-tight">
                {current.listed
                  ? <><LinkButton href={`/games/${current.id}`} icon="external">View game page</LinkButton><Button variant="ghost" onClick={() => setUnlisting(current)}>Remove from Discover</Button></>
                  : <Button variant="primary" icon="publish" onClick={() => setPublishing(current)}>Publish locally</Button>}
              </div>
            </div>
          </div>
        ) : (
          <Empty title="Generate this revision first" action={<LinkButton href={`${base}/game`} variant="primary" icon="spark">Open Game Studio</LinkButton>}>
            Only generated revisions can be published, because a release is the validated package itself.
          </Empty>
        )}
      </section>
      <section className="panel stack" aria-labelledby="builds-title">
        <h2 id="builds-title">All builds of this project</h2>
        {builds.data === null && builds.loading ? <Loading label="Loading builds" /> : null}
        {builds.data === null && builds.error ? <ErrorState error={builds.error} onRetry={builds.reload} /> : null}
        {builds.data && list.length === 0 ? <p className="muted">No builds yet.</p> : null}
        {list.length > 0 ? (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Builds of this project table">
            <table className="table">
              <thead><tr><th scope="col">Revision</th><th scope="col">Built</th><th scope="col">Game Check</th><th scope="col">Discover</th><th scope="col">Release</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>
                {list.map((b) => (
                  <tr key={b.id}>
                    <td>{b.revision}{b.revision === project.current_revision ? <> <Badge kind="accent">Current</Badge></> : null}</td>
                    <td>{formatWhen(b.created_at)}</td>
                    <td>{b.runtime_validated ? "Passed" : "Not run"}</td>
                    <td>{b.listed ? <>Listed {b.listed_at ? formatWhen(b.listed_at) : ""}</> : "Not listed"}</td>
                    <td className="mono small"><Link className="link" href={`/games/${b.id}`}>{b.id}</Link></td>
                    <td>{b.listed ? <Button variant="ghost" onClick={() => setUnlisting(b)}>Remove</Button> : <Button variant="ghost" onClick={() => setPublishing(b)}>Publish</Button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
        <p className="small muted">Builds are immutable. One revision of a game is listed at a time: publishing another replaces it in Discover, and older builds stay installed.</p>
      </section>
      <ConfirmDialog open={publishing !== null} title={`Publish revision ${publishing?.revision ?? ""} locally?`} confirmLabel="Publish locally" busy={busy}
        onClose={() => setPublishing(null)} onConfirm={publish}
        body={<>“{publishing?.summary.title}” will be listed in Discover on this computer. It stays private to this machine{list.some((b) => b.listed && b.id !== publishing?.id) ? ", and replaces the revision of this game that is listed now" : ""}. You can remove it from Discover at any time.</>} />
      <ConfirmDialog open={unlisting !== null} title="Remove from Discover?" confirmLabel="Remove from Discover" busy={busy}
        onClose={() => setUnlisting(null)} onConfirm={unlist}
        body={<>“{unlisting?.summary.title}” (revision {unlisting?.revision}) will no longer be listed. The build, its saves and any library entry are kept, and you can publish it again.</>} />
    </div>
  );
}
