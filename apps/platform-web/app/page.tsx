"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, captureUrl } from "@/lib/api";
import { PROMPT_HANDOFF_KEY } from "@/lib/newgame";
import { formatWhen, STUDIOS, titleCase } from "@/lib/format";
import type { Project, ProjectSummary, Provider, Release } from "@/lib/types";
import { GameCard } from "@/components/GameCard";
import { VoxelScene } from "@/components/kiln";
import { Badge, Empty, ErrorState, Icon, Key, LinkButton, Loading, Quest, useLoad } from "@/components/ui";

const IDEAS = [
  "A forest survival game at dusk where I gather wood and craft a camp",
  "Explore a large island and recover the parts of a rescue signal",
  "Scavenge supplies from an industrial yard guarded by a drone",
];

/** The prompt console: the question is the label. Enter fires; Shift+Enter adds a line. */
function PromptConsole({ provider }: { provider: Provider | null }) {
  const router = useRouter();
  const [prompt, setPrompt] = useState("");
  const submit = () => {
    const text = prompt.trim();
    if (!text) return;
    // The text travels in session storage, never in the address. New game opens on Review with the closest preset.
    try { window.sessionStorage.setItem(PROMPT_HANDOFF_KEY, text); } catch { /* New game then starts without the text */ }
    router.push("/new/review");
  };
  return (
    <form className="console" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <label className="console-label" htmlFor="home-prompt">What should we fire up?</label>
      <div className="console-row">
        <textarea id="home-prompt" className="console-input" rows={2} maxLength={2000} value={prompt}
          placeholder="A small island where I search abandoned huts for the parts of a radio"
          aria-describedby="home-prompt-note" onChange={(e) => setPrompt(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }} />
        <button type="submit" className="btn btn-primary btn-lg" disabled={prompt.trim().length === 0} aria-keyshortcuts="Enter">
          Fire it <kbd aria-hidden="true">Enter</kbd>
        </button>
      </div>
      <p className="console-note" id="home-prompt-note">
        You&apos;ll review every choice before anything is built.{" "}
        {provider?.ai ? `Interpreted by ${provider.label}, limited to supported settings; your description is sent to Anthropic.`
          : "Interpreted on this computer by a keyword-matching provider, not an AI model."}
      </p>
    </form>
  );
}

const OWN_ORIGINS = new Set(["prompt", "template", "duplicate", "remix", "preset"]);

/** First-run quest. Every step is read from real project, build and library state; nothing is assumed. */
function FirstWorldQuest({ projects, releases }: { projects: ProjectSummary[]; releases: Release[] }) {
  const own = projects.filter((p) => OWN_ORIGINS.has(p.origin.kind));
  const latest = own[0] ?? null;
  const detail = useLoad<Project>(latest ? `quest-${latest.id}` : null, (signal) => api(`/projects/${latest!.id}`, { signal }));
  const ownIds = new Set(own.map((p) => p.id));
  const build = detail.data?.current_build ?? null;
  const ownListed = releases.filter((r) => ownIds.has(r.project_id));
  const steps = [
    { key: "describe", label: "Start a new game and review its choices", done: own.length > 0 },
    { key: "fire", label: "Fire it and pass Kiln Check", done: Boolean(build?.runtime_validated) || ownListed.some((r) => r.runtime_validated) },
    { key: "play", label: "Play it in the Kiln window", done: Boolean(build?.last_played) || ownListed.some((r) => r.last_played) },
    { key: "publish", label: "Publish it to Discover on this computer", done: ownListed.length > 0 },
  ];
  if (steps.every((s) => s.done)) return null;
  const next = steps.find((s) => !s.done)!;
  const href = next.key === "describe" || !latest ? "/new" : next.key === "publish" ? `/projects/${latest.id}/publish` : `/projects/${latest.id}/game`;
  return (
    <section className="section" style={{ paddingBottom: 0 }} aria-label="Getting started">
      <div style={{ maxWidth: 620 }}>
        <Quest title="Your first world" active steps={steps} headingLevel={2}
          description="Four steps from an idea to a game other people on this computer can play."
          footer={<div className="row" style={{ marginTop: 12 }}><LinkButton href={href} icon={next.key === "describe" ? "create" : "play"}>{next.key === "describe" ? "New game" : "Continue"}</LinkButton></div>} />
      </div>
    </section>
  );
}

