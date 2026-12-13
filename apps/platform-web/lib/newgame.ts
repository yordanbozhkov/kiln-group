"use client";

// New game: the capability registry, presets and the choices a builder makes before the first prompt
// (docs/kiln/specs/01-presets-and-capabilities.md and 02-new-game-flow.md). Every status shown comes from the
// registry the local API serves. The check below mirrors engine/quanta_engine/presets.py::check so cards update as
// they are picked; the server runs the same check again when the project is created and is the one that counts.
import { ApiError } from "./api";

export type Status = "ready" | "preview" | "coming" | "unavailable";
export interface RegistryOption {
  dimension: string; value: string; label: string; description: string; status: Status; note: string | null;
  requires_modules: string[]; module: string | null; ready_on: string[];
}
export interface Dimension { id: string; label: string; multiple: boolean; max?: number }
export interface Preset {
  schema_version: 1; preset_id: string; preset_version: string; origin: "kiln_gallery" | "builder_saved" | "blank";
  title?: string; pitch?: string; cover?: string; showcase_id?: string | null;
  camera: string; genre: string; loops: string[]; art_style: string;
  mood: { time_of_day: string; weather: string }; world: { biome: string; size: string; structure: string };
  players: { mode: string; max_players?: number }; platforms: string[]; engine: string | null; tags?: string[];
}
export interface Registry {
  schema_version: number; registry_version: string; engine: string; status_labels: Record<Status, string>;
  dimensions: Dimension[]; defaults: Preset; options: RegistryOption[]; etag: string;
}
export interface CheckChoice { dimension: string; value: string; label: string; status: Status; note: string | null }
export interface PresetCheck { overall: Status; overall_label: string; can_generate: boolean; choices: CheckChoice[]; blocking: CheckChoice[]; limits: CheckChoice[] }
export interface PresetEntry { preset: Preset; check: PresetCheck; summary: string; saved_at?: string }
export interface PresetList { registry_version: string; engine: string; gallery: PresetEntry[]; saved: PresetEntry[] }
export interface Wish { dimension: string; value: string }
export interface Conflict { field: string; mentioned: string; matched: string; kept: string; message: string }

export const SEVERITY: Record<Status, number> = { ready: 0, preview: 1, coming: 2, unavailable: 3 };
export const UNKNOWN_NOTE = "Not in the capability registry";
export const BLOCKED_REASON = "Remove or change the choices marked Coming to build this game.";
export const REGISTRY_FAILED = "Couldn't load the game options. Check that the local service is running, then try again.";
export const COMING_HINT = "Not built yet. Pick it and we'll note you want it.";
export const WISH_NOTE = "Not built yet. We'll note you want it.";

// ---- steps ------------------------------------------------------------------------------------------------
export interface StepDef { id: string; label: string; heading: string; groups: { dimension: string; heading?: string }[] }
export const STEPS: StepDef[] = [
  { id: "start", label: "Start", heading: "Start from a preset, or build your own", groups: [] },
  { id: "camera", label: "Camera", heading: "How will players see the world?", groups: [{ dimension: "camera" }] },
  { id: "genre", label: "Genre", heading: "What kind of game is it?", groups: [{ dimension: "genre" }, { dimension: "loop", heading: "What do players spend their time doing?" }] },
  { id: "look", label: "Look", heading: "How should it look and feel?", groups: [{ dimension: "art_style", heading: "Art style" }, { dimension: "time_of_day", heading: "Time of day" }, { dimension: "weather", heading: "Weather" }] },
  { id: "world", label: "World", heading: "Where does it take place?", groups: [{ dimension: "biome", heading: "Biome" }, { dimension: "world_size", heading: "Size" }, { dimension: "structure", heading: "Structure" }] },
  { id: "players", label: "Players", heading: "Who plays it?", groups: [{ dimension: "player_mode" }] },
  { id: "platform", label: "Platform", heading: "Where will people play it?", groups: [{ dimension: "platform" }] },
  { id: "review", label: "Review", heading: "Ready to fire?", groups: [] },
];
export function stepHref(id: string): string { return id === "start" ? "/new" : `/new/${id}`; }
export function stepOf(dimension: string): StepDef { return STEPS.find((s) => s.groups.some((g) => g.dimension === dimension)) ?? STEPS[0]; }

