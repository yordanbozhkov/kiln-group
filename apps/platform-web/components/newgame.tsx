"use client";

// New game building blocks (docs/kiln/specs/02-new-game-flow.md section 3 and 03-game-ui-components.md):
// StatusBadge, OptionCard, OptionGroup, PresetCard, StepStrip and PickedSettingsBar. Statuses always come from the
// capability registry; nothing here decides what is Ready.
import Link from "next/link";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent, ReactNode } from "react";
import { art } from "@/lib/art";
import {
  COMING_HINT, SEVERITY, STEPS, WISH_NOTE, dimensionOf, optionOf, optionsOf, stepHref, stepOf, valuesOf,
} from "@/lib/newgame";
import type { Conflict, PresetCheck, PresetEntry, Registry, RegistryOption, Preset, Status } from "@/lib/newgame";
import type { NewGameInfo } from "@/lib/types";
import { Art, ConceptTag } from "./Art";
import { Icon, Notice } from "./ui";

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
  tabIndex: number; onPick: () => void; onKeyDown: (e: ReactKeyboardEvent<HTMLButtonElement>) => void;
  onFocus: () => void; buttonRef: (el: HTMLButtonElement | null) => void;
}

export function OptionCard({ option, statusLabel, selected, multiple, index, tabIndex, onPick, onKeyDown, onFocus, buttonRef }: OptionCardProps) {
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
      tabIndex={tabIndex} onClick={onPick} onKeyDown={onKeyDown} onFocus={onFocus}>
      {picture ? <Art id={picture.id} decorative tag={false} className="option-art" />
        : <span className="option-icon" aria-hidden="true"><Icon name={OPTION_ICONS[`${option.dimension}.${option.value}`] ?? OPTION_ICONS[option.dimension] ?? "kiln"} size={22} /></span>}
      <span className="option-body">
        <span className="option-head">
          <span className="option-mark" aria-hidden="true">{selected ? <Icon name="check" size={12} /> : null}</span>
          <span className="option-label">{option.label}</span>
          {index < 9 ? <kbd aria-hidden="true">{index + 1}</kbd> : null}
        </span>
        <span className="option-desc" id={descId}>{sentence(option.description)}{note ? <span className="option-note"> {sentence(note)}</span> : null}</span>
        <StatusBadge status={option.status} label={statusLabel} />
      </span>
    </button>
  );
}

