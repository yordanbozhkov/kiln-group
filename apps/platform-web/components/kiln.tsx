"use client";

import type { ReactNode } from "react";

// ---- FiringLoader: the kiln mouth, one picture per real job state ------------------------------------------------
export type FiringStage = "describe" | "firing" | "ready" | "failed" | "cancelled";
export type FiringSize = "large" | "medium" | "small";
const FIRING_PX: Record<FiringSize, number> = { large: 160, medium: 64, small: 20 };
/** What each picture means, for anyone who can't see it. The visible title carries the same information. */
export const FIRING_STAGE_TEXT: Record<FiringStage, string> = {
  describe: "Waiting to start", firing: "Firing", ready: "Ready", failed: "Failed", cancelled: "Cancelled",
};

/**
 * The firing loader. The stage must come from real state (a job's recorded stages, a launch status), never a timer.
 * `progress` is completed real stages over total; leave it undefined when the duration is unknown (indeterminate bar).
 * It never shows a percentage. Sizes: large (a loading screen, 160 px), medium (panels, 64 px), small (inline, 20 px).
 * Screen readers hear one short line, `announce` (for example "Building, step 3 of 5"), each time it changes; the
 * title, detail, tip and bar are not a live region, so a build is not read out in full at every stage.
 */
export function FiringLoader({ stage, title, detail, tip, progress, size = "medium", announce, children }: {
  stage: FiringStage; title: ReactNode; detail?: ReactNode; tip?: ReactNode; progress?: number; size?: FiringSize; announce?: string; children?: ReactNode;
}) {
  const pct = progress === undefined ? undefined : Math.round(Math.max(0, Math.min(1, progress)) * 100);
  const px = FIRING_PX[size];
  if (size === "small") {
    return (
      <span className="firing firing-small" data-stage={stage} data-size="small" role="status">
        <svg viewBox="0 0 24 24" width={px} height={px} aria-hidden="true" focusable="false" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path className="mouth-arch" d="M5 21v-9a7 7 0 0 1 14 0v9z" />
          <path d="M9.5 21v-5a2.5 2.5 0 0 1 5 0v5" />
        </svg>
        <span className="firing-title">{title}</span>
      </span>
    );
  }
  const outline = stage === "failed" || stage === "cancelled";
  return (
    <div className="stack-sm">
      <span className="sr-only" role="status">{announce ?? (typeof title === "string" ? title : FIRING_STAGE_TEXT[stage])}</span>
      <div className="firing" data-stage={stage} data-size={size}>
        <svg viewBox="0 0 100 100" width={px} height={px} aria-hidden="true" focusable="false">
          {outline
            ? <path className="mouth-arch" d="M18 88 V50 A32 32 0 0 1 82 50 V88 Z" fill="none" strokeWidth="4" strokeLinejoin="round" />
            : <path className="mouth-arch" d="M16 90 V50 A34 34 0 0 1 84 50 V90 Z" fill="#FF8A4C" />}
          <path d="M34 90 V64 A16 16 0 0 1 66 64 V90 Z" fill="#0F1A30" />
          <rect className="ember" x="38" y="84" width="6" height="4" rx="1" />
          <rect className="ember" x="47" y="85" width="6" height="3" rx="1" />
          <rect className="ember" x="56" y="84" width="6" height="4" rx="1" />
          <polygon className="voxel-top" points="50,65 57.79,69.5 50,74 42.21,69.5" fill="#FFC940" />
          <polygon className="voxel-left" points="42.21,69.5 50,74 50,83 42.21,78.5" fill="#E39A1C" />
          <polygon className="voxel-right" points="50,74 57.79,69.5 57.79,78.5 50,83" fill="#B8720E" />
        </svg>
        <div className="firing-text">
          <span className="firing-title">{title}</span>
          {detail ? <span className="firing-detail">{detail}</span> : null}
          {tip ? <span className="firing-tip">{tip}</span> : null}
          {children}
        </div>
      </div>
      {stage === "firing" ? (
        <div className="firing-bar" data-indeterminate={pct === undefined} role="progressbar" aria-label="Firing progress"
          aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
          <span style={pct === undefined ? undefined : { width: `${pct}%` }} />
        </div>
      ) : null}
    </div>
  );
}
/** The earlier name, kept so existing screens read the same. */
export const Firing = FiringLoader;

// ---- voxel concept art --------------------------------------------------------------------------------------------
const SCENE = { water: "#3A64A8", sand: "#F2D58A", grass: "#8CD47E", rock: "#C3CDDD", trees: "#4E9A55", trunk: "#B8720E", lamp: "#FFC940", metal: "#6383B8", roof: "#FF8A4C" };
type Block = [number, number, number, string];   // x, y (ground grid), z (height), colour

function shade(hex: string, amount: number): string {
  const n = parseInt(hex.slice(1), 16);
  const f = (c: number) => Math.max(0, Math.min(255, Math.round(c * (1 - amount))));
  return `#${[(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => f(c).toString(16).padStart(2, "0")).join("")}`;
}

/** Deterministic hash so a scene is identical on every render (no randomness in concept art). */
function hash(x: number, y: number, seed: number): number {
  let h = (x * 374761393 + y * 668265263 + seed * 2147483647) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967295;
}

