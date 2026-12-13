"use client";

// Preview page for the game-style components (docs/kiln/specs/03-game-ui-components.md): every component in each of
// its states, with sample data. The browser tests drive this page by keyboard and under reduced motion.
import { useEffect, useState } from "react";
import { UI_SOUNDS, playSound, soundMutedBy } from "@/lib/sound";
import type { UiSound } from "@/lib/sound";
import type { Profile, ProjectSummary, QuestsView, Release } from "@/lib/types";
import { DIRECTOR_STATE_TEXT, DirectorAvatar } from "@/components/DirectorDrawer";
import type { DirectorState } from "@/components/DirectorDrawer";
import { ConceptTag } from "@/components/Art";
import { BadgeTile, EditionCard, EmptySlot, GameOver, InventoryGrid, PlayerCard, QuestLog, SaveSlotCard } from "@/components/game-ui";
import type { GameOverScene, InventoryItem } from "@/components/game-ui";
import { FiringLoader } from "@/components/kiln";
import { Badge, Button, LinkButton, Loading, Notice, useToast } from "@/components/ui";

const PROJECT: ProjectSummary = {
  id: "sample-1", name: "Sunberry Bay", current_revision: 4, created_at: "2026-11-02T09:00:00Z", updated_at: "2026-11-20T16:30:00Z",
  origin: { kind: "preset" }, title: "Sunberry Bay", genre: "survival", biome: "island", lighting: "day", size_m: 256,
  new_game: { origin: "kiln_gallery", preset_id: "island-rescue", title: "Island rescue", cover: null },
  builds: 3, last_played: "2026-11-19T18:00:00Z", quests: { done: 3, total: 5, dismissed: false },
  latest_build: { id: "sample-release", revision: 3, capture: false, current: false },
};
const FRESH: ProjectSummary = { ...PROJECT, id: "sample-2", name: "Pine hollow", biome: "forest", current_revision: 1, builds: 0, last_played: null,
  latest_build: null, quests: { done: 0, total: 5, dismissed: false }, new_game: undefined };