// ---- OptionGroup: a radio group or a checkbox group with roving focus --------------------------------------------------
export function OptionGroup({ registry, preset, dimension, heading, onPick, onNext, autoFocus = false }:
  { registry: Registry; preset: Preset; dimension: string; heading?: string; onPick: (dimension: string, value: string) => void;
    onNext: () => void; autoFocus?: boolean }) {
  const dim = dimensionOf(registry, dimension);
  const options = optionsOf(registry, dimension);
  const selected = valuesOf(preset, dimension);
  const headingId = useId();
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const firstSelected = Math.max(0, options.findIndex((o) => selected.includes(o.value)));
  const [focusIndex, setFocusIndex] = useState(firstSelected);
  const pictures = options.map((o) => art(`option.${o.dimension}.${o.value}`)).filter((p) => p !== null);
  const hasPictures = pictures.length > 0;

  useEffect(() => { if (autoFocus) buttons.current[firstSelected]?.focus({ preventScroll: true }); }, [autoFocus, dimension]); // eslint-disable-line react-hooks/exhaustive-deps

  const move = useCallback((from: number, delta: number) => {
    const next = (from + delta + options.length) % options.length;
    setFocusIndex(next);
    buttons.current[next]?.focus();
  }, [options.length]);

  const onKeyDown = (index: number) => (e: ReactKeyboardEvent<HTMLButtonElement>) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); move(index, 1); }
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); move(index, -1); }
    else if (e.key === "Home") { e.preventDefault(); move(0, 0); }
    else if (e.key === "End") { e.preventDefault(); move(options.length - 1, 0); }
    else if (e.key === " ") { e.preventDefault(); onPick(dimension, options[index].value); }
    else if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); onNext(); }
  };
  const count = dim.multiple ? `${selected.length} of ${dim.max ?? options.length} ${dim.label.toLowerCase()}` : null;
  return (
    <section className="option-section" data-dimension={dimension}>
      <div className="option-section-head">
        {heading ? <h3 id={headingId}>{heading}</h3> : <span id={headingId} className="sr-only">{dim.label}</span>}
        {pictures.some((p) => p.placeholder) ? <ConceptTag inline /> : null}
        {count ? <span className="small muted" aria-live="polite">{dimension === "loop" ? `${selected.length} of ${dim.max ?? options.length} loops` : count}</span> : null}
      </div>
      <div className="option-grid" role={dim.multiple ? "group" : "radiogroup"} aria-labelledby={headingId} data-pictures={hasPictures || undefined}>
        {options.map((option, i) => (
          <OptionCard key={option.value} option={option} statusLabel={registry.status_labels[option.status]} multiple={dim.multiple}
            selected={selected.includes(option.value)} index={i} tabIndex={i === focusIndex ? 0 : -1}
            onPick={() => onPick(dimension, option.value)} onKeyDown={onKeyDown(i)} onFocus={() => setFocusIndex(i)}
            buttonRef={(el) => { buttons.current[i] = el; }} />
        ))}
      </div>
    </section>
  );
}

