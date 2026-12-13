"use client";

import Link from "next/link";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { formatWhen } from "@/lib/format";
import type { Release } from "@/lib/types";
import { Capture, ReleaseBadges } from "@/components/GameCard";
import { LaunchStatus, useLaunch } from "@/components/launch";
import { LoadFailed } from "@/components/game-ui";
import { Badge, Button, Empty, LinkButton, Loading, useLoad, useToast } from "@/components/ui";

export default function LibraryPage() {
  const toast = useToast();
  const loaded = useLoad<{ entries: Release[] }>("library", (signal) => api("/library", { signal }));
  const launch = useLaunch();
  const [launching, setLaunching] = useState<string | null>(null);
  const entries = loaded.data?.entries ?? [];

  const remove = async (release: Release) => {
    try {
      await api(`/library/${release.id}`, { method: "DELETE" });
      toast("success", `Removed “${release.summary.title}” from your library. The game and its saves stay installed.`);
      loaded.reload();
    } catch (err) { toast("error", errorMessage(err)); }
  };
  const save = async (release: Release) => {
    try { await api(`/library/${release.id}`, { method: "PUT" }); loaded.reload(); } catch (err) { toast("error", errorMessage(err)); }
  };
  const play = (release: Release) => { setLaunching(release.id); void launch.start(`/releases/${release.id}/launch`); };

  return (
    <div>
      <div className="page-head">
        <div><h1>Library</h1><p>Games you saved or played on this computer. Last-played times come from real launches.</p></div>
        <LinkButton href="/discover" icon="discover">Find games</LinkButton>
      </div>
      {loaded.data === null && loaded.loading ? <Loading label="Loading library" lines={4} /> : null}
      {loaded.data === null && loaded.error ? <LoadFailed error={loaded.error} onRetry={loaded.reload} what="your library" /> : null}
      {loaded.data && entries.length === 0 ? (
        <Empty title="Your library is empty" action={<LinkButton href="/discover" variant="primary">Browse local games</LinkButton>}>
          Save a game from its page, or play one, and it will appear here.
        </Empty>
      ) : null}
      {launching ? <div style={{ marginBottom: 20 }}><LaunchStatus state={launch} /></div> : null}
      <div className="grid-wide">
        {entries.map((release) => (
          <article key={release.id} className="card">
            <div className="card-media"><Capture release={release} /></div>
            <div className="card-body">
              <h3><Link className="card-link" href={`/games/${release.id}`}>{release.summary.title}</Link></h3>
              <ReleaseBadges release={release} />
              <div className="row-tight">
                {release.in_library ? <Badge kind="accent">Saved</Badge> : <Badge>Recently played</Badge>}
                {release.installed ? <Badge kind="success">Installed</Badge> : <Badge kind="error">Package missing</Badge>}
              </div>
              <span className="small muted">Last played: {release.last_played ? formatWhen(release.last_played) : "not yet"} · revision {release.revision}</span>
            </div>
            <div className="card-actions">
              <Button variant="primary" icon="play" disabled={!release.installed || !release.compatible || launch.active}
                loading={launch.starting && launching === release.id} onClick={() => play(release)}>Play</Button>
              {release.in_library
                ? <Button variant="ghost" icon="trash" onClick={() => remove(release)}>Remove</Button>
                : <><Button variant="ghost" icon="library" onClick={() => save(release)}>Save</Button><Button variant="ghost" icon="trash" onClick={() => remove(release)}>Forget</Button></>}
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
