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
  runtime_validation: "Runtime load and Game Check",
  delivery: "Delivery",
};

export const STUDIOS = [
  { id: "game", name: "Game Studio", summary: "Turn an idea into a blueprint, generate it and play.", planned: false },
  { id: "world", name: "World Studio", summary: "Seed, size, biome, terrain, vegetation and lighting.", planned: false },
  { id: "gameplay", name: "Gameplay Studio", summary: "Modules, objectives and typed rules.", planned: false },
  { id: "assets", name: "Asset Studio", summary: "Browse the built-in catalogue and place props.", planned: false },
  { id: "characters", name: "Character Studio", summary: "Archetypes and behaviour.", planned: true },
  { id: "sound", name: "Sound Studio", summary: "Ambience and audio settings.", planned: true },
] as const;
