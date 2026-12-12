"use client";

import Link from "next/link";
import { api, captureUrl } from "@/lib/api";
import { STUDIOS } from "@/lib/format";
import type { Release } from "@/lib/types";
import { GameCard } from "@/components/GameCard";
import { Badge, Empty, ErrorState, Icon, LinkButton, Loading, useLoad } from "@/components/ui";

export default function HomePage() {
  const releases = useLoad<{ releases: Release[] }>("home", (signal) => api("/releases", { signal }));
  const hero = releases.data?.releases.find((r) => r.capture) ?? null;
  return (
    <>
      <section className="hero" aria-labelledby="hero-title">
        {hero ? (
          <div className="hero-media">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={captureUrl(hero.id)} alt="" />
          </div>
        ) : null}
        <div className="hero-inner">
          <span className="eyebrow">Small ideas. Entire worlds.</span>
          <h1 id="hero-title">Build the game you&apos;ve always wanted to play.</h1>
          <p className="lede">
            Describe a small 3D game or start from a template. Quanta turns it into an editable blueprint, generates a
            validated game package and runs it in a native player on this computer.
          </p>
          <div className="row">
            <LinkButton href="/create" variant="primary" size="lg" icon="spark">Start creating</LinkButton>
            <LinkButton href="/discover" size="lg" icon="discover">Explore local games</LinkButton>
          </div>
          <p className="small muted">Local pre-alpha: three biomes, three game types, single-player. Generation uses a deterministic development provider, not an AI model.</p>
        </div>
        {hero ? <span className="hero-caption">Runtime capture: {hero.summary.title}</span> : null}
      </section>

      <section className="section" aria-labelledby="studios-title">
        <div className="section-head">
          <div><h2 id="studios-title">Six studios, one project</h2><p>Each studio edits the same versioned game specification. Four work today; two are planned.</p></div>
          <LinkButton href="/studios">All studios</LinkButton>
        </div>
        <div className="grid">
          {STUDIOS.map((studio) => studio.planned ? (
            <div key={studio.id} className="tile tile-planned">
              <div className="spread"><span className="icon-wrap"><Icon name={studio.id} /></span><Badge>Planned</Badge></div>
              <h3>{studio.name}</h3><p>{studio.summary}</p>
            </div>
          ) : (
            <Link key={studio.id} href="/studios" className="tile">
              <span className="icon-wrap"><Icon name={studio.id} /></span>
              <h3>{studio.name}</h3><p>{studio.summary}</p>
            </Link>
          ))}
        </div>
      </section>

      <section className="section" aria-labelledby="showcase-title" style={{ paddingTop: 0 }}>
        <div className="section-head">
          <div><h2 id="showcase-title">Playable on this machine</h2><p>Releases published locally. Screenshots are captured from the running game.</p></div>
          <LinkButton href="/discover">Discover</LinkButton>
        </div>
        {releases.data === null && releases.loading ? <Loading label="Loading local releases" /> : null}
        {releases.data === null && releases.error ? <ErrorState error={releases.error} onRetry={releases.reload} /> : null}
        {releases.data && releases.data.releases.length === 0 ? (
          <Empty title="No local releases yet" action={<LinkButton href="/create" variant="primary">Create a game</LinkButton>}>
            Generate a game and publish it locally to see it here. Run <code>scripts/setup.ps1</code> to seed the three showcase games.
          </Empty>
        ) : null}
        {releases.data && releases.data.releases.length > 0 ? (
          <div className="grid-wide">{releases.data.releases.slice(0, 6).map((r) => <GameCard key={r.id} release={r} />)}</div>
        ) : null}
      </section>

      <section className="section" aria-labelledby="how-title" style={{ paddingTop: 0 }}>
        <div className="section-head"><div><h2 id="how-title">How it works</h2></div></div>
        <ol className="steps">
          <li><h3>Describe or pick a template</h3><p>Supported ideas are interpreted openly. Anything unsupported is named, never silently dropped.</p></li>
          <li><h3>Review the blueprint</h3><p>World, modules, objectives and rules are editable data with validation before anything is built.</p></li>
          <li><h3>Generate and check</h3><p>The compiler builds a data-only package. The runtime loads it and a scripted player completes the objectives.</p></li>
          <li><h3>Play, revise, repeat</h3><p>Launch the native player, then change the world or rules. Every change is a new revision you can undo.</p></li>
        </ol>
      </section>

      <footer className="footer">
        <div className="footer-inner">
          <span>Quanta internal pre-alpha. Not a public service: no accounts, payments, telemetry or public publishing.</span>
          <span className="row"><Link className="link" href="/docs">Docs and known limitations</Link><Link className="link" href="/download">Runtime setup</Link></span>
        </div>
      </footer>
    </>
  );
}