// ---- PresetCard -----------------------------------------------------------------------------------------------------------
export function PresetCard({ entry, registry, onChoose, onRemove, busy = false }:
  { entry: PresetEntry; registry: Registry; onChoose: () => void; onRemove?: () => void; busy?: boolean }) {
  const { preset, check } = entry;
  const cover = art(`cover.${preset.preset_id}`) ?? art(`option.biome.${preset.world.biome}`);
  const title = preset.title ?? "Untitled preset";
  const name = check.overall === "ready" ? title : `${title}, ${registry.status_labels[check.overall].toLowerCase()}`;
  const blocked = SEVERITY[check.overall] >= SEVERITY.coming;
  return (
    <article className="card preset-card" data-status={check.overall} data-preset={preset.preset_id}>
      <div className="card-media">{cover ? <Art id={cover.id} decorative /> : null}</div>
      <div className="card-body">
        <h3><button type="button" className="card-link preset-choose" aria-label={name} disabled={busy} onClick={onChoose}>{title}</button></h3>
        <p>{preset.pitch ?? entry.summary}</p>
        <div className="row-tight">
          <span className="badge">{optionOf(registry, "biome", preset.world.biome)?.label ?? preset.world.biome}</span>
          <span className="badge">{optionOf(registry, "genre", preset.genre)?.label ?? preset.genre}</span>
          <span className="badge">{optionOf(registry, "time_of_day", preset.mood.time_of_day)?.label ?? preset.mood.time_of_day}</span>
          <StatusBadge status={check.overall} label={registry.status_labels[check.overall]} />
        </div>
        {blocked ? <span className="small muted">{nameList(check.blocking.map((c) => c.label))} {check.blocking.length === 1 ? "isn't" : "aren't"} built yet.</span> : null}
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
export function StepStrip({ current, check, onLeaveStep }: { current: string; check: PresetCheck; onLeaveStep?: (to: string) => void }) {
  const index = STEPS.findIndex((s) => s.id === current);
  return (
    <nav aria-label="New game steps">
      <ol className="step-strip">
        {STEPS.map((step, i) => {
          const blocked = check.blocking.some((c) => stepOf(c.dimension).id === step.id);
          return (
            <li key={step.id}>
              <Link href={stepHref(step.id)} className="step-link" aria-current={step.id === current ? "step" : undefined}
                data-state={i < index ? "done" : "todo"} data-blocked={blocked || undefined} onClick={() => onLeaveStep?.(step.id)}>
                <span className="num" aria-hidden="true">{i < index ? <Icon name="check" size={12} /> : i + 1}</span>
                {step.label}{blocked ? <span className="sr-only">, has a choice that isn&apos;t built yet</span> : null}
              </Link>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

// ---- PickedSettingsBar ----------------------------------------------------------------------------------------------------------
export interface PickedChip { dimension: string; value: string; label: string; status: Status; step: string; stepLabel: string }
export function pickedChips(registry: Registry, check: PresetCheck): PickedChip[] {
  return check.choices.map((c) => {
    const step = stepOf(c.dimension);
    return { dimension: c.dimension, value: c.value, label: c.label, status: c.status, step: step.id, stepLabel: step.label };
  });
}

/** One chip per choice. Each opens the step where that choice is made. Blocked choices are outlined in rose and say why. */
export function PickedChipLink({ chip, registry }: { chip: PickedChip; registry: Registry }) {
  const blocked = SEVERITY[chip.status] >= SEVERITY.coming;
  return (
    <Link href={stepHref(chip.step)} className="chip picked-chip" data-status={chip.status} data-dimension={chip.dimension}
      aria-label={`${dimensionOf(registry, chip.dimension).label}: ${chip.label}${chip.status === "ready" ? "" : `, ${registry.status_labels[chip.status].toLowerCase()}`}. Change in ${chip.stepLabel}`}>
      {blocked ? <Icon name="alert" size={12} /> : null}{chip.label}
      {chip.status !== "ready" ? <span className="picked-status">{registry.status_labels[chip.status]}</span> : null}
    </Link>
  );
}

export function PickedSettingsBar({ registry, check, children }: { registry: Registry; check: PresetCheck; children?: ReactNode }) {
  const chips = pickedChips(registry, check);
  return (
    <div className="picked-bar" role="group" aria-label="Picked settings">
      <span className="eyebrow">Picked settings</span>
      <div className="chips">{chips.map((chip) => <PickedChipLink key={`${chip.dimension}.${chip.value}`} chip={chip} registry={registry} />)}</div>
      {children}
    </div>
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
          : <>Started in New game from your own choices.</>}
      </p>
      <ul className="chips" aria-label="Choices this game was started from">
        {(check?.choices ?? []).map((c) => <li key={`${c.dimension}:${c.value}`}><span className="chip">{c.label}</span></li>)}
      </ul>
      {info.wishes.length ? (
        <p className="small muted"><Icon name="favorite" size={14} /> Noted as wishes, not built: {info.wishes.map((w) => w.label).join(", ")}.</p>
      ) : null}
      {prompt ? (
        <>
          <p className="secondary">Your description:</p>
          <blockquote className="log" style={{ whiteSpace: "pre-wrap", maxHeight: 160 }}>{prompt}</blockquote>
        </>
      ) : null}
      {(conflicts ?? []).map((c) => (
        <Notice key={`${c.field}:${c.mentioned}`} kind="info" title={`Your choices kept ${c.kept}`}>{c.message}</Notice>
      ))}
      {(unsupported ?? []).map((u) => <Notice key={u.term} kind="warning" title={`“${u.term}” was left out`}>{u.message}</Notice>)}
      {info.drift.length ? (
        <Notice kind="info" title="Changed since New game">
          <ul className="small" style={{ margin: 0, paddingLeft: 18 }}>
            {info.drift.map((d, i) => (
              <li key={i}>
                {d.change === "removed" ? `${d.chosen?.label} was turned off.`
                  : d.change === "added" ? `${d.now?.label} was turned on.`
                  : `${d.label}: ${d.chosen?.label} became ${d.now?.label ?? "a custom setting"}.`}
              </li>
            ))}
          </ul>
        </Notice>
      ) : null}
    </div>
  );
}
