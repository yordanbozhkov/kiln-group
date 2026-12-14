"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, captureUrl } from "@/lib/api";
import { PROMPT_HANDOFF_KEY } from "@/lib/newgame";
import type { Reading } from "@/lib/newgame";
import { formatWhen, STUDIOS, titleCase } from "@/lib/format";
import type { Project, ProjectSummary, Provider, Release } from "@/lib/types";
import { GameCard } from "@/components/GameCard";
import { DescriptionReading } from "@/components/newgame";
import { VoxelScene } from "@/components/kiln";
import { Badge, Empty, ErrorState, Icon, Key, LinkButton, Loading, Quest, useDebounced, useLoad } from "@/components/ui";
import { NewGameButton } from "@/components/Prefs";

// Each of these is read in full by the keyword reader, so an example never shows a "left out" warning.
const IDEAS = [
  "A forest survival game at dusk where I gather wood and craft a camp",
  "Explore a large island and find the parts of a rescue signal",
  "Scavenge supplies from an industrial yard guarded by a drone",
];

/**
 * The description box. It never builds anything: it opens Review, where every choice can be changed first.
 * While the person types, the words are read on this computer (never by a hosted model) and what was and was not
 * understood is shown at once, so an idea Kiln cannot build is not discovered two pages later.
 */
