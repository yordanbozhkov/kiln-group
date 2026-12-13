"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { Job, Release, Revision } from "@/lib/types";
import { EditionCard, LoadFailed } from "@/components/game-ui";
import type { EditionStatus } from "@/components/game-ui";
import { LaunchStatus, useLaunch } from "@/components/launch";
import { useProject } from "@/components/project";
import { Button, ConfirmDialog, LinkButton, Loading, Notice, useLoad, useToast } from "@/components/ui";

interface Edition { key: string; revision: number; status: EditionStatus; release: Release | null; reason?: string | null; changes: string[] }

export default function PublishPage() {
  const { project, reload } = useProject();
  const toast = useToast();
  const router = useRouter();
  const launch = useLaunch();
  const base = `/projects/${project.id}`;
  const key = `${project.id}:${project.current_revision}:${project.builds}`;
  const builds = useLoad<{ builds: Release[] }>(`builds:${key}`, (signal) => api(`${base}/builds`, { signal }));
  const jobs = useLoad<{ jobs: Job[] }>(`jobs:${key}`, (signal) => api(`/jobs?project_id=${project.id}`, { signal }));
  const revisions = useLoad<{ revisions: Revision[] }>(`revisions:${key}`, (signal) => api(`${base}/revisions`, { signal }));
  const [publishing, setPublishing] = useState<Release | null>(null);
  const [unlisting, setUnlisting] = useState<Release | null>(null);
  const [busy, setBusy] = useState(false);
  const list = useMemo(() => builds.data?.builds ?? [], [builds.data]);

  const editions = useMemo<Edition[]>(() => {
    const revs = revisions.data?.revisions ?? [];
    const sorted = [...list].sort((a, b) => b.revision - a.revision);
    const out: Edition[] = [];
    const changesFor = (revision: number, previous: number) => revs
      .filter((r) => r.revision > previous && r.revision <= revision && r.revision > 1)
      .sort((a, b) => a.revision - b.revision).map((r) => r.summary);
    if (!sorted.some((b) => b.revision === project.current_revision)) {
      // The current revision has no edition yet: say whether a build is running, failed, or simply hasn't been asked for.
      const mine = (jobs.data?.jobs ?? []).filter((j) => j.base_revision === project.current_revision);
      const active = mine.find((j) => j.state === "queued" || j.state === "running" || j.state === "cancel_requested");
      const failed = !active && mine[0]?.state === "failed" ? mine[0] : null;
      out.push({ key: "current", revision: project.current_revision, release: null,
        status: active ? "checking" : failed ? "failed" : "draft", reason: failed?.error?.message,
        changes: changesFor(project.current_revision, sorted[0]?.revision ?? 0) });
    }
    sorted.forEach((build, i) => out.push({
      key: build.id, revision: build.revision, release: build, status: build.runtime_validated ? "ready" : "unchecked",
      changes: build.revision === 1 ? [] : changesFor(build.revision, sorted[i + 1]?.revision ?? 0),
    }));
    return out;
  }, [jobs.data, list, project.current_revision, revisions.data]);

  const publish = async () => {
    if (!publishing) return;
    setBusy(true);
    try {
      const done = await api<Release>(`${base}/releases`, { method: "POST", body: { revision: publishing.revision, confirm: true }, idempotent: true });
      toast("success", `Revision ${publishing.revision} is in Discover on this computer.`, { title: "Release ready", icon: "release", action: { label: "Open", href: `/games/${done.id}` } });
      window.dispatchEvent(new Event("kiln:progress"));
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
  const copyId = async (release: Release) => {
    try { await navigator.clipboard.writeText(release.id); toast("info", "Release id copied."); }
    catch { toast("error", "The release id could not be copied."); }
  };

  const loading = builds.data === null && builds.loading;
  return (
    <div className="stack">
      <Notice kind="info" title="Publishing is local only">
        A local release appears in Discover and Library on this computer. Nothing is uploaded, shared or made public, and public publishing is not part of this pre-alpha.
      </Notice>
      {launch.launch || launch.error ? <LaunchStatus state={launch} /> : null}
      <section className="panel stack" aria-labelledby="editions-title">
        <div className="panel-head"><h2 id="editions-title">Editions</h2>
          <span className="small muted">{list.length} built · revision {project.current_revision} is current</span></div>
        {loading ? <Loading label="Loading editions" /> : null}
        {builds.data === null && builds.error ? <LoadFailed error={builds.error} onRetry={builds.reload} what="the editions" /> : null}
        {builds.data ? (
          <div className="edition-list">
            {editions.map((e) => {
              const r = e.release;
              return (
                <EditionCard key={e.key} title={r?.summary.title ?? project.spec.title} revision={e.revision} status={e.status} release={r} reason={e.reason}
                  changes={e.changes} current={e.revision === project.current_revision}
                  menu={r ? [
                    { label: "Open game page", icon: "external", onSelect: () => router.push(`/games/${r.id}`) },
                    { label: "Copy release id", icon: "copy", onSelect: () => void copyId(r) },
                  ] : undefined}
                  actions={r ? (
                    <>
                      <Button variant="primary" icon="play" disabled={launch.active || launch.starting} onClick={() => void launch.start(`/releases/${r.id}/launch`)}>Play</Button>
                      {r.listed
                        ? <Button onClick={() => setUnlisting(r)}>Remove from Discover</Button>
                        : <Button icon="publish" onClick={() => setPublishing(r)}>Publish locally</Button>}
                    </>
                  ) : <LinkButton href={`${base}/game`} variant={e.status === "draft" ? "primary" : "secondary"} icon="fire">
                    {e.status === "checking" ? "Watch the build" : e.status === "failed" ? "Open Game Studio to fix it" : "Fire it in Game Studio"}</LinkButton>} />
              );
            })}
          </div>
        ) : null}
        <p className="small muted">Editions are immutable. One revision of a game is in Discover at a time: publishing another replaces it, and older editions stay installed.
          Downloading and sharing editions are not part of this pre-alpha, so there are no buttons for them.</p>
      </section>
      <ConfirmDialog open={publishing !== null} title={`Publish revision ${publishing?.revision ?? ""} locally?`} confirmLabel="Publish locally" busy={busy}
        onClose={() => setPublishing(null)} onConfirm={publish}
        body={<>“{publishing?.summary.title}” will be listed in Discover on this computer. It stays private to this machine{list.some((b) => b.listed && b.id !== publishing?.id) ? ", and replaces the revision of this game that is listed now" : ""}. You can remove it from Discover at any time.
          {publishing && !publishing.runtime_validated ? " This build was not checked in the runtime, so it may not be completable." : ""}</>} />
      <ConfirmDialog open={unlisting !== null} title="Remove from Discover?" confirmLabel="Remove from Discover" busy={busy}
        onClose={() => setUnlisting(null)} onConfirm={unlist}
        body={<>“{unlisting?.summary.title}” (revision {unlisting?.revision}) will no longer be listed. The build, its saves and any library entry are kept, and you can publish it again.</>} />
    </div>
  );
}
