"use client";

import { formatDuration, STAGE_ACTIVITY, STAGE_LABELS } from "@/lib/format";
import type { ReactNode } from "react";
import { FiringLoader } from "./kiln";
import type { FiringSize } from "./kiln";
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
export function JobProgress({ job, stageNames, size = "medium", tip }: { job: Job; stageNames: string[]; size?: FiringSize; tip?: ReactNode }) {
  const done = new Map(job.stages.map((s) => [s.name, s]));
  const live = job.state === "queued" || job.state === "running" || job.state === "cancel_requested";
  const finished = job.stages.filter((s) => s.state === "succeeded" || s.state === "skipped").length;
  const runningStage = job.stages.find((s) => s.state === "running")?.name ?? job.stage ?? null;
  const fireStage = job.state === "succeeded" ? "ready" : job.state === "failed" ? "failed" : job.state === "cancelled" ? "cancelled" : job.state === "queued" ? "describe" : "firing";
  const title = job.state === "succeeded" ? (job.stages.some((s) => s.name === "runtime_validation" && s.state === "succeeded") ? "Fired and ready to play." : "Compiled. Not checked in the runtime.")
    : job.state === "failed" ? "Firing stopped" : job.state === "cancelled" ? "Cancelled" : job.state === "cancel_requested" ? "Cancelling after the current stage"
    : job.state === "queued" ? "Waiting for the kiln" : "Firing your world.";
  const detail = live && runningStage ? `${STAGE_ACTIVITY[runningStage] ?? STAGE_LABELS[runningStage] ?? runningStage} Stage ${Math.min(finished + 1, stageNames.length)} of ${stageNames.length}.`
    : job.state === "failed" ? `Stopped at ${STAGE_LABELS[job.stage ?? ""] ?? "a stage"}. The details are below.` : undefined;
  // One short line for screen readers, changed only when a stage finishes or the build ends.
  const announce = job.state === "queued" ? "Build queued"
    : live ? `${job.state === "cancel_requested" ? "Cancelling" : "Building"}, step ${Math.min(finished + 1, stageNames.length)} of ${stageNames.length}`
    : job.state === "succeeded" ? "Build finished" : job.state === "failed" ? "Build failed" : "Build cancelled";
  return (
    <div className="stack">
      <FiringLoader size={size} tip={live ? tip : undefined} stage={fireStage} title={title} detail={detail} announce={announce} progress={live ? finished / Math.max(1, stageNames.length) : undefined} />
      <div className="row-tight"><JobStateBadge state={job.state} />{job.attempt > 1 ? <Badge>Attempt {job.attempt}</Badge> : null}</div>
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
          {job.error.details?.diagnostics ? <Diagnostics items={job.error.details.diagnostics.filter((d) => d.severity === "error")} /> : <>No release was created. Fix what the message names, then fire it again.</>}
        </Notice>
      ) : null}
      {job.state === "cancelled" ? <Notice kind="warning" title="Build cancelled">Stages that finished are listed above. No release was created.</Notice> : null}
      <details className="error-details">
        <summary>Details</summary>
        <dl>
          <dt>Build id</dt><dd className="mono">{job.id}</dd>
          {job.error ? <><dt>Code</dt><dd className="mono">{job.error.code}</dd></> : null}
          {job.release_id ? <><dt>Release id</dt><dd className="mono">{job.release_id}</dd></> : null}
        </dl>
      </details>
    </div>
  );
}