// ---- reading and changing a preset ----------------------------------------------------------------------------
export function valuesOf(preset: Preset, dimension: string): string[] {
  switch (dimension) {
    case "camera": return [preset.camera];
    case "genre": return [preset.genre];
    case "loop": return preset.loops;
    case "art_style": return [preset.art_style];
    case "time_of_day": return [preset.mood.time_of_day];
    case "weather": return [preset.mood.weather];
    case "biome": return [preset.world.biome];
    case "world_size": return [preset.world.size];
    case "structure": return [preset.world.structure];
    case "player_mode": return [preset.players.mode];
    case "platform": return preset.platforms;
    default: return [];
  }
}

/** A copy with one dimension set. Changing any choice makes the preset the builder's own selection. */
function withValues(preset: Preset, dimension: string, values: string[]): Preset {
  const next: Preset = { ...preset, mood: { ...preset.mood }, world: { ...preset.world }, players: { ...preset.players } };
  const one = values[0];
  switch (dimension) {
    case "camera": next.camera = one; break;
    case "genre": next.genre = one; break;
    case "loop": next.loops = values; break;
    case "art_style": next.art_style = one; break;
    case "time_of_day": next.mood.time_of_day = one; break;
    case "weather": next.mood.weather = one; break;
    case "biome": next.world.biome = one; break;
    case "world_size": next.world.size = one; break;
    case "structure": next.world.structure = one; break;
    case "player_mode":
      next.players = one === "single" ? { mode: one } : { mode: one, max_players: Math.min(Math.max(preset.players.max_players ?? 2, 2), 64) };
      break;
    case "platform": next.platforms = values; break;
  }
  return next;
}

export function dimensionOf(registry: Registry, id: string): Dimension {
  return registry.dimensions.find((d) => d.id === id) ?? { id, label: id, multiple: false };
}
export function optionsOf(registry: Registry, dimension: string): RegistryOption[] {
  return registry.options.filter((o) => o.dimension === dimension);
}
export function optionOf(registry: Registry, dimension: string, value: string): RegistryOption | null {
  return registry.options.find((o) => o.dimension === dimension && o.value === value) ?? null;
}

/**
 * Picks a card. One-of dimensions replace the value; many-of dimensions toggle it, never dropping below one and
 * never going past the dimension's limit. Returns null when nothing changes (so callers can say why).
 */
export function pick(registry: Registry, preset: Preset, dimension: string, value: string): Preset | null {
  const option = optionOf(registry, dimension, value);
  if (option === null || option.status === "unavailable") return null;
  const dim = dimensionOf(registry, dimension);
  const current = valuesOf(preset, dimension);
  if (!dim.multiple) return current[0] === value ? null : withValues(preset, dimension, [value]);
  if (current.includes(value)) return current.length === 1 ? null : withValues(preset, dimension, current.filter((v) => v !== value));
  if (dim.max !== undefined && current.length >= dim.max) return null;
  // Keep registry order so the same set of choices always reads the same way.
  const order = optionsOf(registry, dimension).map((o) => o.value);
  return withValues(preset, dimension, [...current, value].sort((a, b) => order.indexOf(a) - order.indexOf(b)));
}

export function setMaxPlayers(preset: Preset, count: number): Preset {
  if (preset.players.mode === "single") return preset;
  return { ...preset, players: { mode: preset.players.mode, max_players: Math.min(64, Math.max(2, Math.round(count))) } };
}

export function choicesOf(preset: Preset, registry: Registry): [string, string][] {
  return registry.dimensions.flatMap((d) => valuesOf(preset, d.id).map((v) => [d.id, v] as [string, string]));
}

export function sameChoices(a: Preset, b: Preset, registry: Registry): boolean {
  return JSON.stringify(choicesOf(a, registry)) === JSON.stringify(choicesOf(b, registry)) && (a.players.max_players ?? null) === (b.players.max_players ?? null);
}

// ---- the check (mirror of presets.check) --------------------------------------------------------------------------
export function checkPreset(registry: Registry, preset: Preset): PresetCheck {
  const choices: CheckChoice[] = choicesOf(preset, registry).map(([dimension, value]) => {
    const option = optionOf(registry, dimension, value);
    return option ? { dimension, value, label: option.label, status: option.status, note: option.note }
      : { dimension, value, label: value, status: "unavailable" as Status, note: UNKNOWN_NOTE };
  });
  const overall = choices.reduce<Status>((worst, c) => SEVERITY[c.status] > SEVERITY[worst] ? c.status : worst, "ready");
  return {
    overall, overall_label: registry.status_labels[overall], can_generate: SEVERITY[overall] <= SEVERITY.preview, choices,
    blocking: choices.filter((c) => SEVERITY[c.status] >= SEVERITY.coming), limits: choices.filter((c) => c.status === "preview"),
  };
}

