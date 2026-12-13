"use client";

import Link from "next/link";
import { api } from "@/lib/api";
import { formatDuration, formatWhen } from "@/lib/format";
import type { Job, ProjectSummary, Provider } from "@/lib/types";
import { JobStateBadge } from "@/components/JobProgress";
import { Badge, Empty, ErrorState, LinkButton, Loading, Notice, useLoad } from "@/components/ui";

interface UsageResponse { jobs: Job[]; provider: Provider; billing: string; total_cost: number }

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
        <Empty title="No build jobs yet" action={<LinkButton href="/create" variant="primary">Create a game</LinkButton>}>Jobs appear here when you fire a game in a project.</Empty>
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
    </div>
  );
}
