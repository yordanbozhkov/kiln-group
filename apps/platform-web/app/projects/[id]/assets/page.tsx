"use client";

import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { formatBytes, titleCase } from "@/lib/format";
import type { Asset, Capabilities, Entity, PrefabPart } from "@/lib/types";
import { useProject } from "@/components/project";
import { Badge, Button, ConfirmDialog, Dialog, Empty, ErrorState, Field, IconButton, Loading, Notice, NumberField, useDebounced, useLoad } from "@/components/ui";

interface AssetsResponse {
  assets: Asset[]; total: number; catalogue_version: string; categories: string[];
  provenance: { source: string; author: string; license: string; allowed_uses: string[]; note: string };
}

function extent(part: PrefabPart): [number, number] {
  if (part.shape === "box") return [part.size[0], part.size[1]];
  if (part.shape === "sphere") return [part.size[0] * 2, part.size[0] * 2];
  return [part.size[0] * 2, part.size[1]];
}

/** Schematic front elevation drawn from the prefab's own primitive parts (sizes and offsets in metres). */
function PrefabPreview({ asset }: { asset: Asset }) {
  const parts = [...asset.prefab.parts].sort((a, b) => a.offset[2] - b.offset[2]);
  let minX = Infinity, maxX = -Infinity, maxY = 0.1;
  for (const p of parts) {
    const [w, h] = extent(p);
    minX = Math.min(minX, p.offset[0] - w / 2); maxX = Math.max(maxX, p.offset[0] + w / 2); maxY = Math.max(maxY, p.offset[1] + h / 2);
  }
  const width = Math.max(0.5, maxX - minX), pad = Math.max(width, maxY) * 0.12;
  return (
    <svg viewBox={`${minX - pad} ${-maxY - pad} ${width + pad * 2} ${maxY + pad * 2}`} role="img" preserveAspectRatio="xMidYMax meet"
      aria-label={`Schematic front view of ${asset.name}, about ${width.toFixed(1)} m wide and ${maxY.toFixed(1)} m tall`}
      style={{ width: "100%", height: "100%", background: "var(--color-space-950)" }}>
      <line x1={minX - pad} x2={maxX + pad} y1={0} y2={0} stroke="#343846" strokeWidth={Math.max(width, maxY) * 0.008} />
      {parts.map((p, i) => {
        const [w, h] = extent(p);
        const cx = p.offset[0], cy = -p.offset[1];
        const tilt = p.rot ? -p.rot[2] : 0;
        const common = { fill: p.color, transform: tilt ? `rotate(${tilt} ${cx} ${cy})` : undefined };
        if (p.shape === "sphere") return <circle key={i} cx={cx} cy={cy} r={p.size[0]} {...common} />;
        if (p.shape === "cone") return <polygon key={i} points={`${cx - w / 2},${cy + h / 2} ${cx + w / 2},${cy + h / 2} ${cx},${cy - h / 2}`} {...common} />;
        return <rect key={i} x={cx - w / 2} y={cy - h / 2} width={w} height={h} rx={p.shape === "cylinder" ? Math.min(w, h) * 0.12 : 0} {...common} />;
      })}
    </svg>
  );
}

