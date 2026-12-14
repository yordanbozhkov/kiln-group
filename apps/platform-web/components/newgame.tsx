"use client";

// New game building blocks (docs/kiln/specs/02-new-game-flow.md section 3 and 03-game-ui-components.md):
// StatusBadge, OptionCard, OptionGroup, PresetCard, StepStrip, PickedSettingsBar and DescriptionReading. Statuses
// always come from the capability registry, and what a description "means" always comes from the API's reading of it;
// nothing here decides what is Ready or what was understood.
import Link from "next/link";
import { useId, useRef } from "react";
import type { KeyboardEvent as ReactKeyboardEvent, ReactNode } from "react";
import { art } from "@/lib/art";
import {
  BLOCKED_REASON, COMING_HINT, FIELD_LABELS, PROMPT_HANDOFF_KEY, PROVENANCE_LABEL, SEVERITY, STEPS, WISH_NOTE, dimensionOf, optionOf, optionsOf,
  provenanceOf, readValue, stepHref, stepOf, switchFor, valuesOf,
} from "@/lib/newgame";
import type {
  Conflict, ConflictSwitch, NewGameState, PresetCheck, PresetEntry, Provenance, Reading, Registry, RegistryOption, Preset, Status,
} from "@/lib/newgame";
import type { NewGameInfo } from "@/lib/types";
import { Art, ConceptTag } from "./Art";
import { Button, Icon, Notice, shortcutBlocked, useSingleKeys } from "./ui";

/**
 * True when a key press must not act as a New game shortcut: a field, list or editable text has the focus, a
 * modifier is held, the key is repeating, a dialog is open, or the app-wide rule (ui.tsx) says shortcuts are off.
 */
