"use client";

import { useEffect, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { SEVERITY, STEPS } from "@/lib/newgame";
import type { PresetEntry } from "@/lib/newgame";
import { useNewGame } from "@/components/NewGameProvider";
import { InputHint, PresetCard, keyIgnored } from "@/components/newgame";
import { Button, ConfirmDialog, ErrorState, Icon, Key, Loading, Notice, useSingleKeys, useToast } from "@/components/ui";
import { LaunchStatus, useLaunch } from "@/components/launch";
import { FiringLoader } from "@/components/kiln";

export default function StartPage() {
  const ng = useNewGame();
  const toast = useToast();
  const studio = useLaunch();
  const [removing, setRemoving] = useState<PresetEntry | null>(null);
  const [busy, setBusy] = useState(false);
  const keysOn = useSingleKeys();      // Options, Controls: single-key shortcuts on or off
  const list = ng.presets.data;
  // Ready first, then Preview, and anything that can't be built yet last (the API already sorts the gallery this way).
  const order = (entries: PresetEntry[]) => [...entries].sort((a, b) => SEVERITY[a.check.overall] - SEVERITY[b.check.overall]);
  const saved = list ? order(list.saved) : [];
  const gallery = list ? order(list.gallery) : [];
  // Presets that can be built get full cards; the ones that can't yet share one compact row below them (GD-3).
  const buildable = gallery.filter((entry) => SEVERITY[entry.check.overall] < SEVERITY.coming);
  const notYet = gallery.filter((entry) => SEVERITY[entry.check.overall] >= SEVERITY.coming);
  // Number keys: the blank game is 1, then the cards in the order they are shown, up to 9.
  const keyOf = (presetId: string): number | undefined => {
    const index = [...saved, ...gallery].findIndex((entry) => entry.preset.preset_id === presetId) + 2;
    return keysOn && index >= 2 && index <= 9 ? index : undefined;
  };

  // 1–9 jump to a card; Enter then starts from it. A number alone never starts a game, because starting from a
  // card replaces any choices in progress.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (keyIgnored(e) || e.shiftKey) return;
      const n = Number(e.key);
      if (!Number.isInteger(n) || n < 1 || n > 9) return;
      const card = document.querySelector<HTMLElement>(`[data-card-key="${n}"]`);
      if (!card) return;
      e.preventDefault();
      card.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const remove = async () => {
    if (!removing) return;
    setBusy(true);
    try {
      await api(`/presets/${removing.preset.preset_id}`, { method: "DELETE" });
      toast("success", `Removed “${removing.preset.title ?? "preset"}” from your presets`);
      setRemoving(null);
      ng.presets.reload();
    } catch (err) { toast("error", errorMessage(err)); } finally { setBusy(false); }
  };

  return (
    <div className="stack">
      <div className="stack-sm">
        <h2 id="step-title" tabIndex={-1}>{STEPS[0].heading}</h2>
        <InputHint keys={<>Keyboard: <Key>1</Key>–<Key>9</Key> jump to a card, then <Key>Enter</Key> starts from it.</>}
          keysOff={<>Keyboard: <Key>Tab</Key> moves between the cards and <Key>Enter</Key> starts from one.</>}
          touch="Tap a card to start from it. A dashed card isn't built yet." />
      </div>
      {ng.state.touched ? (
        <Notice kind="info" title="You have choices in progress" action={<Button onClick={() => ng.go("review")}>Review them</Button>}>
          Picking a preset or a blank game replaces them.
        </Notice>
      ) : null}

      <article className="card preset-card blank-card blank-row">
        <div className="card-body blank-row-body">
          <span className="option-icon" aria-hidden="true"><Icon name="add" size={22} /></span>
          <div className="grow">
            <h3><button type="button" className="card-link preset-choose" data-card-key={1} aria-keyshortcuts={keysOn ? "1" : undefined} onClick={ng.startBlank}>Blank game</button></h3>
            <p>Choose everything yourself, one step at a time. Starts at Camera.</p>
          </div>
          {keysOn ? <kbd className="keys-only" aria-hidden="true">1</kbd> : null}
        </div>
      </article>

      {list === null && ng.presets.loading ? <Loading label="Loading presets" lines={3} /> : null}
      {list === null && ng.presets.error ? <ErrorState error={ng.presets.error} onRetry={ng.presets.reload} /> : null}

      {saved.length > 0 ? (
        <section className="stack" aria-labelledby="yours-title">
          <h3 id="yours-title" className="title-s">Yours</h3>
          <div className="grid-wide">
            {saved.map((entry) => (
              <PresetCard key={entry.preset.preset_id} entry={entry} registry={ng.registry} keyIndex={keyOf(entry.preset.preset_id)}
                onChoose={() => ng.applyPreset(entry, "saved")} onRemove={() => setRemoving(entry)} />
            ))}
          </div>
        </section>
      ) : null}

      {list ? (
        <section className="stack" aria-labelledby="gallery-title">
          <div>
            <h3 id="gallery-title" className="title-s">Kiln gallery</h3>
            <p className="small muted" style={{ marginTop: 4 }}>
              A preset fills in every choice and takes you to Review, where you can change any of them.
            </p>
          </div>
          <div className="grid-wide">
            {buildable.map((entry) => (
              <PresetCard key={entry.preset.preset_id} entry={entry} registry={ng.registry} keyIndex={keyOf(entry.preset.preset_id)}
                onChoose={() => ng.applyPreset(entry, "gallery")} />
            ))}
          </div>
          {notYet.length > 0 ? (
            <section className="stack-sm" aria-labelledby="not-yet-title">
              <h4 id="not-yet-title" className="field-label">Not built yet</h4>
              <p className="small muted">Ideas Kiln can't build today. Opening one shows which choices to change.</p>
              <div className="coming-row">
                {notYet.map((entry) => (
                  <PresetCard key={entry.preset.preset_id} entry={entry} registry={ng.registry} keyIndex={keyOf(entry.preset.preset_id)} compact
                    onChoose={() => ng.applyPreset(entry, "gallery")} />
                ))}
              </div>
            </section>
          ) : null}
        </section>
      ) : null}

      <section className="panel stack-sm" aria-labelledby="studio-title">
        <h3 id="studio-title" className="title-s">Prefer the desktop app?</h3>
        <p className="small secondary">Kiln Studio has the same steps, options and presets. A game you start there appears in Projects here.</p>
        <div><Button icon="external" loading={studio.starting} disabled={studio.active} onClick={() => void studio.start("/studio/new-game")}>Open New game in Kiln Studio</Button></div>
        {studio.error ? <LaunchStatus state={studio} /> : null}
        {!studio.error && studio.launch?.state === "starting" ? <FiringLoader size="small" stage="firing" title="Opening Kiln Studio" /> : null}
        {!studio.error && studio.launch?.state === "running" ? (
          <div className="row"><FiringLoader size="small" stage="ready" title="New game is open in the Kiln Studio window" /><Button icon="stop" onClick={() => void studio.stop()}>Close it</Button></div>
        ) : null}
        {!studio.error && studio.launch && (studio.launch.state === "failed" || studio.launch.state === "rejected") ? <Notice kind="error" title="Kiln Studio stopped unexpectedly">{studio.launch.message}</Notice> : null}
      </section>

      <ConfirmDialog open={removing !== null} danger busy={busy} title={`Remove “${removing?.preset.title ?? ""}”?`} confirmLabel="Remove preset"
        onClose={() => setRemoving(null)} onConfirm={remove}
        body="The saved preset is removed from this computer. Games already made from it are not affected." />
    </div>
  );
}
