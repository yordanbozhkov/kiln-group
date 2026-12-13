"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, errorMessage, newKey } from "@/lib/api";
import { art } from "@/lib/art";
import {
  BLOCKED_REASON, SEVERITY, STEPS, UNTITLED, dimensionOf, forRequest, optionOf, optionsOf, promptPlaceholder, sameChoices,
  statusLine, stepOf, summaryOf,
} from "@/lib/newgame";
import type { Conflict, StepDef } from "@/lib/newgame";
import type { Interpretation, Project, Provider } from "@/lib/types";
import { Art, ConceptTag } from "@/components/Art";
import { useNewGame } from "@/components/NewGameProvider";
import { OptionGroup, PickedChipLink, pickedChips } from "@/components/newgame";
import { biomeOf, VoxelScene } from "@/components/kiln";
import { Button, Dialog, Field, Icon, Key, Notice, NumberField, shortcutBlocked, useDebounced, useLoad, useToast } from "@/components/ui";

// ---- a choice step ---------------------------------------------------------------------------------------------
function ChoiceStep({ def }: { def: StepDef }) {
  const ng = useNewGame();
  const toast = useToast();
  const index = STEPS.findIndex((s) => s.id === def.id);
  const nextStep = STEPS[index + 1];
  const { registry, state } = ng;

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

  // 1–9 pick the n-th card of the group that has focus (or the first group); Enter goes on; Esc goes back.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (shortcutBlocked(e) || e.repeat) return;
      if (e.key === "Escape") { e.preventDefault(); ng.back(); return; }
      const target = e.target as HTMLElement | null;
      if (e.key === "Enter") {
        if (target && ["BUTTON", "A"].includes(target.tagName)) return;      // an option card handles its own Enter
        e.preventDefault(); ng.next(); return;
      }
      const n = Number(e.key);
      if (e.shiftKey || !Number.isInteger(n) || n < 1 || n > 9) return;
      const focused = (document.activeElement as HTMLElement | null)?.closest?.("[data-dimension]")?.getAttribute("data-dimension");
      const dimension = def.groups.some((g) => g.dimension === focused) ? focused! : def.groups[0].dimension;
      const option = optionsOf(registry, dimension)[n - 1];
      if (!option) return;
      e.preventDefault();
      pickCard(dimension, option.value);
      document.querySelector<HTMLElement>(`[data-dimension="${dimension}"] [data-value="${option.value}"]`)?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [def.groups, ng, pickCard, registry]);

  const coop = state.preset.players.mode !== "single";
  return (
    <section className="stack-lg" aria-labelledby="step-title">
      <h2 id="step-title">{def.heading}</h2>
      {def.groups.map((group, i) => (
        <OptionGroup key={group.dimension} registry={registry} preset={state.preset} dimension={group.dimension} heading={group.heading}
          onPick={pickCard} onNext={ng.next} autoFocus={i === 0} />
      ))}
      {def.id === "players" && coop ? (
        <div style={{ maxWidth: 320 }}>
          <NumberField label="Players at once" value={state.preset.players.max_players ?? 2} min={2} max={64} unit="players" onChange={ng.setPlayers}
            hint="2 to 64. Co-op isn't built yet, so this is noted with your wish." />
        </div>
      ) : null}
      <div className="step-nav">
        <Button variant="ghost" icon="arrow-left" onClick={ng.back} aria-keyshortcuts="Escape">Back<kbd aria-hidden="true">Esc</kbd></Button>
        <span className="small muted">Arrow keys move between cards. <Key>Space</Key> picks one.</span>
        <Button variant="primary" onClick={ng.next} aria-keyshortcuts="Enter">{nextStep.id === "review" ? "Review" : `Next: ${nextStep.label}`}<kbd aria-hidden="true">Enter</kbd></Button>
      </div>
    </section>
  );
}