function PromptConsole({ provider }: { provider: Provider | null }) {
  const router = useRouter();
  const input = useRef<HTMLTextAreaElement>(null);
  const [prompt, setPrompt] = useState("");
  const [asked, setAsked] = useState(false);
  const text = prompt.trim();
  const debounced = useDebounced(text, 600);
  const [read, setRead] = useState<{ text: string; reading: Reading } | null>(null);
  useEffect(() => {
    if (debounced === "") return;
    const controller = new AbortController();
    // `typing: true`: a read made while typing never starts a hosted model call. The text goes in the request body.
    api<Reading>("/director/interpret", { method: "POST", body: { prompt: debounced, typing: true }, signal: controller.signal })
      .then((reading) => { if (!controller.signal.aborted) setRead({ text: debounced, reading }); },
        () => { if (!controller.signal.aborted) setRead(null); });   // no reading is shown rather than a wrong one; Review reads it again
    return () => controller.abort();
  }, [debounced]);
  const reading = text !== "" && read !== null && read.text === text ? read.reading : null;

  const submit = () => {
    if (!text) { setAsked(true); input.current?.focus(); return; }
    // The text travels in session storage, never in the address. New game opens on Review with the closest preset.
    try { window.sessionStorage.setItem(PROMPT_HANDOFF_KEY, text); } catch { /* New game then starts without the text */ }
    router.push("/new/review");
  };
  return (
    <>
      <form className="console" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <label className="console-label" htmlFor="home-prompt">Describe your game</label>
        <div className="console-row">
          <textarea ref={input} id="home-prompt" className="console-input" rows={2} maxLength={2000} value={prompt}
            placeholder="For example: explore a small island at dusk"
            aria-describedby="home-prompt-note" onChange={(e) => { setPrompt(e.target.value); setAsked(false); }}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); } }} />
          <button type="submit" className="btn btn-primary btn-lg" aria-disabled={text === "" || undefined} aria-keyshortcuts="Enter">
            Review choices <kbd className="keys-only" aria-hidden="true">Enter</kbd>
          </button>
        </div>
        <p className="console-note" id="home-prompt-note">
          {text === "" ? <><strong>{asked ? "Type a few words first, or start from a preset." : "Type a few words to continue."}</strong>{" "}</> : null}
          Nothing is built yet: the next page shows every choice and what Kiln read from your words.{" "}
          {provider?.ai ? `While you type, the words are matched on this computer. On the next page ${provider.label} reads them: your description is sent to Anthropic, with the biome, genre and time of day chosen for the game.`
            : "Your words are matched to keywords on this computer. No AI model is used."}{" "}
          <span className="keys-only"><Key>Shift</Key> + <Key>Enter</Key> adds a line.</span>
        </p>
      </form>
      {reading ? <DescriptionReading reading={reading} where="home"
        next={<span>You can still go on and choose everything yourself, or <Link className="link" href="/new">start from a preset</Link>.</span>} /> : null}
    </>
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
    { key: "fire", label: "Build it and pass Kiln Check, the automatic test that the game can be finished", done: Boolean(build?.runtime_validated) || ownListed.some((r) => r.runtime_validated) },
    { key: "play", label: "Play it in the Kiln window", done: Boolean(build?.last_played) || ownListed.some((r) => r.last_played) },
    { key: "publish", label: "Publish it to Discover on this computer", done: ownListed.length > 0 },
  ];
  if (steps.every((s) => s.done)) return null;
  const next = steps.find((s) => !s.done)!;
  const href = next.key === "describe" || !latest ? "/new" : next.key === "publish" ? `/projects/${latest.id}/publish` : `/projects/${latest.id}/game`;
  return (
    <section className="section" style={{ paddingTop: 0, paddingBottom: 0 }} aria-label="Getting started">
      <div style={{ maxWidth: 620 }}>
        <Quest title="Your first game" active steps={steps} headingLevel={2}
          description="Four steps from an idea to a game that anyone using this computer can play."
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
            <h1 id="hero-title" className="display-xl">Build a small game and play it on this PC.</h1>
            <p className="lede">
              Kiln makes first-person survival, exploration and scavenging games for Windows. Each one is built from your choices and a
              fixed set of ready-made parts.
            </p>
            <p className="small secondary" style={{ maxWidth: "60ch" }}>
              You need a Windows 10 or 11 PC with a keyboard and mouse. Games are single-player. There is no phone or tablet version yet.
            </p>
            <PromptConsole provider={templates.data?.provider ?? null} />
            <div className="chips" aria-label="Ideas to start from">
              {IDEAS.map((idea) => (
                <Link key={idea} className="chip" href="/new/review" onClick={() => {
                  try { window.sessionStorage.setItem(PROMPT_HANDOFF_KEY, idea); } catch { /* ignore */ }
                }}>{idea}</Link>
              ))}
            </div>
            <p className="small"><Link className="link" href="/new">Or start from a preset</Link></p>
          </div>
          <div className="hero-frame">
            {hero ? (
              <>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={captureUrl(hero.id)} alt={`Screenshot from the game ${hero.summary.title}`} />
                <span className="frame-tag">Screenshot from the game: {hero.summary.title}</span>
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

      <section className="section" aria-labelledby="worlds-title" style={{ paddingTop: 40 }}>
        <div className="section-head">
          <div>
            <h2 id="worlds-title" className="title">Games on this computer</h2>
            <p>Published here, ready to play. A picture is a screenshot from the running game unless it is marked Concept art.</p>
          </div>
          <LinkButton href="/discover" icon="discover">All games</LinkButton>
        </div>
        {releases.data === null && releases.loading ? <Loading label="Loading local games" /> : null}
        {releases.data === null && releases.error ? <ErrorState error={releases.error} onRetry={releases.reload} /> : null}
        {releases.data && list.length === 0 ? (
          <Empty title="No games are published on this computer yet" action={<NewGameButton />}>
            Build a game and publish it on this computer to see it here.
          </Empty>
        ) : null}
        {list.length > 0 ? <div className="grid-wide">{list.slice(0, 6).map((r) => <GameCard key={r.id} release={r} />)}</div> : null}
      </section>

      {projects.data && releases.data ? <FirstWorldQuest projects={projects.data.projects} releases={list} /> : null}

      {recent.length > 0 ? (
        <section className="section" aria-labelledby="continue-title">
          <div className="section-head">
            <div><h2 id="continue-title" className="title">Continue</h2><p>Your most recently changed projects. They are saved on this computer.</p></div>
            <LinkButton href="/projects" icon="projects">All projects</LinkButton>
          </div>
          <div className="grid">
            {recent.map((p) => (
              <Link key={p.id} href={`/projects/${p.id}`} className="tile" style={{ minHeight: 0 }}>
                <div className="row-tight"><Badge>{titleCase(p.biome)}</Badge><Badge>{titleCase(p.genre)}</Badge></div>
                <h3 className="truncate">{p.name}</h3>
                <p className="small">Changed {formatWhen(p.updated_at)}</p>
              </Link>
            ))}
          </div>
        </section>
      ) : null}

      <section className="section" aria-labelledby="studios-title" style={{ paddingTop: 0 }}>
        <div className="section-head">
          <div>
            <h2 id="studios-title" className="title">Six studios for one game</h2>
            <p>
              Each studio changes one part of the same game: its world, its rules, its things. They open inside a project.
              <span className="keys-only"> There, <Key>1</Key> to <Key>6</Key> switch between them.</span>
            </p>
          </div>
          <LinkButton href="/studios">About the studios</LinkButton>
        </div>
        <div className="grid">
          {STUDIOS.map((studio, i) => studio.planned ? (
            <div key={studio.id} className="tile tile-planned">
              <div className="spread"><span className="icon-wrap"><Icon name={studio.id} /></span><span className="row-tight"><Badge kind="locked"><Icon name="lock" size={12} />Planned</Badge><kbd className="key-locked keys-only" aria-hidden="true">{i + 1}</kbd></span></div>
              <h3>{studio.name}</h3><p>{studio.summary}</p>
            </div>
          ) : (
            <Link key={studio.id} href={`/studios#${studio.id}`} className="tile">
              <div className="spread"><span className="icon-wrap"><Icon name={studio.id} /></span><span className="keys-only"><Key>{i + 1}</Key></span></div>
              <h3>{studio.name}</h3><p>{studio.summary}</p>
            </Link>
          ))}
        </div>
      </section>

      <section className="section" aria-labelledby="how-title" style={{ paddingTop: 0 }}>
        <div className="section-head"><div><h2 id="how-title" className="title">How it works</h2></div></div>
        <ol className="steps">
          <li><h3>Pick a preset or choose your own</h3><p>Camera, genre, look and world. Each choice says whether it is ready, works with limits, or is not built yet.</p></li>
          <li><h3>Review the choices</h3><p>See everything the game will be made from, and what Kiln read from your description, before anything is built.</p></li>
          <li><h3>Build and check</h3><p>Kiln builds the game, then plays it through automatically to make sure every goal can be reached.</p></li>
          <li><h3>Play, change, repeat</h3><p>Play it in the Kiln window, then change the world or the rules. Every change is saved as a step you can undo.</p></li>
        </ol>
      </section>
    </>
  );
}
