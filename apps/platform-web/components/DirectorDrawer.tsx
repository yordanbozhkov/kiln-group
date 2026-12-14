"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, errorMessage, newKey } from "@/lib/api";
import type { DirectorProposal, Job, MutationResult } from "@/lib/types";
import { Art, ConceptTag } from "./Art";
import { useProject } from "./project";
import { Badge, Button, Diagnostics, ErrorDetails, Field, Icon, IconButton, Notice, usePoller } from "./ui";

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
  proposal?: DirectorProposal; error?: string; failure?: unknown; revision?: number;
}
/** The id of the panel, for the `aria-controls` of the button that opens it. */
export const DIRECTOR_PANEL_ID = "kiln-director";
/** At this width and below the panel is a sheet over the page, and the page behind it is switched off. */
const SHEET = "(max-width: 900px)";
/** The parts of the page that are switched off while the sheet is open. The panel itself is outside all of them. */
const BEHIND = ".skip-link, .site-header, .hotbar-strip, #main, .footer";

/** What an offer will change, as a short phrase for the toast: "time of day changed, walk speed changed". */
function changeList(proposal: DirectorProposal): string {
  const parts = (proposal.changes ?? []).map((c) => `${c.label.toLowerCase()} ${c.before === null || c.before === undefined ? "added" : "changed"}`);
  return parts.length > 0 ? parts.slice(0, 3).join(", ") + (parts.length > 3 ? ` and ${parts.length - 3} more` : "") : (proposal.summary ?? "change saved").toLowerCase();
}

export function DirectorAvatar({ state, size = 56 }: { state: DirectorState; size?: number }) {
  return <Art id={`director.${state}`} decorative tag={false} eager className="companion-avatar" style={{ width: size, height: size }} />;
}

/**
 * Kiln Director as a companion panel. On a wide screen it is docked on the right, below the header, and the page
 * beside it stays usable. At 900 px and below it is a sheet over the page: the page behind it cannot be reached by
 * Tab or by a screen reader until the sheet is closed. It proposes scoped, typed changes as quest offers. Nothing is
 * applied until the builder chooses Apply. While focus is anywhere in the panel, single-key shortcuts are off.
 */
