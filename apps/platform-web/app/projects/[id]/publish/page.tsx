"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { formatBytes, formatWhen } from "@/lib/format";
import type { ExportList, GameExport, Job, Release, Revision } from "@/lib/types";
import { EditionCard, LoadFailed } from "@/components/game-ui";
import type { EditionStatus } from "@/components/game-ui";
import { LaunchStatus, useLaunch } from "@/components/launch";
import { useProject } from "@/components/project";
import { useAction } from "@/components/Prefs";
import { Button, ConfirmDialog, ErrorDetails, ErrorState, LinkButton, Loading, Notice, useLoad, useToast } from "@/components/ui";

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
  // The build of the revision on screen, as the API reports it. It can carry an earlier revision number when a later
  // revision did not change the game itself (a rename, an undo back to it), so revisions are not compared here.
  const currentBuild = project.current_build;

  // ---- export to a folder ---------------------------------------------------------------------------
  const exportsList = useLoad<ExportList>(`exports:${project.id}`, (signal) => api("/exports", { signal }));
  const [exporting, setExporting] = useState<string | null>(null);
  const [exported, setExported] = useState<GameExport | null>(null);
  const [exportError, setExportError] = useState<unknown>(null);
  const playerBuilt = exportsList.data?.player_built ?? null;
  const mine = useMemo(() => {
    const ids = new Set(list.map((b) => b.id));
    return (exportsList.data?.exports ?? []).filter((e) => ids.has(e.release_id));
  }, [exportsList.data, list]);
  const exportGame = async (release: Release) => {
    if (exporting !== null) return;                              // one export at a time: a second click does nothing
    setExporting(release.id); setExportError(null); setExported(null);
    try {
      const done = await api<GameExport>(`/releases/${release.id}/export`, { method: "POST", idempotent: true });
      setExported(done);
      toast("success", `“${done.title}” was written to a folder on this computer.`, { title: "Export finished" });
      exportsList.reload();
    } catch (err) {
      setExportError(err);
      exportsList.reload();                                      // the player may have been built or removed meanwhile
    } finally {
      setExporting(null);
    }
  };
  const copyPath = async (path: string) => {
    try { await navigator.clipboard.writeText(path); toast("info", "Folder path copied."); }
    catch { toast("error", "The folder path could not be copied. Select the text and copy it with Ctrl+C."); }
  };

  const editions = useMemo<Edition[]>(() => {
    const revs = revisions.data?.revisions ?? [];
    const sorted = [...list].sort((a, b) => b.revision - a.revision);
    const out: Edition[] = [];
    const changesFor = (revision: number, previous: number) => revs
      .filter((r) => r.revision > previous && r.revision <= revision && r.revision > 1)
      .sort((a, b) => a.revision - b.revision).map((r) => r.summary);
    if (!currentBuild) {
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
  }, [currentBuild, jobs.data, list, project.current_revision, revisions.data]);

  const publish = async () => {
    if (!publishing) return;
    setBusy(true);
    try {
      const done = await api<Release>(`${base}/releases`, { method: "POST", body: { revision: publishing.revision, confirm: true }, idempotent: true });
      toast("success", `Revision ${publishing.revision} is in Discover on this computer.`, { title: "Release ready", icon: "release", action: { label: "Open", href: `/games/${done.id}` } });
      window.dispatchEvent(new Event("kiln:progress"));
      setPublishing(null); builds.reload(); reload();
    } catch (err) { toast("error", errorMessage(err), { error: err }); } finally { setBusy(false); }
  };
  const unlist = async () => {
    if (!unlisting) return;
    setBusy(true);
    try {
      await api(`/releases/${unlisting.id}`, { method: "DELETE" });
      toast("success", "Removed from Discover. The build and its saves are kept.");
      setUnlisting(null); builds.reload(); reload();
    } catch (err) { toast("error", errorMessage(err), { error: err }); } finally { setBusy(false); }
  };
  const copyId = async (release: Release) => {
    try { await navigator.clipboard.writeText(release.id); toast("info", "Release id copied."); }
    catch { toast("error", "The release id could not be copied. Open the game page: the id is at the end of its address."); }
  };
  // Publish (shortcut): opens the confirmation for the current build when it is not in Discover yet.
  const publishable = currentBuild && !currentBuild.listed ? list.find((b) => b.id === currentBuild.id) ?? null : null;
  const publishKey = useAction("publish", () => { if (publishable) setPublishing(publishable); }, publishable !== null && publishing === null);

  const loading = builds.data === null && builds.loading;
  return (
    <div className="stack">
      <Notice kind="info" title="Publishing is local only">
        A local release appears in Discover and Library on this computer. Nothing is uploaded, shared or made public, and public publishing is not part of this pre-alpha.
      </Notice>
      {launch.launch || launch.error ? <LaunchStatus state={launch} /> : null}
      {project.description_from === "prompt" ? (
        <Notice kind="info" title="Check the description before you publish" live={false}>
          <span data-testid="description-from">The description shown in Discover is the text you typed when you made this game. Read it once more, or write a new one in Game Studio.</span>{" "}
          <Link className="text-link" href={`${base}/game#define`}>Edit the description in Game Studio</Link>
        </Notice>
      ) : project.description_from === "kiln" ? (
        <Notice kind="info" title="Check the description before you publish" live={false}>
          <span data-testid="description-from">Kiln wrote this description from your starting choices. If you changed the game since, it may no longer match. You can rewrite it in Game Studio.</span>{" "}
          <Link className="text-link" href={`${base}/game#define`}>Edit the description in Game Studio</Link>
        </Notice>
      ) : null}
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
                  changes={e.changes} current={r ? r.id === currentBuild?.id : true}
                  menu={r ? [
                    { label: "Open game page", icon: "external", onSelect: () => router.push(`/games/${r.id}`) },
                    { label: "Copy release id", icon: "copy", onSelect: () => void copyId(r) },
                  ] : undefined}
                  actions={r ? (
                    <>
                      <Button variant={r.id === currentBuild?.id ? "primary" : undefined} icon="play" disabled={launch.active || launch.starting} onClick={() => void launch.start(`/releases/${r.id}/launch`)}>Play</Button>
                      {r.listed
                        ? <Button onClick={() => setUnlisting(r)}>Remove from Discover</Button>
                        : <Button icon="publish" shortcut={publishable?.id === r.id ? publishKey : undefined} onClick={() => setPublishing(r)}>Publish locally</Button>}
                      {r.listed ? (
                        <Button icon="download" loading={exporting === r.id} disabled={exporting !== null || playerBuilt !== true}
                          aria-describedby="export-note" onClick={() => void exportGame(r)}>Export to a folder</Button>
                      ) : null}
                    </>
                  ) : <LinkButton href={`${base}/game`} variant={e.status === "draft" ? "primary" : "secondary"} icon="fire">
                    {e.status === "checking" ? "Watch the build" : e.status === "failed" ? "Open Game Studio to fix it" : "Fire it in Game Studio"}</LinkButton>} />
              );
            })}
          </div>
        ) : null}
        <p className="small muted">Editions are immutable. One revision of a game is in Discover at a time: publishing another replaces it, and older editions stay installed.
          Nothing is uploaded or shared from here. To hand a game to someone, export the published edition to a folder (below) and copy that folder yourself.</p>
      </section>
      <section className="panel stack" aria-labelledby="export-title">
        <div className="panel-head"><h2 id="export-title">Export to a folder</h2></div>
        <p id="export-note" className="secondary">
          Writes a folder with the Windows player, this game&apos;s data and a start file. The folder can be copied to another Windows PC.
          It has not been tested on other computers, and the player is not signed, so Windows may show a warning before it starts.
          The action is on the published edition above.
        </p>
        {exportsList.data === null && exportsList.loading ? <Loading label="Checking the player" lines={1} /> : null}
        {exportsList.data === null && exportsList.error ? <ErrorState error={exportsList.error} onRetry={exportsList.reload} /> : null}
        {playerBuilt === false ? (
          <Notice kind="warning" title="Export is not available yet">
            The Windows player has not been built on this computer, so there is nothing to put in the folder. Run <code>scripts\export.ps1</code> once in the Kiln folder, then reload this page.
          </Notice>
        ) : null}
        {playerBuilt === true && !list.some((b) => b.listed) ? <p className="small muted">No edition of this game is published yet. Publish one locally first; then it can be exported.</p> : null}
        {exporting !== null ? (
          <Notice kind="info" title="Writing the folder">This can take a minute or two: the player is copied and started once to check it. Keep this page open.</Notice>
        ) : null}
        {exportError ? (
          <Notice kind="error" title="The folder was not written">
            {errorMessage(exportError)}<ErrorDetails error={exportError} />
          </Notice>
        ) : null}
        {exported ? (
          <Notice kind="success" title="Export finished">
            <p>“{exported.title}” is in this folder{exported.files ? ` (${exported.files} files, ${formatBytes(exported.bytes)})` : ""}. Copy the whole folder{exported.start_file ? <>; the game starts from <span className="mono">{exported.start_file}</span></> : null}.</p>
            <p className="mono export-path" data-testid="export-path">{exported.path}</p>
            {!exported.player_checked ? <p className="small">The copied player was not started to check it on this computer.</p> : null}
            {exported.licences && exported.licences.length > 0 ? <p className="small">The licence texts for what the game contains are in the folder's <span className="mono">licences</span> folder ({exported.licences.length} file{exported.licences.length === 1 ? "" : "s"}). Keep them with the game when you copy it.</p> : null}
            <div><Button icon="copy" onClick={() => void copyPath(exported.path)}>Copy folder path</Button></div>
          </Notice>
        ) : null}
        {mine.length > 0 ? (
          <div className="stack-sm">
            <h3>Earlier exports of this game</h3>
            <ul className="list" aria-label="Earlier exports of this game">
              {mine.map((e) => (
                <li key={e.path} className="list-item">
                  <div className="grow" style={{ minWidth: 0 }}>
                    <div>{e.title} <span className="small muted">· exported {formatWhen(e.exported_at).toLowerCase()} · {formatBytes(e.bytes)}{e.player_checked ? "" : " · player not checked"}</span></div>
                    <div className="small mono export-path">{e.path}</div>
                  </div>
                  <Button icon="copy" aria-label={`Copy the folder path of the export from ${formatWhen(e.exported_at).toLowerCase()}`} onClick={() => void copyPath(e.path)}>Copy path</Button>
                </li>
              ))}
            </ul>
          </div>
        ) : exportsList.data ? <p className="small muted">This game has not been exported yet.{exportsList.data.folder ? <> Exports are written under <span className="mono export-path">{exportsList.data.folder}</span>.</> : null}</p> : null}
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