export function keyIgnored(e: KeyboardEvent): boolean {
  if (e.repeat || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return true;
  const el = e.target instanceof HTMLElement ? e.target : null;
  if (el && (el.isContentEditable || el.closest("input, textarea, select, [contenteditable='true'], [role='textbox'], [role='combobox'], [role='searchbox']") !== null)) return true;
  if (document.querySelector("dialog[open]") !== null) return true;
  return shortcutBlocked(e);
}

/**
 * A hint shown to keyboard users and another to touch users; CSS picks the one that fits the device. `keysOff` is
 * shown in place of `keys` when single-key shortcuts are turned off in Options, so a hint never names a dead key.
 */
export function InputHint({ keys, keysOff, touch }: { keys: ReactNode; keysOff?: ReactNode; touch: ReactNode }) {
  const on = useSingleKeys();
  return <p className="small muted input-hint"><span className="keys-only">{on ? keys : keysOff}</span><span className="touch-only">{touch}</span></p>;
}

// ---- StatusBadge ----------------------------------------------------------------------------------------------
/** Shown only for options that are not Ready. Colour is never the only signal: the label is always there. */
export function StatusBadge({ status, label }: { status: Status; label: string }) {
  if (status === "ready") return null;
  return (
    <span className="status-badge" data-status={status}>
      {status === "unavailable" ? <Icon name="lock" size={12} /> : status === "coming" ? <Icon name="clock" size={12} /> : <Icon name="show" size={12} />}
      {label}
    </span>
  );
}

// ---- OptionCard -----------------------------------------------------------------------------------------------
function sentence(text: string): string {
  return /[.!?]$/.test(text) ? text : `${text}.`;
}

/** "Third person, Building and 3 more": names without repeats, short enough for a card. */
function nameList(labels: string[], limit = 3): string {
  const unique = [...new Set(labels)];
  if (unique.length <= limit) return unique.length <= 1 ? unique.join("") : `${unique.slice(0, -1).join(", ")} and ${unique[unique.length - 1]}`;
  return `${unique.slice(0, limit).join(", ")} and ${unique.length - limit} more`;
}

const OPTION_ICONS: Record<string, string> = {
  genre: "studio-game", loop: "studio-gameplay", art_style: "layers", weather: "weather", world_size: "map",
  structure: "terrain", player_mode: "player-card", platform: "platform",
  "loop.combat": "combat", "loop.quests": "quest", "loop.gathering": "nature", "loop.crafting": "build",
  "player_mode.local_coop": "co-op", "player_mode.online_coop": "co-op", "player_mode.mmo": "kiln-cloud",
};

export interface OptionCardProps {
  option: RegistryOption; statusLabel: string; selected: boolean; multiple: boolean; index: number;
  /** Show the number keycap. Only the group the number keys act on shows them, so one screen has one set of numbers. */
  showKey: boolean;
  tabIndex: number; onPick: () => void; onKeyDown: (e: ReactKeyboardEvent<HTMLButtonElement>) => void;
  buttonRef: (el: HTMLButtonElement | null) => void;
}

export function OptionCard({ option, statusLabel, selected, multiple, index, showKey, tabIndex, onPick, onKeyDown, buttonRef }: OptionCardProps) {
  const descId = useId();
  const picture = art(`option.${option.dimension}.${option.value}`);
  const unavailable = option.status === "unavailable";
  const coming = option.status === "coming";
  const name = option.status === "ready" ? option.label : `${option.label}, ${statusLabel.toLowerCase()}`;
  const note = unavailable ? option.note ?? "Not available in this engine." : coming ? (selected ? WISH_NOTE : option.note) : option.note;
  return (
    <button type="button" ref={buttonRef} className="option" role={multiple ? "checkbox" : "radio"} aria-checked={selected}
      aria-disabled={unavailable || undefined} aria-label={name} aria-describedby={descId} data-status={option.status}
      data-value={option.value} data-picture={picture ? "true" : undefined}
      title={unavailable ? option.note ?? "Not available in this engine." : coming ? COMING_HINT : undefined}
      tabIndex={tabIndex} onClick={onPick} onKeyDown={onKeyDown}>
      {picture ? <Art id={picture.id} decorative tag={false} className="option-art" />
        : <span className="option-icon" aria-hidden="true"><Icon name={OPTION_ICONS[`${option.dimension}.${option.value}`] ?? OPTION_ICONS[option.dimension] ?? "kiln"} size={22} /></span>}
      <span className="option-body">
        <span className="option-head">
          <span className="option-mark" aria-hidden="true">{selected ? <Icon name="check" size={12} /> : null}</span>
          <span className="option-label">{option.label}</span>
          {showKey && index < 9 ? <kbd className="keys-only" aria-hidden="true">{index + 1}</kbd> : null}
        </span>
        <span className="option-desc" id={descId}>{sentence(option.description)}{note ? <span className="option-note"> {sentence(note)}</span> : null}</span>
        <StatusBadge status={option.status} label={statusLabel} />
      </span>
    </button>
  );
}

// ---- OptionGroup ---------------------------------------------------------------------------------------------------
/**
 * One choice (a radio group): Tab reaches the chosen card and the arrow keys move the choice with the focus, as in
 * any radio group, skipping options this engine can't build. Several choices (a checkbox group): every card is a
 * Tab stop, the arrow keys also move between them, and Space ticks or unticks.
 */
export function OptionGroup({ registry, preset, dimension, heading, onPick, onNext, numbered = true, onActive }:
  { registry: Registry; preset: Preset; dimension: string; heading?: string; onPick: (dimension: string, value: string) => void;
    onNext: () => void; numbered?: boolean; onActive?: (dimension: string) => void }) {
  const dim = dimensionOf(registry, dimension);
  const options = optionsOf(registry, dimension);
  const selected = valuesOf(preset, dimension);
  const headingId = useId();
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const firstSelected = Math.max(0, options.findIndex((o) => selected.includes(o.value)));
  const pictures = options.map((o) => art(`option.${o.dimension}.${o.value}`)).filter((p) => p !== null);
  const hasPictures = pictures.length > 0;

  /** The next card in a direction. A one-choice group skips cards that can't be picked at all. */
  const step = (from: number, delta: number): number => {
    for (let i = 1; i <= options.length; i += 1) {
      const next = (from + delta * i + options.length * i) % options.length;
      if (dim.multiple || options[next].status !== "unavailable") return next;
    }
    return from;
  };
  const moveTo = (index: number) => {
    buttons.current[index]?.focus();
    if (!dim.multiple && options[index].status !== "unavailable" && !selected.includes(options[index].value)) onPick(dimension, options[index].value);
  };
  const edge = (last: boolean): number => {
    const order = last ? [...options.keys()].reverse() : [...options.keys()];
    return order.find((i) => dim.multiple || options[i].status !== "unavailable") ?? 0;
  };

  const onKeyDown = (index: number) => (e: ReactKeyboardEvent<HTMLButtonElement>) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); moveTo(step(index, 1)); }
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); moveTo(step(index, -1)); }
    else if (e.key === "Home") { e.preventDefault(); moveTo(edge(false)); }
    else if (e.key === "End") { e.preventDefault(); moveTo(edge(true)); }
    else if (e.key === " ") { e.preventDefault(); onPick(dimension, options[index].value); }
    else if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); onNext(); }
  };
  const count = dim.multiple ? `${selected.length} of ${dim.max ?? options.length} ${dim.label.toLowerCase()}` : null;
  return (
    <section className="option-section" data-dimension={dimension} onFocusCapture={() => onActive?.(dimension)}>
      <div className="option-section-head">
        {heading ? <h3 id={headingId}>{heading}</h3> : <span id={headingId} className="sr-only">{dim.label}</span>}
        {pictures.some((p) => p.placeholder) ? <ConceptTag inline /> : null}
        {count ? <span className="small muted" aria-live="polite">{dimension === "loop" ? `${selected.length} of ${dim.max ?? options.length} loops` : count}</span> : null}
        {dim.multiple ? <span className="small muted">Pick one or more.</span> : null}
      </div>
      <div className="option-grid" role={dim.multiple ? "group" : "radiogroup"} aria-labelledby={headingId} data-pictures={hasPictures || undefined}>
        {options.map((option, i) => (
          <OptionCard key={option.value} option={option} statusLabel={registry.status_labels[option.status]} multiple={dim.multiple}
            selected={selected.includes(option.value)} index={i} showKey={numbered}
            tabIndex={dim.multiple || i === firstSelected ? 0 : -1}
            onPick={() => onPick(dimension, option.value)} onKeyDown={onKeyDown(i)}
            buttonRef={(el) => { buttons.current[i] = el; }} />
        ))}
      </div>
    </section>
  );
}

