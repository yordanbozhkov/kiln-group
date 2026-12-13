"use client";

import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { SEVERITY, STEPS } from "@/lib/newgame";
import type { PresetEntry } from "@/lib/newgame";
import { useNewGame } from "@/components/NewGameProvider";
import { PresetCard } from "@/components/newgame";
import { Button, ConfirmDialog, ErrorState, Icon, Key, Loading, Notice, useToast } from "@/components/ui";
import { LaunchStatus, useLaunch } from "@/components/launch";
import { FiringLoader } from "@/components/kiln";

export default function StartPage() {
  const ng = useNewGame();
  const toast = useToast();
  const studio = useLaunch();
  const [removing, setRemoving] = useState<PresetEntry | null>(null);
  const [busy, setBusy] = useState(false);
  const list = ng.presets.data;
  // Ready first, then Preview, and anything that can't be built yet last (the API already sorts the gallery this way).
  const order = (entries: PresetEntry[]) => [...entries].sort((a, b) => SEVERITY[a.check.overall] - SEVERITY[b.check.overall]);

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
    <div className="stack-lg">
      <h2 id="start-title">{STEPS[0].heading}</h2>
      {ng.state.touched ? (
        <Notice kind="info" title="You have choices in progress" action={<Button onClick={() => ng.go("review")}>Review them</Button>}>
          Picking a preset or a blank game replaces them.
        </Notice>
      ) : null}
      <div className="grid-wide" aria-labelledby="start-title">
        <article className="card preset-card blank-card">
          <div className="card-media blank-media" aria-hidden="true"><Icon name="add" size={40} /></div>
          <div className="card-body">
            <h3><button type="button" className="card-link preset-choose" onClick={ng.startBlank}>Blank game</button></h3>
            <p>Choose everything yourself</p>
            <span className="small muted">Starts at Camera. <Key>1</Key>–<Key>9</Key> pick a card on each step.</span>
          </div>
        </article>
      </div>

      {list === null && ng.presets.loading ? <Loading label="Loading presets" lines={3} /> : null}
      {list === null && ng.presets.error ? <ErrorState error={ng.presets.error} onRetry={ng.presets.reload} /> : null}

      {list && list.saved.length > 0 ? (
        <section className="stack" aria-labelledby="yours-title">
          <h3 id="yours-title" className="title-s">Yours</h3>
          <div className="grid-wide">
            {order(list.saved).map((entry) => (
              <PresetCard key={entry.preset.preset_id} entry={entry} registry={ng.registry} onChoose={() => ng.applyPreset(entry, "saved")} onRemove={() => setRemoving(entry)} />
            ))}
          </div>
        </section>
      ) : null}

      {list ? (
        <section className="stack" aria-labelledby="gallery-title">
          <div>
            <h3 id="gallery-title" className="title-s">Kiln gallery</h3>
            <p className="small muted" style={{ marginTop: 4 }}>A preset fills in every choice and takes you to Review. You can change any of them there.</p>
          </div>
          <div className="grid-wide">
            {order(list.gallery).map((entry) => (
              <PresetCard key={entry.preset.preset_id} entry={entry} registry={ng.registry} onChoose={() => ng.applyPreset(entry, "gallery")} />
            ))}
          </div>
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