export function CompanionPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { project, mutate, busy } = useProject();
  const [text, setText] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [building, setBuilding] = useState(false);
  const [sheet, setSheet] = useState(false);
  const counter = useRef(0);
  const input = useRef<HTMLTextAreaElement | null>(null);
  const log = useRef<HTMLDivElement>(null);
  const thinking = turns.some((t) => t.status === "thinking");
  const last = turns[turns.length - 1];
  const state: DirectorState = thinking ? "thinking" : building ? "building" : last?.status === "unsupported" ? "cant" : "idle";
  const toBox = useCallback(() => { window.requestAnimationFrame(() => input.current?.focus()); }, []);

  useEffect(() => {
    if (!open) return;
    document.body.classList.add("has-companion");
    const focus = window.setTimeout(() => input.current?.focus(), 30);
    return () => { document.body.classList.remove("has-companion"); window.clearTimeout(focus); };
  }, [open]);

  useEffect(() => {
    const query = window.matchMedia(SHEET);
    const read = () => setSheet(query.matches);
    read();
    query.addEventListener("change", read);
    return () => query.removeEventListener("change", read);
  }, []);

  // As a sheet the panel is modal: everything behind it is inert until it closes.
  useEffect(() => {
    if (!open || !sheet) return;
    const behind = Array.from(document.querySelectorAll<HTMLElement>(BEHIND)).filter((el) => !el.inert);
    behind.forEach((el) => { el.inert = true; });
    return () => { behind.forEach((el) => { el.inert = false; }); };
  }, [open, sheet]);

  // "Building" is real: it is true only while the job list says a build of this project is queued or running.
  const poller = usePoller(2500);
  useEffect(() => {
    if (!open) return;
    const check = async (signal?: AbortSignal) => {
      const res = await api<{ jobs: Job[] }>(`/jobs?project_id=${project.id}`, { signal });
      setBuilding(res.jobs.some((j) => j.state === "queued" || j.state === "running" || j.state === "cancel_requested"));
      return true;
    };
    void check().catch(() => undefined);
    poller.start(check);
    return poller.stop;
  }, [open, poller, project.id]);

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
      patch(id, { status: "error", error: errorMessage(err), failure: err });
    }
    toBox();
  };
  /** Puts a suggested instruction in the box, ready to send or change. Nothing is sent until the builder sends it. */
  const suggest = (suggestion: string) => { setText(suggestion); toBox(); };

  const apply = async (turn: Turn) => {
    const proposal = turn.proposal;
    if (!proposal?.commands) return;
    let result: MutationResult | null = null;
    for (const [index, cmd] of proposal.commands.entries()) {
      result = await mutate(`/projects/${project.id}/commands`, {
        command: cmd.command, command_version: 1, project_id: project.id, parameters: cmd.parameters,
        idempotency_key: newKey("director"),
      }, index === proposal.commands.length - 1 ? `Applied: ${changeList(proposal)}.` : undefined);
      if (!result) { toBox(); return; }
    }
    if (result) patch(turn.id, { status: "applied", revision: result.revision });
    // The Apply button is gone now. Focus goes back to the text box, so the next key is typed there and not sent to
    // the page as a shortcut.
    toBox();
  };
  const decline = (turn: Turn) => { patch(turn.id, { status: "declined" }); toBox(); };

  if (!open) return null;
  return createPortal(
    <aside id={DIRECTOR_PANEL_ID} className="companion" aria-label="Kiln Director" data-testid="companion" data-state={state} data-keyboard-layer=""
      role={sheet ? "dialog" : undefined} aria-modal={sheet ? true : undefined}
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
              {turn.status === "error" ? (
                <Notice kind="error" title="Kiln Director couldn't answer" live={false}>
                  {turn.error} Nothing was changed.<ErrorDetails error={turn.failure ?? turn.error} />
                </Notice>
              ) : null}
              {turn.status === "unsupported" && proposal ? (
                <Notice kind="warning" title="Can't do that yet" live={false}>
                  <p>{proposal.message}</p>
                  {(proposal.suggestions ?? []).length > 0 ? (
                    <div className="chips" role="group" aria-label="Closest instructions that work" style={{ marginTop: 8 }}>
                      {(proposal.suggestions ?? []).map((s) => <button key={s} type="button" className="chip" onClick={() => suggest(s)}>{s}</button>)}
                    </div>
                  ) : null}
                  {(proposal.suggestions ?? []).length > 0 ? <p className="small muted" style={{ marginTop: 6 }}>Choosing one puts it in the box. It is sent only when you send it.</p> : null}
                  {proposal.supported ? (
                    <details style={{ marginTop: 8 }}>
                      <summary>What Kiln Director understands</summary>
                      <ul className="small mono" style={{ marginTop: 8, display: "grid", gap: 4 }}>{proposal.supported.map((s) => <li key={s}>{s}</li>)}</ul>
                    </details>
                  ) : null}
                  {proposal.note ? <p className="small muted" style={{ marginTop: 8 }}>{proposal.note}</p> : null}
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
                  {(proposal.skipped ?? []).length > 0 ? (
                    <div className="offer-skipped" data-testid="offer-skipped">
                      <strong className="small">Left out of this offer</strong>
                      <ul className="stack-sm" aria-label="Parts of the request that were left out">
                        {(proposal.skipped ?? []).map((part, i) => (
                          <li key={`${i}-${part.text}`} className="small">
                            <span>“{part.text}”: {part.message}</span>
                            {(part.suggestions ?? []).length > 0 ? (
                              <span className="chips" role="group" aria-label={`Closest instructions for “${part.text}”`} style={{ marginTop: 4 }}>
                                {(part.suggestions ?? []).map((s) => <button key={s} type="button" className="chip" onClick={() => suggest(s)}>{s}</button>)}
                              </span>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {blocked ? <Notice kind="error" title="This change would make the game invalid" live={false}><Diagnostics items={proposal.blocked ?? []} /></Notice> : null}
                  {stale ? <Notice kind="warning" live={false}>The project changed since this offer was made. Ask again.</Notice> : null}
                  {turn.status === "offer" ? (
                    <div className="row-tight">
                      <Button variant="primary" onClick={() => apply(turn)} loading={busy} disabled={stale || blocked}>Apply</Button>
                      <Button onClick={() => decline(turn)} disabled={busy}>Decline</Button>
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
          {(id, describedBy) => <textarea id={id} ref={input} aria-label="What should change?" aria-describedby={describedBy} className="textarea" style={{ minHeight: 64 }} maxLength={500}
            value={text} onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void ask(); } }} />}
        </Field>
        <div className="chips" role="group" aria-label="Examples">
          {EXAMPLES.map((example) => <button key={example} type="button" className="chip" onClick={() => { setText(example); input.current?.focus(); }}>{example}</button>)}
        </div>
        <Button variant="primary" type="submit" loading={thinking} disabled={text.trim().length === 0}>Propose change</Button>
      </form>
    </aside>,
    document.body,
  );
}