// ---- PresetCard -----------------------------------------------------------------------------------------------------------
export function PresetCard({ entry, registry, onChoose, onRemove, busy = false, keyIndex, compact = false }:
  { entry: PresetEntry; registry: Registry; onChoose: () => void; onRemove?: () => void; busy?: boolean;
    /** Position among the first nine cards on the page: shows the number key that jumps to this card. */
    keyIndex?: number;
    /** A small card without the picture or the option badges, for the row of presets that can't be built yet. */
    compact?: boolean }) {
  const { preset, check } = entry;
  const cover = art(`cover.${preset.preset_id}`) ?? art(`option.biome.${preset.world.biome}`);
  const title = preset.title ?? "Untitled preset";
  const name = check.overall === "ready" ? title : `${title}, ${registry.status_labels[check.overall].toLowerCase()}`;
  const blocked = SEVERITY[check.overall] >= SEVERITY.coming;
  const combat = preset.loops.includes("combat");
  return (
    <article className={compact ? "card preset-card preset-card-compact" : "card preset-card"} data-status={check.overall} data-preset={preset.preset_id}>
      {compact ? null : <div className="card-media">{cover ? <Art id={cover.id} decorative /> : null}</div>}
      <div className="card-body">
        <h3><button type="button" className="card-link preset-choose" aria-label={name} disabled={busy} onClick={onChoose}
          data-card-key={keyIndex} aria-keyshortcuts={keyIndex ? String(keyIndex) : undefined}>{title}</button></h3>
        <p>{preset.pitch ?? entry.summary}</p>
        <div className="row-tight">
          {compact ? null : <>
          <span className="badge">{optionOf(registry, "biome", preset.world.biome)?.label ?? preset.world.biome}</span>
          <span className="badge">{optionOf(registry, "genre", preset.genre)?.label ?? preset.genre}</span>
          <span className="badge">{optionOf(registry, "time_of_day", preset.mood.time_of_day)?.label ?? preset.mood.time_of_day}</span>
          <span className="badge">{combat ? "Has combat" : "No combat"}</span>
          </>}
          <StatusBadge status={check.overall} label={registry.status_labels[check.overall]} />
          {keyIndex ? <kbd className="keys-only" aria-hidden="true">{keyIndex}</kbd> : null}
        </div>
        {blocked ? (
          <span className="small muted" data-testid="preset-reason">
            {check.blocking.length > 0 ? `${nameList(check.blocking.map((c) => c.label))} ${check.blocking.length === 1 ? "isn't" : "aren't"} built yet. ` : ""}
            {check.reason ?? BLOCKED_REASON}
          </span>
        ) : null}
      </div>
      {onRemove ? (
        <div className="card-actions">
          <button type="button" className="btn btn-ghost" onClick={onRemove}><Icon name="delete" />Remove<span className="sr-only"> {title} from your presets</span></button>
        </div>
      ) : null}
    </article>
  );
}