const RELEASE: Release = {
  id: "sample-release", project_id: "sample-1", revision: 3, runtime_version: "0.2.0", created_at: "2026-11-18T12:00:00Z", listed: true, listed_at: "2026-11-18T12:05:00Z",
  capture: false, runtime_validated: true, compatible: true, in_library: true, last_played: null, files: 9,
  summary: { title: "Sunberry Bay", genre: "survival", description: "", biome: "island", size_m: 256, lighting: "day", modules: [],
    objectives: [{ id: "a", type: "collect", label: "Gather 6 driftwood" }, { id: "b", type: "craft", label: "Build the signal fire" }],
    counts: { entities: 14, items: 5, recipes: 2, rules: 3 }, world_sha256: "", diagnostics: { errors: 0, warnings: 0 }, game_check: null },
};
const QUESTS: QuestsView = {
  project_id: "sample-1", done: 3, total: 5, dismissed: false,
  quests: [
    { id: "fire", title: "Fire your first world", description: "", done: true, done_at: "2026-11-02T09:05:00Z", action: { label: "Open Game Studio", href: "#quest" } },
    { id: "walk", title: "Walk into it", description: "", done: true, done_at: "2026-11-02T09:20:00Z", action: { label: "Open Playtest", href: "#quest" } },
    { id: "change", title: "Change one thing", description: "", done: true, done_at: "2026-11-03T10:00:00Z", action: { label: "Open Gameplay Studio", href: "#quest" } },
    { id: "play", title: "Play it", description: "Play a finished build from its game page.", done: false, done_at: null, action: { label: "Open the game page", href: "#quest" } },
    { id: "ship", title: "Ship a release", description: "Publish a build to Discover on this computer.", done: false, done_at: null, action: { label: "Open Publish", href: "#quest" } },
  ],
  check: { state: "failed", revision: 4, message: "Kiln Check: the scripted player could not complete every objective",
    objectives: [{ id: "a", label: "Gather 6 driftwood", ok: true }, { id: "b", label: "Build the signal fire", ok: false }] },
};
const PROFILE: Profile = {
  name: "Sample builder", named: true, xp: 420, level: 2, title: "Apprentice",
  next: { level: 3, title: "Apprentice", at_xp: 600, from_xp: 300, remaining: 180 },
  counts: { worlds_fired: 6, releases_shipped: 1, plays_received: null }, plays_tracked: false, sources: [],
  badges: [
    { id: "first-fire", name: "First fire", description: "Fire your first world.", art: "badge.first-fire", earned: true, earned_at: "2026-11-02T09:05:00Z", have: 1, need: 1 },
    { id: "first-release", name: "First release", description: "Publish your first release.", art: "badge.first-release", earned: true, earned_at: "2026-11-18T12:05:00Z", have: 1, need: 1 },
    { id: "five-worlds", name: "Five worlds", description: "Fire worlds in five different projects.", art: "badge.five-worlds", earned: false, earned_at: null, have: 2, need: 5 },
    { id: "every-biome", name: "Every biome", description: "Fire a world in every biome that is ready.", art: "badge.every-biome", earned: false, earned_at: null, have: 2, need: 3 },
    { id: "check-perfect", name: "Check perfect", description: "Publish 10 releases whose revision never failed Kiln Check.", art: "badge.check-perfect", earned: false, earned_at: null, have: 1, need: 10 },
  ],
  quests: { done: 3, total: 5, items: [] }, last_award_at: null, counted_from: "",
};
const swatch = (color: string) => <svg viewBox="0 0 10 10"><rect x="2" y="3" width="6" height="6" fill={color} /></svg>;
const ITEMS: InventoryItem[] = [
  { id: "crate", name: "Supply crate", type: "props", thumb: swatch("#C58B4E"), meta: "Sample" },
  { id: "barrel", name: "Barrel", type: "props", thumb: swatch("#8A5A32"), meta: "Sample" },
  { id: "cabin", name: "Cabin", type: "buildings", thumb: swatch("#E39A1C"), meta: "Sample" },
  { id: "tower", name: "Watch tower", type: "buildings", thumb: swatch("#B8720E"), meta: "Sample" },
  { id: "pine", name: "Pine tree", type: "nature", thumb: swatch("#4E9A4A"), meta: "Sample" },
  { id: "rock", name: "Boulder", type: "nature", thumb: swatch("#8E9AAE"), meta: "Sample" },
  { id: "sentry", name: "Sentry", type: "characters", thumb: swatch("#80A7FF"), meta: "Sample" },
  { id: "locked-audio", name: "Sound packs", type: "audio", locked: "Coming. The runtime has no audio yet." },
];
const SCENES: { scene: GameOverScene; title: string; text: string; action: string }[] = [
  { scene: "offline", title: "Can't reach the Kiln service", text: "The local service isn't answering, so this page can't load.", action: "Try again" },
  { scene: "service-down", title: "The Kiln service couldn't load this", text: "The service answered with an error.", action: "Try again" },
  { scene: "not-found", title: "This project doesn't exist", text: "It may have been deleted, or the link is wrong.", action: "Open another project" },
  { scene: "generic-error", title: "This page hit an unexpected error", text: "Your saved projects are not affected.", action: "Try again" },
];

