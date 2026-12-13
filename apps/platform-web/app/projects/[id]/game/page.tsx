"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, errorMessage } from "@/lib/api";
import { count, titleCase } from "@/lib/format";
import type { Capabilities, Job, ValidationReport } from "@/lib/types";
import { Capture } from "@/components/GameCard";
import { JobProgress } from "@/components/JobProgress";
import { LaunchStatus, useLaunch } from "@/components/launch";
import { useProject } from "@/components/project";
import { Badge, Button, Diagnostics, Field, Icon, LinkButton, Loading, Notice, Quest, useLoad, useToast } from "@/components/ui";
import { useAction } from "@/components/Prefs";
import { NewGameOrigin } from "@/components/newgame";
import { playSound } from "@/lib/sound";

const STEPS = ["Imagine", "Define", "Configure", "Fire", "Play"] as const;
type Step = (typeof STEPS)[number];
const LIVE: Job["state"][] = ["queued", "running", "cancel_requested"];

export default function GameStudioPage() {
  const { project, command, busy, reload } = useProject();
  const toast = useToast();
  const base = `/projects/${project.id}`;
  const spec = project.spec;
  const built = project.current_build;
  const [step, setStep] = useState<Step>(built ? "Play" : "Define");
  const caps = useLoad<Capabilities>("caps", (signal) => api("/capabilities", { signal }));
  const validation = useLoad<ValidationReport>(`validate:${project.id}:${project.current_revision}`,
    (signal) => api(`${base}/validate`, { method: "POST", signal }));

  // ---- Define -------------------------------------------------------------------------------------
  const [title, setTitle] = useState(spec.title);
  const [description, setDescription] = useState(spec.description);
  const [genre, setGenre] = useState(spec.genre);
  useEffect(() => { setTitle(spec.title); setDescription(spec.description); setGenre(spec.genre); }, [spec.title, spec.description, spec.genre]);
  const dirty = title !== spec.title || description !== spec.description || genre !== spec.genre;
  const titleError = title.trim().length === 0 ? "A title is required" : null;
  const saveDefinition = () => command("game.describe", { title: title.trim(), description, genre });

  // ---- Generate -----------------------------------------------------------------------------------
  const [job, setJob] = useState<Job | null>(null);
  const [jobError, setJobError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const timer = useRef<number | null>(null);
  const finished = useRef<string | null>(null);

  const poll = useCallback((id: string) => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(async () => {
      try {
        const next = await api<Job>(`/jobs/${id}`);
        setJob(next);
        setJobError(null);
        if (LIVE.includes(next.state)) { poll(id); return; }
        if (next.state === "succeeded" && finished.current !== next.id) {
          finished.current = next.id;
          reload();
          setStep("Play");
          playSound("fire_ready");
          toast("success", "Fired and ready to play.", { title: "World ready", icon: "kiln", action: next.release_id ? { label: "Game page", href: `/games/${next.release_id}` } : undefined });
          window.dispatchEvent(new Event("kiln:progress"));       // the header re-reads the builder's level
        } else if (next.state === "failed" && finished.current !== next.id) {
          finished.current = next.id;
          toast("error", next.error?.message ?? "The build failed.", { title: "Build failed" });
        }
      } catch (err) {
        // Keep polling through a transient outage: the job itself continues (or resumes) on the server.
        setJobError(errorMessage(err));
        poll(id);
      }
    }, 700);
  }, [reload, toast]);

  useEffect(() => {
    // Resume watching a job that was already running for this project (for example after a page reload).
    let cancelled = false;
    api<{ jobs: Job[] }>(`/jobs?project_id=${encodeURIComponent(project.id)}`).then((res) => {
      if (cancelled) return;
      const latest = res.jobs[0];
      if (!latest) return;
      if (LIVE.includes(latest.state)) { setJob(latest); setStep("Fire"); poll(latest.id); }
      else if (latest.base_revision === project.current_revision) setJob(latest);
    }, () => undefined);
    return () => { cancelled = true; if (timer.current !== null) window.clearTimeout(timer.current); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project.id]);

  const generate = async () => {
    setStarting(true); setJobError(null);
    try {
      const created = await api<Job>(`${base}/jobs`, { method: "POST", body: { expected_revision: project.current_revision }, idempotent: true });
      setJob(created);
      playSound("fire_start");
      poll(created.id);
    } catch (err) {
      if (err instanceof ApiError && err.code === "revision.conflict") { reload(); setJobError("The project changed. It has been reloaded; fire it again."); }
      else setJobError(errorMessage(err));
    } finally {
      setStarting(false);
    }
  };
  const cancel = async () => {
    if (!job) return;
    try { setJob(await api<Job>(`/jobs/${job.id}/cancel`, { method: "POST", idempotent: true })); } catch (err) { toast("error", errorMessage(err)); }
  };

  const launch = useLaunch();
  const canPlay = step === "Play" && built !== null && !launch.active && !launch.starting;
  const playKey = useAction("play", () => { if (built) void launch.start(`/releases/${built.id}/launch`); }, canPlay);
  const report = validation.data;
  const jobLive = job !== null && LIVE.includes(job.state);
  const jobForCurrent = job !== null && job.base_revision === project.current_revision;
  const stepState = (s: Step): "done" | "todo" => {
    if (s === "Imagine") return "done";
    if (s === "Define") return spec.title && spec.objectives.length > 0 ? "done" : "todo";
    if (s === "Configure") return report?.releasable ? "done" : "todo";
    if (s === "Fire") return built ? "done" : "todo";
    return "todo";
  };

  return (
    <div className="stack">
      <ol className="stepper" aria-label="Game Studio steps">
        {STEPS.map((s, i) => (
          <li key={s}>
            <button type="button" aria-current={step === s ? "step" : undefined} data-state={stepState(s)} onClick={() => setStep(s)}>
              <span className="num" aria-hidden="true">{stepState(s) === "done" ? <Icon name="check" size={12} /> : i + 1}</span>{s}
            </button>
          </li>
        ))}
      </ol>

      {step === "Imagine" ? (
        <section className="panel stack" aria-labelledby="imagine-title">
          <h2 id="imagine-title">Imagine</h2>
          {project.origin.kind === "prompt" ? (
            <>
              <p className="secondary">Your description:</p>
              <blockquote className="log" style={{ whiteSpace: "pre-wrap" }}>{project.origin.prompt}</blockquote>
              <h3>How it was understood</h3>
              <dl className="kv">
                {(project.origin.interpreted ?? []).map((i) => (
                  <div key={i.field} style={{ display: "contents" }}>
                    <dt>{titleCase(i.field)}</dt><dd>{String(i.value)} <span className="small muted">· {i.source === "keyword" ? `matched “${i.matched}”` : i.source}</span></dd>
                  </div>
                ))}
              </dl>
              {(project.origin.unsupported ?? []).map((u) => <Notice key={u.term} kind="warning" title={`“${u.term}” was left out`}>{u.message}</Notice>)}
              <p className="small muted">Interpretation is keyword matching by the deterministic development provider. It is not an AI model, and the description is not re-read after the project is created: edit the blueprint directly instead.</p>
            </>
          ) : project.origin.kind === "preset" && project.new_game?.preset ? (
            <>
              <NewGameOrigin info={project.new_game} prompt={project.origin.prompt} unsupported={project.origin.unsupported} conflicts={project.origin.conflicts} />
              <p className="small muted">These were the starting choices. Everything in the blueprint can be changed in the next steps; a description is read once, by keyword matching, not by an AI model.</p>
            </>
          ) : (
            <p className="secondary">This project started from {project.origin.kind === "template" ? `the ${titleCase(project.origin.template_id ?? "")} template` : `a ${project.origin.kind}`}, so there is no description to interpret. Everything in the blueprint is editable in the next steps.</p>
          )}
          <div><Button variant="primary" onClick={() => setStep("Define")}>Continue to Define</Button></div>
        </section>
      ) : null}

      {step === "Define" ? (
        <div className="split">
          <form className="panel stack" aria-labelledby="define-title" onSubmit={(e) => { e.preventDefault(); if (dirty && !titleError) void saveDefinition(); }}>
            <h2 id="define-title">Define</h2>
            <Field label="Game title" error={titleError}>
              {(id, describedBy) => <input id={id} aria-describedby={describedBy} aria-invalid={titleError ? true : undefined} className="input" maxLength={100} value={title} onChange={(e) => setTitle(e.target.value)} />}
            </Field>
            <Field label="Description" hint={`${description.length} of 2000 characters. Shown on the game page.`}>
              {(id, describedBy) => <textarea id={id} aria-describedby={describedBy} className="textarea" maxLength={2000} value={description} onChange={(e) => setDescription(e.target.value)} />}
            </Field>
            <Field label="Game type" hint="A label for browsing. Mechanics come from the modules and objectives.">
              {(id, describedBy) => (
                <select id={id} aria-describedby={describedBy} className="select" value={genre} onChange={(e) => setGenre(e.target.value)}>
                  <option value="survival">Survival</option><option value="exploration">Exploration</option><option value="scavenging">Scavenging</option>
                </select>
              )}
            </Field>
            <div className="row">
              <Button variant="primary" type="submit" loading={busy} disabled={!dirty || titleError !== null}>Save changes</Button>
              {dirty ? <Button variant="ghost" onClick={() => { setTitle(spec.title); setDescription(spec.description); setGenre(spec.genre); }}>Discard</Button> : <span className="small muted">Saved in revision {project.current_revision}</span>}
            </div>
          </form>
          <aside className="stack">
            <Quest title="The player's quest" description="Objectives are completed in order. The game ends when the last one is done."
              steps={spec.objectives.map((o) => ({ key: o.id, label: o.label, done: false }))}
              footer={<div className="row-tight"><LinkButton href={`${base}/gameplay`} variant="ghost" icon="edit">Edit objectives</LinkButton></div>} />
            <Button onClick={() => setStep("Configure")}>Continue to Configure</Button>
          </aside>
        </div>
      ) : null}

      {step === "Configure" ? (
        <div className="split">
          <section className="panel stack" aria-labelledby="configure-title">
            <h2 id="configure-title">Configure</h2>
            <div className="list">
              <div className="list-item">
                <span className="icon-wrap"><Icon name="world" /></span>
                <div className="grow"><div>World</div><div className="small muted">{titleCase(spec.world.biome)} · {spec.world.size_m} m · {spec.world.lighting} · elevation {spec.world.elevation_m} m · vegetation {Math.round(spec.world.vegetation_density * 100)}% · seed {spec.world.seed}</div></div>
                <LinkButton href={`${base}/world`}>Open World Studio</LinkButton>
              </div>
              <div className="list-item">
                <span className="icon-wrap"><Icon name="gameplay" /></span>
                <div className="grow"><div>Gameplay</div><div className="small muted">{count(spec.modules.length, "module")} · {count(spec.objectives.length, "objective")} · {count(spec.rules.length, "rule")} · {count(spec.recipes.length, "recipe")}</div></div>
                <LinkButton href={`${base}/gameplay`}>Open Gameplay Studio</LinkButton>
              </div>
              <div className="list-item">
                <span className="icon-wrap"><Icon name="assets" /></span>
                <div className="grow"><div>Objects</div><div className="small muted">{spec.entities.length} placed objects from the built-in catalogue</div></div>
                <LinkButton href={`${base}/assets`}>Open Asset Studio</LinkButton>
              </div>
            </div>
            <div><Button variant="primary" onClick={() => setStep("Fire")}>Continue to Fire</Button></div>
          </section>
          <aside className="panel stack" aria-live="polite">
            <div className="panel-head"><h3>Validation</h3><Button variant="ghost" icon="refresh" onClick={validation.reload}>Re-check</Button></div>
            {report === null && validation.loading ? <Loading label="Validating" /> : null}
            {report === null && validation.error ? <Notice kind="error">{validation.error}</Notice> : null}
            {report ? (
              <>
                {report.releasable
                  ? <Notice kind="success" title="No blocking problems">Checked: {report.checks.join(", ")}.</Notice>
                  : <Notice kind="error" title={`${report.errors} problem${report.errors === 1 ? "" : "s"} block firing`}>Fix these before you fire the game.</Notice>}
                {report.diagnostics.length > 0 ? <Diagnostics items={report.diagnostics} /> : null}
              </>
            ) : null}
          </aside>
        </div>
      ) : null}

      {step === "Fire" ? (
        <div className="split">
          <section className="panel stack" aria-labelledby="generate-title">
            <h2 id="generate-title">Build and check revision {project.current_revision}</h2>
            <p className="secondary">This validates the blueprint, builds the world, compiles a data-only package, loads it in the runtime and has a scripted player complete every objective (Kiln Check). A release is created only if all of that succeeds.</p>
            {report && !report.releasable ? (
              <Notice kind="error" title="This revision can't be built yet" action={<Button onClick={() => setStep("Configure")}>See problems</Button>}>
                {report.errors} validation problem{report.errors === 1 ? "" : "s"} must be fixed first.
              </Notice>
            ) : null}
            {caps.data && !caps.data.runtime_available ? (
              <Notice kind="warning" title="The native runtime isn't installed">The package will be compiled, but Kiln Check and the screenshot will be skipped and the result is marked as not runtime-checked.</Notice>
            ) : null}
            {jobError ? <Notice kind="error" title="The build didn't start">{jobError}</Notice> : null}
            {job && (jobLive || jobForCurrent) ? <JobProgress job={job} stageNames={caps.data?.job_stages ?? job.stages.map((s) => s.name)} size={jobLive ? "large" : "medium"}
                tip={spec.objectives[0] ? <>First objective when it&apos;s ready: {spec.objectives[0].label}.</> : undefined} /> : null}
            {jobLive && job && job.base_revision !== project.current_revision ? (
              <Notice kind="warning">This job is building revision {job.base_revision}. The project is now at revision {project.current_revision}; fire it again afterwards to build the latest.</Notice>
            ) : null}
            <div className="row">
              {jobLive ? (
                <Button icon="stop" onClick={cancel} disabled={job?.state === "cancel_requested"}>{job?.state === "cancel_requested" ? "Cancelling…" : "Cancel build"}</Button>
              ) : built ? (
                <>
                  <Button variant="primary" icon="play" onClick={() => setStep("Play")}>Go to Play</Button>
                  <span className="small muted">Revision {project.current_revision} is already built. Change the project to build again.</span>
                </>
              ) : (
                <Button variant="primary" size="lg" icon="fire" loading={starting} disabled={report !== null && !report.releasable} onClick={generate}>
                  {jobForCurrent && (job?.state === "failed" || job?.state === "cancelled") ? "Fire it again" : "Fire it"}
                </Button>
              )}
            </div>
          </section>
          <aside className="panel stack">
            <h3>Provider and cost</h3>
            <dl className="kv">
              <dt>Builder</dt><dd>Kiln compiler on this computer <Badge>Not AI</Badge></dd>
              <dt>Estimated cost</dt><dd>0 (local, nothing is billed)</dd>
              <dt>Runs on</dt><dd>This computer only</dd>
              <dt>Typical time</dt><dd>Under a minute. Kiln Check plays the game at accelerated speed.</dd>
            </dl>
            <p className="small muted">Progress counts the real pipeline stages as they finish. Nothing is estimated.</p>
          </aside>
        </div>
      ) : null}

      {step === "Play" ? (
        built ? (
          <div className="split">
            <section className="panel stack" aria-labelledby="play-title">
              <div className="panel-head"><h2 id="play-title">{built.runtime_validated ? "Fired and ready to play." : "Built, not checked in the runtime."}</h2>
                {built.runtime_validated ? <Badge kind="success"><Icon name="check" size={12} />Kiln Check passed</Badge> : <Badge kind="warning">Not runtime-checked</Badge>}</div>
              <div className="card-media" style={{ borderRadius: 12, overflow: "hidden" }}><Capture release={built} /></div>
              <div className="row">
                <Button variant="primary" size="lg" icon="play" loading={launch.starting} disabled={launch.active} shortcut={launch.active ? undefined : playKey}
                  onClick={() => launch.start(`/releases/${built.id}/launch`)}>
                  {launch.active ? "Playing" : "Play in Kiln"}
                </Button>
                <LinkButton href={`${base}/publish`} icon="publish">{built.listed ? "Published locally" : "Publish locally"}</LinkButton>
              </div>
              <LaunchStatus state={launch} />
              <p className="small muted">The game opens in a separate native window. Release <span className="mono">{built.id}</span>, revision {built.revision}.</p>
            </section>
            <aside className="panel stack">
              <h3>Change it and build again</h3>
              <p className="secondary">Edit the world, rules or objects, or ask the Kiln Director. Each change is a new revision; building again creates a new release and keeps this one.</p>
              <div className="stack-sm">
                <LinkButton href={`${base}/world`} icon="world">World Studio</LinkButton>
                <LinkButton href={`${base}/gameplay`} icon="gameplay">Gameplay Studio</LinkButton>
                <LinkButton href={`${base}/playtest`} icon="playtest">Playtest and native editor</LinkButton>
              </div>
            </aside>
          </div>
        ) : (
          <section className="panel stack">
            <h2>Nothing to play yet</h2>
            <p className="secondary">Revision {project.current_revision} hasn&apos;t been built. {project.builds > 0 ? <>Earlier builds are listed under <Link className="link" href={`${base}/publish`}>Publish</Link>.</> : null}</p>
            <div><Button variant="primary" icon="fire" onClick={() => setStep("Fire")}>Go to Fire</Button></div>
          </section>
        )
      ) : null}
    </div>
  );
}