/** The Review status line (spec 02 section 4). */
export function statusLine(check: PresetCheck): string {
  if (check.blocking.length > 0) return check.blocking.length === 1 ? "1 choice isn't built yet." : `${check.blocking.length} choices aren't built yet.`;
  if (check.limits.length > 0) return `Ready, with ${check.limits.length} preview feature${check.limits.length === 1 ? "" : "s"}.`;
  return "Everything here is ready to build.";
}

function labelOf(registry: Registry, dimension: string, value: string): string {
  return optionOf(registry, dimension, value)?.label ?? value;
}

/** An example first prompt built from the choices: "A forest survival game at dusk with gathering, crafting and quests". */
export function promptPlaceholder(registry: Registry, preset: Preset): string {
  const loops = preset.loops.map((l) => labelOf(registry, "loop", l).toLowerCase());
  const list = loops.length <= 1 ? loops.join("") : `${loops.slice(0, -1).join(", ")} and ${loops[loops.length - 1]}`;
  const article = /^[aeiou]/i.test(preset.world.biome) ? "An" : "A";
  const time = labelOf(registry, "time_of_day", preset.mood.time_of_day).toLowerCase();
  const when = preset.mood.time_of_day === "overcast" ? "under an overcast sky" : preset.mood.time_of_day === "day" ? "by day" : `at ${time}`;
  return `${article} ${labelOf(registry, "biome", preset.world.biome).toLowerCase()} ${labelOf(registry, "genre", preset.genre).toLowerCase()} game ${when}${list ? ` with ${list}` : ""}`;
}

/** A line of chips text, as the API's summary: "Forest survival, first person, dusk, small". */
export function summaryOf(registry: Registry, preset: Preset): string {
  return [`${labelOf(registry, "biome", preset.world.biome)} ${labelOf(registry, "genre", preset.genre).toLowerCase()}`,
    labelOf(registry, "camera", preset.camera).toLowerCase(), labelOf(registry, "time_of_day", preset.mood.time_of_day).toLowerCase(),
    labelOf(registry, "world_size", preset.world.size).toLowerCase()].join(", ");
}

/**
 * Swaps every choice that can't be built for one that can, and returns the Coming ones as wishes. A many-of
 * dimension just loses the value (keeping at least one Ready value); a one-of dimension takes the registry default,
 * or the first Ready option when the default itself is not Ready.
 */
export function buildable(registry: Registry, preset: Preset): { preset: Preset; wishes: Wish[] } {
  let next = preset;
  const wishes: Wish[] = [];
  for (const dim of registry.dimensions) {
    const ok = (value: string) => SEVERITY[optionOf(registry, dim.id, value)?.status ?? "unavailable"] <= SEVERITY.preview;
    const values = valuesOf(next, dim.id);
    const blocked = values.filter((v) => !ok(v));
    if (blocked.length === 0) continue;
    for (const value of blocked) if (optionOf(registry, dim.id, value)?.status === "coming") wishes.push({ dimension: dim.id, value });
    const fallback = valuesOf(registry.defaults, dim.id).filter(ok);
    const firstReady = optionsOf(registry, dim.id).find((o) => SEVERITY[o.status] <= SEVERITY.preview)?.value;
    const kept = values.filter(ok);
    const replacement = dim.multiple ? (kept.length > 0 ? kept : fallback.length > 0 ? fallback : firstReady ? [firstReady] : values)
      : [fallback[0] ?? firstReady ?? values[0]];
    next = withValues(next, dim.id, replacement);
  }
  return { preset: next, wishes };
}