function PlaceDialog({ asset, onClose }: { asset: Asset; onClose: () => void }) {
  const { project, command, busy, lastError, clearError } = useProject();
  const spec = project.spec;
  const kinds = asset.kinds;
  const [kind, setKind] = useState(kinds[0]);
  const [x, setX] = useState(Math.round(spec.world.spawn[0] + 6));
  const [z, setZ] = useState(Math.round(spec.world.spawn[2] + 6));
  const [yaw, setYaw] = useState(0);
  const [item, setItem] = useState(spec.items[0]?.id ?? "");
  const [quantity, setQuantity] = useState(1);
  const half = spec.world.size_m / 2 - 2;
  const yields = kind === "resource" || kind === "loot";
  const noItems = yields && spec.items.length === 0;

  const place = async () => {
    const short = asset.id.replace(/^builtin\./, "");
    const taken = spec.entities.map((e) => e.id);
    let n = taken.length + 1;
    while (taken.includes(`${short}_${n}`)) n++;
    const entity: Entity = { id: `${short}_${n}`, asset_id: asset.id, kind: kind as Entity["kind"], position: [x, 0, z], rotation_deg: [0, yaw, 0], scale: [1, 1, 1],
      ...(yields ? { item_id: item, quantity } : {}) };
    if (await command("entity.create", entity as unknown as Record<string, unknown>, `Placed ${asset.name} at ${x}, ${z}`)) onClose();
  };

  return (
    <Dialog open onClose={() => { clearError(); onClose(); }} title={`Place ${asset.name}`} busy={busy}
      actions={<><Button onClick={() => { clearError(); onClose(); }} disabled={busy}>Cancel</Button><Button variant="primary" loading={busy} disabled={noItems} onClick={place}>Place in world</Button></>}>
      <p className="secondary">Positions are in metres from the centre of the {spec.world.size_m} m world. The player starts at {spec.world.spawn[0]}, {spec.world.spawn[2]}. Height follows the terrain.</p>
      <div className="form-grid">
        <Field label="Use as" hint={kind === "resource" ? "Gathered with E; yields an item." : kind === "loot" ? "Opened with E; gives an item once." : kind === "marker" ? "A place a “reach” objective can target." : kind === "npc" ? "Experimental hostile." : "Scenery with collision."}>
          {(id, describedBy) => <select id={id} aria-describedby={describedBy} className="select" value={kind} onChange={(e) => setKind(e.target.value)}>{kinds.map((k) => <option key={k} value={k}>{titleCase(k)}</option>)}</select>}
        </Field>
        <NumberField label="Facing" unit="°" value={yaw} min={-180} max={180} onChange={setYaw} />
        <NumberField label="X (east)" unit="m" value={x} min={-half} max={half} onChange={setX} />
        <NumberField label="Z (south)" unit="m" value={z} min={-half} max={half} onChange={setZ} />
        {yields ? (
          <>
            <Field label="Gives item" error={noItems ? "This game has no items to give." : null}>
              {(id, describedBy) => <select id={id} aria-describedby={describedBy} className="select" value={item} disabled={noItems} onChange={(e) => setItem(e.target.value)}>{spec.items.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</select>}
            </Field>
            <NumberField label="Quantity" value={quantity} min={1} max={10000} onChange={(v) => setQuantity(Math.round(v))} />
          </>
        ) : null}
      </div>
      {lastError ? <Notice kind="error" title="This placement isn't valid">{lastError.message}. Nothing was changed.</Notice> : null}
      <p className="small muted">The placement is validated (bounds, water, overlaps, required modules) before it is saved as a new revision. Fine positioning is easier in the native editor.</p>
    </Dialog>
  );
}

export default function AssetStudioPage() {
  const { project, command, busy } = useProject();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const q = useDebounced(query.trim(), 200);
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (category) params.set("category", category);
  const loaded = useLoad<AssetsResponse>(`assets:${params.toString()}`, (signal) => api(`/assets?${params.toString()}`, { signal }));
  const caps = useLoad<Capabilities>("caps", (signal) => api("/capabilities", { signal }));
  const [placing, setPlacing] = useState<Asset | null>(null);
  const [removing, setRemoving] = useState<Entity | null>(null);
  const [showAll, setShowAll] = useState(false);
  const entities = project.spec.entities;
  const usage = useMemo(() => {
    const counts = new Map<string, number>();
    for (const e of entities) counts.set(e.asset_id, (counts.get(e.asset_id) ?? 0) + 1);
    return counts;
  }, [entities]);
  const assets = loaded.data?.assets ?? [];
  const provenance = loaded.data?.provenance;

  return (
    <div className="stack">
      <section className="panel stack" aria-labelledby="catalogue-title">
        <div className="panel-head">
          <h2 id="catalogue-title">Built-in catalogue</h2>
          {loaded.data ? <Badge>Version {loaded.data.catalogue_version} · {loaded.data.total} assets</Badge> : null}
        </div>
        {provenance ? <p className="small muted">{provenance.note} Licence: {provenance.license}. Allowed uses: {provenance.allowed_uses.map((u) => titleCase(u)).join(", ")}.</p> : null}
        <div className="toolbar">
          <div className="field wide">
            <label htmlFor="asset-search">Search assets</label>
            <input id="asset-search" className="input" type="search" placeholder="Name, category or tag" value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="asset-category">Category</label>
            <select id="asset-category" className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">All categories</option>
              {(loaded.data?.categories ?? []).map((c) => <option key={c} value={c}>{titleCase(c)}</option>)}
            </select>
          </div>
          {q || category ? <Button variant="ghost" icon="x" onClick={() => { setQuery(""); setCategory(""); }}>Clear filters</Button> : null}
        </div>
        {loaded.data === null && loaded.loading ? <Loading label="Loading catalogue" lines={4} /> : null}
        {loaded.data === null && loaded.error ? <ErrorState error={loaded.error} onRetry={loaded.reload} /> : null}
        {loaded.data && assets.length === 0 ? <Empty title="No assets match" action={<Button onClick={() => { setQuery(""); setCategory(""); }}>Reset filters</Button>} /> : null}
        <div className="grid">
          {assets.map((asset) => (
            <article key={asset.id} className="card">
              <div className="card-media" style={{ aspectRatio: "4 / 3" }}><PrefabPreview asset={asset} /></div>
              <div className="card-body">
                <h3>{asset.name}</h3>
                <div className="row-tight"><Badge>{titleCase(asset.category)}</Badge>{asset.kinds.map((k) => <Badge key={k}>{titleCase(k)}</Badge>)}</div>
                <span className="small muted">{asset.prefab.parts.length} primitive parts{asset.triangles ? ` · about ${asset.triangles} triangles` : ""} · {formatBytes(asset.bytes)} · used {usage.get(asset.id) ?? 0}× here</span>
                <span className="small muted mono truncate" title={asset.sha256}>{asset.id} · sha256 {asset.sha256.slice(0, 12)}…</span>
              </div>
              <div className="card-actions"><Button icon="create" disabled={busy} onClick={() => setPlacing(asset)}>Place in world</Button></div>
            </article>
          ))}
        </div>
      </section>

      <div className="split-2">
        <section className="panel stack" aria-labelledby="placed-title">
          <div className="panel-head"><h2 id="placed-title">Placed objects</h2><Badge>{entities.length}</Badge></div>
          {entities.length === 0 ? <p className="muted">Nothing has been placed by hand. Scattered trees, rocks and structures come from the world generator.</p> : (
            <ul className="list">
              {(showAll ? entities : entities.slice(0, 10)).map((e) => (
                <li key={e.id} className="list-item">
                  <div className="grow">
                    <div className="mono">{e.id}</div>
                    <div className="small muted">{titleCase(e.kind)} · {e.asset_id.replace("builtin.", "")} · at {e.position[0]}, {e.position[2]}{e.item_id ? ` · gives ${e.quantity} ${e.item_id}` : ""}</div>
                  </div>
                  <IconButton label={`Remove ${e.id}`} icon="trash" disabled={busy} onClick={() => setRemoving(e)} />
                </li>
              ))}
            </ul>
          )}
          {entities.length > 10 ? <Button variant="ghost" onClick={() => setShowAll((v) => !v)}>{showAll ? "Show fewer" : `Show all ${entities.length}`}</Button> : null}
        </section>
        <section className="panel stack" aria-labelledby="import-title">
          <div className="panel-head"><h2 id="import-title">Import your own assets</h2><Badge>Unavailable</Badge></div>
          <Notice kind="warning" title="External import is disabled in this pre-alpha">
            {caps.data?.asset_import.reason ?? "Isolated validation of untrusted files is not implemented."}
          </Notice>
          <p className="secondary">Imported models, textures and audio are untrusted files. Until they can be inspected and converted in an isolated process, Kiln accepts none, so there is no upload control here.</p>
          <p className="small muted">AI asset generation is also not available: there is no generation provider in local mode.</p>
        </section>
      </div>
      {placing ? <PlaceDialog asset={placing} onClose={() => setPlacing(null)} /> : null}
      <ConfirmDialog open={removing !== null} title={`Remove ${removing?.id ?? ""}?`} confirmLabel="Remove object" busy={busy} onClose={() => setRemoving(null)}
        onConfirm={async () => { if (removing) { await command("entity.delete", { entity_id: removing.id }); setRemoving(null); } }}
        body="If an objective targets this object, the removal is refused and nothing changes. Otherwise it is saved as a new revision you can undo." />
    </div>
  );
}