// ---- StepStrip ----------------------------------------------------------------------------------------------------------------
/** A step is ticked only once the builder has opened it. A preset or a default filling a step in is not a visit. */
export function StepStrip({ current, check, visited, onLeaveStep }: { current: string; check: PresetCheck; visited: string[]; onLeaveStep?: (to: string) => void }) {
  return (
    <nav aria-label="New game steps">
      <ol className="step-strip">
        {STEPS.map((step, i) => {
          const blocked = check.blocking.some((c) => stepOf(c.dimension).id === step.id);
          const seen = step.id !== current && visited.includes(step.id) && !blocked;
          return (
            <li key={step.id}>
              <Link href={stepHref(step.id)} className="step-link" aria-current={step.id === current ? "step" : undefined}
                data-state={seen ? "done" : "todo"} data-blocked={blocked || undefined} onClick={() => onLeaveStep?.(step.id)}>
                <span className="num" aria-hidden="true">{seen ? <Icon name="check" size={12} /> : i + 1}</span>
                {step.label}{seen ? <span className="sr-only">, opened</span> : null}{blocked ? <span className="sr-only">, has a choice that isn&apos;t built yet</span> : null}
              </Link>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

// ---- PickedSettingsBar ----------------------------------------------------------------------------------------------------------
export interface PickedChip { dimension: string; value: string; label: string; status: Status; step: string; stepLabel: string; provenance?: Provenance }
/** One chip per choice. With `state`, each chip also knows where its value came from (a pick, a preset, a default). */
export function pickedChips(registry: Registry, check: PresetCheck, state?: NewGameState): PickedChip[] {
  return check.choices.map((c) => {
    const step = stepOf(c.dimension);
    return { dimension: c.dimension, value: c.value, label: c.label, status: c.status, step: step.id, stepLabel: step.label,
      provenance: state ? provenanceOf(registry, state, c.dimension) : undefined };
  });
}

/**
 * One chip per choice. Each opens the step where that choice is made. Blocked choices are outlined in rose and say
 * why. With `tag`, a chip that did not come from the starting preset says where it did come from ("Default").
 */
export function PickedChipLink({ chip, registry, tag = false }: { chip: PickedChip; registry: Registry; tag?: boolean }) {
  const blocked = SEVERITY[chip.status] >= SEVERITY.coming;
  const from = tag && chip.provenance && chip.provenance !== "preset" ? PROVENANCE_LABEL[chip.provenance] : null;
  return (
    // The name is built from the visible text plus hidden words around it (no aria-label), so what is read out
    // always contains what is seen.
    <Link href={stepHref(chip.step)} className="chip picked-chip" data-status={chip.status} data-dimension={chip.dimension} data-from={chip.provenance}>
      <span className="sr-only">{dimensionOf(registry, chip.dimension).label}: </span>
      {blocked ? <Icon name="alert" size={12} /> : null}{chip.label}
      {chip.status !== "ready" ? <><span className="sr-only">, </span><span className="picked-status">{registry.status_labels[chip.status]}</span></> : null}
      {from ? <><span className="sr-only">, </span><span className="picked-status">{from}</span></> : null}
      <span className="sr-only">. Change in {chip.stepLabel}</span>
    </Link>
  );
}

const BAR_GROUPS: { from: Provenance; label: string }[] = [
  { from: "yours", label: "Your picks" },
  { from: "description", label: "From your description" },
  { from: "preset", label: "From the preset" },
  { from: "random", label: "Picked at random" },
  { from: "swapped", label: "Swapped in for a choice that isn't built" },
  { from: "default", label: "Defaults, until you pick" },
];

/** The choices so far, grouped by where each came from, so a default never reads as something the builder picked. */
export function PickedSettingsBar({ registry, check, state, children }: { registry: Registry; check: PresetCheck; state: NewGameState; children?: ReactNode }) {
  const chips = pickedChips(registry, check, state);
  const presetName = state.source.kind === "remix" ? state.source.game_title : state.source.preset?.title;
  return (
    <div className="picked-bar" role="group" aria-label="Choices so far">
      {BAR_GROUPS.map((group) => {
        const list = chips.filter((c) => c.provenance === group.from);
        if (list.length === 0) return null;
        const label = group.from === "preset" && presetName ? `From ${presetName}` : group.label;
        return (
          <div key={group.from} className="row-tight" role="group" aria-label={label} data-from={group.from}>
            <span className="eyebrow">{label}</span>
            <div className="chips">{list.map((chip) => <PickedChipLink key={`${chip.dimension}.${chip.value}`} chip={chip} registry={registry} />)}</div>
          </div>
        );
      })}
      {children}
    </div>
  );
}

// ---- DescriptionReading: what Kiln read in a description, and what it left out -----------------------------------------
const CONFLICT_DIMENSION: Record<string, string> = { biome: "biome", genre: "genre", lighting: "time_of_day", size_m: "world_size", loops: "loop" };
const READ_SOURCES = new Set(["keyword", "close_match", "hosted_ai"]);

interface ReadLine { key: string; field: string; value: string; matched: string | null; close: boolean }

/** The words that were read, from either shape of reading: `understood` next to New game choices, `interpreted` without. */
function readLines(reading: Reading): ReadLine[] {
  const refusedEnemies = (reading.negated ?? []).some((n) => n.field === "hostile");
  if (reading.understood) {
    return reading.understood.map((u, i) => ({ key: `${u.field}:${i}`, field: u.field, value: readValue(u.field, u.value), matched: u.matched || null, close: u.close }));
  }
  return (reading.interpreted ?? [])
    .filter((item) => READ_SOURCES.has(item.source ?? "") && !(item.field === "hostile" && refusedEnemies))
    .map((item, i) => ({ key: `${item.field}:${i}`, field: item.field, value: readValue(item.field, item.value), matched: item.matched, close: item.source === "close_match" }));
}

/** Counts for the Review status line: how many parts of the description will not be in the game. */
export function leftOut(reading: Reading): { conflicts: number; unsupported: number; unrecognised: number; negated: number; total: number } {
  const counts = { conflicts: reading.conflicts?.length ?? 0, unsupported: reading.unsupported?.length ?? 0,
    unrecognised: reading.unrecognised?.length ?? 0, negated: reading.negated?.length ?? 0 };
  return { ...counts, total: counts.conflicts + counts.unsupported + counts.unrecognised };
}

/** full, partial or none. Falls back to counting when the API did not say (an older build). */
export function understandingOf(reading: Reading): "full" | "partial" | "none" {
  if (reading.understanding) return reading.understanding;
  const read = readLines(reading).length + (reading.conflicts?.length ?? 0);
  if (read === 0) return "none";
  return leftOut(reading).total > 0 ? "partial" : "full";
}

/**
 * Three states, never a confident summary of something that was not read:
 * understood (each thing read, with the word it came from), partly understood (also what was left out and why),
 * not understood (the API's note, plainly, and what to do next).
 */
export function DescriptionReading({ reading, registry, preset, onSwitch, next, where = "review" }: {
  reading: Reading; registry?: Registry; preset?: Preset; onSwitch?: (change: ConflictSwitch) => void;
  /** What the person can do when nothing was read. */
  next?: ReactNode; where?: "review" | "home";
}) {
  const state = understandingOf(reading);
  const lines = readLines(reading);
  const conflicts = reading.conflicts ?? [];
  const unsupported = reading.unsupported ?? [];
  const unrecognised = reading.unrecognised ?? [];
  const negated = reading.negated ?? [];
  const notes = reading.notes ?? [];
  // On the home page there are no choices yet, so "choose one" is answered on the next page.
  const open = (reading.choices ?? []).filter((c) => c.field !== "template");
  const noSetting = (reading.choices ?? []).some((c) => c.field === "template") && state !== "none";
  const title = state === "full" ? "Kiln read your description" : state === "partial" ? "Kiln read part of your description" : "Kiln could not use this description";
  const game = where === "home" ? "the game" : "this game";
  return (
    <div data-testid="reading" data-understanding={state}>
      {/* Only the one-line verdict is announced, and only when it changes; the details are read on demand (WEB-10). */}
      <p className="sr-only" role="status">{title}</p>
      <Notice kind={state === "full" ? "success" : "warning"} title={title} live={false}>
        <div className="prose" style={{ maxWidth: "none", gap: 8 }}>
          {notes.map((note) => <p key={note.code} data-note={note.code}>{note.message}</p>)}
          {state === "none" && notes.length === 0 ? <p>None of these words matched something Kiln can build, so they will not change {game}.</p> : null}
          {lines.length > 0 ? (
            <>
              <p className="eyebrow">Read from your words</p>
              <ul data-testid="reading-understood">
                {lines.map((line) => (
                  <li key={line.key}>
                    <strong>{FIELD_LABELS[line.field] ?? line.field}:</strong>{" "}
                    {line.close && line.matched ? <>read “{line.matched}” as {line.value}</> : line.matched ? <>{line.value}, from “{line.matched}”</> : line.value}
                  </li>
                ))}
              </ul>
            </>
          ) : null}
          {conflicts.length > 0 ? (
            <>
              <p className="eyebrow">Different from the choices</p>
              <ul data-testid="reading-conflicts">
                {conflicts.map((c) => <ConflictLine key={`${c.field}:${c.mentioned}`} conflict={c} registry={registry} preset={preset} onSwitch={onSwitch} />)}
              </ul>
            </>
          ) : null}
          {open.length > 0 ? <ul>{open.map((c) => <li key={c.field}>{c.reason}{where === "home" ? " You can choose on the next page." : ""}</li>)}</ul> : null}
          {noSetting ? <p>The description does not say where the game is set or what kind of game it is. {where === "home" ? "You will choose those on the next page." : "Those come from the choices."}</p> : null}
          {unsupported.length > 0 ? (
            <>
              <p className="eyebrow">Not built yet, so left out</p>
              <ul data-testid="reading-unsupported">
                {unsupported.map((u) => <li key={u.term}><strong>“{u.term}”:</strong> {u.message}</li>)}
              </ul>
            </>
          ) : null}
          {negated.length > 0 ? (
            <ul data-testid="reading-negated">
              {negated.map((n) => (
                <li key={`${n.field}:${n.value}`}>
                  <strong>{n.field === "hostile" ? "Enemies" : n.field === "needs" ? "Hunger and cold" : `${FIELD_LABELS[n.field] ?? n.field} ${readValue(n.field, n.value)}`}:</strong> left out because you said no “{n.matched}”.
                </li>
              ))}
            </ul>
          ) : null}
          {unrecognised.length > 0 ? <p data-testid="reading-unrecognised">These words did not change anything: {unrecognised.join(", ")}.</p> : null}
          {state === "none" && next ? <div>{next}</div> : null}
          {reading.fallback ? <p className="small">The hosted reader was not used: {reading.fallback.reason} This reading was made on this computer by matching keywords.</p> : null}
          {reading.provider?.ai ? <p className="small">Read by {reading.provider.label}. Some of the notes above may be worded by that model, not by Kiln.</p> : null}
        </div>
      </Notice>
    </div>
  );
}

function ConflictLine({ conflict, registry, preset, onSwitch }: { conflict: Conflict; registry?: Registry; preset?: Preset; onSwitch?: (change: ConflictSwitch) => void }) {
  const change = registry && preset && onSwitch ? switchFor(registry, preset, conflict) : null;
  const dimension = CONFLICT_DIMENSION[conflict.field];
  const step = dimension ? stepOf(dimension) : null;
  return (
    <li data-field={conflict.field}>
      <span>{conflict.message}</span>{" "}
      {change && onSwitch ? <Button onClick={() => onSwitch(change)}>{change.label}</Button>
        : step && step.groups.length > 0 ? <Link className="link" href={stepHref(step.id)}>Change it on the {step.label} step</Link> : null}
    </li>
  );
}

// ---- NewGameOrigin: what a project was started from, shown on the project pages -------------------------------
export function NewGameOrigin({ info, prompt, unsupported, conflicts }: {
  info: NewGameInfo; prompt?: string | null;
  unsupported?: { term: string; message: string }[]; conflicts?: Conflict[];
}) {
  const preset = info.preset;
  if (!preset) return null;
  const check = info.check;
  return (
    <div className="stack" data-testid="newgame-origin">
      <p className="secondary">
        {preset.origin === "kiln_gallery" ? <>Started in New game from the <strong>{preset.title}</strong> preset.</>
          : preset.origin === "builder_saved" ? <>Started in New game from your preset <strong>{preset.title}</strong>.</>
          : <>Started in New game from a blank game. Choices nobody changed are Kiln&apos;s defaults.</>}
      </p>
      <ul className="chips" aria-label="Choices this game was started from">
        {(check?.choices ?? []).map((c) => <li key={`${c.dimension}:${c.value}`}><span className="chip">{c.label}</span></li>)}
      </ul>
      {info.wishes.length ? (
        <p className="small muted"><Icon name="favorite" size={14} /> Noted as wishes, not built: {info.wishes.map((w) => w.label).join(", ")}.</p>
      ) : null}
      {prompt ? (
        <>
          <p className="secondary">The description typed for it:</p>
          <blockquote className="log" style={{ whiteSpace: "pre-wrap", maxHeight: 160 }}>{prompt}</blockquote>
          <p className="small muted">The goals, items and rules came from the choices above, not from this text.</p>
          <div>
            {/* The text travels in session storage, never in the address. The label wraps in a narrow side panel. */}
            <Link className="btn btn-wrap" href="/new/review" onClick={() => { try { window.sessionStorage.setItem(PROMPT_HANDOFF_KEY, prompt.slice(0, 2000)); } catch { /* New game then opens without the text */ } }}>
              <Icon name="refresh" size={18} />Start another game from this description
            </Link>
          </div>
        </>
      ) : null}
      {(conflicts ?? []).map((c) => (
        <Notice key={`${c.field}:${c.mentioned}`} kind="info" title={`The description asked for ${readValue(c.field, c.mentioned)}; the game kept ${readValue(c.field, c.kept)}`}>{c.message}</Notice>
      ))}
      {(unsupported ?? []).map((u) => <Notice key={u.term} kind="warning" title={`“${u.term}” was left out`}>{u.message}</Notice>)}
      {info.drift.length ? (
        <Notice kind="info" title="Changed since New game">
          <ul className="small" style={{ margin: 0, paddingLeft: 18 }}>
            {info.drift.map((d, i) => (
              <li key={i}>
                {d.change === "removed" ? `${d.chosen?.label} was turned off.`
                  : d.change === "added" ? `${d.now?.label} was turned on.`
                  : `${d.dimension_label}: ${d.chosen?.label} became ${d.now?.label ?? "a custom setting"}.`}
              </li>
            ))}
          </ul>
        </Notice>
      ) : null}
    </div>
  );
}