function islandScene(): Block[] {
  const blocks: Block[] = [];
  const n = 10;
  for (let x = 0; x < n; x++) for (let y = 0; y < n; y++) {
    const d = Math.hypot(x - 4.5, y - 4.5);
    if (d > 4.6) { blocks.push([x, y, 0, SCENE.water]); continue; }
    const h = d > 3.6 ? 1 : d > 2.2 ? 2 : 3;
    for (let z = 0; z < h; z++) blocks.push([x, y, z, z === h - 1 ? (d > 3.6 ? SCENE.sand : d > 2.2 ? SCENE.grass : SCENE.grass) : SCENE.sand]);
    if (d <= 3.2 && d > 1 && hash(x, y, 3) > 0.62) { blocks.push([x, y, h, SCENE.trunk]); blocks.push([x, y, h + 1, SCENE.trees]); blocks.push([x, y, h + 2, SCENE.trees]); }
    if (d <= 1) blocks.push([x, y, h, SCENE.rock], [x, y, h + 1, SCENE.lamp]);
  }
  return blocks;
}

function forestScene(): Block[] {
  const blocks: Block[] = [];
  const n = 10;
  for (let x = 0; x < n; x++) for (let y = 0; y < n; y++) {
    const river = Math.abs(y - (3 + Math.round(Math.sin(x * 0.8) * 1.2))) < 1;
    if (river) { blocks.push([x, y, 0, SCENE.water]); continue; }
    const h = 1 + (hash(x, y, 7) > 0.8 ? 1 : 0) + (x + y > 13 ? 1 : 0);
    for (let z = 0; z < h; z++) blocks.push([x, y, z, z === h - 1 ? SCENE.grass : SCENE.rock]);
    if (hash(x, y, 11) > 0.66) {
      const t = hash(x, y, 13) > 0.5 ? 3 : 2;
      blocks.push([x, y, h, SCENE.trunk]);
      for (let z = 1; z <= t; z++) blocks.push([x, y, h + z, SCENE.trees]);
    } else if (hash(x, y, 17) > 0.93) blocks.push([x, y, h, SCENE.rock]);
  }
  blocks.push([7, 7, 3, SCENE.roof], [7, 6, 3, SCENE.lamp]);
  return blocks;
}

function industrialScene(): Block[] {
  const blocks: Block[] = [];
  const n = 10;
  for (let x = 0; x < n; x++) for (let y = 0; y < n; y++) {
    blocks.push([x, y, 0, (x + y) % 5 === 0 ? SCENE.sand : SCENE.rock]);
    const shed = x >= 1 && x <= 3 && y >= 5 && y <= 8;
    const tank = Math.hypot(x - 7, y - 3) < 1.6;
    if (shed) { blocks.push([x, y, 1, SCENE.metal]); blocks.push([x, y, 2, SCENE.metal]); blocks.push([x, y, 3, SCENE.roof]); }
    if (tank) for (let z = 1; z <= 4; z++) blocks.push([x, y, z, z === 4 ? SCENE.rock : SCENE.metal]);
    if (x === 5 && y % 2 === 0 && y > 4) blocks.push([x, y, 1, SCENE.sand], [x, y, 2, SCENE.sand]);
  }
  blocks.push([8, 8, 1, SCENE.metal], [8, 8, 2, SCENE.metal], [8, 8, 3, SCENE.metal], [8, 8, 4, SCENE.lamp]);
  return blocks;
}

const SCENES = { island: islandScene, forest: forestScene, industrial: industrialScene } as const;
export type VoxelBiome = keyof typeof SCENES;

/** Small isometric voxel diorama in the Kiln scene palette. Always labelled as concept art by the caller or `tag`. */
export function VoxelScene({ biome, label, className = "voxel" }: { biome: VoxelBiome; label?: string; className?: string }) {
  const blocks = SCENES[biome]();
  const w = 20, h = 10, hz = 12;
  const sorted = [...blocks].sort((a, b) => (a[0] + a[1]) - (b[0] + b[1]) || a[2] - b[2]);
  const px = (x: number, y: number, z: number) => [200 + (x - y) * (w / 2) * 1, 70 + (x + y) * (h / 2) - z * hz];
  return (
    <svg className={className} viewBox="0 0 400 260" role="img" aria-label={label ?? `Concept art: voxel ${biome} diorama`} focusable="false">
      {sorted.map(([x, y, z, color], i) => {
        const [cx, cy] = px(x, y, z);
        const top = `${cx},${cy - h / 2} ${cx + w / 2},${cy} ${cx},${cy + h / 2} ${cx - w / 2},${cy}`;
        const left = `${cx - w / 2},${cy} ${cx},${cy + h / 2} ${cx},${cy + h / 2 + hz} ${cx - w / 2},${cy + hz}`;
        const right = `${cx},${cy + h / 2} ${cx + w / 2},${cy} ${cx + w / 2},${cy + hz} ${cx},${cy + h / 2 + hz}`;
        return (
          <g key={i}>
            <polygon points={left} fill={shade(color, 0.18)} />
            <polygon points={right} fill={shade(color, 0.34)} />
            <polygon points={top} fill={color} />
          </g>
        );
      })}
    </svg>
  );
}

export function ConceptArt({ biome, children }: { biome: VoxelBiome; children?: ReactNode }) {
  return (
    <>
      <VoxelScene biome={biome} />
      <span className="frame-tag">Concept art</span>
      {children}
    </>
  );
}

export function biomeOf(value: string | undefined): VoxelBiome {
  return value === "island" || value === "industrial" ? value : "forest";
}
