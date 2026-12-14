"use client";

import { api } from "@/lib/api";
import type { Capabilities, ValidationReport } from "@/lib/types";
import { LaunchBadge, LaunchStatus, useLaunch } from "@/components/launch";
import { useProject } from "@/components/project";
import { Badge, Button, Diagnostics, ErrorDetails, Icon, LinkButton, Loading, Notice, useLoad } from "@/components/ui";

export default function PlaytestPage() {
  const { project } = useProject();
  const base = `/projects/${project.id}`;
  const caps = useLoad<Capabilities>("caps", (signal) => api("/capabilities", { signal }));
  const validation = useLoad<ValidationReport>(`validate:${project.id}:${project.current_revision}`, (signal) => api(`${base}/validate`, { method: "POST", signal }));
  const launch = useLaunch();
  const report = validation.data;
  const runtime = caps.data?.runtime_available ?? false;
  const check = project.current_build?.summary.game_check ?? null;
  const output = launch.launch?.output ?? [];
  const canStart = runtime && report?.releasable === true && !launch.active;

  return (
    <div className="split-2">
      <div className="stack">
        <section className="panel stack" aria-labelledby="playtest-title">
          <div className="panel-head"><h2 id="playtest-title">Playtest revision {project.current_revision}</h2><LaunchBadge launch={launch.launch} /></div>
          <p className="secondary">A playtest compiles the current revision as a draft package and opens it in the native runtime straight away. No release is created and playtest progress is not saved.</p>
          {caps.data && !runtime ? <Notice kind="warning" title="The native runtime isn't installed">Run <code>scripts/setup.ps1</code> in the Kiln folder to install it. Playtest and the native editor need it.</Notice> : null}
          {report && !report.releasable ? <Notice kind="error" title="Fix validation problems before playtesting">{report.errors} blocking problem{report.errors === 1 ? "" : "s"}.</Notice> : null}
          <div className="row">
            <Button variant="primary" size="lg" icon="play" loading={launch.starting && launch.launch?.kind !== "editor"} disabled={!canStart} onClick={() => launch.start(`${base}/playtest`)}>Start playtest</Button>
            <Button size="lg" icon="edit" disabled={!canStart} onClick={() => launch.start(`${base}/editor`)}>Open native editor</Button>
          </div>
          <LaunchStatus state={launch} />
          <p className="small muted">The native editor opens the same revision for selecting, moving, rotating and scaling objects. Its saves create new revisions here; reload this page after closing it.</p>
        </section>
        <section className="panel stack" aria-labelledby="log-title">
          <div className="panel-head"><h3 id="log-title">Runtime output</h3>{launch.launch ? <Badge>{launch.launch.kind}</Badge> : null}</div>
          {output.length > 0 ? <pre className="log" tabIndex={0} aria-label="Runtime output">{output.join("\n")}</pre>
            : <p className="muted">Output from the runtime appears here while a playtest or editor session is running.</p>}
        </section>
      </div>
      <div className="stack">
        <section className="panel stack" aria-labelledby="validation-title">
          <div className="panel-head"><h3 id="validation-title">Validation</h3><Button variant="ghost" icon="refresh" onClick={validation.reload}>Validate again</Button></div>
          {report === null && validation.loading ? <Loading label="Validating" /> : null}
          {report === null && validation.error ? <Notice kind="error" title="The project could not be checked">{validation.error}<ErrorDetails error={validation.failure ?? validation.error} /></Notice> : null}
          {report ? (
            <>
              <div className="row-tight">
                {report.releasable ? <Badge kind="success"><Icon name="check" size={12} />Valid</Badge> : <Badge kind="error">{report.errors} error{report.errors === 1 ? "" : "s"}</Badge>}
                {report.warnings > 0 ? <Badge kind="warning">{report.warnings} warning{report.warnings === 1 ? "" : "s"}</Badge> : null}
              </div>
              <p className="small muted">Checked: {report.checks.join(", ")}.</p>
              <Diagnostics items={report.diagnostics} />
            </>
          ) : null}
        </section>
        <section className="panel stack" aria-labelledby="check-title">
          <h3 id="check-title">Kiln Check</h3>
          {check ? (
            <>
              <p className="secondary">When revision {project.current_revision} was built, a scripted player in the real runtime completed {check.objectives.filter((o) => o.completed).length} of {check.objectives.length} objectives{check.sim_seconds !== null ? ` in ${Math.round(check.sim_seconds)} s of game time` : ""}.</p>
              <ul className="stack-sm">
                {check.objectives.map((o) => (
                  <li key={o.id} className="row-tight">
                    <span style={{ color: o.completed ? "var(--color-success)" : "var(--color-error)" }}><Icon name={o.completed ? "check" : "x"} size={16} /></span>
                    <span>{project.spec.objectives.find((x) => x.id === o.id)?.label ?? o.id}</span><span className="sr-only">{o.completed ? "completed" : "not completed"}</span>
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <>
              <p className="secondary">Kiln Check runs as part of every build: the runtime loads the package and a scripted player completes every objective. It has not run for revision {project.current_revision}.</p>
              <div><LinkButton href={`${base}/game`} icon="game">Open Game Studio</LinkButton></div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