/** A random selection from Ready options only. */
export function randomPreset(registry: Registry, random: () => number = Math.random): Preset {
  let next: Preset = { ...registry.defaults, preset_id: "custom", origin: "blank" };
  delete next.title; delete next.pitch; delete next.cover; delete next.showcase_id; delete next.tags;
  for (const dim of registry.dimensions) {
    const ready = optionsOf(registry, dim.id).filter((o) => o.status === "ready").map((o) => o.value);
    if (ready.length === 0) continue;
    if (!dim.multiple) { next = withValues(next, dim.id, [ready[Math.floor(random() * ready.length)]]); continue; }
    if (dim.id === "platform") continue;                     // platforms stay as they are: nothing to roll
    const count = 1 + Math.floor(random() * Math.min(ready.length, dim.max ?? ready.length));
    const pool = [...ready];
    const chosen: string[] = [];
    while (chosen.length < count && pool.length > 0) chosen.push(pool.splice(Math.floor(random() * pool.length), 1)[0]);
    next = withValues(next, dim.id, ready.filter((v) => chosen.includes(v)));
  }
  return next;
}

/** What is sent to the API: the choices only, marked as the builder's own unless they are still exactly a named preset. */
export function forRequest(preset: Preset, source: Preset | null, registry: Registry): Preset {
  if (source !== null && sameChoices(preset, source, registry)) return source;
  const { title: _t, pitch: _p, cover: _c, showcase_id: _s, tags: _g, ...choices } = preset;
  return { ...choices, preset_id: "custom", preset_version: "1.0.0", origin: "blank" };
}

// ---- loading the registry: cached, revalidated with its ETag, usable offline -------------------------------------------
const CACHE_KEY = "kiln.registry.godot";
export interface LoadedRegistry { registry: Registry; offline: boolean }

export async function loadRegistry(signal?: AbortSignal): Promise<LoadedRegistry> {
  let cached: Registry | null = null;
  try { cached = JSON.parse(window.localStorage.getItem(CACHE_KEY) ?? "null") as Registry | null; } catch { cached = null; }
  if (cached !== null && (typeof cached.etag !== "string" || !Array.isArray(cached.options))) cached = null;
  const headers: Record<string, string> = { "X-Quanta-Client": "web" };
  if (cached) headers["If-None-Match"] = `"${cached.etag}"`;
  let response: Response;
  try {
    response = await fetch("/api/q/capabilities/registry?engine=godot", { headers, cache: "no-store", signal });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    if (cached) return { registry: cached, offline: true };
    throw new ApiError(0, "network.offline", REGISTRY_FAILED);
  }
  if (response.status === 304 && cached) return { registry: cached, offline: false };
  if (!response.ok) {
    if (cached) return { registry: cached, offline: true };
    throw new ApiError(response.status, "registry.unavailable", REGISTRY_FAILED);
  }
  let registry: Registry;
  try { registry = await response.json() as Registry; } catch { throw new ApiError(response.status, "registry.unavailable", REGISTRY_FAILED); }
  try { window.localStorage.setItem(CACHE_KEY, JSON.stringify(registry)); } catch { /* the next visit fetches it again */ }
  return { registry, offline: false };
}

// ---- the choices in progress: kept for this browser tab -----------------------------------------------------------------
export interface Source { kind: "blank" | "gallery" | "saved" | "remix" | "prompt"; preset: Preset | null; release_id?: string; game_title?: string }
export interface NewGameState {
  preset: Preset; title: string; prompt: string; wishes: Wish[]; source: Source;
  /** True once the builder has picked or typed anything. Leaving then asks first. */
  touched: boolean;
  opened_at: number; steps_changed: string[];
}
const STATE_KEY = "kiln.newgame";
export const PROMPT_HANDOFF_KEY = "kiln.newgame.prompt";

export function loadState(): NewGameState | null {
  try {
    const saved = JSON.parse(window.sessionStorage.getItem(STATE_KEY) ?? "null") as NewGameState | null;
    return saved && typeof saved === "object" && saved.preset && Array.isArray(saved.preset.loops) ? saved : null;
  } catch { return null; }
}
export function saveState(state: NewGameState): void {
  try { window.sessionStorage.setItem(STATE_KEY, JSON.stringify(state)); } catch { /* choices then last only while the page is open */ }
}
export function clearState(): void {
  try { window.sessionStorage.removeItem(STATE_KEY); } catch { /* nothing to clear */ }
}
export function freshState(registry: Registry): NewGameState {
  return { preset: registry.defaults, title: "", prompt: "", wishes: [], source: { kind: "blank", preset: null }, touched: false, opened_at: Date.now(), steps_changed: [] };
}
export const UNTITLED = "Untitled world";
