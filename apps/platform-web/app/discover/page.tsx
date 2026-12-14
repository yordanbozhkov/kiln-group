"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { Release } from "@/lib/types";
import { Capture, GameCard, ReleaseBadges } from "@/components/GameCard";
import { LoadFailed } from "@/components/game-ui";
import { Button, Empty, LinkButton, Loading, useDebounced, useLoad } from "@/components/ui";
import { NewGameButton } from "@/components/Prefs";

export default function DiscoverPage() {
  const [query, setQuery] = useState("");
  const [genre, setGenre] = useState("");
  const [biome, setBiome] = useState("");
  const q = useDebounced(query.trim(), 250);
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (genre) params.set("genre", genre);
  if (biome) params.set("biome", biome);
  const key = params.toString();
  const loaded = useLoad<{ releases: Release[]; total: number }>(`discover:${key}`, (signal) => api(`/releases${key ? "?" + key : ""}`, { signal }));
  const filtered = q !== "" || genre !== "" || biome !== "";
  const reset = () => { setQuery(""); setGenre(""); setBiome(""); };
  const releases = loaded.data?.releases ?? [];
  const feature = !filtered ? releases[0] : undefined;

  return (
    <div>
      <div className="page-head">
        <div><h1>Discover</h1><p>Games published on this computer, for anyone who uses it. Nothing here is shared on the internet, and there are no play counts or ratings because none are measured.</p></div>
      </div>
      <div className="toolbar">
        <div className="field wide">
          <label htmlFor="discover-search">Search games</label>
          <input id="discover-search" className="input" type="search" placeholder="Title, description or objective" value={query} onChange={(e) => setQuery(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="discover-genre">Genre</label>
          <select id="discover-genre" className="select" value={genre} onChange={(e) => setGenre(e.target.value)}>
            <option value="">All genres</option><option value="survival">Survival</option><option value="exploration">Exploration</option><option value="scavenging">Scavenging</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="discover-biome">Biome</label>
          <select id="discover-biome" className="select" value={biome} onChange={(e) => setBiome(e.target.value)}>
            <option value="">All biomes</option><option value="forest">Forest</option><option value="island">Island</option><option value="industrial">Industrial</option>
          </select>
        </div>
        {filtered ? <Button variant="ghost" icon="x" onClick={reset}>Clear filters</Button> : null}
        {loaded.data ? <span className="small muted" aria-live="polite" style={{ paddingBottom: 8 }}>{releases.length} of {loaded.data.total} game{loaded.data.total === 1 ? "" : "s"}</span> : null}
      </div>
      {loaded.data === null && loaded.loading ? <Loading label="Loading games" lines={4} /> : null}
      {loaded.data === null && loaded.error ? <LoadFailed error={loaded.error} onRetry={loaded.reload} what="Discover" /> : null}
      {loaded.data && loaded.data.total === 0 ? (
        <Empty title="No games are published on this computer yet" action={<NewGameButton />}>
          Build a game, then publish it from the project&apos;s Publish tab. It then appears here.
        </Empty>
      ) : null}
      {loaded.data && loaded.data.total > 0 && releases.length === 0 ? (
        <Empty title="No games match these filters" action={<Button onClick={reset}>Reset search and filters</Button>} />
      ) : null}
      <div className="stack-lg">
        {feature ? (
          <section className="feature" aria-label={`Featured: ${feature.summary.title}`}>
            <div className="card-media"><Capture release={feature} /></div>
            <div className="feature-body">
              <span className="eyebrow">Published most recently</span>
              <h2>{feature.summary.title}</h2>
              <ReleaseBadges release={feature} />
              <p className="secondary">{feature.summary.description || "No description was written for this game."}</p>
              <div><LinkButton href={`/games/${feature.id}`} variant="primary" icon="play">View and play</LinkButton></div>
            </div>
          </section>
        ) : null}
        {releases.length > 0 ? <div className="grid-wide">{releases.filter((r) => r.id !== feature?.id || releases.length === 1).map((r) => <GameCard key={r.id} release={r} />)}</div> : null}
      </div>
    </div>
  );
}
