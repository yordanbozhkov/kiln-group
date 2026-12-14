"use client";

import Link from "next/link";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { count, formatWhen, STUDIOS, titleCase } from "@/lib/format";
import type { QuestsView, Revision } from "@/lib/types";
import { QuestLog } from "@/components/game-ui";
import { useProject } from "@/components/project";
import { Badge, Button, ConfirmDialog, ErrorState, Icon, LinkButton, Loading, Notice, moveFocusByArrows, useLoad, useToast } from "@/components/ui";
import { NewGameOrigin } from "@/components/newgame";

interface RevisionsResponse { revisions: Revision[]; current_revision: number }

export default function ProjectOverviewPage() {
  const { project, command, busy } = useProject();
  const base = `/projects/${project.id}`;
  const revisions = useLoad<RevisionsResponse>(`revisions:${project.id}:${project.current_revision}`,
    (signal) => api(`${base}/revisions`, { signal }));
  const quests = useLoad<QuestsView>(`quests:${project.id}:${project.current_revision}:${project.builds}:${project.current_build?.listed ?? ""}`,
    (signal) => api(`${base}/quests`, { signal }));
  const toast = useToast();
  const [questBusy, setQuestBusy] = useState(false);
  const setDismissed = async (dismissed: boolean) => {
    setQuestBusy(true);
    try { quests.setData(await api<QuestsView>(`${base}/quests`, { method: "PUT", body: { dismissed } })); }
    catch (err) { toast("error", errorMessage(err), { error: err }); quests.reload(); }
    finally { setQuestBusy(false); }
  };
  const [restoring, setRestoring] = useState<Revision | null>(null);
  const [showAll, setShowAll] = useState(false);
  const spec = project.spec;
  const origin = project.origin;
  const list = revisions.data?.revisions ?? [];

  const restore = async () => {
    if (!restoring) return;
    const done = await command("revision.restore", { revision: restoring.revision }, `Restored revision ${restoring.revision} as a new revision`);
    if (done) setRestoring(null);
  };

  return (
    <div className="split">
      <div className="stack">
        <section className="panel stack" aria-labelledby="summary-title">
          <div className="panel-head">
            <h2 id="summary-title">{spec.title}</h2>
            <LinkButton href={`${base}/game`} variant="primary" icon="game">Open Game Studio</LinkButton>
          </div>
          <p className="secondary">{spec.description || "No description yet. Add one in Game Studio."}</p>
          <dl className="kv">
            <dt>Game type</dt><dd>{titleCase(spec.genre)}</dd>
            <dt>World</dt><dd>{titleCase(spec.world.biome)}, {spec.world.size_m} m, {spec.world.lighting} lighting, seed {spec.world.seed}</dd>
            <dt>Modules</dt><dd>{spec.modules.map((m) => titleCase(m.id)).join(", ")}</dd>
            <dt>Content</dt><dd>{count(spec.objectives.length, "objective")} · {count(spec.entities.length, "placed object")} · {count(spec.items.length, "item")} · {count(spec.recipes.length, "recipe")} · {count(spec.rules.length, "rule")}</dd>
            <dt>Players</dt><dd>{spec.session.max_players} (single-player)</dd>
          </dl>
          {project.current_build ? (
            <Notice kind="success" title={`Revision ${project.current_revision} is built`}
              action={<LinkButton href={`${base}/game`} icon="play">Play</LinkButton>}>
              {project.current_build.runtime_validated ? "It passed Kiln Check in the runtime." : "It was compiled but not checked in the runtime."}
            </Notice>
          ) : (
            <Notice kind="info" title={`Revision ${project.current_revision} hasn't been built`}
              action={<LinkButton href={`${base}/game#fire`} icon="fire">Fire it</LinkButton>}>
              Changes are saved. A playable package is built when you fire it in Game Studio.
            </Notice>
          )}
        </section>

        <section className="stack" aria-labelledby="studios-title">
          <h2 id="studios-title">Studios</h2>
          <div className="grid" onKeyDown={(e) => moveFocusByArrows(e, "a.tile")}>
            {STUDIOS.map((studio) => (
              <Link key={studio.id} href={`${base}/${studio.id}`} className={`tile ${studio.planned ? "tile-planned" : ""}`} style={{ minHeight: 0 }}>
                <div className="spread"><span className="icon-wrap"><Icon name={studio.id} /></span>{studio.planned ? <Badge>Planned</Badge> : null}</div>
                <h3>{studio.name}</h3>
                <p>{studio.summary}</p>
              </Link>
            ))}
          </div>
        </section>
      </div>

      <aside className="stack">
        {quests.data ? <QuestLog view={quests.data} busy={questBusy} onDismiss={() => setDismissed(true)} onRestore={() => setDismissed(false)} />
          : quests.error ? <ErrorState error={quests.error} onRetry={quests.reload} />
          : <Loading label="Loading quests" lines={4} minHeight={180} />}
        <section className="panel stack" aria-labelledby="origin-title">
          <h3 id="origin-title">Where this came from</h3>
          {origin.kind === "prompt" ? (
            <>
              <p className="secondary">Created from this description:</p>
              <blockquote className="log" style={{ whiteSpace: "pre-wrap", maxHeight: 160 }}>{origin.prompt}</blockquote>
              {(origin.unsupported ?? []).map((u) => <Notice key={u.term} kind="warning">“{u.term}” was left out: {u.message}</Notice>)}
              <p className="small muted">{origin.provider === "anthropic-claude" ? "Interpreted by Claude (hosted by Anthropic), limited to supported settings. The blueprint was built and checked locally." : "Interpreted by the deterministic development provider (keyword matching, not AI)."}</p>
            </>
          ) : origin.kind === "preset" && project.new_game?.preset ? (
            <NewGameOrigin info={project.new_game} prompt={origin.prompt} unsupported={origin.unsupported} conflicts={origin.conflicts} />
          ) : origin.kind === "template" ? <p className="secondary">Created from the {titleCase(origin.template_id ?? "")} template.</p>
            : origin.kind === "duplicate" ? <p className="secondary">Duplicated from another project.</p>
            : origin.kind === "remix" ? <p className="secondary">Remixed from a local release.</p>
            : origin.kind === "showcase" ? <p className="secondary">Seeded showcase project. It uses the same runtime and specification format as any other project.</p>
            : <p className="secondary">{titleCase(origin.kind)}</p>}
          <dl className="kv">
            <dt>Created</dt><dd>{formatWhen(project.created_at)}</dd>
            <dt>Last change</dt><dd>{formatWhen(project.revision_created_at)}</dd>
            <dt>Builds</dt><dd>{project.builds}</dd>
          </dl>
        </section>

        <section className="panel stack" aria-labelledby="history-title">
          <div className="panel-head"><h3 id="history-title">Revision history</h3><Badge>{list.length} revision{list.length === 1 ? "" : "s"}</Badge></div>
          <p className="small muted">Revisions are immutable. Restoring an old one creates a new revision, so nothing is lost.</p>
          {revisions.data === null && revisions.loading ? <Loading label="Loading revisions" /> : null}
          {revisions.data === null && revisions.error ? <ErrorState error={revisions.error} onRetry={revisions.reload} /> : null}
          <ul className="list">
            {(showAll ? list : list.slice(0, 8)).map((rev) => (
              <li key={rev.revision} className="list-item">
                <div className="grow">
                  <div>Revision {rev.revision} {rev.revision === project.current_revision ? <Badge kind="accent">Current</Badge> : null}</div>
                  <div className="small muted">{rev.summary} · {formatWhen(rev.created_at)}</div>
                </div>
                {rev.revision !== project.current_revision ? (
                  <Button variant="ghost" disabled={busy} onClick={() => setRestoring(rev)}>Restore</Button>
                ) : null}
              </li>
            ))}
          </ul>
          {list.length > 8 ? <Button variant="ghost" onClick={() => setShowAll((v) => !v)}>{showAll ? "Show fewer" : `Show all ${list.length}`}</Button> : null}
        </section>
      </aside>
      <ConfirmDialog open={restoring !== null} title={`Restore revision ${restoring?.revision ?? ""}?`} confirmLabel="Restore as new revision" busy={busy}
        onClose={() => setRestoring(null)} onConfirm={restore}
        body={<>The project will go back to how it was at revision {restoring?.revision} (“{restoring?.summary}”). This is saved as a new revision; the current one stays in the history.</>} />
    </div>
  );
}
