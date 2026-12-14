"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { titleCase } from "@/lib/format";
import type { Capabilities, WorldConfig, WorldPreview } from "@/lib/types";
import { WorldMap } from "@/components/WorldMap";
import { useProject } from "@/components/project";
import { Badge, Button, ErrorDetails, Field, Loading, Notice, NumberField, useDebounced, useLoad } from "@/components/ui";

const BIOME_NOTES: Record<string, string> = {
  forest: "Rolling ground with pines, rocks and a cabin clearing.",
  island: "A landmass surrounded by sea, with palms and a beach camp.",
  industrial: "A flat yard of containers, sheds and concrete.",
};

function same(a: WorldConfig, b: WorldConfig): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

export default function WorldStudioPage() {
  const { project, mutate, busy, lastError, clearError } = useProject();
  const saved = project.spec.world;
  const [draft, setDraft] = useState<WorldConfig>(saved);
  const [preview, setPreview] = useState<WorldPreview | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const caps = useLoad<Capabilities>("caps", (signal) => api("/capabilities", { signal }));
  // Entity positions for the saved revision: shown on the map so placement problems are visible.
  const savedPreview = useLoad<WorldPreview>(`world:${project.id}:${project.current_revision}`,
    (signal) => api(`/projects/${project.id}/world/preview`, { signal }));

  // A new revision (undo, Director, the editor, "Reload latest" after a conflict) updates the form, one setting at a
  // time: a setting that was changed here and not saved yet keeps the value on screen.
  const synced = useRef(saved);
  useEffect(() => {
    const was = synced.current;
    synced.current = saved;
    setDraft((draft) => {
      const next = { ...saved };
      for (const key of Object.keys(saved) as (keyof WorldConfig)[]) {
        if (JSON.stringify(draft[key]) !== JSON.stringify(was[key])) (next as Record<string, unknown>)[key] = draft[key];
      }
      return same(next, draft) ? draft : next;
    });
  }, [saved]);
  const dirty = !same(draft, saved);
  const debounced = useDebounced(draft, 350);

  useEffect(() => {
    if (same(debounced, saved)) { setPreview(null); setPreviewError(null); return; }
    const controller = new AbortController();
    setPreviewing(true);
    api<WorldPreview>("/world/preview", { method: "POST", body: { world: debounced }, signal: controller.signal }).then(
      (p) => { setPreview(p); setPreviewError(null); setPreviewing(false); },
      (err: unknown) => { if (!controller.signal.aborted) { setPreviewError(errorMessage(err)); setPreviewing(false); } });
    return () => controller.abort();
  }, [debounced, saved]);

  const set = <K extends keyof WorldConfig>(key: K, value: WorldConfig[K]) => { clearError(); setDraft((d) => ({ ...d, [key]: value })); };
  const apply = async () => {
    const result = await mutate(`/projects/${project.id}/world`, { world: draft });
    if (result?.relayout) setPreview(null);
  };
  const fields = caps.data?.world_fields;
  const shown = dirty ? preview : savedPreview.data;
  const unreachable = useMemo(() => (savedPreview.data?.entities ?? []).filter((e) => !e.reachable), [savedPreview.data]);
  const layoutChanges = draft.seed !== saved.seed || draft.size_m !== saved.size_m || draft.biome !== saved.biome || draft.elevation_m !== saved.elevation_m;

  return (
    <div className="split-2">
      <form className="panel stack" aria-labelledby="world-title" onSubmit={(e) => { e.preventDefault(); if (dirty) void apply(); }}>
        <div className="panel-head"><h2 id="world-title">World settings</h2>{dirty ? <Badge kind="warning">Unsaved changes</Badge> : <Badge>Saved in revision {project.current_revision}</Badge>}</div>
        <div className="form-grid">
          <Field label="Biome" hint={BIOME_NOTES[draft.biome]}>
            {(id, describedBy) => (
              <select id={id} aria-describedby={describedBy} className="select" value={draft.biome} onChange={(e) => set("biome", e.target.value as WorldConfig["biome"])}>
                {(fields?.biome.enum ?? ["forest", "island", "industrial"]).map((b) => <option key={b} value={b}>{titleCase(String(b))}</option>)}
              </select>
            )}
          </Field>
          <Field label="World size" hint="Length of one side. Larger worlds take longer to build and load.">
            {(id, describedBy) => (
              <select id={id} aria-describedby={describedBy} className="select" value={draft.size_m} onChange={(e) => set("size_m", Number(e.target.value) as 256 | 512)}>
                {(fields?.size_m.enum ?? [256, 512]).map((s) => <option key={s} value={s}>{s} m × {s} m</option>)}
              </select>
            )}
          </Field>
          <Field label="Lighting" hint="Sun, sky and fog preset. Does not move anything.">
            {(id, describedBy) => (
              <select id={id} aria-describedby={describedBy} className="select" value={draft.lighting} onChange={(e) => set("lighting", e.target.value as WorldConfig["lighting"])}>
                {(fields?.lighting.enum ?? ["day", "overcast", "dusk"]).map((l) => <option key={l} value={l}>{titleCase(String(l))}</option>)}
              </select>
            )}
          </Field>
          <div className="field">
            <NumberField label="Seed" value={draft.seed} min={fields?.seed.minimum ?? 0} max={fields?.seed.maximum ?? 2147483647} step={1}
              hint="The same seed and settings always produce the same world." onChange={(v) => set("seed", Math.round(v))} />
            <div><Button onClick={() => set("seed", Math.floor(Math.random() * 2147483647))}>New random seed</Button></div>
          </div>
          <NumberField label="Elevation range" unit="m" slider value={draft.elevation_m} min={fields?.elevation_m.minimum ?? 0} max={fields?.elevation_m.maximum ?? 100} step={1}
            onChange={(v) => set("elevation_m", v)} />
          <NumberField label="Vegetation density" slider value={draft.vegetation_density} min={fields?.vegetation_density.minimum ?? 0} max={fields?.vegetation_density.maximum ?? 1} step={0.05}
            hint="0 is bare, 1 is densest. Affects trees and rocks only." onChange={(v) => set("vegetation_density", Math.round(v * 100) / 100)} />
        </div>
        {dirty && layoutChanges ? (
          <Notice kind="warning" title="This changes the terrain">
            Objects keep their positions where the new terrain allows it. If any would end up underwater, on a steep slope or cut off from the start, all objects are re-placed at similar distances and the result is validated before saving.
          </Notice>
        ) : null}
        {lastError ? <Notice kind="error" title="These settings can't be saved">{lastError.message}. Nothing was changed. Adjust the setting it names, then apply again.<ErrorDetails error={lastError} /></Notice> : null}
        <div className="row">
          <Button variant="primary" type="submit" loading={busy} disabled={!dirty || previewError !== null}>Apply to project</Button>
          <Button variant="ghost" disabled={!dirty || busy} onClick={() => { setDraft(saved); clearError(); }}>Reset to saved</Button>
        </div>
        <p className="small muted">Applying saves a new revision. Build again in Game Studio to play the changed world.</p>
      </form>

      <section className="panel stack" aria-labelledby="preview-title">
        <div className="panel-head">
          <h2 id="preview-title">Map preview</h2>
          {previewing ? <Badge kind="info"><span className="spinner" style={{ width: 10, height: 10 }} />Updating</Badge> : dirty ? <Badge kind="warning">Preview of unsaved settings</Badge> : <Badge>Revision {project.current_revision}</Badge>}
        </div>
        {previewError ? <Notice kind="error" title="The preview could not be drawn">{previewError}<ErrorDetails error={previewError} /></Notice> : null}
        {shown ? (
          <>
            <WorldMap preview={shown} biome={dirty ? draft.biome : saved.biome}
              label={`Top-down map of a ${shown.size_m} metre ${dirty ? draft.biome : saved.biome} world with ${shown.structures.length} structures and ${shown.prop_count} scattered props`} />
            <dl className="kv">
              <dt>Scattered props</dt><dd>{shown.prop_count}</dd>
              <dt>Structures</dt><dd>{shown.structures.length}</dd>
              <dt>Water</dt><dd>{shown.water_level_cm === null ? "None" : "Sea level"}</dd>
              <dt>World hash</dt><dd className="mono">{shown.world_sha256.slice(0, 16)}…</dd>
            </dl>
            {dirty ? <p className="small muted">Placed objects are shown after you apply, because they may be re-placed.</p> : null}
            {!dirty && unreachable.length > 0 ? (
              <Notice kind="error" title={`${unreachable.length} object${unreachable.length === 1 ? " is" : "s are"} not reachable from the start`}>
                Ringed in red on the map: {unreachable.map((e) => e.id).join(", ")}.
              </Notice>
            ) : null}
          </>
        ) : !previewError ? <Loading label="Building preview" lines={4} /> : null}
        <p className="small muted">Drawn from the same deterministic generator the runtime uses (height samples every {shown?.step_m ?? 4} m). North is up.</p>
      </section>
    </div>
  );
}
