"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { api, errorMessage, isFinal, isNotFound } from "@/lib/api";
import { formatWhen, titleCase } from "@/lib/format";
import { sizeName } from "@/lib/newgame";
import type { Project, Release } from "@/lib/types";
import { Capture, ReleaseBadges } from "@/components/GameCard";
import { LaunchStatus, useLaunch } from "@/components/launch";
import { LoadFailed } from "@/components/game-ui";
import { Badge, Button, Empty, Icon, Key, LinkButton, Loading, Notice, Quest, useLoad, usePageTitle, useToast } from "@/components/ui";
import { useAction } from "@/components/Prefs";

export default function GamePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const toast = useToast();
  const loaded = useLoad<Release>(`game:${id}`, (signal) => api(`/releases/${id}`, { signal }));
  const launch = useLaunch();
  const [busy, setBusy] = useState<string | null>(null);
  const release = loaded.data;
  const playable = release !== null && release.installed === true && release.compatible;
  const playKey = useAction("play", () => { if (release) void launch.start(`/releases/${release.id}/launch`); }, playable && !launch.active && !launch.starting);
  usePageTitle(release ? `${release.summary.title} · Game` : null);     // each game's tab says which game it is

  if (release === null) {
    if (loaded.loading) return <Loading label="Loading game" lines={5} />;
    // Decided by the failure's status, not by its wording. A missing game or a malformed address cannot be fixed by
    // trying again, so neither offers it.
    if (isNotFound(loaded.failure) || isFinal(loaded.failure)) {
      return <Empty title="This game isn't on this computer" action={<LinkButton href="/discover" variant="primary">Back to Discover</LinkButton>}>It may have been removed, or the link is wrong.</Empty>;
    }
    return <LoadFailed error={loaded.error ?? "This game could not be loaded. Try again."} onRetry={loaded.reload} what="this game" />;
  }

  const toggleLibrary = async () => {
    setBusy("library");
    try {
      if (release.in_library) await api(`/library/${release.id}`, { method: "DELETE" });
      else await api(`/library/${release.id}`, { method: "PUT" });
      toast("success", release.in_library ? "Removed from your library" : "Saved to your library");
      loaded.reload();
    } catch (err) { toast("error", errorMessage(err)); } finally { setBusy(null); }
  };
  const remix = async () => {
    setBusy("remix");
    try {
      const project = await api<Project>(`/releases/${release.id}/remix`, { method: "POST", idempotent: true });
      toast("success", `“${project.name}” is saved on this computer as a new project of yours.`);
      router.push(`/projects/${project.id}/game`);
    } catch (err) { toast("error", errorMessage(err)); setBusy(null); }
  };
  const check = release.summary.game_check;
  const objectiveLabel = (objectiveId: string) => release.summary.objectives.find((o) => o.id === objectiveId)?.label ?? objectiveId;

  return (
    <div className="stack-lg">
      <nav className="breadcrumb" aria-label="Breadcrumb"><Link href="/discover">Discover</Link><Icon name="chevron" size={12} /><span className="secondary">{release.summary.title}</span></nav>
      <div className="split">
        <div className="stack">
          <div className="panel panel-flush"><div className="card-media"><Capture release={release} /></div></div>
          {release.capture ? <p className="small muted">A screenshot taken from this game while it was running.</p> : null}
          <div className="panel stack">
            <h2>About this game</h2>
            <p className="secondary">{release.summary.description || "No description was written for this game."}</p>
            <Quest title="Quest" description="Complete the objectives in order. The game ends when the last one is done."
              steps={release.summary.objectives.map((o) => ({ key: o.id, label: o.label, done: false }))} />
            <h3>Controls</h3>
            <div className="row-tight">{(release.controls ?? []).map((c) => <Key key={c}>{c}</Key>)}</div>
            <p className="small muted">First-person, with a mouse and keyboard. Your progress in this game is saved on this computer when you quit from the pause menu.</p>
          </div>
        </div>
        <aside className="stack">
          <div className="panel stack">
            <h1>{release.summary.title}</h1>
            <ReleaseBadges release={release} />
            {!release.compatible ? <Notice kind="error" title="This game can't be played with this version of Kiln">It was built for a different version of the Kiln player ({release.runtime_version}). Build it again from its project to play it.</Notice> : null}
            {release.installed === false ? <Notice kind="error" title="This game's files are missing">They are no longer on this computer. Build the game again from its project, then publish it again.</Notice> : null}
            <Button variant="primary" size="lg" icon="play" disabled={!playable || launch.active} loading={launch.starting} shortcut={playable && !launch.active ? playKey : undefined}
              onClick={() => launch.start(`/releases/${release.id}/launch`)}>{launch.active ? "Playing" : "Play"}</Button>
            <LaunchStatus state={launch} />
            <div className="row-tight">
              <Button icon="library" loading={busy === "library"} onClick={toggleLibrary}>{release.in_library ? "Remove from library" : "Save to library"}</Button>
              {release.remix_allowed && release.new_game?.preset ? <LinkButton href={`/new/review?remix=${release.id}`} icon="refresh">Remix</LinkButton> : null}
              {release.remix_allowed ? <Button icon="copy" loading={busy === "remix"} onClick={remix}>{release.new_game?.preset ? "Copy as a project" : "Remix"}</Button> : null}
            </div>
            <p className="small muted">{release.new_game?.preset
              ? "Remix opens New game with the choices this game was made from, so you can change them and build your own. Copy as a project makes an exact copy that you can edit."
              : "Remix makes an exact copy of this game as a new project of yours, which you can edit."} Everything in a Kiln game may be reused this way.</p>
          </div>
          <div className="panel stack">
            <h3>About this version</h3>
            {/* The same names as New game uses: Biome, World size, Time of day. */}
            <dl className="kv">
              <dt>Biome</dt><dd>{titleCase(release.summary.biome)}</dd>
              <dt>World size</dt><dd>{sizeName(release.summary.size_m)} across</dd>
              <dt>Time of day</dt><dd>{titleCase(release.summary.lighting)}</dd>
              <dt>Players</dt><dd>1, offline</dd>
              <dt>Plays on</dt><dd>A Windows 10 or 11 PC with a graphics card that supports Vulkan. No phone, tablet or browser version.</dd>
              <dt>Built</dt><dd>{formatWhen(release.created_at)}</dd>
              <dt>Last played</dt><dd>{release.last_played ? formatWhen(release.last_played) : "Not played yet"}</dd>
              <dt>Works with this Kiln</dt><dd>{release.compatible ? <Badge kind="success">Yes</Badge> : <Badge kind="error">No</Badge>}</dd>
            </dl>
            <details>
              <summary className="small" style={{ cursor: "pointer" }}>Details</summary>
              <p className="small muted" style={{ margin: "8px 0" }}>Identifiers for this exact published version. Useful when reporting a problem.</p>
              <dl className="kv">
                <dt>Version id</dt><dd className="mono">{release.id}</dd>
                <dt>Project revision</dt><dd>{release.revision}</dd>
                <dt>Kiln player</dt><dd>{release.runtime_version}</dd>
                <dt>World fingerprint</dt><dd className="mono">{release.summary.world_sha256.slice(0, 16)}…</dd>
              </dl>
            </details>
          </div>
          <div className="panel stack">
            <h3>Kiln Check</h3>
            {check ? (
              <>
                <p className="secondary">Kiln Check is an automatic play-through. A scripted player completed {check.objectives.filter((o) => o.completed).length} of {check.objectives.length} objectives
                  {check.sim_seconds !== null ? ` in ${Math.round(check.sim_seconds)} s of game time` : ""} in the real game before it was published.</p>
                <ul className="stack-sm">{check.objectives.map((o) => (
                  <li key={o.id} className="row-tight"><span style={{ color: o.completed ? "var(--meadow)" : "var(--rose)" }}><Icon name={o.completed ? "check" : "x"} size={16} /></span>
                    <span className="small">{objectiveLabel(o.id)}</span><span className="sr-only">{o.completed ? ", completed" : ", not completed"}</span></li>
                ))}</ul>
              </>
            ) : <p className="muted">This game was not checked by playing it, because the Kiln player wasn&apos;t installed when it was built.</p>}
          </div>
        </aside>
      </div>
    </div>
  );
}
