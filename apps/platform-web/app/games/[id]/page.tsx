"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { formatWhen, titleCase } from "@/lib/format";
import type { Project, Release } from "@/lib/types";
import { Capture, ReleaseBadges } from "@/components/GameCard";
import { LaunchStatus, useLaunch } from "@/components/launch";
import { LoadFailed } from "@/components/game-ui";
import { Badge, Button, Empty, Icon, Key, LinkButton, Loading, Notice, Quest, useLoad, useToast } from "@/components/ui";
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

  if (release === null) {
    if (loaded.loading) return <Loading label="Loading game" lines={5} />;
    if (loaded.error?.startsWith("No such")) {
      return <Empty title="This game isn't on this computer" action={<LinkButton href="/discover" variant="primary">Back to Discover</LinkButton>}>The release may have been removed, or the link is wrong.</Empty>;
    }
    return <LoadFailed error={loaded.error ?? "Unknown error"} onRetry={loaded.reload} what="this game" />;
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
      toast("success", `Remix created: “${project.name}”`);
      router.push(`/projects/${project.id}/game`);
    } catch (err) { toast("error", errorMessage(err)); setBusy(null); }
  };
  const check = release.summary.game_check;

  return (
    <div className="stack-lg">
      <nav className="breadcrumb" aria-label="Breadcrumb"><Link href="/discover">Discover</Link><Icon name="chevron" size={12} /><span className="secondary">{release.summary.title}</span></nav>
      <div className="split">
        <div className="stack">
          <div className="panel panel-flush"><div className="card-media"><Capture release={release} /></div></div>
          {release.capture ? <p className="small muted">Screenshot captured from the Kiln runtime running this exact release.</p> : null}
          <div className="panel stack">
            <h2>About this game</h2>
            <p className="secondary">{release.summary.description || "No description was written for this game."}</p>
            <Quest title="Quest" description="Complete the objectives in order. The game ends when the last one is done."
              steps={release.summary.objectives.map((o) => ({ key: o.id, label: <>{o.label} <span className="small muted">· {o.type}</span></>, done: false }))} />
            <h3>Controls</h3>
            <div className="row-tight">{(release.controls ?? []).map((c) => <Key key={c}>{c}</Key>)}</div>
            <p className="small muted">First-person, mouse and keyboard. Progress is saved per release when you quit from the pause menu.</p>
          </div>
        </div>
        <aside className="stack">
          <div className="panel stack">
            <h1>{release.summary.title}</h1>
            <ReleaseBadges release={release} />
            {!release.compatible ? <Notice kind="error" title="Not compatible with the installed runtime">This release needs runtime {release.runtime_version}.</Notice> : null}
            {release.installed === false ? <Notice kind="error" title="Package missing">The release files are no longer on this computer. Build it again from its project.</Notice> : null}
            <Button variant="primary" size="lg" icon="play" disabled={!playable || launch.active} loading={launch.starting} shortcut={playable && !launch.active ? playKey : undefined}
              onClick={() => launch.start(`/releases/${release.id}/launch`)}>{launch.active ? "Playing" : "Play"}</Button>
            <LaunchStatus state={launch} />
            <div className="row-tight">
              <Button icon="library" loading={busy === "library"} onClick={toggleLibrary}>{release.in_library ? "Remove from library" : "Save to library"}</Button>
              {release.remix_allowed && release.new_game?.preset ? <LinkButton href={`/new/review?remix=${release.id}`} icon="refresh">Remix</LinkButton> : null}
              {release.remix_allowed ? <Button icon="copy" loading={busy === "remix"} onClick={remix}>{release.new_game?.preset ? "Copy blueprint" : "Remix"}</Button> : null}
            </div>
            <p className="small muted">{release.new_game?.preset
              ? "Remix opens New game with the choices this game was made from, so you can change them and build your own. Copy blueprint makes an exact copy as a new project."
              : "Remix copies this release's specification into a new project of yours."} All built-in assets allow remixing.</p>
          </div>
          <div className="panel stack">
            <h3>Version and requirements</h3>
            <dl className="kv">
              <dt>Release</dt><dd className="mono">{release.id}</dd>
              <dt>Project revision</dt><dd>{release.revision}</dd>
              <dt>Built</dt><dd>{formatWhen(release.created_at)}</dd>
              <dt>Runtime</dt><dd>Kiln runtime {release.runtime_version} {release.compatible ? <Badge kind="success">Compatible</Badge> : <Badge kind="error">Incompatible</Badge>}</dd>
              <dt>World</dt><dd>{titleCase(release.summary.biome)}, {release.summary.size_m} m, {release.summary.lighting}</dd>
              <dt>Players</dt><dd>1 (offline)</dd>
              <dt>Platform</dt><dd>Windows 10 or 11, Vulkan-capable GPU</dd>
              <dt>Last played</dt><dd>{release.last_played ? formatWhen(release.last_played) : "Not played yet"}</dd>
              <dt>World hash</dt><dd className="mono">{release.summary.world_sha256.slice(0, 16)}…</dd>
            </dl>
          </div>
          <div className="panel stack">
            <h3>Kiln Check</h3>
            {check ? (
              <>
                <p className="secondary">A scripted player completed {check.objectives.filter((o) => o.completed).length} of {check.objectives.length} objectives
                  {check.sim_seconds !== null ? ` in ${Math.round(check.sim_seconds)} s of game time` : ""} inside the real runtime before this release was created.</p>
                <ul className="stack-sm">{check.objectives.map((o) => (
                  <li key={o.id} className="row-tight"><span style={{ color: o.completed ? "var(--meadow)" : "var(--rose)" }}><Icon name={o.completed ? "check" : "x"} size={16} /></span>
                    <span className="mono small">{o.id}</span><span className="sr-only">{o.completed ? "completed" : "not completed"}</span></li>
                ))}</ul>
              </>
            ) : <p className="muted">This release was compiled without a runtime check, because the runtime wasn&apos;t installed when it was built.</p>}
          </div>
        </aside>
      </div>
    </div>
  );
}