// ---- Review ------------------------------------------------------------------------------------------------------
function Review() {
  const ng = useNewGame();
  const router = useRouter();
  const toast = useToast();
  const { registry, state, check } = ng;
  const source = state.source.preset;
  const unchanged = source !== null && sameChoices(state.preset, source, registry);
  const defaultTitle = (unchanged ? source.title : undefined) ?? UNTITLED;
  const [title, setTitle] = useState(state.title || defaultTitle);
  const sourceId = source?.preset_id ?? null;
  useEffect(() => { if (state.title === "") setTitle(defaultTitle); }, [defaultTitle, sourceId]); // eslint-disable-line react-hooks/exhaustive-deps
  // A title that arrives after this screen is shown (the game being remixed, a preset applied elsewhere) replaces the default.
  useEffect(() => { if (state.title !== "") setTitle(state.title); }, [state.title]);
  const [firing, setFiring] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [saveBusy, setSaveBusy] = useState(false);
  const keys = useRef<{ body: string; key: string } | null>(null);
  const provider = useLoad<{ provider: Provider }>("newgame-provider", (signal) => api("/templates", { signal }));

  const cover = (unchanged ? art(`cover.${source.preset_id}`) : null) ?? art(`option.biome.${state.preset.world.biome}`);
  const chips = pickedChips(registry, check);
  const groups = STEPS.filter((s) => s.groups.length > 0).map((s) => ({ step: s, chips: chips.filter((c) => c.step === s.id) }));
  const blocked = !check.can_generate;
  const limits = check.choices.filter((c) => c.status !== "ready");
  const prompt = state.prompt.trim();
  const name = title.trim() || defaultTitle;

  // What the description would add or contradict, read by the same interpreter the build uses. Shown before firing.
  const debounced = useDebounced(prompt, 600);
  const presetKey = JSON.stringify(state.preset);
  const reading = useLoad<Interpretation & { conflicts?: Conflict[] }>(debounced && !blocked ? `read:${debounced}:${presetKey}` : null,
    (signal) => api("/director/interpret", { method: "POST", body: { prompt: debounced, preset: forRequest(state.preset, source, registry) }, signal }));
  const notes = debounced && !blocked ? reading.data : null;

  const fire = useCallback(async () => {
    if (blocked || firing) return;
    setFiring(true); setError(null);
    const body = { preset: forRequest(state.preset, source, registry), wishes: state.wishes, name, ...(prompt ? { prompt } : {}) };
    const text = JSON.stringify(body);
    if (keys.current?.body !== text) keys.current = { body: text, key: newKey("newgame") };   // a retry of the same choices is the same request
    try {
      const project = await api<Project>("/projects", { method: "POST", body, idempotent: keys.current.key });
      ng.record("newgame.fired", body.preset.preset_id, { seconds: Math.round((Date.now() - state.opened_at) / 100) / 10, steps: state.steps_changed.length });
      ng.finish();
      try {
        await api(`/projects/${project.id}/jobs`, { method: "POST", body: { expected_revision: project.current_revision }, idempotent: true });
      } catch (err) {
        toast("error", `“${project.name}” was created, but the build didn't start: ${errorMessage(err)} Start it from Game Studio.`);
      }
      router.push(`/projects/${project.id}/game`);
    } catch (err) {
      const message = err instanceof ApiError && err.code === "preset.blocked" ? BLOCKED_REASON : errorMessage(err);
      setError(message);
      toast("error", message);
      setFiring(false);
    }
  }, [blocked, firing, name, ng, prompt, registry, router, source, state.opened_at, state.preset, state.steps_changed.length, state.wishes, toast]);

  // Enter fires from anywhere on Review except a field or a control; Esc goes back a step.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (shortcutBlocked(e) || e.repeat) return;
      const target = e.target as HTMLElement | null;
      if (e.key === "Escape") { e.preventDefault(); ng.back(); }
      else if (e.key === "Enter" && !(target && ["BUTTON", "A"].includes(target.tagName))) { e.preventDefault(); void fire(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fire, ng]);

  const savePreset = async () => {
    setSaveBusy(true);
    try {
      await api("/presets", { method: "POST", body: { ...forRequest(state.preset, null, registry), title: saveName.trim() } });
      toast("success", `Saved “${saveName.trim()}” to your presets`);
      setSaving(false);
      ng.presets.reload();
    } catch (err) { toast("error", errorMessage(err)); } finally { setSaveBusy(false); }
  };

  return (
    <section className="review" aria-labelledby="step-title">
      <div className="review-card panel panel-flush">
        <div className="card-media">
          {cover ? <Art id={cover.id} alt={`${cover.alt}. Concept art, not a screenshot of your game.`} eager />
            : <><VoxelScene biome={biomeOf(state.preset.world.biome)} /><ConceptTag /></>}
        </div>
        <div className="review-card-body stack">
          <Field label="Title" hint="Up to 48 characters. You can rename the game later.">
            {(id, describedBy) => <input id={id} aria-describedby={describedBy} className="input review-title" maxLength={48} value={title}
              onChange={(e) => { setTitle(e.target.value); ng.setTitle(e.target.value); }}
              onBlur={() => { if (title.trim() === "") { setTitle(defaultTitle); ng.setTitle(""); } }} />}
          </Field>
          <p className="small muted">
            {state.source.kind === "remix" && state.source.game_title ? `Starting from the choices behind “${state.source.game_title}”. ` : ""}
            {unchanged && source.origin === "kiln_gallery" ? `Gallery preset: ${source.title}.` : unchanged && source.origin === "builder_saved" ? `Your preset: ${source.title}.` : `Your own selection: ${summaryOf(registry, state.preset)}.`}
          </p>
          <dl className="review-groups">
            {groups.map(({ step, chips: list }) => (
              <div key={step.id} className="review-group">
                <dt>{step.label}</dt>
                <dd className="chips">
                  {list.map((chip) => <PickedChipLink key={`${chip.dimension}.${chip.value}`} chip={chip} registry={registry} />)}
                  {step.id === "players" && state.preset.players.max_players ? <span className="badge">Up to {state.preset.players.max_players} players</span> : null}
                </dd>
              </div>
            ))}
          </dl>
          {state.wishes.length > 0 ? (
            <p className="small secondary" data-testid="wishes">
              <Icon name="favorite" size={14} /> Noted as wishes, not built: {state.wishes.map((w) => optionOf(registry, w.dimension, w.value)?.label ?? w.value).join(", ")}.
            </p>
          ) : null}
        </div>
      </div>

      <div className="stack">
        <h2 id="step-title">{STEPS[STEPS.length - 1].heading}</h2>
        <p className="review-status" data-overall={check.overall} role="status">
          <Icon name={blocked ? "alert" : check.limits.length > 0 ? "info" : "check"} size={18} />{statusLine(check)}
        </p>
        {limits.length > 0 ? (
          <ul className="limits" aria-label="Limits of these choices">
            {limits.map((c) => (
              <li key={`${c.dimension}.${c.value}`} data-status={c.status}>
                <strong>{c.label}</strong> <span className="picked-status">{registry.status_labels[c.status]}</span>
                <span className="secondary"> {c.note ?? (c.status === "preview" ? "Works, with limits." : "Not built yet.")}</span>{" "}
                <a className="link" href={`/new/${stepOf(c.dimension).id}`} onClick={(e) => { e.preventDefault(); ng.go(stepOf(c.dimension).id); }}>Change</a>
              </li>
            ))}
          </ul>
        ) : null}
        {blocked ? (
          <Notice kind="warning" title="These choices can't be built yet"
            action={<Button onClick={ng.makeBuildable}>Use what&apos;s ready instead</Button>}>
            You can swap each choice marked Coming for one that is ready. Kiln notes that you want it.
          </Notice>
        ) : null}

        <form className="console" onSubmit={(e) => { e.preventDefault(); void fire(); }}>
          <label className="console-label" htmlFor="review-prompt">What should we fire up?</label>
          <div className="console-row">
            <textarea id="review-prompt" className="console-input" rows={2} maxLength={2000} value={state.prompt} placeholder={promptPlaceholder(registry, state.preset)}
              aria-describedby="review-prompt-note" onChange={(e) => ng.setPrompt(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void fire(); } }} />
            <button type="submit" className="btn btn-primary btn-lg" aria-disabled={blocked || undefined} aria-busy={firing || undefined}
              aria-describedby={blocked ? "fire-reason" : undefined} aria-keyshortcuts="Enter" data-testid="fire-it">
              {firing ? <span className="spinner" aria-hidden="true" /> : null}Fire it <kbd aria-hidden="true">Enter</kbd>
            </button>
          </div>
          <p className="console-note" id="review-prompt-note">
            Optional. Your choices decide the game; a description adds detail and can&apos;t override them.{" "}
            {provider.data ? (provider.data.provider.ai ? `Read by ${provider.data.provider.label}; your description is sent to Anthropic.`
              : "Read on this computer by a keyword-matching provider, not an AI model.") : ""}
          </p>
          {blocked ? <p className="console-note fire-reason" id="fire-reason"><Icon name="lock" size={14} /> {BLOCKED_REASON}</p> : null}
        </form>

        {notes ? (
          <div className="stack-sm" aria-live="polite">
            {(notes.conflicts ?? []).map((c) => <Notice key={c.field} kind="warning" title={`Your choices keep ${c.kept}`}>{c.message}</Notice>)}
            {notes.unsupported.map((u) => <Notice key={u.term} kind="warning" title={`“${u.term}” isn't ready for the kiln yet`}>{u.message} It will be left out.</Notice>)}
          </div>
        ) : null}
        {error ? <Notice kind="error" title="The game wasn't created" action={<Button icon="refresh" onClick={() => void fire()}>Try again</Button>}>{error} Your choices are still here.</Notice> : null}

        <div className="row-tight review-actions">
          <Button icon="save" onClick={() => { setSaveName(title.trim() === UNTITLED ? "" : title.trim()); setSaving(true); }}>Save these choices as a preset</Button>
          <Button variant="ghost" icon="refresh" onClick={ng.randomise}>Randomise</Button>
          <Button variant="ghost" icon="undo" onClick={ng.startOver}>Start over</Button>
        </div>
        <p className="small muted">Randomise picks from Ready options only.</p>
      </div>

      <Dialog open={saving} onClose={() => setSaving(false)} title="Save these choices as a preset" busy={saveBusy}
        actions={<><Button onClick={() => setSaving(false)} disabled={saveBusy}>Cancel</Button>
          <Button variant="primary" loading={saveBusy} disabled={saveName.trim().length === 0} onClick={savePreset}>Save preset</Button></>}>
        <Field label="Preset name" hint="1 to 48 characters. It appears under Yours when you start a new game.">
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
