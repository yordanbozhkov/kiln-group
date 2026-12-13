"use client";

import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { formatBytes, titleCase } from "@/lib/format";
import type { DiagnosticsReport } from "@/lib/types";
import { Badge, Button, ConfirmDialog, ErrorState, Loading, Notice, useLoad, useToast } from "@/components/ui";

interface SettingsResponse { settings: Record<string, string>; options?: Record<string, string[]> }
const LABELS: Record<string, { label: string; hint: string; values: Record<string, string> }> = {
  reduced_motion: { label: "Reduced motion", hint: "Turns off interface transitions in this web app.", values: { system: "Follow system setting", on: "Always reduce motion", off: "Allow motion" } },
  graphics_quality: { label: "Graphics quality", hint: "Applied the next time a game or playtest starts.", values: { low: "Low (no shadows or anti-aliasing)", balanced: "Balanced (shadows, 2x anti-aliasing)", high: "High (longer shadows, 4x anti-aliasing, ambient occlusion)" } },
  window_mode: { label: "Game window", hint: "How the native player opens.", values: { windowed: "Windowed", fullscreen: "Fullscreen" } },
};

export default function SettingsPage() {
  const toast = useToast();
  const loaded = useLoad<SettingsResponse>("settings", (signal) => api("/settings", { signal }));
  const diagnostics = useLoad<DiagnosticsReport>("diagnostics", (signal) => api("/diagnostics", { signal }));
  const [confirmReset, setConfirmReset] = useState(false);
  const [busy, setBusy] = useState(false);

  const applyMotion = (value: string) => {
    window.localStorage.setItem("quanta.reduced_motion", value);
    window.dispatchEvent(new CustomEvent("quanta:motion", { detail: value }));
  };
  const change = async (key: string, value: string) => {
    try {
      const next = await api<SettingsResponse>("/settings", { method: "PUT", body: { [key]: value } });
      loaded.setData({ settings: next.settings, options: loaded.data?.options });
      if (key === "reduced_motion") applyMotion(value);
      toast("success", `${LABELS[key]?.label ?? key} saved`);
    } catch (err) { toast("error", errorMessage(err)); }
  };
  const reset = async () => {
    setBusy(true);
    try {
      const next = await api<SettingsResponse>("/settings", { method: "DELETE" });
      loaded.setData({ settings: next.settings, options: loaded.data?.options });
      applyMotion(next.settings.reduced_motion);
      toast("success", "Preferences reset to defaults");
      setConfirmReset(false);
    } catch (err) { toast("error", errorMessage(err)); } finally { setBusy(false); }
  };
  const d = diagnostics.data;
  return (
    <div className="stack-lg">
      <div className="page-head"><div><h1>Settings</h1><p>Preferences are stored in the local Kiln database on this computer.</p></div></div>
      <section className="panel stack" aria-labelledby="prefs-title">
        <div className="panel-head"><h2 id="prefs-title">Preferences</h2><Button variant="ghost" onClick={() => setConfirmReset(true)}>Reset to defaults</Button></div>
        {loaded.data === null && loaded.loading ? <Loading label="Loading settings" /> : null}
        {loaded.data === null && loaded.error ? <ErrorState error={loaded.error} onRetry={loaded.reload} /> : null}
        {loaded.data ? (
          <div className="form-grid">
            {Object.entries(loaded.data.options ?? {}).map(([key, values]) => (
              <div className="field" key={key}>
                <label htmlFor={`setting-${key}`}>{LABELS[key]?.label ?? titleCase(key)}</label>
                <select id={`setting-${key}`} className="select" value={loaded.data?.settings[key]} aria-describedby={`setting-${key}-hint`} onChange={(e) => change(key, e.target.value)}>
                  {values.map((v) => <option key={v} value={v}>{LABELS[key]?.values[v] ?? titleCase(v)}</option>)}
                </select>
                <span className="hint" id={`setting-${key}-hint`}>{LABELS[key]?.hint}</span>
              </div>
            ))}
          </div>
        ) : null}
        <p className="small muted">Audio volume and key rebinding are not implemented in this pre-alpha, so there are no controls for them.</p>
      </section>

      <section className="panel stack" aria-labelledby="diag-title">
        <div className="panel-head"><h2 id="diag-title">Local data and diagnostics</h2><Button variant="ghost" icon="refresh" onClick={diagnostics.reload}>Refresh</Button></div>
        {d === null && diagnostics.loading ? <Loading label="Loading diagnostics" /> : null}
        {d === null && diagnostics.error ? <ErrorState error={diagnostics.error} onRetry={diagnostics.reload} /> : null}
        {d ? (
          <>
            {!d.runtime_available ? <Notice kind="warning" title="The native runtime is not installed">Run <code>scripts/setup.ps1</code> to install the pinned Godot runtime. Until then games can be compiled but not played or runtime-checked.</Notice> : null}
            <dl className="kv">
              <dt>Native runtime</dt><dd>{d.runtime_available ? <Badge kind="success">Installed</Badge> : <Badge kind="warning">Not installed</Badge>} version {d.runtime_version}</dd>
              <dt>Runtime window</dt><dd>{d.active_runtime_window ? "A game or editor window is open" : "None open"}</dd>
              <dt>Interpretation provider</dt><dd>{d.provider.label} {d.provider.ai ? <Badge kind="info">AI</Badge> : <Badge>Not AI</Badge>}<div className="small muted">{d.provider.ai ? "Descriptions are sent to Anthropic. Usage is billed to the account that owns the credential." : "Keyword and template matching on this computer. No cost."}</div></dd>
              <dt>Hosted AI (optional)</dt><dd>{d.hosted_ai.available ? <Badge kind="success">On</Badge> : <Badge>Off</Badge>} <span className="small muted">{d.hosted_ai.reason}{d.hosted_ai.available ? ` ${d.hosted_ai.calls_today} of ${d.hosted_ai.daily_limit} interpretations used today.` : ""}</span></dd>
              <dt>Network</dt><dd>{titleCase(d.network)}</dd>
              <dt>Telemetry</dt><dd>{titleCase(d.telemetry)}</dd>
              <dt>Database schema</dt><dd>Version {d.database_schema}</dd>
              <dt>Projects</dt><dd>{d.counts.projects}</dd>
              <dt>Releases</dt><dd>{d.counts.releases} built, {d.counts.listed_releases} published locally</dd>
              <dt>Build jobs</dt><dd>{d.counts.jobs}</dd>
              <dt>Library entries</dt><dd>{d.counts.library}</dd>
            </dl>
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Local storage table">
              <table className="table">
                <caption className="sr-only">Local storage by folder</caption>
                <thead><tr><th scope="col">Folder (.quanta/)</th><th scope="col">Files</th><th scope="col">Size</th></tr></thead>
                <tbody>{Object.entries(d.storage).map(([name, s]) => <tr key={name}><td className="mono">{name}</td><td>{s.files}</td><td>{formatBytes(s.bytes)}</td></tr>)}</tbody>
              </table>
            </div>
            <p className="small muted">To remove all local data, stop Kiln and delete the <code>.quanta</code> folder in the repository. There is no in-app delete-everything button.</p>
          </>
        ) : null}
      </section>
      <ConfirmDialog open={confirmReset} title="Reset preferences?" confirmLabel="Reset preferences" busy={busy} onClose={() => setConfirmReset(false)} onConfirm={reset}
        body="Reduced motion, graphics quality and game window go back to their defaults. Projects, releases and saves are not affected." />
    </div>
  );
}
