"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, errorMessage, newKey } from "@/lib/api";
import { art } from "@/lib/art";
import {
  BLOCKED_REASON, PROVENANCE_LABEL, REVIEW_PLACEHOLDER, STEPS, dimensionOf, forRequest, optionOf, optionsOf, provenanceOf, sameChoices,
  statusLine, stepOf, summaryOf, titleFromChoices,
} from "@/lib/newgame";
import type { ConflictSwitch, NewGameState, Reading, Registry, StepDef } from "@/lib/newgame";
import type { Project, Provider } from "@/lib/types";
import { Art, ConceptTag } from "@/components/Art";
import { useNewGame } from "@/components/NewGameProvider";
import {
  DescriptionReading, InputHint, OptionGroup, PickedChipLink, keyIgnored, leftOut, pickedChips, understandingOf,
} from "@/components/newgame";
import { biomeOf, VoxelScene } from "@/components/kiln";
import { Button, Dialog, Field, Icon, Key, Notice, NumberField, useDebounced, useLoad, useSingleKeys, useToast } from "@/components/ui";

function listOf(labels: string[]): string {
  return labels.length <= 1 ? labels.join("") : `${labels.slice(0, -1).join(", ")} and ${labels[labels.length - 1]}`;
}

// ---- a choice step ---------------------------------------------------------------------------------------------
function ChoiceStep({ def }: { def: StepDef }) {
  const ng = useNewGame();
  const toast = useToast();
  const index = STEPS.findIndex((s) => s.id === def.id);
  const nextStep = STEPS[index + 1];
  const { registry, state, check } = ng;
  // The group the number keys act on: the one that has the focus, or the first. Only that group shows keycaps.
  const [active, setActive] = useState(def.groups[0].dimension);
  const keysOn = useSingleKeys();      // Options, Controls: single-key shortcuts on or off

  const pickCard = useCallback((dimension: string, value: string) => {
    const option = optionOf(registry, dimension, value);
    if (!option) return;
    if (option.status === "unavailable") { toast("locked", `${option.label}: ${option.note ?? "not available in this engine."}`); return; }
    const dim = dimensionOf(registry, dimension);
    const selected = dimension === "loop" ? state.preset.loops : dimension === "platform" ? state.preset.platforms : [];
    if (dim.multiple && !selected.includes(value) && dim.max !== undefined && selected.length >= dim.max) {
      toast("info", `You can pick up to ${dim.max} ${dim.label.toLowerCase()}. Remove one to add another.`); return;
    }
    if (dim.multiple && selected.length === 1 && selected[0] === value) { toast("info", `Keep at least one of ${dim.label.toLowerCase()}.`); return; }
    ng.choose(dimension, value);
  }, [ng, registry, state.preset.loops, state.preset.platforms, toast]);

  // 1–9 pick the n-th card of the active group; Enter goes on. Neither fires while typing in a field. Escape is
  // left alone: people press it to dismiss things, and it must not take them off the step.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (keyIgnored(e)) return;
      const target = e.target as HTMLElement | null;
      if (e.key === "Enter") {
        if (target && ["BUTTON", "A"].includes(target.tagName)) return;      // an option card handles its own Enter
        e.preventDefault(); ng.next(); return;
      }
      const n = Number(e.key);
      if (e.shiftKey || !Number.isInteger(n) || n < 1 || n > 9) return;
      const dimension = def.groups.some((g) => g.dimension === active) ? active : def.groups[0].dimension;
      const option = optionsOf(registry, dimension)[n - 1];
      if (!option) return;
      e.preventDefault();
      pickCard(dimension, option.value);        // picking the card that is already chosen in a one-choice group changes nothing
      document.querySelector<HTMLElement>(`[data-dimension="${dimension}"] [data-value="${option.value}"]`)?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, def.groups, ng, pickCard, registry]);

  const coop = state.preset.players.mode !== "single";
  const blockedHere = check.blocking.filter((c) => def.groups.some((g) => g.dimension === c.dimension));
  return (
    <section className="stack-lg" aria-labelledby="step-title">
      <div className="stack-sm">
        <h2 id="step-title" tabIndex={-1}>{def.heading}</h2>
        {def.note ? <p className="secondary">{def.note}</p> : null}
        <InputHint
          keys={<>Keyboard: <Key>1</Key>–<Key>9</Key> or the arrow keys choose a card{def.groups.length > 1 ? " in the group you are in" : ""}. <Key>Enter</Key> goes to the next step.</>}
          keysOff={<>Keyboard: <Key>Tab</Key> moves to a group, the arrow keys choose a card and <Key>Enter</Key> on a card goes to the next step.</>}
          touch="Tap a card to choose it. A dashed card isn't built yet." />
      </div>
      {def.groups.map((group) => (
        <OptionGroup key={group.dimension} registry={registry} preset={state.preset} dimension={group.dimension} heading={group.heading}
          onPick={pickCard} onNext={ng.next} numbered={keysOn && group.dimension === active} onActive={setActive} />
      ))}
      {blockedHere.length > 0 ? (
        <Notice kind="warning" title={`${listOf(blockedHere.map((c) => c.label))} ${blockedHere.length === 1 ? "isn't" : "aren't"} built yet`}
          action={<Button onClick={ng.makeBuildable}>Use what&apos;s ready instead</Button>}>
          You can leave {blockedHere.length === 1 ? "it" : "them"} picked, and Kiln notes that you want {blockedHere.length === 1 ? "it" : "them"}. But a game
          can only be built from choices that are ready, so Review will ask you to change {blockedHere.length === 1 ? "it" : "them"} before building.
        </Notice>
      ) : null}
      {def.id === "players" && coop ? (
        <div style={{ maxWidth: 320 }}>
          <NumberField label="Players at once" value={state.preset.players.max_players ?? 2} min={2} max={64} unit="players" onChange={ng.setPlayers}
            hint="2 to 64. Co-op isn't built yet, so this is noted with your wish." />
        </div>
      ) : null}
      <div className="step-nav">
        <Button variant="ghost" icon="arrow-left" onClick={ng.back}>Back</Button>
        <Button variant="primary" onClick={ng.next} aria-keyshortcuts="Enter">{nextStep.id === "review" ? "Review" : `Next: ${nextStep.label}`}<kbd className="keys-only" aria-hidden="true">Enter</kbd></Button>
      </div>
    </section>
  );
}

