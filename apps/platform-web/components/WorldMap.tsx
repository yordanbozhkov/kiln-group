"use client";

import { useEffect, useRef } from "react";
import type { WorldPreview } from "@/lib/types";

const PALETTES: Record<string, [number, number, number][]> = {
  forest: [[38, 66, 44], [62, 98, 58], [104, 128, 78], [150, 150, 120]],
  island: [[206, 190, 140], [120, 160, 88], [78, 124, 70], [128, 128, 112]],
  industrial: [[70, 72, 76], [96, 98, 100], [122, 122, 120], [150, 148, 142]],
};
const KIND_COLORS: Record<string, string> = { resource: "#8CD47E", loot: "#80A7FF", marker: "#FFC940", npc: "#FF5C7A", prop: "#C3CDDD" };

function ramp(palette: [number, number, number][], t: number): [number, number, number] {
  const scaled = Math.min(0.999, Math.max(0, t)) * (palette.length - 1);
  const i = Math.floor(scaled), f = scaled - i;
  const a = palette[i], b = palette[i + 1];
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}

/** Top-down map rendered from the generator's real height samples (north is up, +X right). */
export function WorldMap({ preview, biome, label }: { preview: WorldPreview; biome: string; label: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const rows = preview.heights_cm;
    const n = rows.length;
    const scale = Math.max(2, Math.ceil(640 / n));
    canvas.width = n * scale;
    canvas.height = n * scale;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    let min = Infinity, max = -Infinity;
    for (const row of rows) for (const h of row) { if (h < min) min = h; if (h > max) max = h; }
    const water = preview.water_level_cm;
    const floor = water !== null ? Math.max(min, water) : min;
    const span = Math.max(1, max - floor);
    const palette = PALETTES[biome] ?? PALETTES.forest;
    const image = ctx.createImageData(n, n);
    for (let j = 0; j < n; j++) {
      for (let i = 0; i < n; i++) {
        const h = rows[j][i];
        const o = (j * n + i) * 4;
        let rgb: [number, number, number];
        if (water !== null && h < water) {
          const depth = Math.min(1, (water - h) / 600);
          rgb = [58 - depth * 24, 100 - depth * 36, 168 - depth * 46];
        } else {
          rgb = ramp(palette, (h - floor) / span);
          const west = rows[j][Math.max(0, i - 1)], north = rows[Math.max(0, j - 1)][i];
          const shade = Math.max(-0.22, Math.min(0.22, ((h - west) + (h - north)) / 900));   // simple relief shading
          rgb = [rgb[0] * (1 + shade), rgb[1] * (1 + shade), rgb[2] * (1 + shade)];
        }
        image.data[o] = rgb[0]; image.data[o + 1] = rgb[1]; image.data[o + 2] = rgb[2]; image.data[o + 3] = 255;
      }
    }
    const buffer = document.createElement("canvas");
    buffer.width = n; buffer.height = n;
    buffer.getContext("2d")?.putImageData(image, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(buffer, 0, 0, n * scale, n * scale);

    const half = preview.size_m / 2;
    const px = (metres: number) => ((metres + half) / preview.size_m) * n * scale;
    ctx.lineWidth = 1;
    for (const s of preview.structures) {
      const swap = Math.round(s.rot_deg / 90) % 2 !== 0;
      const hx = swap ? s.half_m[1] : s.half_m[0], hz = swap ? s.half_m[0] : s.half_m[1];
      const x = px(s.x_cm / 100 - hx), y = px(s.z_cm / 100 - hz);
      const w = (hx * 2 / preview.size_m) * n * scale, h = (hz * 2 / preview.size_m) * n * scale;
      ctx.fillStyle = "rgba(34, 38, 49, 0.92)";
      ctx.strokeStyle = "#C3CDDD";
      ctx.fillRect(x, y, Math.max(3, w), Math.max(3, h));
      ctx.strokeRect(x + 0.5, y + 0.5, Math.max(3, w), Math.max(3, h));
    }
    for (const e of preview.entities ?? []) {
      const x = px(e.x), y = px(e.z);
      ctx.beginPath();
      ctx.arc(x, y, e.kind === "marker" ? 7 : 5, 0, Math.PI * 2);
      ctx.fillStyle = KIND_COLORS[e.kind] ?? "#C3CDDD";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = e.reachable ? "#0F1A30" : "#FF5C7A";
      ctx.stroke();
      if (!e.reachable) { ctx.beginPath(); ctx.arc(x, y, 11, 0, Math.PI * 2); ctx.stroke(); }
    }
    const sx = px(preview.spawn_cm[0] / 100), sy = px(preview.spawn_cm[2] / 100);
    ctx.lineWidth = 2;
    ctx.strokeStyle = "#0F1A30";
    ctx.fillStyle = "#EEF2F7";
    ctx.beginPath();
    ctx.moveTo(sx, sy - 9); ctx.lineTo(sx + 8, sy + 7); ctx.lineTo(sx - 8, sy + 7); ctx.closePath();
    ctx.fill(); ctx.stroke();
  }, [preview, biome]);

  return (
    <figure style={{ margin: 0 }}>
      <canvas ref={ref} className="map" role="img" aria-label={label} />
      <figcaption className="map-legend">
        <span><i style={{ background: "#EEF2F7" }} />Spawn</span>
        <span><i style={{ background: KIND_COLORS.resource }} />Resource</span>
        <span><i style={{ background: KIND_COLORS.loot }} />Loot</span>
        <span><i style={{ background: KIND_COLORS.marker }} />Objective marker</span>
        <span><i style={{ background: KIND_COLORS.npc }} />Hostile</span>
        <span><i style={{ background: KIND_COLORS.prop }} />Prop</span>
        <span><i style={{ background: "#22385F", outline: "2px solid #C3CDDD" }} />Structure</span>
        {preview.water_level_cm !== null ? <span><i style={{ background: "#3A64A8" }} />Water</span> : null}
      </figcaption>
    </figure>
  );
}
