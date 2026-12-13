"use client";

import { api } from "@/lib/api";
import { titleCase } from "@/lib/format";
import type { Capabilities } from "@/lib/types";
import { ErrorState, Loading, SupportBadge, useLoad } from "@/components/ui";

export default function DocsPage() {
  const caps = useLoad<Capabilities>("docs-caps", (signal) => api("/capabilities", { signal }));
  const c = caps.data;
  return (
    <div className="stack-lg">
      <div className="page-head"><div><h1>Docs</h1><p>What this pre-alpha can do, generated from the running system&apos;s own capability list, plus controls, setup and known limitations.</p></div></div>
      {c === null && caps.loading ? <Loading label="Loading capabilities" lines={6} /> : null}
      {c === null && caps.error ? <ErrorState error={caps.error} onRetry={caps.reload} /> : null}
      <div className="prose" style={{ maxWidth: "none" }}>
        <h2>Supported game ideas</h2>
        <p>Descriptions are matched against the keyword lists below by the <strong>{c?.provider.label ?? "deterministic development provider"}</strong>. It is not an AI model: it recognises these words and nothing else. If nothing matches, you are asked to choose a template.</p>
        {c ? (
          <div className="grid">
            {(["biome", "genre", "lighting", "modifiers"] as const).map((group) => (
              <div key={group} className="panel stack-sm" style={{ padding: 16 }}>
                <h3 style={{ marginTop: 0 }}>{group === "genre" ? "Game type" : titleCase(group)}</h3>
                <dl className="kv" style={{ gridTemplateColumns: "minmax(90px, auto) 1fr" }}>
                  {Object.entries(c.intents[group]).map(([value, words]) => (
                    <div key={value} style={{ display: "contents" }}><dt>{titleCase(value)}</dt><dd className="small">{words.join(", ")}</dd></div>
                  ))}
                </dl>
              </div>
            ))}
          </div>
        ) : null}

        <h2>Gameplay modules</h2>
        {c ? (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Gameplay modules table">
            <table className="table">
              <thead><tr><th scope="col">Module</th><th scope="col">Status</th><th scope="col">What it does</th><th scope="col">Requires</th></tr></thead>
              <tbody>{c.modules.map((m) => (
                <tr key={m.id}><td>{titleCase(m.id)}</td><td><SupportBadge support={m.support} /></td><td>{m.description}</td>
                  <td className="small">{m.dependencies.map((d) => titleCase(d.id)).join(", ") || "Nothing"}</td></tr>
              ))}</tbody>
            </table>
          </div>
        ) : null}

        <h2>Not supported yet</h2>
        <p>These are recognised in a description so you can be told plainly that they will be left out.</p>
        {c ? <ul>{c.unsupported.map((u) => <li key={u.message}>{u.message} <span className="small muted">(recognised words: {u.terms.join(", ")})</span></li>)}</ul> : null}

        <h2>Kiln Director edit instructions</h2>
        <p>Inside a project, the Kiln Director turns these instructions into typed changes that you approve or decline:</p>
        {c ? <ul className="mono small">{c.edit_commands.map((e) => <li key={e}>{e}</li>)}</ul> : null}

        <h2>Player controls</h2>
        <ul>
          <li><kbd>W</kbd> <kbd>A</kbd> <kbd>S</kbd> <kbd>D</kbd> move, mouse to look</li>
          <li><kbd>Shift</kbd> sprint, <kbd>Space</kbd> jump, <kbd>Ctrl</kbd> crouch</li>
          <li><kbd>E</kbd> interact: gather a resource, open a container</li>
          <li><kbd>Tab</kbd> inventory and crafting (when the game has an inventory)</li>
          <li>Left mouse button: melee attack (when the game has combat)</li>
          <li><kbd>F5</kbd> save, <kbd>Esc</kbd> pause, save and quit</li>
        </ul>

        <h2>Native editor controls</h2>
        <ul>
          <li>Hold right mouse button and use <kbd>W</kbd> <kbd>A</kbd> <kbd>S</kbd> <kbd>D</kbd> <kbd>Q</kbd> <kbd>E</kbd> to fly; scroll to change speed</li>
          <li>Left click selects an object in the viewport or hierarchy; <kbd>F</kbd> focuses it</li>
          <li><kbd>W</kbd> move, <kbd>E</kbd> rotate, <kbd>R</kbd> scale (when not flying); drag to preview, release to commit</li>
          <li><kbd>Ctrl</kbd>+<kbd>Z</kbd> undo, <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd> redo, <kbd>Esc</kbd> cancel a drag, <kbd>Delete</kbd> remove the selection</li>
        </ul>

        <h2>Setup</h2>
        <ul>
          <li><code>scripts/setup.ps1</code> installs the pinned toolchain into the repository and seeds the showcase games.</li>
          <li><code>scripts/dev.ps1</code> starts the local API and this web app; <code>scripts/stop.ps1</code> stops them.</li>
          <li><code>scripts/test.ps1</code> runs every automated check and writes the results to <code>artifacts/evidence/</code>.</li>
        </ul>

        <h2>Known limitations</h2>
        <ul>
          <li>Single-player and offline only. {c ? `Maximum players: ${c.limits.max_players}.` : ""} There is no multiplayer, account system, billing or public publishing.</li>
          <li>Worlds are {c ? c.limits.world_sizes_m.join(" m or ") : "256 or 512"} m across, in three biomes, built from simple original low-polygon shapes. There are no textures, animation or audio.</li>
          <li>Natural-language understanding is keyword matching against the lists on this page. No AI model is used.</li>
          <li>External asset import is disabled: {c?.asset_import.reason ?? "isolated validation of untrusted files is not implemented."}</li>
          <li>Hostile characters are one experimental sentry drone with straight-line movement. Survival needs and construction are planned modules.</li>
          <li>The native editor supports selecting, moving, rotating, scaling, adding and deleting objects with undo and redo. Terrain sculpting is not available.</li>
        </ul>
        <p className="small muted">Building Kiln itself? The <a className="link" href="/docs/components">component preview</a> shows every game-style component in each state, on sample data.</p>
      </div>
    </div>
  );
}