// ---- Review ------------------------------------------------------------------------------------------------------
type ReadResult = { key: string; reading: Reading } | { key: string; error: string };

/** One honest sentence on where the choices on Review came from. Defaults are never called the builder's own. */
function originLine(registry: Registry, state: NewGameState, unchanged: boolean): string {
  const { source } = state;
  const summary = summaryOf(registry, state.preset);
  const from = registry.dimensions.map((d) => provenanceOf(registry, state, d.id));
  const count = (kind: string) => from.filter((p) => p === kind).length;
  const yours = count("yours");
  const picks = yours === 0 ? "" : ` ${yours} of ${from.length} choices ${yours === 1 ? "is your pick" : "are your picks"}.`;
  if (source.kind === "prompt" && source.match === "pending") return "Looking for the closest preset to your description.";
  if (unchanged && source.preset) {
    if (source.kind === "prompt") return `Closest gallery preset to your description: ${source.preset.title}.`;
    return source.preset.origin === "builder_saved" ? `Your preset: ${source.preset.title}.` : `Gallery preset: ${source.preset.title}.`;
  }
  if (source.preset) return `Started from ${source.preset.title ?? "a preset"}, then changed: ${summary}.${picks}`;
  if (source.kind === "random") return `Picked at random from the ready options: ${summary}.${picks}`;
  if (source.kind === "prompt") {
    const read = count("description");
    if (source.match === "failed") return `Kiln could not look for a matching preset, so these are Kiln's defaults: ${summary}.${picks}`;
    if (read === 0 && yours === 0) return `Nothing in your description matched a preset or a choice, so these are Kiln's defaults: ${summary}.`;
    return `No gallery preset matched your description. ${read} ${read === 1 ? "choice was" : "choices were"} set from it and the rest are Kiln's defaults: ${summary}.${picks}`;
  }
  if (yours === 0) return `Kiln's defaults: ${summary}. You have not picked anything yet.`;
  return `${summary}.${picks} The rest are Kiln's defaults.`;
}

