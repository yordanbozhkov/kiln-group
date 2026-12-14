"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent, ReactNode } from "react";
import { api } from "@/lib/api";
import { formatBytes, titleCase } from "@/lib/format";
import { SOUND_SET_READY, soundMutedBy } from "@/lib/sound";
import type { DiagnosticsReport, Health, KilnSettings } from "@/lib/types";
import { LoadFailed } from "@/components/game-ui";
import { SHORTCUT_ACTIONS, SHORTCUT_DEFAULTS, SHORTCUT_RESERVED, keyLabel, usePrefs } from "@/components/Prefs";
import type { ShortcutAction } from "@/components/Prefs";
import { Badge, Button, ConfirmDialog, ErrorState, Icon, Key, Loading, Notice, useLoad, usePageTitle, useToast } from "@/components/ui";

const TABS = [
  { id: "video", label: "Video", icon: "show" },
  { id: "audio", label: "Audio", icon: "sound" },
  { id: "controls", label: "Controls", icon: "controls" },
  { id: "account", label: "Account", icon: "player-card" },
  { id: "storage", label: "Storage and data", icon: "layers" },
] as const;
type TabId = typeof TABS[number]["id"];
const CHOICES: Record<string, { label: string; hint: string; values: Record<string, string> }> = {
  reduced_motion: { label: "Reduced motion", hint: "Turns off interface transitions in this web app. Interface sounds follow it.", values: { system: "Follow system setting", on: "Always reduce motion", off: "Allow motion" } },
  graphics_quality: { label: "Graphics quality", hint: "Applied the next time a game or playtest starts.", values: { low: "Low (no shadows or anti-aliasing)", balanced: "Balanced (shadows, 2x anti-aliasing)", high: "High (longer shadows, 4x anti-aliasing)" } },
  window_mode: { label: "Game window", hint: "How the native player opens.", values: { windowed: "Windowed", fullscreen: "Fullscreen" } },
};

/** One labelled setting. The "Saved" tick appears beside the control that changed and is announced once. */
function Row({ id, label, hint, saved, group = false, children }: { id: string; label: string; hint?: ReactNode; saved: boolean; group?: boolean; children: ReactNode }) {
  return (
    <div className="option-row">
      <div>
        {group ? <span id={`${id}-label`} className="option-label">{label}</span> : <label htmlFor={id} className="option-label">{label}</label>}
        {hint ? <div className="hint" id={`${id}-hint`}>{hint}</div> : null}
      </div>
      <div className="stack-sm">
        {children}
        <span className="saved-tick" role="status" data-testid={`saved-${id}`}>{saved ? <><Icon name="check" size={12} />Saved</> : null}</span>
      </div>
    </div>
  );
}