export default function HomePage() {
  const releases = useLoad<{ releases: Release[] }>("home", (signal) => api("/releases", { signal }));
  const projects = useLoad<{ projects: ProjectSummary[] }>("home-projects", (signal) => api("/projects", { signal }));
  const list = releases.data?.releases ?? [];
  // Prefer a dusk capture for the title screen (it matches the Dusk theme); any real capture otherwise.
  const captured = list.filter((r) => r.capture);
  const hero = captured.find((r) => r.summary.lighting === "dusk") ?? captured[0] ?? null;
  const recent = projects.data?.projects.slice(0, 3) ?? [];
  const templates = useLoad<{ provider: Provider }>("home-provider", (signal) => api("/templates", { signal }));

  return (
    <>
      <section className="title-screen" aria-labelledby="hero-title">
        <div className="title-inner">
          <div className="title-copy">
            <Badge>Local pre-alpha</Badge>
            <h1 id="hero-title" className="display-xl">Build the game you&apos;ve always wanted to play.</h1>
            <p className="lede">
              Describe a small 3D world, or start from a preset. Kiln turns it into a blueprint you can edit, builds a
              validated game package and runs it in a native player on this computer.
            </p>
            <PromptConsole provider={templates.data?.provider ?? null} />
            <div className="chips" aria-label="Ideas to start from">
              {IDEAS.map((idea) => (
                <Link key={idea} className="chip" href="/new/review" onClick={() => {
                  try { window.sessionStorage.setItem(PROMPT_HANDOFF_KEY, idea); } catch { /* ignore */ }
                }}>{idea}</Link>
              ))}
            </div>
          </div>
          <div className="hero-frame">
            {hero ? (
              <>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={captureUrl(hero.id)} alt={`Runtime screenshot of ${hero.summary.title}`} />
                <span className="frame-tag">Runtime capture: {hero.summary.title}</span>
              </>
            ) : (
              <>
                <VoxelScene biome="island" label="Concept art: a small voxel island with a lantern at its peak" />
                <span className="frame-tag">Concept art</span>
              </>
            )}
          </div>
        </div>
      </section>

      {projects.data && releases.data ? <FirstWorldQuest projects={projects.data.projects} releases={list} /> : null}

      <section className="section" aria-labelledby="worlds-title">
        <div className="section-head">
          <div>
            <h2 id="worlds-title" className="title">Choose a world</h2>
            <p>Games published on this computer. Screenshots are captured from the running game; anything else is labelled concept art.</p>
          </div>
          <LinkButton href="/discover" icon="discover">All games</LinkButton>
        </div>
        {releases.data === null && releases.loading ? <Loading label="Loading local games" /> : null}
        {releases.data === null && releases.error ? <ErrorState error={releases.error} onRetry={releases.reload} /> : null}
        {releases.data && list.length === 0 ? (
          <Empty title="Your first world is waiting for the fire." action={<LinkButton href="/new" variant="primary" icon="create" shortcut="N">New game</LinkButton>}>
            Build a game and publish it on this computer to see it here. <code>scripts/setup.ps1</code> seeds three showcase worlds.
          </Empty>
        ) : null}
        {list.length > 0 ? <div className="grid-wide">{list.slice(0, 6).map((r) => <GameCard key={r.id} release={r} />)}</div> : null}
      </section>

      {recent.length > 0 ? (
        <section className="section" aria-labelledby="continue-title" style={{ paddingTop: 0 }}>
          <div className="section-head">
            <div><h2 id="continue-title" className="title">Continue</h2><p>Your most recently changed projects.</p></div>
            <LinkButton href="/projects" icon="projects">All projects</LinkButton>
          </div>
          <div className="grid">
            {recent.map((p) => (
              <Link key={p.id} href={`/projects/${p.id}`} className="tile" style={{ minHeight: 0 }}>
                <div className="row-tight"><Badge>{titleCase(p.biome)}</Badge><Badge>{titleCase(p.genre)}</Badge></div>
                <h3 className="truncate">{p.name}</h3>
                <p className="small">Revision {p.current_revision} · changed {formatWhen(p.updated_at)}</p>
              </Link>
            ))}
          </div>
        </section>
      ) : null}

      <section className="section" aria-labelledby="studios-title" style={{ paddingTop: 0 }}>
        <div className="section-head">
          <div>
            <h2 id="studios-title" className="title">Six studios on one hotbar</h2>
            <p>Every studio edits the same versioned game specification. Press <Key>1</Key> to <Key>6</Key> to switch between them inside a project.</p>
          </div>
          <LinkButton href="/studios">About the studios</LinkButton>
        </div>
        <div className="grid">
          {STUDIOS.map((studio, i) => studio.planned ? (
            <div key={studio.id} className="tile tile-planned">
              <div className="spread"><span className="icon-wrap"><Icon name={studio.id} /></span><span className="row-tight"><Badge kind="locked"><Icon name="lock" size={12} />Planned</Badge><kbd className="key-locked" aria-hidden="true">{i + 1}</kbd></span></div>
              <h3>{studio.name}</h3><p>{studio.summary}</p>
            </div>
          ) : (
            <Link key={studio.id} href={`/studios#${studio.id}`} className="tile">
              <div className="spread"><span className="icon-wrap"><Icon name={studio.id} /></span><Key>{i + 1}</Key></div>
              <h3>{studio.name}</h3><p>{studio.summary}</p>
            </Link>
          ))}
        </div>
      </section>

      <section className="section" aria-labelledby="how-title" style={{ paddingTop: 0 }}>
        <div className="section-head"><div><h2 id="how-title" className="title">How it works</h2></div></div>
        <ol className="steps">
          <li><h3>Pick a preset or choose your own</h3><p>Camera, genre, look and world. Each choice says whether it is ready, in preview or still coming.</p></li>
          <li><h3>Review the blueprint</h3><p>World, modules, objectives and rules are editable data, validated before anything is built.</p></li>
          <li><h3>Build and check</h3><p>The compiler builds a data-only package. The runtime loads it and a scripted player completes every objective.</p></li>
          <li><h3>Play, change, repeat</h3><p>Play in the native player, then change the world or rules. Every change is a revision you can undo.</p></li>
        </ol>
      </section>
    </>
  );
}