function Review() {
  const ng = useNewGame();
  const router = useRouter();
  const toast = useToast();
  const { registry, state, check } = ng;
  const source = state.source.preset;
  const unchanged = source !== null && sameChoices(state.preset, source, registry);
  const defaultTitle = (unchanged ? source.title : undefined) ?? titleFromChoices(registry, state.preset);
  // null: nothing typed on this visit, so the saved title or the default is shown and follows the choices.
  const [typedTitle, setTypedTitle] = useState<string | null>(null);
  const title = typedTitle ?? (state.title || defaultTitle);
  const [firing, setFiring] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [saveBusy, setSaveBusy] = useState(false);
  const keys = useRef<{ body: string; key: string } | null>(null);
  const provider = useLoad<{ provider: Provider }>("newgame-provider", (signal) => api("/templates", { signal }));
  const hosted = provider.data?.provider.ai === true;

  const cover = (unchanged ? art(`cover.${source.preset_id}`) : null) ?? art(`option.biome.${state.preset.world.biome}`);
  const biomeLabel = optionOf(registry, "biome", state.preset.world.biome)?.label ?? state.preset.world.biome;
  const chips = pickedChips(registry, check, state);
  const groups = STEPS.filter((s) => s.groups.length > 0).map((s) => ({ step: s, chips: chips.filter((c) => c.step === s.id) }));
  const blocked = !check.can_generate;
  const blockedReason = check.reason ?? BLOCKED_REASON;
  const limits = check.choices.filter((c) => c.status !== "ready");
  const prompt = state.prompt.trim();
  const name = title.trim() || defaultTitle;
  const requestPreset = useMemo(() => forRequest(state.preset, source, registry), [registry, source, state.preset]);

  // ---- what the description would add or contradict, read by the same interpreter the build uses ----------------
  // A read made while the person is typing says so (`typing: true`), which never starts a hosted model call. The read
  // made on arriving here, or asked for with the button, is an explicit one. A result is only ever shown for the exact
  // text and choices it was made for: after any change the old reading is dropped until the new one arrives.
  const debounced = useDebounced(prompt, 600);
  const [typedHere, setTypedHere] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const matching = state.source.kind === "prompt" && state.source.match === "pending";
  const readKey = debounced !== "" && !blocked && !matching ? JSON.stringify([debounced, requestPreset, typedHere, attempt]) : null;
  const [read, setRead] = useState<ReadResult | null>(null);
  // One explicit read per text and per press of the button. Changing a choice afterwards re-reads the same text the
  // quiet way, so a hosted model is not asked again for every click on Review (WEB-12).
  const explicitDone = useRef<string | null>(null);
  useEffect(() => {
    if (readKey === null) return;
    const explicitKey = JSON.stringify([debounced, attempt]);
    const quiet = typedHere || explicitDone.current === explicitKey;
    const controller = new AbortController();
    api<Reading>("/director/interpret", { method: "POST", body: { prompt: debounced, preset: requestPreset, ...(quiet ? { typing: true } : {}) }, signal: controller.signal })
      .then((reading) => { if (!controller.signal.aborted) { if (!quiet) explicitDone.current = explicitKey; setRead({ key: readKey, reading }); } },
        (err: unknown) => { if (!controller.signal.aborted) setRead({ key: readKey, error: errorMessage(err) }); });
    return () => controller.abort();
  }, [attempt, debounced, readKey, requestPreset, typedHere]);
  const current = prompt !== "" && prompt === debounced && read !== null && read.key === readKey ? read : null;
  const reading = current && "reading" in current ? current.reading : null;
  const readError = current && "error" in current ? current.error : null;
  const understanding = reading ? understandingOf(reading) : null;
  const dropped = reading ? leftOut(reading).total : 0;

  const fire = useCallback(async () => {
    if (blocked || firing) return;
    setFiring(true); setError(null);
    const body = { preset: requestPreset, wishes: state.wishes, name, ...(prompt ? { prompt } : {}) };
    const text = JSON.stringify(body);
    if (keys.current?.body !== text) keys.current = { body: text, key: newKey("newgame") };   // a retry of the same choices is the same request
    try {
      const project = await api<Project>("/projects", { method: "POST", body, idempotent: keys.current.key });
      ng.record("newgame.fired", body.preset.preset_id, { seconds: Math.round((Date.now() - state.opened_at) / 100) / 10, steps: state.steps_changed.length });
      ng.finish();
      toast("success", `“${project.name}” is saved on this computer. You can find it under Projects.`);
      try {
        await api(`/projects/${project.id}/jobs`, { method: "POST", body: { expected_revision: project.current_revision }, idempotent: true });
      } catch (err) {
        toast("error", `“${project.name}” was created, but the build didn't start: ${errorMessage(err)} Start it from Game Studio.`);
      }
      router.push(`/projects/${project.id}/game`);
    } catch (err) {
      const message = err instanceof ApiError && err.code === "preset.blocked" ? (err.message || BLOCKED_REASON) : errorMessage(err);
      setError(message);
      toast("error", message);
      setFiring(false);
    }
  }, [blocked, firing, name, ng, prompt, requestPreset, router, state.opened_at, state.steps_changed.length, state.wishes, toast]);

  // Ctrl+Enter (Cmd+Enter on a Mac) builds from anywhere on Review. Plain Enter never does: in the description it
  // adds a line, so a slip of the finger cannot start a build.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Enter" || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.repeat || e.defaultPrevented) return;
      if (document.querySelector("dialog[open]") !== null) return;
      e.preventDefault();
      void fire();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fire]);

  const savePreset = async () => {
    setSaveBusy(true);
    try {
      await api("/presets", { method: "POST", body: { ...forRequest(state.preset, null, registry), title: saveName.trim() } });
      toast("success", `Saved “${saveName.trim()}” to your presets`);
      setSaving(false);
      ng.presets.reload();
    } catch (err) { toast("error", errorMessage(err)); } finally { setSaveBusy(false); }
  };

  const onSwitch = (change: ConflictSwitch) => ng.choose(change.dimension, change.value);
  // The top line never says "everything" while part of the description is unread, left out or still being read.
  const choicesOnly = !blocked && check.limits.length === 0 && prompt !== "" && !(understanding === "full" && dropped === 0);
  const allGood = !blocked && check.limits.length === 0 && !choicesOnly;
  const descriptionState = prompt === "" ? "empty" : blocked ? "waiting" : readError ? "error" : understanding ?? "reading";
  const swappable = check.blocking.some((c) => c.status === "coming");

  return (
    <section className="review" aria-labelledby="step-title">
      <div className="review-main">
        <h2 id="step-title" tabIndex={-1}>{STEPS[STEPS.length - 1].heading}</h2>
        <div className="stack-sm">
          <p className="review-status" data-overall={choicesOnly ? "preview" : check.overall} data-testid="review-status" data-description={descriptionState} role="status">
            <Icon name={blocked ? "alert" : allGood ? "check" : "info"} size={18} />{choicesOnly ? "The choices are ready to build." : statusLine(check)}
          </p>
          {prompt !== "" ? (
            <p className="small secondary" data-testid="description-status" data-understanding={descriptionState}>
              {blocked ? "Your description will be read once the choices can be built."
                : readError ? "Your description could not be read. See below."
                : reading === null ? "Reading your description…"
                : understanding === "full" && dropped === 0 ? "Your description was read in full."
                : understanding !== "none" ? `${dropped === 1 ? "1 part" : dropped > 1 ? `${dropped} parts` : "Part"} of your description will be left out. See what was read, below the description.`
                : "Your description did not change anything. The game comes from the choices."}
            </p>
          ) : null}
        </div>
        {limits.length > 0 ? (
          <ul className="limits" aria-label="Limits of these choices">
            {limits.map((c) => (
              <li key={`${c.dimension}.${c.value}`} data-status={c.status}>
                <strong>{c.label}</strong> <span className="picked-status">{registry.status_labels[c.status]}</span>
                <span className="secondary"> {c.note ?? (c.status === "preview" ? "Works, with limits." : "Not built yet.")}</span>{" "}
                <a className="link" href={`/new/${stepOf(c.dimension).id}`} onClick={(e) => { e.preventDefault(); ng.go(stepOf(c.dimension).id); }}>Change<span className="sr-only"> {c.label}</span></a>
              </li>
            ))}
          </ul>
        ) : null}
        {blocked ? (
          <Notice kind="warning" title="These choices can't be built yet"
            action={<Button onClick={ng.makeBuildable}>Use what&apos;s ready instead</Button>}>
            You can swap each choice that isn&apos;t ready for one that is.{swappable ? " Kiln notes the ones marked Coming as things you want." : ""}
          </Notice>
        ) : null}

        <Field label="Title" hint="Up to 48 characters. You can rename the game later. If you publish it, the title is shown in Discover on this computer, so leave out full names.">
          {(id, describedBy) => <input id={id} aria-describedby={describedBy} className="input review-title" maxLength={48} value={title}
            onChange={(e) => { setTypedTitle(e.target.value); ng.setTitle(e.target.value); }}
            onBlur={() => { if (title.trim() === "") { setTypedTitle(null); ng.setTitle(""); } }} />}
        </Field>

        <div className="console">
          <label className="console-label" htmlFor="review-prompt">Describe your game</label>
          <div className="console-row">
            <textarea id="review-prompt" className="console-input" rows={2} maxLength={2000} value={state.prompt} placeholder={REVIEW_PLACEHOLDER}
              aria-describedby="review-prompt-note" onChange={(e) => { setTypedHere(true); ng.setPrompt(e.target.value); }} />
          </div>
          <p className="console-note" id="review-prompt-note">
            Optional. <strong>The choices decide the game</strong>: its goals, items and rules come from the genre and the other choices on this page.
            A description can only change how hilly the land is and how much grows on it. Anything else it mentions is listed below, so you can change the choice yourself.{" "}
            <span className="keys-only"><Key>Enter</Key> adds a line. </span>
            {provider.data ? (hosted ? `Read by ${provider.data.provider.label}: your description is sent to Anthropic, with the biome, genre and time of day chosen here.`
              : "Read on this computer by matching keywords. No AI model is used.") : ""}
          </p>
        </div>

        {prompt !== "" && !blocked ? (
          <div className="stack-sm" data-testid="description-reading">
            {reading ? (
              <DescriptionReading reading={reading} registry={registry} preset={state.preset} onSwitch={onSwitch}
                next={<div className="stack-sm"><span>What you can do: pick from the steps, start from a preset, or build with the choices shown here.</span>
                  <div className="row-tight"><Button onClick={() => ng.go("start")}>Choose a preset</Button><Button onClick={() => ng.go("camera")}>Go through the steps</Button></div></div>} />
            ) : readError ? (
              <Notice kind="error" title="The description could not be read" action={<Button icon="refresh" onClick={() => setAttempt((n) => n + 1)}>Try again</Button>}>
                {readError} You can still build: the game comes from the choices.
              </Notice>
            ) : <p className="small muted">Reading your description…</p>}
            {reading && hosted && typedHere ? <div><Button onClick={() => setTypedHere(false)}>Read it with {provider.data?.provider.label} now</Button></div> : null}
            {reading && hosted && typedHere ? (
              <p className="small muted">
                Read on this computer by keywords while you type. When you build, {provider.data?.provider.label} reads the final text.{" "}
              </p>
            ) : null}
          </div>
        ) : null}
        {error ? <Notice kind="error" title="The game wasn't created" action={<Button icon="refresh" onClick={() => void fire()}>Try again</Button>}>{error} Your choices are still here.</Notice> : null}

        <div className="review-bar">
          <button type="button" className="btn btn-primary btn-lg" aria-disabled={blocked || undefined} aria-busy={firing || undefined}
            aria-describedby={blocked ? "fire-reason" : "fire-note"} aria-keyshortcuts="Control+Enter" data-testid="fire-it" onClick={() => void fire()}>
            {firing ? <span className="spinner" aria-hidden="true" /> : null}Fire it <kbd className="keys-only" aria-hidden="true">Ctrl+Enter</kbd>
          </button>
          {blocked ? <p className="small fire-reason" id="fire-reason"><Icon name="lock" size={14} /> {blockedReason}</p>
            : <p className="small muted" id="fire-note">Creates the game and starts building it. You can cancel the build on the next page.</p>}
        </div>

        <div className="row-tight review-actions">
          <Button icon="save" onClick={() => { setSaveName(typedTitle === null && state.title === "" ? "" : title.trim()); setSaving(true); }}>Save these choices as a preset</Button>
          <Button variant="ghost" icon="refresh" onClick={ng.randomise}>Randomise</Button>
          <Button variant="ghost" icon="undo" onClick={ng.startOver}>Start over</Button>
        </div>
        <p className="small muted">Randomise picks from Ready options only.</p>
      </div>

      <div className="review-card panel panel-flush">
        <div className="card-media">
          {cover ? <Art id={cover.id} alt={`${cover.alt}. Concept art, not a screenshot of your game.`} eager />
            : <><VoxelScene biome={biomeOf(state.preset.world.biome)} /><ConceptTag /></>}
        </div>
        <div className="review-card-body stack">
          <p className="small muted">
            Concept art for the {biomeLabel.toLowerCase()} biome, not a picture of your game. A real screenshot is taken when the game is built.
          </p>
          <p className="small secondary" data-testid="review-origin">
            {state.source.kind === "remix" && state.source.game_title ? `Starting from the choices behind “${state.source.game_title}”. ` : ""}
            {originLine(registry, state, unchanged)}
          </p>
          <dl className="review-groups">
            {groups.map(({ step, chips: list }) => (
              <div key={step.id} className="review-group">
                <dt>{step.label}</dt>
                <dd className="chips">
                  {list.map((chip) => <PickedChipLink key={`${chip.dimension}.${chip.value}`} chip={chip} registry={registry} tag />)}
                  {step.id === "players" && state.preset.players.max_players ? <span className="badge">Up to {state.preset.players.max_players} players</span> : null}
                </dd>
              </div>
            ))}
          </dl>
          <p className="small muted">
            “{PROVENANCE_LABEL.default}” marks a choice nobody made: it is Kiln&apos;s starting value. Select any choice to change it.
          </p>
          {state.wishes.length > 0 ? (
            <p className="small secondary" data-testid="wishes">
              <Icon name="favorite" size={14} /> Noted as wishes, not built: {state.wishes.map((w) => optionOf(registry, w.dimension, w.value)?.label ?? w.value).join(", ")}.
            </p>
          ) : null}
          <p className="small muted">
            Every new game gets its own map layout, so building the same choices twice gives two different maps. After the build, World Studio shows
            the layout number (called the seed) and lets you change it.
          </p>
        </div>
      </div>

      <Dialog open={saving} onClose={() => setSaving(false)} title="Save these choices as a preset" busy={saveBusy}
        actions={<><Button onClick={() => setSaving(false)} disabled={saveBusy}>Cancel</Button>
          <Button variant="primary" loading={saveBusy} disabled={saveName.trim().length === 0} onClick={savePreset}>Save preset</Button></>}>
        <Field label="Preset name" hint="1 to 48 characters. It appears under Yours when you start a new game.">
          {/* oxlint-disable-next-line jsx-a11y/no-autofocus -- the dialog opened to name the preset: its only field takes focus */}
          {(id, describedBy) => <input id={id} aria-describedby={describedBy} className="input" maxLength={48} value={saveName} autoFocus
            onChange={(e) => setSaveName(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && saveName.trim()) void savePreset(); }} />}
        </Field>
      </Dialog>
    </section>
  );
}

function BackToStart() {
  const router = useRouter();
  useEffect(() => { router.replace("/new"); }, [router]);
  return null;
}

export default function StepPage() {
  const { step } = useParams<{ step: string }>();
  if (step === "review") return <Review />;
  const def = STEPS.find((s) => s.id === step && s.groups.length > 0);
  return def ? <ChoiceStep key={def.id} def={def} /> : <BackToStart />;
}
