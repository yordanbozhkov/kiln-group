export function titleCase(value: string): string {
  return value.replace(/[_-]+/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

/** API timestamps are UTC ISO strings. Rendered in the viewer's locale; relative for recent times. */
export function formatWhen(iso: string | null | undefined, now: number = Date.now()): string {
  if (!iso) return "Never";
  const then = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z").getTime();
  if (Number.isNaN(then)) return iso;
  const seconds = Math.round((now - then) / 1000);
  if (seconds < 45) return "Just now";
  if (seconds < 3600) return `${Math.round(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.round(seconds / 3600)} h ago`;
  return new Date(then).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function formatDuration(ms: number | undefined): string {
  if (ms === undefined) return "";
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}

export const STAGE_LABELS: Record<string, string> = {
  blueprint_validation: "Blueprint validation",
  asset_resolution: "Asset resolution",
  world_generation: "World generation",
  compile: "Package compile",
  runtime_validation: "Runtime load and Kiln Check",
  delivery: "Delivery",
};

export const STUDIOS = [
  { id: "game", name: "Game Studio", short: "Game", summary: "Turn an idea into a blueprint, fire it and play.", planned: false },
  { id: "world", name: "World Studio", short: "World", summary: "Seed, size, biome, terrain, vegetation and lighting.", planned: false },
  { id: "gameplay", name: "Gameplay Studio", short: "Gameplay", summary: "Modules, objectives and typed rules.", planned: false },
  { id: "assets", name: "Asset Studio", short: "Assets", summary: "Browse the built-in catalogue and place props.", planned: false },
  { id: "characters", name: "Character Studio", short: "Characters", summary: "Archetypes and behaviour.", planned: true },
  { id: "sound", name: "Sound Studio", short: "Sound", summary: "Ambience and audio settings.", planned: true },
] as const;

/** What the firing loader says for each real job stage while it runs. */
export const STAGE_ACTIVITY: Record<string, string> = {
  blueprint_validation: "Checking the blueprint.",
  asset_resolution: "Gathering the assets.",
  world_generation: "Shaping the terrain.",
  compile: "Packing the game files.",
  runtime_validation: "Playing it through to check every objective.",
  delivery: "Setting it on the shelf.",
};

/** "1 rule", "3 rules": a number with its noun, singular when it is one. */
export function count(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}