export default function ComponentPreviewPage() {
  const toast = useToast();
  const [selected, setSelected] = useState<string | null>(null);
  const [used, setUsed] = useState<string | null>(null);
  const [dismissed, setDismissed] = useState(false);
  const [lastAction, setLastAction] = useState("");
  const [sounds, setSounds] = useState<string[]>([]);
  useEffect(() => {
    const onSound = (e: Event) => setSounds((list) => [...list.slice(-7), (e as CustomEvent<{ event: UiSound; volume: number }>).detail.event]);
    window.addEventListener("kiln:sound", onSound);
    return () => window.removeEventListener("kiln:sound", onSound);
  }, []);
  const note = (text: string) => setLastAction(text);
  // Dates are shown in the viewer's own locale and time zone, so the samples are drawn in the browser only.
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  if (!ready) return <Loading label="Loading the preview" lines={4} />;

  return (
    <div className="stack-lg">
      <div className="page-head"><div><h1>Component preview</h1>
        <p>The game-style components in each of their states. Everything on this page is sample data for review: none of it is your games, your level or your files.</p></div>
        <LinkButton href="/docs">Back to docs</LinkButton></div>
      <p className="small muted" role="status" data-testid="last-action">{lastAction ? `Last action: ${lastAction}` : "No action yet."}</p>

      <section className="preview-block" aria-labelledby="pv-slots">
        <div className="spread"><h2 id="pv-slots">SaveSlotCard</h2><Badge>Sample data</Badge></div>
        <div className="grid-wide">
          <SaveSlotCard project={PROJECT} onPlay={() => note("Play Sunberry Bay")} onRename={() => note("Rename Sunberry Bay")} onDuplicate={() => note("Duplicate Sunberry Bay")} onDelete={() => note("Delete Sunberry Bay")} />
          <SaveSlotCard project={FRESH} onPlay={() => note("Play Pine hollow")} onRename={() => note("Rename Pine hollow")} onDuplicate={() => note("Duplicate Pine hollow")} onDelete={() => note("Delete Pine hollow")} />
          <EmptySlot />
        </div>
      </section>

      <section className="preview-block" aria-labelledby="pv-director">
        <h2 id="pv-director">CompanionPanel: Kiln Director states</h2>
        <div className="preview-states">
          {(Object.keys(DIRECTOR_STATE_TEXT) as DirectorState[]).map((state) => (
            <div key={state} className="row" data-testid={`director-${state}`}><DirectorAvatar state={state} /><div><strong>{state === "cant" ? "Can't yet" : state[0].toUpperCase() + state.slice(1)}</strong>
              <div className="small muted">{DIRECTOR_STATE_TEXT[state]}</div></div></div>
          ))}
        </div>
        <span><ConceptTag inline /></span>
        <p className="small muted">The panel itself opens from the Kiln Director button in a project, docked on the right, or as a bottom sheet on narrow screens.</p>
      </section>

      <section className="preview-block" aria-labelledby="pv-toast">
        <h2 id="pv-toast">QuestToast</h2>
        <div className="row-tight">
          <Button onClick={() => toast("success", "Revision 3 is in Discover on this computer.", { title: "Release ready", icon: "release", action: { label: "Play", onClick: () => note("Toast action: Play") } })}>Success with action</Button>
          <Button onClick={() => toast("error", "The scripted player could not finish every objective.", { title: "Build failed" })}>Error</Button>
          <Button onClick={() => toast("info", "Kiln noted that you want third person.", { title: "Wish noted" })}>Info</Button>
          <Button onClick={() => toast("locked", "Sound Studio is planned. It isn't available in this pre-alpha.")}>Locked</Button>
          <Button onClick={() => { for (let i = 1; i <= 5; i++) toast("info", `Sample notice ${i} of 5.`, { title: `Notice ${i}` }); }}>Send five</Button>
        </div>
        <p className="small muted">At most three show at once. Older ones are in the notifications list, under the bell in the header.</p>
      </section>

      <section className="preview-block" aria-labelledby="pv-inventory">
        <div className="spread"><h2 id="pv-inventory">InventoryGrid and InventorySlot</h2><Badge>Sample data</Badge></div>
        <InventoryGrid items={ITEMS} selectedId={selected} onSelect={setSelected} onUse={(item) => { setUsed(item.name); note(`Place ${item.name}`); }} />
        <p className="small muted" data-testid="inventory-used">{used ? `Placed: ${used}` : "Nothing placed yet."}</p>
      </section>

      <section className="preview-block" aria-labelledby="pv-quests">
        <div className="spread"><h2 id="pv-quests">QuestLog</h2><Badge>Sample data</Badge></div>
        <div className="preview-states">
          <QuestLog view={{ ...QUESTS, dismissed }} headingLevel={3} onDismiss={() => { setDismissed(true); note("Quests put away"); }} onRestore={() => { setDismissed(false); note("Quests shown"); }} />
          <QuestLog view={{ ...QUESTS, done: 5, quests: QUESTS.quests.map((q) => ({ ...q, done: true, done_at: q.done_at ?? "2026-11-20T10:00:00Z" })), check: { ...QUESTS.check, state: "passed", message: null, objectives: QUESTS.check.objectives.map((o) => ({ ...o, ok: true })) } }} headingLevel={3} />
        </div>
      </section>

      <section className="preview-block" aria-labelledby="pv-editions">
        <div className="spread"><h2 id="pv-editions">EditionCard</h2><Badge>Sample data</Badge></div>
        <div className="edition-list">
          <EditionCard title="Sunberry Bay" revision={5} status="draft" current changes={["Added a berry bush at 12, 8"]} actions={<Button variant="primary" onClick={() => note("Fire revision 5")}>Fire it in Game Studio</Button>} />
          <EditionCard title="Sunberry Bay" revision={5} status="checking" current />
          <EditionCard title="Sunberry Bay" revision={3} status="ready" release={RELEASE} changes={["Set the time of day to dusk", "Raised walk speed to 6"]}
            menu={[{ label: "Open game page", icon: "external", onSelect: () => note("Open game page") }, { label: "Copy release id", icon: "copy", onSelect: () => note("Copy release id") }]}
            actions={<><Button variant="primary" icon="play" onClick={() => note("Play revision 3")}>Play</Button><Button onClick={() => note("Remove revision 3")}>Remove from Discover</Button></>} />
          <EditionCard title="Sunberry Bay" revision={2} status="unchecked" release={{ ...RELEASE, id: "sample-2", revision: 2, listed: false, runtime_validated: false }} />
          <EditionCard title="Sunberry Bay" revision={4} status="failed" reason="Kiln Check: the scripted player could not complete every objective" />
        </div>
      </section>

      <section className="preview-block" aria-labelledby="pv-player">
        <div className="spread"><h2 id="pv-player">PlayerCard and badges</h2><Badge>Sample data</Badge></div>
        <PlayerCard profile={PROFILE} />
        <PlayerCard profile={{ ...PROFILE, name: "Local builder", xp: 0, level: 0, next: { level: 1, title: "Apprentice", at_xp: 100, from_xp: 0, remaining: 100 }, counts: { worlds_fired: 0, releases_shipped: 0, plays_received: null }, badges: PROFILE.badges.map((b) => ({ ...b, earned: false, earned_at: null, have: 0 })) }} compact />
        <ul className="badge-grid">{PROFILE.badges.map((b) => <BadgeTile key={b.id} badge={b} />)}</ul>
      </section>

      <section className="preview-block" aria-labelledby="pv-firing">
        <h2 id="pv-firing">FiringLoader sizes</h2>
        <div className="preview-states">
          <FiringLoader size="medium" stage="firing" title="Firing your world." detail="Shaping the terrain. Stage 3 of 6." />
          <FiringLoader size="medium" stage="failed" title="The build failed." />
          <div className="stack-sm"><FiringLoader size="small" stage="firing" title="Checking" /><FiringLoader size="small" stage="ready" title="Ready to play" /><FiringLoader size="small" stage="cancelled" title="Cancelled" /></div>
        </div>
      </section>

      <section className="preview-block" aria-labelledby="pv-gameover">
        <h2 id="pv-gameover">GameOverScreen</h2>
        <div className="preview-states">
          {SCENES.map((s) => (
            <GameOver key={s.scene} scene={s.scene} title={s.title} alert={false} action={<Button variant="primary" onClick={() => note(`${s.action}: ${s.scene}`)}>{s.action}</Button>}>{s.text}</GameOver>
          ))}
        </div>
      </section>

      <section className="preview-block" aria-labelledby="pv-options">
        <h2 id="pv-options">OptionsMenu</h2>
        <p className="secondary">The options menu is a full page, so it is not repeated here.</p>
        <div><LinkButton href="/settings" icon="settings">Open Options</LinkButton></div>
      </section>

      <section className="preview-block" aria-labelledby="pv-sound">
        <h2 id="pv-sound">Interface sound hooks</h2>
        <Notice kind="info" title="Silent for now">The hooks fire, and no sound plays, until the sound set exists. They are off while motion is reduced.</Notice>
        <div className="row-tight">
          {UI_SOUNDS.map((event) => <Button key={event} onClick={() => { const fired = playSound(event); note(`${event}: ${fired ? "hook fired" : `off (${soundMutedBy()})`}`); }}>{event}</Button>)}
        </div>
        <p className="small mono" data-testid="sound-log">{sounds.length > 0 ? sounds.join(" · ") : "No hooks fired yet."}</p>
      </section>
    </div>
  );
}
