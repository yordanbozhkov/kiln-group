"use client";

import { formatDuration, STAGE_LABELS } from "@/lib/format";
import type { Job } from "@/lib/types";
import { Badge, Diagnostics, Icon, Notice } from "./ui";

const STATE_TEXT: Record<Job["state"], string> = {
  queued: "Queued", running: "Running", cancel_requested: "Cancelling", succeeded: "Succeeded", failed: "Failed", cancelled: "Cancelled",
};

export function JobStateBadge({ state }: { state: Job["state"] }) {
  const kind = state === "succeeded" ? "success" : state === "failed" ? "error" : state === "cancelled" ? "warning" : "info";
  return <Badge kind={kind}>{STATE_TEXT[state]}</Badge>;
}

/** Real stage progress: every row is a stage the worker recorded, with its own timestamps and detail. */
export function JobProgress({ job, stageNames }: { job: Job; stageNames: string[] }) {
  const done = new Map(job.stages.map((s) => [s.name, s]));
  const live = job.state === "queued" || job.state === "running" || job.state === "cancel_requested";
  return (
    <div className="stack" aria-live="polite">
      <div className="spread">
        <div className="row-tight"><JobStateBadge state={job.state} />{job.attempt > 1 ? <Badge>Attempt {job.attempt}</Badge> : null}</div>
        <span className="small muted mono">{job.id}</span>
      </div>
      <ol className="stage-list">
        {stageNames.map((name) => {
          const stage = done.get(name);
          const state = stage?.state ?? "pending";
          return (
            <li key={name} className="stage" data-state={state}>
              <span className="dot" aria-hidden="true">
                {state === "succeeded" ? <Icon name="check" size={12} /> : state === "failed" ? <Icon name="x" size={12} /> :
                  state === "running" ? <span className="spinner" style={{ width: 10, height: 10 }} /> : state === "skipped" ? <Icon name="alert" size={12} /> : null}
              </span>
              <div>
                <div>{STAGE_LABELS[name] ?? name} <span className="sr-only">: {state}</span></div>
                <div className="detail">{stage ? stage.detail || (state === "running" ? "In progress" : "") : live ? "Waiting" : "Not run"}</div>
              </div>
              <span className="small muted mono">{stage && stage.ended_at ? formatDuration(stage.duration_ms) : ""}</span>
            </li>
          );
        })}
      </ol>
      {job.state === "failed" && job.error ? (
        <Notice kind="error" title={job.error.message}>
          <span className="small mono">{job.error.code}</span>
          {job.error.details?.diagnostics ? <Diagnostics items={job.error.details.diagnostics.filter((d) => d.severity === "error")} /> : null}
        </Notice>
      ) : null}
      {job.state === "cancelled" ? <Notice kind="warning" title="Generation cancelled">Stages that finished are listed above. No release was created.</Notice> : null}
    </div>
  );
}