export default function OptionsPage() {
  const prefs = usePrefs();
  const toast = useToast();
  const settings = prefs.settings;
  const [tab, setTab] = useState<TabId>("video");
  const [saved, setSaved] = useState<string | null>(null);
  const [problem, setProblem] = useState<{ key: string; message: string } | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState<ShortcutAction | null>(null);
  const [volume, setVolume] = useState<number | null>(null);
  const [name, setName] = useState<string | null>(null);
  const timer = useRef<number | null>(null);
  const diagnostics = useLoad<DiagnosticsReport>(tab === "storage" ? "diagnostics" : null, (signal) => api("/diagnostics", { signal }));
  // Which build this is: the version and commit the local service reports about itself.
  const health = useLoad<Health>("health", (signal) => api("/health", { signal }));
  usePageTitle(`${TABS.find((t) => t.id === tab)?.label ?? "Options"} · Options`);

  useEffect(() => {
    const fromHash = () => { const id = window.location.hash.slice(1); if (TABS.some((t) => t.id === id)) setTab(id as TabId); };
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, []);

  const change = useCallback(async (key: string, patch: Partial<KilnSettings>) => {
    const error = await prefs.save(patch);
    if (error) { setProblem({ key, message: error }); setSaved(null); return false; }
    setProblem(null); setSaved(key);
    if (key === "display_name") window.dispatchEvent(new Event("kiln:progress"));      // the header chip and the profile show the new name
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setSaved(null), 2500);
    return true;
  }, [prefs]);

  // Rebinding: after "Change", the next key pressed becomes the shortcut. Esc cancels. Tab is left alone, so the
  // keyboard can always leave the button, and leaving it (by Tab or a click elsewhere) cancels.
  useEffect(() => {
    if (!listening || !settings) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Tab") return;
      e.preventDefault(); e.stopPropagation();
      if (e.key === "Escape") { setListening(null); return; }
      if (["Shift", "Control", "Alt", "Meta"].includes(e.key)) return;
      const key = e.key.toLowerCase();
      setListening(null);
      if (key.length !== 1 || e.ctrlKey || e.metaKey || e.altKey) { setProblem({ key: `bind-${listening}`, message: "Use one letter, digit or punctuation key. Combinations with Ctrl or Alt cannot be saved yet. To stop single keys from firing, turn single-key shortcuts off above." }); return; }
      if (SHORTCUT_RESERVED.includes(key)) { setProblem({ key: `bind-${listening}`, message: `${key} opens studios and picks cards, so it can't be rebound. Choose another key.` }); return; }
      const clash = SHORTCUT_ACTIONS.find((a) => a.id !== listening && prefs.rebindable(a.id) && prefs.keyFor(a.id) === key);
      if (clash) { setProblem({ key: `bind-${listening}`, message: `${keyLabel(key)} is already used for “${clash.label}”. Choose another key, or change that one first.` }); return; }
      const next = { ...settings.shortcuts, [listening]: key };
      if (SHORTCUT_DEFAULTS[listening] === key) delete next[listening];
      void change(`bind-${listening}`, { shortcuts: next });
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [change, listening, prefs, settings]);

  const reset = async () => {
    setBusy(true);
    const error = await prefs.reset();
    setBusy(false);
    if (error) { toast("error", error); return; }
    setVolume(null); setName(null); setConfirmReset(false);
    toast("success", "Every option is back to its default.", { title: "Options reset" });
  };
  const tabKey = (e: ReactKeyboardEvent) => {
    const at = TABS.findIndex((t) => t.id === tab);
    const next = e.key === "ArrowDown" || e.key === "ArrowRight" ? (at + 1) % TABS.length : e.key === "ArrowUp" || e.key === "ArrowLeft" ? (at - 1 + TABS.length) % TABS.length
      : e.key === "Home" ? 0 : e.key === "End" ? TABS.length - 1 : -1;
    if (next < 0) return;
    e.preventDefault();
    setTab(TABS[next].id);
    document.getElementById(`options-tab-${TABS[next].id}`)?.focus();
  };
  const error = (key: string) => problem?.key === key ? <span className="small" role="alert" style={{ color: "var(--rose)" }}>{problem.message}</span> : null;
  const select = (key: "reduced_motion" | "graphics_quality" | "window_mode") => settings ? (
    <Row id={`setting-${key}`} label={CHOICES[key].label} hint={CHOICES[key].hint} saved={saved === key}>
      <select id={`setting-${key}`} className="select" value={settings[key]} aria-describedby={`setting-${key}-hint`}
        onChange={(e) => void change(key, { [key]: e.target.value } as Partial<KilnSettings>)}>
        {Object.entries(CHOICES[key].values).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
      </select>
      {error(key)}
    </Row>
  ) : null;
  const muted = soundMutedBy();
  const d = diagnostics.data;

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div><h1>Options</h1><p>Each change applies straight away and is saved in the local Kiln database on this computer.</p></div>
        <Button variant="ghost" onClick={() => setConfirmReset(true)}>Reset to defaults</Button>
      </div>
      {settings === null && prefs.loading ? <Loading label="Loading options" /> : null}
      {settings === null && prefs.error ? <LoadFailed error={prefs.error} onRetry={prefs.reload} what="your options" /> : null}
      {settings ? (
        <div className="options">
          <div className="options-tabs" role="tablist" aria-label="Options" aria-orientation="vertical">
            {TABS.map((t) => (
              <button key={t.id} id={`options-tab-${t.id}`} type="button" role="tab" className="options-tab" aria-selected={tab === t.id} aria-controls="options-panel"
                tabIndex={tab === t.id ? 0 : -1} onClick={() => { setTab(t.id); window.history.replaceState(null, "", `#${t.id}`); }} onKeyDown={tabKey}>
                <Icon name={t.icon} />{t.label}
              </button>
            ))}
          </div>
          <section id="options-panel" role="tabpanel" aria-labelledby={`options-tab-${tab}`} className="panel" tabIndex={0}>
            {tab === "video" ? (
              <>
                <h2 className="title-s">Video</h2>
                <Row group id="setting-density" label="Density" hint="Compact fits more on screen by tightening spacing. Contrast and focus rings stay the same." saved={saved === "density"}>
                  <div className="segmented" role="group" aria-labelledby="setting-density-label" aria-describedby="setting-density-hint">
                    {(["comfortable", "compact"] as const).map((v) => (
                      <button key={v} type="button" aria-pressed={settings.density === v} onClick={() => void change("density", { density: v })}>{titleCase(v)}</button>
                    ))}
                  </div>
                </Row>
                {select("reduced_motion")}
                {select("graphics_quality")}
                {select("window_mode")}
              </>
            ) : null}
            {tab === "audio" ? (
              <>
                <h2 className="title-s">Audio</h2>
                <Notice kind="info" title={SOUND_SET_READY ? "Interface sounds" : "Kiln is silent for now"}>
                  {SOUND_SET_READY ? "Interface sounds play for presses, confirmations and builds." : "The sound set doesn't exist yet, so nothing plays. These options are saved and apply the day it ships."} Games made in this pre-alpha have no audio either.
                </Notice>
                <Row group id="setting-ui_sounds" label="Interface sounds" hint="Hover, press, confirm, error, level up, and the start and end of a build." saved={saved === "ui_sounds"}>
                  <div className="segmented" role="group" aria-labelledby="setting-ui_sounds-label" aria-describedby="setting-ui_sounds-hint">
                    {(["on", "off"] as const).map((v) => (
                      <button key={v} type="button" aria-pressed={settings.ui_sounds === v} onClick={() => void change("ui_sounds", { ui_sounds: v })}>{titleCase(v)}</button>
                    ))}
                  </div>
                </Row>
                <Row id="setting-ui_volume" label="Volume" hint="For interface sounds. The default is 40%." saved={saved === "ui_volume"}>
                  <div className="row-tight" style={{ flexWrap: "nowrap" }}>
                    <input id="setting-ui_volume" className="range" type="range" min={0} max={100} step={5} value={volume ?? settings.ui_volume} aria-describedby="setting-ui_volume-hint"
                      aria-valuetext={`${volume ?? settings.ui_volume}%`} disabled={settings.ui_sounds === "off"}
                      onChange={(e) => setVolume(Number(e.target.value))}
                      onPointerUp={() => { if (volume !== null && volume !== settings.ui_volume) void change("ui_volume", { ui_volume: volume }); }}
                      onKeyUp={() => { if (volume !== null && volume !== settings.ui_volume) void change("ui_volume", { ui_volume: volume }); }}
                      onBlur={() => { if (volume !== null && volume !== settings.ui_volume) void change("ui_volume", { ui_volume: volume }); }} />
                    <span className="mono" style={{ minWidth: 44, textAlign: "right" }}>{volume ?? settings.ui_volume}%</span>
                  </div>
                  {error("ui_volume")}
                </Row>
                <p className="small muted" data-testid="sound-status">
                  Right now the sound hooks are {muted === null ? "on" : muted === "setting" ? "off: interface sounds are turned off" : muted === "volume" ? "off: the volume is 0" : "off: motion is reduced, and sounds follow that setting"}.
                </p>
              </>
            ) : null}
            {tab === "controls" ? (
              <>
                <div className="spread"><h2 className="title-s">Controls</h2>
                  <Button variant="ghost" disabled={Object.keys(settings.shortcuts).length === 0} onClick={() => void change("shortcuts-all", { shortcuts: {} })}>Reset to default</Button></div>
                <span className="saved-tick" role="status">{saved === "shortcuts-all" ? <><Icon name="check" size={12} />Saved</> : null}</span>
                <Row group id="setting-single_keys" label="Single-key shortcuts" saved={saved === "single_keys"}
                  hint="Off means no single letter, digit or symbol does anything in Kiln: the keys in the list below, 1 to 6 and E. Tab, Enter, Esc, the arrow keys, F6 and Ctrl+Z keep working. This choice is kept in this browser.">
                  <div className="segmented" role="group" aria-labelledby="setting-single_keys-label" aria-describedby="setting-single_keys-hint">
                    {([true, false] as const).map((on) => (
                      <button key={String(on)} type="button" aria-pressed={prefs.singleKeys === on}
                        onClick={() => { prefs.setSingleKeys(on); setProblem(null); setSaved("single_keys"); if (timer.current !== null) window.clearTimeout(timer.current); timer.current = window.setTimeout(() => setSaved(null), 2500); }}>
                        {on ? "On" : "Off"}</button>
                    ))}
                  </div>
                </Row>
                <p className="small muted">Choose Change, then press the key you want. Esc cancels, and so does moving away with Tab. Single-key shortcuts never fire while you are typing in a field, while a dialog, a menu or Kiln Director is open, or with Ctrl, Alt or the Windows key held.</p>
                {SHORTCUT_ACTIONS.filter((a) => prefs.rebindable(a.id)).map((a) => {
                  const key = prefs.keyFor(a.id);
                  const changed = key !== SHORTCUT_DEFAULTS[a.id];
                  return (
                    <Row group key={a.id} id={`bind-${a.id}`} label={a.label} hint={a.where} saved={saved === `bind-${a.id}`}>
                      <div className="bind" role="group" aria-labelledby={`bind-${a.id}-label`}>
                        <Key large>{keyLabel(key)}</Key>
                        <Button data-listening={listening === a.id} aria-label={listening === a.id ? `Press a key for ${a.label}. Esc cancels.` : `Change the key for ${a.label}, now ${keyLabel(key)}`}
                          onBlur={() => { if (listening === a.id) setListening(null); }}
                          onClick={() => { setProblem(null); setListening(listening === a.id ? null : a.id); }}>
                          {listening === a.id ? "Press a key…" : "Change"}</Button>
                        {changed ? <Button variant="ghost" aria-label={`Reset ${a.label} to ${keyLabel(SHORTCUT_DEFAULTS[a.id])}`}
                          onClick={() => { const next = { ...settings.shortcuts }; delete next[a.id]; void change(`bind-${a.id}`, { shortcuts: next }); }}>Reset</Button> : null}
                      </div>
                      {error(`bind-${a.id}`)}
                    </Row>
                  );
                })}
                <h3 className="label-display" style={{ marginTop: 16 }}>Fixed shortcuts</h3>
                <div className="shortcut-list">
                  {SHORTCUT_ACTIONS.filter((a) => !prefs.rebindable(a.id)).map((a) => {
                    const key = prefs.keyFor(a.id);
                    return [
                      <span className="keys" key={`${a.id}-key`}>{key ? <Key>{keyLabel(key)}</Key> : <span className="small muted">No key</span>}</span>,
                      <span key={`${a.id}-what`}>{a.label}. {a.where}{key ? "" : `. Its key, ${keyLabel(SHORTCUT_DEFAULTS[a.id])}, is in use for a shortcut above`}</span>,
                    ];
                  })}
                  <span className="keys"><Key>1</Key>–<Key>6</Key></span><span>Open a studio, in a project. In New game, number keys pick a card</span>
                  <span className="keys"><Key>E</Key></span><span>Place the selected asset, in Asset Studio</span>
                  <span className="keys"><Key>Enter</Key></span><span>Fire it, in the prompt console and on Review</span>
                  <span className="keys"><Key>Esc</Key></span><span>Close a dialog, a menu or Kiln Director</span>
                  <span className="keys"><Key>Ctrl</Key>+<Key>Z</Key></span><span>Undo the last change to a project. <Key>Ctrl</Key>+<Key>Shift</Key>+<Key>Z</Key> redoes it</span>
                  <span className="keys"><Key>F6</Key></span><span>Go to the newest notification on screen</span>
                </div>
                <p className="small muted">The keys for Continue, Fire it and Publish cannot be changed yet. Each gives way if you bind its key to a shortcut above.</p>
                <p className="small muted">Movement and action keys inside a game are set by the runtime and can&apos;t be changed in this pre-alpha.</p>
              </>
            ) : null}
            {tab === "account" ? (
              <>
                <h2 className="title-s">Account</h2>
                <Notice kind="info" title="There is no account">Kiln runs only on this computer. Nothing is signed in, synced or sent, so there is no password or email here.</Notice>
                <Row id="setting-display_name" label="Builder name" hint="Shown on your builder card. Up to 40 characters. Leave it empty to show “Local builder”." saved={saved === "display_name"}>
                  <input id="setting-display_name" className="input" maxLength={40} value={name ?? settings.display_name} aria-describedby="setting-display_name-hint" autoComplete="off"
                    onChange={(e) => setName(e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }}
                    onBlur={() => { const next = (name ?? settings.display_name).trim(); setName(null); if (next !== settings.display_name) void change("display_name", { display_name: next }); }} />
                  {error("display_name")}
                </Row>
                <p className="small muted">Your level, badges and counts are on the <Link className="link" href="/profile">builder profile</Link>.</p>
              </>
            ) : null}
            {tab === "storage" ? (
              <>
                <div className="spread"><h2 className="title-s">Storage and data</h2><Button variant="ghost" icon="refresh" onClick={diagnostics.reload}>Refresh</Button></div>
                {d === null && diagnostics.loading ? <Loading label="Loading diagnostics" /> : null}
                {d === null && diagnostics.error ? <ErrorState error={diagnostics.error} onRetry={diagnostics.reload} /> : null}
                {d ? (
                  <div className="stack" style={{ marginTop: 12 }}>
                    {!d.runtime_available ? <Notice kind="warning" title="The native runtime is not installed">Run <code>scripts/setup.ps1</code> to install the pinned Godot runtime. Until then games can be compiled but not played or runtime-checked.</Notice> : null}
                    <dl className="kv">
                      <dt>Native runtime</dt><dd>{d.runtime_available ? <Badge kind="success">Installed</Badge> : <Badge kind="warning">Not installed</Badge>} version {d.runtime_version}</dd>
                      <dt>Runtime window</dt><dd>{d.active_runtime_window ? "A game or editor window is open" : "None open"}</dd>
                      <dt>Interpretation provider</dt><dd>{d.provider.label} {d.provider.ai ? <Badge kind="info">AI</Badge> : <Badge>Not AI</Badge>}<div className="small muted">{d.provider.ai ? "Descriptions are sent to Anthropic. Usage is billed to the account that owns the key on this computer." : d.provider.note}</div></dd>
                      <dt>Hosted AI (optional)</dt><dd>{d.hosted_ai.available ? <Badge kind="success">On</Badge> : <Badge>Off</Badge>} <span className="small muted">{d.hosted_ai.reason}{d.hosted_ai.available ? ` ${d.hosted_ai.calls_today} of ${d.hosted_ai.daily_limit} requests used today.` : ""}</span></dd>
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
                        <thead><tr><th scope="col">Folder (in the data folder)</th><th scope="col">Files</th><th scope="col">Size</th></tr></thead>
                        <tbody>{Object.entries(d.storage).map(([folder, s]) => <tr key={folder}><td className="mono">{folder}</td><td>{s.files}</td><td>{formatBytes(s.bytes)}</td></tr>)}</tbody>
                      </table>
                    </div>
                    <p className="small muted">New game notes and builder progress are in the same local database; the notes can be cleared on the <Link className="link" href="/usage">Usage</Link> page.
                      To remove all local data, stop Kiln and delete the data folder. The Start Kiln window names it on its “Data” line: a new install uses <code>%LOCALAPPDATA%\Kiln</code>, and an older one may use <code>.quanta</code> in the Kiln folder. There is no in-app delete-everything button.</p>
                  </div>
                ) : null}
              </>
            ) : null}
          </section>
        </div>
      ) : null}
      <section className="about-build" aria-labelledby="about-build-title">
        <h2 id="about-build-title" className="label-display">About this build</h2>
        {health.data?.version
          ? <p className="mono about-build-line" data-testid="build-identity">Version {health.data.version}{health.data.commit ? ` (commit ${health.data.commit})` : ""}</p>
          : health.loading ? <p className="small muted">Reading the version…</p>
          : <p className="small muted">The version could not be read{health.error ? " because Kiln’s local service did not answer. Check that Kiln is still running, then reload this page" : ""}.</p>}
      </section>
      <ConfirmDialog open={confirmReset} title="Reset every option?" confirmLabel="Reset options" busy={busy} onClose={() => setConfirmReset(false)} onConfirm={reset}
        body="Density, motion, graphics, game window, sounds, volume, shortcuts (single-key shortcuts go back to on) and your builder name go back to their defaults. Projects, releases, saves and progress are not affected." />
    </div>
  );
}
