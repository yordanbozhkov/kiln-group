// Shapes returned by the local platform API (services/platform-api). Kept deliberately close to the JSON.

export type Vec3 = [number, number, number];

export interface WorldConfig {
  seed: number; generator_version: string; catalogue_version: string; size_m: 256 | 512;
  biome: "forest" | "island" | "industrial"; elevation_m: number; vegetation_density: number;
  lighting: "day" | "dusk" | "overcast"; spawn: Vec3;
}
export interface ModuleRef { id: string; version: string; config: Record<string, number | boolean | string> }
export interface Item { id: string; name: string; max_stack: number; weight_kg: number; tags: string[] }
export interface Recipe { id: string; inputs: { item_id: string; quantity: number }[]; output: { item_id: string; quantity: number } }
export interface Entity {
  id: string; asset_id: string; kind: "prop" | "resource" | "loot" | "marker" | "npc" | "building";
  position: Vec3; rotation_deg: Vec3; scale: Vec3; item_id?: string; quantity?: number;
  /** Runtime 0.1.1: a tool needed to take it, an extra item it gives, a cache the game can be finished without,
   *  health it gives back, and a use step on a marker. */
  requires_item?: string; bonus_item?: string; optional?: boolean; heal?: number; use?: { label: string; effect: "none" | "light" };
}
export interface TimeLimit { seconds: number; label: string; message: string }
export interface Objective { id: string; type: "collect" | "craft" | "reach" | "defeat"; target_id: string; quantity: number; label: string }
export interface Rule {
  id: string; event: string;
  condition: { type: string; target_id?: string; quantity?: number };
  action: { type: string; target_id?: string; quantity?: number; message?: string };
  frequency: string;
  /** timer.completed only (runtime 0.1.2). */
  seconds?: number;
}
export interface GameSpec {
  schema_version: string; id: string; revision: number; runtime_version: string; title: string; genre: string;
  description: string; world: WorldConfig; session: { max_players: number; mode: string; friendly_fire: boolean; time_limit?: TimeLimit };
  modules: ModuleRef[]; items: Item[]; recipes: Recipe[]; entities: Entity[]; objectives: Objective[]; rules: Rule[];
}
export interface Diagnostic { code: string; message: string; path?: string; severity: "error" | "warning" | "info" }
export interface HistoryState { can_undo: boolean; can_redo: boolean; undo_to: number | null; redo_to: number | null }

export interface Provider { id: string; label: string; ai: boolean; cost_per_job: number | null; note: string; model?: string }
export interface HostedAiStatus { available: boolean; requested: boolean; provider: string; model: string; daily_limit: number; calls_today: number; reason: string; scope: string }
export interface Interpretation {
  status: "ok" | "choice_required"; provider: Provider; fallback?: { from: string; reason: string };
  interpreted: { field: string; value: string | number; source: string; matched: string | null }[];
  unsupported: { term: string; message: string }[];
  choices: { field: string; options: string[]; reason: string }[];
  params: Record<string, unknown>;
}
export interface ProjectOrigin {
  kind: string; prompt?: string | null; template_id?: string; provider?: string; source_project?: string; source_release?: string;
  interpreted?: Interpretation["interpreted"]; unsupported?: Interpretation["unsupported"];
  conflicts?: import("./newgame").Conflict[]; wishes?: { dimension: string; value: string; label: string }[];
}
export interface NewGameInfo {
  origin: string; preset: import("./newgame").Preset | null; registry_version: string | null;
  wishes: { dimension: string; value: string; label: string }[]; check: import("./newgame").PresetCheck | null;
  drift: { dimension: string; dimension_label: string; change: string; chosen?: { label: string }; now?: { label: string; status: string; note: string | null } }[];
}
export interface ProjectSummary {
  id: string; name: string; current_revision: number; created_at: string; updated_at: string; origin: ProjectOrigin;
  title: string; genre: string; biome: string; lighting?: string; size_m?: number;
  new_game?: { origin: string; preset_id: string | null; title: string | null; cover: string | null };
  /** Save-slot details: how many builds exist, the newest one, when the game was last opened to play, setup quests. */
  builds?: number; last_played?: string | null; quests?: QuestProgress;
  latest_build?: { id: string; revision: number; capture: boolean; current: boolean } | null;
}
export interface Project extends Omit<ProjectSummary, "title" | "genre" | "biome" | "new_game" | "builds" | "quests" | "latest_build" | "last_played"> {
  spec: GameSpec; revision_created_at: string; history: HistoryState; current_build: Release | null; builds: number;
  interpretation?: Interpretation | null; new_game?: NewGameInfo;
  /** Where the description came from: typed into New game word for word, Kiln's summary of the starting choices, or written by the builder. */
  description_from?: "prompt" | "kiln" | "written";
}
export interface Revision { revision: number; created_at: string; summary: string; kind: string; spec_hash?: string }

