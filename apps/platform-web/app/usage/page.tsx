"use client";

import Link from "next/link";
import { api } from "@/lib/api";
import { formatDuration, formatWhen } from "@/lib/format";
import type { Job, ProjectSummary, Provider } from "@/lib/types";
import { JobStateBadge } from "@/components/JobProgress";
import { useState } from "react";
import { errorMessage } from "@/lib/api";
import { titleCase } from "@/lib/format";
import { Badge, Button, ConfirmDialog, Empty, ErrorState, LinkButton, Loading, Notice, useLoad, useToast } from "@/components/ui";

interface UsageResponse { jobs: Job[]; provider: Provider; billing: string; total_cost: number }
interface Tally { subject: string; count: number }
interface EventSummary {
  since: string | null; events: number; counts: Record<string, number>; presets: Tally[]; wishes: Tally[]; steps: Tally[];
  fired: { count: number; median_seconds: number | null }; checks: { passed: number; failed: number }; stored: string;
}

function TallyList({ title, rows, empty, label }: { title: string; rows: Tally[]; empty: string; label: (subject: string) => string }) {
  return (
    <div className="stack-sm">
      <h3>{title}</h3>
      {rows.length === 0 ? <p className="small muted">{empty}</p> : (
        <ul className="list">
          {rows.slice(0, 8).map((row) => <li key={row.subject} className="spread"><span>{label(row.subject)}</span><span className="mono">{row.count}</span></li>)}
        </ul>
      )}
    </div>
  );
}

/** What was recorded about New game on this computer. Counts only: nothing here is estimated or sent anywhere. */
function NewGameNotes() {
  const toast = useToast();
  const summary = useLoad<EventSummary>("usage-events", (signal) => api("/events/summary", { signal }));
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const data = summary.data;
  const clear = async () => {
    setBusy(true);
    try {
      const res = await api<{ cleared: number }>("/events", { method: "DELETE" });
      toast("success", res.cleared === 1 ? "1 note cleared" : `${res.cleared} notes cleared`);
      setConfirm(false);
      summary.reload();
    } catch (err) { toast("error", errorMessage(err)); } finally { setBusy(false); }
  };
  const option = (subject: string) => titleCase(subject.includes(".") ? subject.slice(subject.indexOf(".") + 1) : subject);   // "camera.third_person"
  return (
    <section className="panel stack" aria-labelledby="newgame-notes">
      <div className="row"><h2 id="newgame-notes">New game notes</h2>{data ? <Badge>{data.events} recorded</Badge> : null}</div>
      <p className="small muted">Kiln notes which presets and options are picked in New game, so you can see what gets used and what is wished for. The notes hold no description text and stay in the local database on this computer.</p>
      {data === null && summary.loading ? <Loading label="Loading New game notes" lines={3} /> : null}
      {data === null && summary.error ? <ErrorState error={summary.error} onRetry={summary.reload} /> : null}
      {data ? (
        <>
          <dl className="kv">
            <dt>Games started from New game</dt><dd>{data.fired.count}</dd>
            <dt>Typical time to start one</dt><dd>{data.fired.median_seconds === null ? "Not recorded yet" : formatDuration(Math.round(data.fired.median_seconds * 1000))}</dd>
            <dt>Kiln Check results</dt><dd>{data.checks.passed} passed, {data.checks.failed} failed</dd>
            <dt>Recorded since</dt><dd>{data.since ? formatWhen(data.since) : "Nothing recorded yet"}</dd>
          </dl>
          <div className="tally-grid">
            <TallyList title="Presets used" rows={data.presets} empty="No game has been started from a preset yet." label={(s) => titleCase(s)} />
            <TallyList title="Wished for" rows={data.wishes} empty="No option marked Coming has been picked yet." label={option} />
            <TallyList title="Steps reopened" rows={data.steps} empty="No step has been changed yet." label={(s) => titleCase(s)} />
          </div>
          <div><Button icon="delete" disabled={data.events === 0} onClick={() => setConfirm(true)}>Clear New game notes</Button></div>
        </>
      ) : null}
      <ConfirmDialog open={confirm} title="Clear New game notes?" confirmLabel="Clear notes" danger busy={busy}
        onConfirm={() => void clear()} onClose={() => setConfirm(false)}
        body="This removes the notes about presets, options and wishes. Your projects, releases and builder progress are kept. It can't be undone." />
    </section>
  );
}

export default function UsagePage() {
  const loaded = useLoad<UsageResponse>("usage", (signal) => api("/jobs", { signal }));
  const projects = useLoad<{ projects: ProjectSummary[] }>("usage-projects", (signal) => api("/projects", { signal }));
  const names = new Map((projects.data?.projects ?? []).map((p) => [p.id, p.name]));
  const jobs = loaded.data?.jobs ?? [];
  return (
    <div className="stack-lg">
      <div className="page-head"><div><h1>Usage</h1><p>Every build job that ran on this computer, from the local job history.</p></div></div>
      <Notice kind="info" title="Local mode: nothing is billed">
        Builds use the deterministic development provider, which costs nothing and calls no external service. Paid providers, credits and billing are disabled in this pre-alpha.
      </Notice>
      {loaded.data === null && loaded.loading ? <Loading label="Loading job history" lines={4} /> : null}
      {loaded.data === null && loaded.error ? <ErrorState error={loaded.error} onRetry={loaded.reload} /> : null}
      {loaded.data && jobs.length === 0 ? (
        <Empty title="No build jobs yet" action={<LinkButton href="/new" variant="primary" icon="create" shortcut="N">New game</LinkButton>}>Jobs appear here when you fire a game in a project.</Empty>
      ) : null}
      {jobs.length > 0 ? (
        <section className="panel stack">
          <div className="row"><h2>Job history</h2><Badge>{jobs.length} most recent</Badge><Badge kind="success">Total provider cost: {loaded.data?.total_cost ?? 0}</Badge></div>
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Job history table">
            <table className="table">
              <thead><tr><th scope="col">Started</th><th scope="col">Project</th><th scope="col">Revision</th><th scope="col">Result</th><th scope="col">Stages run</th><th scope="col">Time in stages</th><th scope="col">Provider</th><th scope="col">Cost</th></tr></thead>
              <tbody>
                {jobs.map((job) => {
                  const total = job.stages.reduce((sum, s) => sum + (s.duration_ms ?? 0), 0);
                  return (
                    <tr key={job.id}>
                      <td>{formatWhen(job.created_at)}</td>
                      <td>{names.has(job.project_id) ? <Link className="link" href={`/projects/${job.project_id}`}>{names.get(job.project_id)}</Link> : <span className="muted">Deleted project</span>}</td>
                      <td>{job.base_revision}</td>
                      <td><JobStateBadge state={job.state} />{job.error ? <div className="small muted">{job.error.message}</div> : null}</td>
                      <td>{job.stages.length}</td>
                      <td className="mono">{formatDuration(total)}</td>
                      <td>{job.provider ?? "local-deterministic"}</td>
                      <td className="mono">{job.actual ?? 0}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
      <NewGameNotes />
    </div>
  );
}
