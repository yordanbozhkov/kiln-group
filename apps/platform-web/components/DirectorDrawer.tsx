"use client";

import { useEffect, useRef, useState } from "react";
import { api, errorMessage, newKey } from "@/lib/api";
import type { DirectorProposal, Job, MutationResult } from "@/lib/types";
import { Art, ConceptTag } from "./Art";
import { useProject } from "./project";
import { Badge, Button, Diagnostics, Field, Icon, IconButton, Notice } from "./ui";

function show(value: unknown): string {
  if (value === null || value === undefined) return "none";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

export type DirectorState = "idle" | "thinking" | "building" | "cant";
/** Each avatar state also has words, so the picture is never the only signal. */
export const DIRECTOR_STATE_TEXT: Record<DirectorState, string> = {
  idle: "Ready for an instruction",
  thinking: "Working out the change",
  building: "A build of this project is running",
  cant: "Can't do that yet",
};
const EXAMPLES = ["make it dusk", "more trees", "set walk speed to 6", "add a crate at 8, 8", "new seed"];

interface Turn {
  id: number; text: string;
  status: "thinking" | "offer" | "unsupported" | "error" | "applied" | "declined";
  proposal?: DirectorProposal; error?: string; revision?: number;
}

/** What an offer will change, as a short phrase for the toast: "time of day changed, walk speed changed". */
function changeList(proposal: DirectorProposal): string {
  const parts = (proposal.changes ?? []).map((c) => `${c.label.toLowerCase()} ${c.before === null || c.before === undefined ? "added" : "changed"}`);
  return parts.length > 0 ? parts.slice(0, 3).join(", ") + (parts.length > 3 ? ` and ${parts.length - 3} more` : "") : (proposal.summary ?? "change saved").toLowerCase();
}

export function DirectorAvatar({ state, size = 56 }: { state: DirectorState; size?: number }) {
  return <Art id={`director.${state}`} decorative tag={false} eager className="companion-avatar" style={{ width: size, height: size }} />;
}

/**
 * Kiln Director as a companion panel: docked on the right on wide screens, a bottom sheet on narrow ones. It proposes
 * scoped, typed changes as quest offers. Nothing is applied until the builder chooses Apply.
 */
export function CompanionPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { project, mutate, busy } = useProject();
  const [text, setText] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [building, setBuilding] = useState(false);
  const counter = useRef(0);
  const input = useRef<HTMLTextAreaElement | null>(null);
  const log = useRef<HTMLDivElement>(null);
  const thinking = turns.some((t) => t.status === "thinking");
  const last = turns[turns.length - 1];
  const state: DirectorState = thinking ? "thinking" : building ? "building" : last?.status === "unsupported" ? "cant" : "idle";

  useEffect(() => {
    if (!open) return;
    document.body.classList.add("has-companion");
    const focus = window.setTimeout(() => input.current?.focus(), 30);
    return () => { document.body.classList.remove("has-companion"); window.clearTimeout(focus); };
  }, [open]);

  // "Building" is real: it is true only while the job list says a build of this project is queued or running.
  useEffect(() => {
    if (!open) return;
    let stopped = false;
    const check = () => api<{ jobs: Job[] }>(`/jobs?project_id=${project.id}`).then((res) => {
      if (!stopped) setBuilding(res.jobs.some((j) => j.state === "queued" || j.state === "running" || j.state === "cancel_requested"));
    }, () => undefined);
    void check();
    const timer = window.setInterval(check, 2500);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [open, project.id]);

  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [turns]);

  const patch = (id: number, change: Partial<Turn>) => setTurns((list) => list.map((t) => t.id === id ? { ...t, ...change } : t));

  const ask = async () => {
    const asked = text.trim();
    if (asked === "" || thinking) return;
    const id = ++counter.current;
    setTurns((list) => [...list.slice(-11), { id, text: asked, status: "thinking" }]);
    setText("");
    try {
      const proposal = await api<DirectorProposal>(`/projects/${project.id}/director`, { method: "POST", body: { text: asked } });
      patch(id, { status: proposal.status === "proposal" ? "offer" : "unsupported", proposal });
    } catch (err) {
      patch(id, { status: "error", error: errorMessage(err) });
    }
  };

  const apply = async (turn: Turn) => {
    const proposal = turn.proposal;
    if (!proposal?.commands) return;
    let result: MutationResult | null = null;
    for (const [index, cmd] of proposal.commands.entries()) {
      result = await mutate(`/projects/${project.id}/commands`, {
        command: cmd.command, command_version: 1, project_id: project.id, parameters: cmd.parameters,
        idempotency_key: newKey("director"),
      }, index === proposal.commands.length - 1 ? `Applied: ${changeList(proposal)}.` : undefined);
      if (!result) return;
    }
    if (result) patch(turn.id, { status: "applied", revision: result.revision });
  };

  if (!open) return null;
  return (
    <aside className="companion" aria-label="Kiln Director" data-testid="companion" data-state={state}
      onKeyDown={(e) => { if (e.key === "Escape" && !e.defaultPrevented) { e.preventDefault(); onClose(); } }}>
      <div className="companion-head">
        <DirectorAvatar state={state} />
        <div className="grow">
          <h2 className="label-display">Kiln Director</h2>
          <div className="companion-state" data-state={state} role="status" data-testid="director-state">
            <Icon name={state === "cant" ? "lock" : state === "idle" ? "director" : "clock"} size={14} />{DIRECTOR_STATE_TEXT[state]}
          </div>
        </div>
        <IconButton label="Close Kiln Director" icon="x" onClick={onClose} />
      </div>
      <div className="companion-log" ref={log} role="log" aria-label="Conversation with Kiln Director" tabIndex={0}>
        <div className="row-tight"><Badge kind="info">Deterministic development provider</Badge><Badge>Not AI</Badge><ConceptTag inline /></div>
        <p className="small muted">Understands a fixed list of edit instructions by keyword matching. No model is called and nothing is applied without your approval.</p>
        {turns.map((turn) => {
          const proposal = turn.proposal;
          const stale = turn.status === "offer" && proposal !== undefined && proposal.revision !== project.current_revision;
          const blocked = (proposal?.blocked ?? []).length > 0;
          return (
            <div key={turn.id} className="turn">
              <span className="turn-who sr-only">You asked</span>
              <div className="turn-you">{turn.text}</div>
              <span className="turn-who">Kiln Director</span>
              {turn.status === "thinking" ? <p className="small muted">Working out the change…</p> : null}
              {turn.status === "error" ? <Notice kind="error" title="The request failed">{turn.error}</Notice> : null}
              {turn.status === "unsupported" && proposal ? (
                <Notice kind="warning" title="Can't do that yet">
                  <p>{proposal.message}</p>
                  {proposal.supported ? (
                    <details style={{ marginTop: 8 }}>
                      <summary>What Kiln Director understands</summary>
                      <ul className="small mono" style={{ marginTop: 8, display: "grid", gap: 4 }}>{proposal.supported.map((s) => <li key={s}>{s}</li>)}</ul>
                    </details>
                  ) : null}
                </Notice>
              ) : null}
              {proposal && proposal.status === "proposal" ? (
                <div className="offer" data-state={turn.status === "offer" ? (stale ? "stale" : "open") : turn.status} data-testid="quest-offer">
                  <div className="spread" style={{ gap: 8 }}>
                    <h3 className="label-display">{proposal.summary ?? "Proposed change"}</h3>
                    {proposal.destructive ? <Badge kind="warning">Regenerates content</Badge> : <Badge>Scoped edit</Badge>}
                  </div>
                  <ul className="offer-changes" aria-label="What will change">
                    {(proposal.changes ?? []).map((c) => {
                      const added = c.before === null || c.before === undefined;
                      return (
                        <li key={c.label}>
                          <Icon name={added ? "add" : "edit"} size={14} />
                          <span><strong>{c.label}</strong> <span className="sr-only">{added ? "added: " : "changed from "}</span>
                            <span className="mono">{added ? show(c.after) : `${show(c.before)} → ${show(c.after)}`}</span></span>
                        </li>
                      );
                    })}
                  </ul>
                  {proposal.note ? <p className="small muted">{proposal.note}</p> : null}
                  {blocked ? <Notice kind="error" title="This change would make the game invalid"><Diagnostics items={proposal.blocked ?? []} /></Notice> : null}
                  {stale ? <Notice kind="warning">The project changed since this offer was made. Ask again.</Notice> : null}
                  {turn.status === "offer" ? (
                    <div className="row-tight">
                      <Button variant="primary" onClick={() => apply(turn)} loading={busy} disabled={stale || blocked}>Apply</Button>
                      <Button onClick={() => patch(turn.id, { status: "declined" })} disabled={busy}>Decline</Button>
                    </div>
                  ) : turn.status === "applied" ? (
                    <p className="small"><Icon name="check" size={12} /> Applied as revision {turn.revision}. Undo is in the project header.</p>
                  ) : <p className="small muted">Declined. Nothing was changed.</p>}
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
      <form className="companion-form" onSubmit={(e) => { e.preventDefault(); void ask(); }}>
        <Field label="What should change?" hint="One instruction at a time, for example “make it dusk” or “set walk speed to 6”.">
          {(id, describedBy) => <textarea id={id} ref={input} aria-describedby={describedBy} className="textarea" style={{ minHeight: 64 }} maxLength={500}
            value={text} onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void ask(); } }} />}
        </Field>
        <div className="chips" aria-label="Examples">
          {EXAMPLES.map((example) => <button key={example} type="button" className="chip" onClick={() => { setText(example); input.current?.focus(); }}>{example}</button>)}
        </div>
        <Button variant="primary" type="submit" loading={thinking} disabled={text.trim().length === 0}>Propose change</Button>
      </form>
    </aside>
  );
}