export interface GameCheck { ok: boolean; objectives: { id: string; type: string; completed: boolean }[]; sim_seconds: number | null; errors: string[] }
export interface ReleaseSummary {
  title: string; genre: string; description: string; biome: string; size_m: number; lighting: string; modules: string[];
  objectives: { id: string; type: string; label: string }[];
  counts: { entities: number; items: number; recipes: number; rules: number };
  world_sha256: string; diagnostics: { errors: number; warnings: number }; game_check: GameCheck | null;
}
export interface Release {
  id: string; project_id: string; revision: number; runtime_version: string; created_at: string; listed: boolean;
  listed_at: string | null; capture: boolean; runtime_validated: boolean; summary: ReleaseSummary; compatible: boolean;
  in_library: boolean; last_played: string | null; installed?: boolean; controls?: string[]; files?: number;
  remix_allowed?: boolean; added_at?: string;
  /** The New game choices this game was made from, when it has any (Remix starts New game from them). */
  new_game?: { origin: string; preset: import("./newgame").Preset | null };
}
export interface JobStage { name: string; state: "running" | "succeeded" | "failed" | "skipped"; started_at: string; ended_at: string | null; detail: string; duration_ms?: number }
export interface Job {
  id: string; project_id: string; base_revision: number; state: "queued" | "running" | "cancel_requested" | "succeeded" | "failed" | "cancelled";
  stage: string | null; stages: JobStage[]; attempt: number; error: { code: string; message: string; details?: { diagnostics?: Diagnostic[] } } | null;
  release_id: string | null; created_at: string; updated_at: string; provider?: string; estimated?: number; actual?: number;
  /** Set when a build request started nothing new: a build of this revision is still "running", or it is already "built". */
  reused?: "running" | "built";
}
export interface Launch {
  id: string; kind: "play" | "playtest" | "editor" | "newgame"; release_id: string | null; project_id: string | null;
  state: "starting" | "running" | "exited" | "failed" | "rejected"; message: string | null; exit_code: number | null;
  started_at: string; ended_at: string | null; output?: string[];
}
export interface PrefabPart { shape: "box" | "cylinder" | "cone" | "sphere"; size: number[]; offset: number[]; rot?: number[]; color: string; solid?: boolean; emissive?: number | boolean }
export interface Asset {
  id: string; name: string; category: string; kinds: string[]; tags: string[]; sha256: string; bytes: number;
  source: string; author: string; license: string; allowed_uses: string[]; type?: string;
  triangles?: number; format?: string;
  prefab: { footprint_m: number | number[]; parts: PrefabPart[]; enterable?: boolean; npc?: Record<string, number> };
}
export interface ModuleInfo {
  id: string; version: string; description: string; dependencies: { id: string; min_version: string }[];
  support: "supported" | "experimental" | "planned"; priority: string; events: string[]; commands: string[];
  config_fields: Record<string, FieldSpec>; default_config: Record<string, number | boolean>;
}
export interface FieldSpec { type?: string; minimum?: number; maximum?: number; enum?: (string | number)[] }
export interface Template { id: string; name: string; genre: string; biome: string; summary: string }
export interface Capabilities {
  provider: Provider; hosted_ai: HostedAiStatus; runtime_version: string; generator_version: string; catalogue_version: string; runtime_available: boolean;
  modules: ModuleInfo[]; templates: Template[];
  intents: { biome: Record<string, string[]>; genre: Record<string, string[]>; lighting: Record<string, string[]>; modifiers: Record<string, string[]>;
    /** "collect: sea shells" or "guard: sentry turrets" -> the words that choose it (improvement plan 3.2). */
    themes?: Record<string, string[]> };
  unsupported: { terms: string[]; message: string }[]; edit_commands: string[]; job_stages: string[];
  limits: { world_sizes_m: number[]; max_entities: number; max_players: number; request_bytes: number };
  asset_import: { available: boolean; reason: string };
  world_fields: Record<string, FieldSpec>;
  rule_options: { event: string[]; condition: string[]; action: string[]; frequency: string[] };
  objective_types: string[];
}
export interface WorldPreview {
  size_m: number; step_m: number; heights_cm: number[][]; water_level_cm: number | null; spawn_cm: Vec3;
  structures: { asset_id: string; x_cm: number; z_cm: number; half_m: [number, number]; rot_deg: number }[];
  prop_count: number; world_sha256: string; revision?: number;
  entities?: { id: string; kind: string; asset_id: string; x: number; z: number; reachable: boolean }[];
}
export interface ValidationReport {
  revision: number; releasable: boolean; diagnostics: Diagnostic[]; errors: number; warnings: number;
  world_sha256: string | null; checks: string[];
}
export interface MutationResult { revision: number; summary: string; kind: string; spec: GameSpec; diagnostics: Diagnostic[]; history: HistoryState; relayout?: boolean }
export interface DirectorProposal {
  status: "proposal" | "unsupported"; message?: string; provider?: Provider; supported?: string[]; revision: number;
  commands?: { command: string; parameters: Record<string, unknown> }[];
  changes?: { label: string; before: unknown; after: unknown }[]; summary?: string; destructive?: boolean; note?: string;
  blocked?: Diagnostic[];
  /** Parts of the request that were left out of the offer, each with the reason and the nearest edits that do work. */
  skipped?: { text: string; message: string; suggestions?: string[] }[];
  /** For a request that was not understood: the nearest instructions that are, written so they can be sent as they are. */
  suggestions?: string[];
}
/** A deleted project: kept with every revision and build until it is restored (GET /projects/deleted). */
export interface DeletedProject { id: string; name: string; deleted_at: string; current_revision: number }
/** One game written to a folder by POST /releases/{id}/export, and the rows of GET /exports. */
export interface GameExport {
  release_id: string; title: string; path: string; folder: string; exported_at: string; bytes: number; player_checked: boolean;
  start_file?: string; files?: number; licences?: string[];
}
export interface ExportList { exports: GameExport[]; folder: string; player_built: boolean }
/** GET /health: which build of Kiln this is. `commit` is null when the build was not made from a git checkout. */
export interface Health { status: string; version?: string; commit?: string | null; runtime_version?: string }
export interface DiagnosticsReport {
  runtime_available: boolean; runtime_version: string; database_schema: number;
  counts: { projects: number; releases: number; listed_releases: number; jobs: number; library: number };
  storage: Record<string, { files: number; bytes: number }>; provider: Provider; hosted_ai: HostedAiStatus; active_runtime_window: boolean;
  network: string; telemetry: string; native_build: { windows_player: boolean; linux_server: boolean };
}

