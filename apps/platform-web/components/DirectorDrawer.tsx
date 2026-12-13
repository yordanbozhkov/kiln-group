"use client";

import { useState } from "react";
import { api, errorMessage, newKey } from "@/lib/api";
import type { DirectorProposal, MutationResult } from "@/lib/types";
import { useProject } from "./project";
import { Badge, Button, Diagnostics, Dialog, Field, Notice } from "./ui";

function show(value: unknown): string {
  if (value === null || value === undefined) return "none";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

/** Kiln Director: proposes scoped, typed changes. Nothing is applied until the creator approves. */
export function DirectorDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { project, mutate, busy } = useProject();
  const [text, setText] = useState("");
  const [proposal, setProposal] = useState<DirectorProposal | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [thinking, setThinking] = useState(false);
  const [applied, setApplied] = useState<string | null>(null);

  const ask = async () => {
    setThinking(true); setError(null); setProposal(null); setApplied(null);
    try {
      setProposal(await api<DirectorProposal>(`/projects/${project.id}/director`, { method: "POST", body: { text } }));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setThinking(false);
    }
  };

  const approve = async () => {
    if (!proposal?.commands) return;
    let result: MutationResult | null = null;
    for (const cmd of proposal.commands) {
      result = await mutate(`/projects/${project.id}/commands`, {
        command: cmd.command, command_version: 1, project_id: project.id, parameters: cmd.parameters,
        idempotency_key: newKey("director"),
      });
      if (!result) return;
    }
    if (result) { setApplied(`Applied as revision ${result.revision}. Use Undo in the project header to revert.`); setProposal(null); setText(""); }
  };

  const stale = proposal !== null && proposal.revision !== project.current_revision;
  return (
    <Dialog open={open} onClose={onClose} title="Kiln Director" drawer busy={busy}>
      <div className="row-tight"><Badge kind="info">Deterministic development provider</Badge><Badge>Not AI</Badge></div>
      <p className="small muted">Understands a fixed list of edit instructions by keyword matching. No model is called and nothing is applied without your approval.</p>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); if (text.trim()) void ask(); }}>
        <Field label="What should change?" hint="One instruction at a time, for example “make it dusk” or “set walk speed to 6”.">
          {(id, describedBy) => <textarea id={id} aria-describedby={describedBy} className="textarea" style={{ minHeight: 84 }} maxLength={500}
            value={text} onChange={(e) => setText(e.target.value)} />}
        </Field>
        <div className="chips" aria-label="Examples">
          {["make it dusk", "more trees", "set walk speed to 6", "add a crate at 8, 8", "new seed"].map((example) => (
            <button key={example} type="button" className="chip" onClick={() => setText(example)}>{example}</button>
          ))}
        </div>
        <Button variant="primary" type="submit" loading={thinking} disabled={text.trim().length === 0}>Propose change</Button>
      </form>
      {error ? <Notice kind="error" title="The request failed">{error}</Notice> : null}
      {applied ? <Notice kind="success" title="Change applied">{applied}</Notice> : null}
      {proposal?.status === "unsupported" ? (
        <Notice kind="warning" title="This request isn't supported yet">
          <p>{proposal.message}</p>
          {proposal.supported ? (
            <details style={{ marginTop: 8 }}>
              <summary>What the Kiln Director understands</summary>
              <ul className="small mono" style={{ marginTop: 8, display: "grid", gap: 4 }}>{proposal.supported.map((s) => <li key={s}>{s}</li>)}</ul>
            </details>
          ) : null}
        </Notice>
      ) : null}
      {proposal?.status === "proposal" ? (
        <div className="panel stack" style={{ padding: 16 }}>
          <div className="spread"><h4>Proposed change</h4>{proposal.destructive ? <Badge kind="warning">Regenerates content</Badge> : <Badge>Scoped edit</Badge>}</div>
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Proposed changes table">
          <table className="table">
            <thead><tr><th scope="col">Setting</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
            <tbody>
              {(proposal.changes ?? []).map((c) => (
                <tr key={c.label}><td>{c.label}</td><td className="mono">{show(c.before)}</td><td className="mono">{show(c.after)}</td></tr>
              ))}
            </tbody>
          </table>
          </div>
          {proposal.note ? <p className="small muted">{proposal.note}</p> : null}
          {(proposal.blocked ?? []).length > 0 ? (
            <Notice kind="error" title="This change would make the game invalid"><Diagnostics items={proposal.blocked ?? []} /></Notice>
          ) : null}
          {stale ? <Notice kind="warning">The project changed since this proposal was made. Ask again.</Notice> : null}
          <div className="row-tight">
            <Button variant="primary" onClick={approve} loading={busy} disabled={stale || (proposal.blocked ?? []).length > 0}>Apply change</Button>
            <Button onClick={() => setProposal(null)} disabled={busy}>Decline</Button>
          </div>
        </div>
      ) : null}
    </Dialog>
  );
}