// ---- builder progress, quests and options (starter pack spec 03) ------------------------------------------------
export interface QuestProgress { done: number; total: number; dismissed: boolean }
export interface SetupQuest { id: string; title: string; description: string; done: boolean; done_at: string | null; action: { label: string; href: string } }
export interface KilnCheckView {
  state: "none" | "not_run" | "passed" | "failed"; revision: number; message: string | null;
  objectives: { id: string; label: string; ok: boolean }[]; errors?: string[];
}
export interface QuestsView { project_id: string; quests: SetupQuest[]; done: number; total: number; dismissed: boolean; showcase?: boolean; check: KilnCheckView }
export interface BuilderBadge { id: string; name: string; description: string; art: string; earned: boolean; earned_at: string | null; have: number; need: number }
export interface Profile {
  name: string; named: boolean; xp: number; level: number; title: string;
  next: { level: number; title: string; at_xp: number; from_xp: number; remaining: number };
  counts: { worlds_fired: number; releases_shipped: number; plays_received: number | null }; plays_tracked: boolean;
  sources: { id: string; label: string; rule: string; count: number; xp: number }[];
  badges: BuilderBadge[];
  quests: { done: number; total: number; items: { id: string; title: string; done: boolean; done_at: string | null }[] };
  last_award_at: string | null; counted_from: string;
}
export interface KilnSettings {
  reduced_motion: "system" | "on" | "off"; graphics_quality: string; window_mode: string; density: "comfortable" | "compact";
  ui_sounds: "on" | "off"; ui_volume: number; display_name: string; shortcuts: Record<string, string>;
}
export interface SettingsResponse {
  settings: KilnSettings; options?: Record<string, string[]>; shortcut_defaults?: Record<string, string>; shortcut_reserved?: string[];
}
