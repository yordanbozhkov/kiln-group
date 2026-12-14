"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, errorMessage, isFinal } from "@/lib/api";
import { count, titleCase } from "@/lib/format";
import type { Capabilities, Job, ValidationReport } from "@/lib/types";
import { Capture } from "@/components/GameCard";
import { JobProgress } from "@/components/JobProgress";
import { LaunchStatus, useLaunch } from "@/components/launch";
import { useProject } from "@/components/project";
import { Badge, Button, Diagnostics, ErrorDetails, Field, Icon, LinkButton, Loading, Notice, Quest, moveFocusByArrows, useLoad, usePoller, useToast } from "@/components/ui";
import { useAction } from "@/components/Prefs";
import { NewGameOrigin } from "@/components/newgame";
import { playSound } from "@/lib/sound";

/** The provider id the API records for keyword matching on this computer (engine/quanta_engine/director.py PROVIDER). */
const LOCAL_PROVIDER = "local-deterministic";
const SOURCE_NAMES: Record<string, string> = {
  hosted_ai: "chosen by the hosted AI model", default: "default, nothing in the description set it", choice: "your choice",
  template: "from the template", close_match: "closest match", preset: "from the preset",
};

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
  // Who read the description is recorded on the project when it is created; it is not what the provider is today.
  const originProvider = project.origin.provider;
  const readByModel = (project.origin.interpreted ?? []).some((i) => i.source === "hosted_ai") || (originProvider !== undefined && originProvider !== LOCAL_PROVIDER);
  const readBy: "model" | "keywords" | "unknown" = readByModel ? "model" : originProvider === LOCAL_PROVIDER ? "keywords" : "unknown";
  const readLabel = readByModel && caps.data && caps.data.provider.ai && caps.data.provider.id === originProvider ? caps.data.provider.label : null;
  const validation = useLoad<ValidationReport>(`validate:${project.id}:${project.current_revision}`,
    (signal) => api(`${base}/validate`, { method: "POST", signal }));

  // ---- Define -------------------------------------------------------------------------------------
  const [title, setTitle] = useState(spec.title);
  const [description, setDescription] = useState(spec.description);
  const [genre, setGenre] = useState(spec.genre);
  // When the project changes underneath (a save, an undo, "Reload latest" after a conflict), a field follows the new
  // revision only if it was not being edited. Text that was typed and not saved stays where it is.
  const synced = useRef({ title: spec.title, description: spec.description, genre: spec.genre });
  useEffect(() => {
    const was = synced.current;
    setTitle((value) => value === was.title ? spec.title : value);
    setDescription((value) => value === was.description ? spec.description : value);
    setGenre((value) => value === was.genre ? spec.genre : value);
    synced.current = { title: spec.title, description: spec.description, genre: spec.genre };
  }, [spec.title, spec.description, spec.genre]);
  const dirty = title !== spec.title || description !== spec.description || genre !== spec.genre;
  const titleError = title.trim().length === 0 ? "A title is required" : null;
  const saveDefinition = () => command("game.describe", { title: title.trim(), description, genre });

  // ---- Generate -----------------------------------------------------------------------------------
  const [job, setJob] = useState<Job | null>(null);
  const [jobError, setJobError] = useState<unknown>(null);
  /** True while the status checks are failing. The build itself carries on (or resumes) on the server. */
  const [lost, setLost] = useState(false);
  /** Set when a build request started nothing new, so the page can say so. */
  const [reused, setReused] = useState<Job["reused"] | null>(null);
  const [starting, setStarting] = useState(false);
  const finished = useRef<string | null>(null);
  const poller = usePoller(700);

  // One request at a time; it stops when this page is left, waits while the tab is hidden, and after a failed try
  // waits longer each time instead of asking every 700 ms.
  const watch = useCallback((id: string) => {
    poller.start(async (signal) => {
      let next: Job;
      try {
        next = await api<Job>(`/jobs/${id}`, { signal });
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return false;
        if (isFinal(err)) { setLost(false); setJobError(err); return false; }      // the build record is gone: asking again cannot help
        setLost(true);
        throw err;
      }
      setJob(next);
      setLost(false);
      if (LIVE.includes(next.state)) return true;
      if (next.state === "succeeded" && finished.current !== next.id) {
        finished.current = next.id;
        reload();
        setStep("Play");
        playSound("fire_ready");
        // "Ready to play" only when Kiln Check really played it; a build whose check was skipped says so (WEB-3).
        const checked = next.stages.some((s) => s.name === "runtime_validation" && s.state === "succeeded");
        toast(checked ? "success" : "info", checked ? "Fired and ready to play." : "Built. Kiln Check did not run, so it was not played through in the runtime.",
          { title: checked ? "World ready" : "Built, not checked", icon: "kiln", action: next.release_id ? { label: "Game page", href: `/games/${next.release_id}` } : undefined });
        window.dispatchEvent(new Event("kiln:progress"));       // the header re-reads the builder's level
      } else if (next.state === "failed" && finished.current !== next.id) {
        finished.current = next.id;
        toast("error", `${next.error?.message ?? "The build failed."} No release was created. The stages and the reason are on this page.`, { title: "Build failed" });
      }
      return false;
    });
  }, [poller, reload, toast]);

  useEffect(() => {
    // Resume watching a job that was already running for this project (for example after a page reload).
    const controller = new AbortController();
    api<{ jobs: Job[] }>(`/jobs?project_id=${encodeURIComponent(project.id)}`, { signal: controller.signal }).then((res) => {
      if (controller.signal.aborted) return;
      const latest = res.jobs[0];
      if (!latest) return;
      if (LIVE.includes(latest.state)) { setJob(latest); setStep("Fire"); watch(latest.id); }
      else if (latest.base_revision === project.current_revision) setJob(latest);
    }, () => undefined);
    // "Fire it" from another project page arrives here with #fire.
    if (window.location.hash === "#fire") setStep("Fire");
    if (window.location.hash === "#define") setStep("Define");      // "write a new description" from the Publish page
    return () => { controller.abort(); poller.stop(); };
    // Runs once per project: a later revision must not restart the watch.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project.id]);

  const generate = async (rebuild = false) => {
    setStarting(true); setJobError(null); setReused(null);
    try {
      const created = await api<Job>(`${base}/jobs`, { method: "POST", idempotent: true,
        body: rebuild ? { expected_revision: project.current_revision, rebuild: true } : { expected_revision: project.current_revision } });
      setJob(created);
      setReused(created.reused ?? null);
      if (created.reused === "built") {
        // This revision already has a build. Nothing new was queued; show the build that exists.
        finished.current = created.id;
        reload();
        return;
      }
      if (!created.reused) playSound("fire_start");
      if (LIVE.includes(created.state)) watch(created.id);
    } catch (err) {
      if (err instanceof ApiError && err.code === "revision.conflict") { reload(); setJobError("The project changed while this page was open. It has been reloaded. Check the change, then build it again."); }
      else setJobError(err);
    } finally {
      setStarting(false);
    }
  };
  const cancel = async () => {
    if (!job) return;
    try {
      setJob(await api<Job>(`/jobs/${job.id}/cancel`, { method: "POST", idempotent: true }));
    } catch (err) {
      if (err instanceof ApiError && err.code === "job.finishing") {
        // Too late to cancel: the build is being delivered. Say so plainly and keep watching it finish.
        toast("info", `${err.message}. It will finish in a moment.`, { title: "Too late to cancel" });
        watch(job.id);
      } else toast("error", errorMessage(err), { error: err });
    }
  };

  const launch = useLaunch();
  const canPlay = step === "Play" && built !== null && !launch.active && !launch.starting;
  const playKey = useAction("play", () => { if (built) void launch.start(`/releases/${built.id}/launch`); }, canPlay);
  const report = validation.data;
  const jobLive = job !== null && LIVE.includes(job.state);
  const jobForCurrent = job !== null && job.base_revision === project.current_revision;
  const canFire = !jobLive && !built && !starting && !(report !== null && !report.releasable);
  // Continue: the next step. Fire it: go to the Fire step, and from there start the build.
  const nextStep = STEPS[STEPS.indexOf(step) + 1] as Step | undefined;
  const continueKey = useAction("continue", () => { if (nextStep) setStep(nextStep); }, nextStep !== undefined);
  const fireKey = useAction("fire", () => { if (step !== "Fire") setStep("Fire"); else if (canFire) void generate(); });
  const stepState = (s: Step): "done" | "todo" => {
    if (s === "Imagine") return "done";
    if (s === "Define") return spec.title && spec.objectives.length > 0 ? "done" : "todo";
    if (s === "Configure") return report?.releasable ? "done" : "todo";
    if (s === "Fire") return built ? "done" : "todo";
    return "todo";
  };

  return (
    <div className="stack">
      <ol className="stepper" aria-label="Game Studio steps" onKeyDown={(e) => moveFocusByArrows(e, "button")}>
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
                    <dt>{titleCase(i.field)}</dt><dd>{String(i.value)} <span className="small muted">· {i.source === "keyword" ? `matched “${i.matched}”` : SOURCE_NAMES[i.source] ?? titleCase(i.source).toLowerCase()}</span></dd>
                  </div>
                ))}
              </dl>
              {(project.origin.unsupported ?? []).map((u) => <Notice key={u.term} kind="warning" title={`“${u.term}” was left out`}>{u.message}</Notice>)}
              <p className="small muted" data-testid="read-by">{readBy === "model"
                ? `The description was read by ${readLabel ?? "a hosted AI model"} when the project was created: the text was sent to that service then. It is not read again. Every edit from here on is made on this computer: edit the blueprint directly.`
                : readBy === "keywords"
                  ? "The description was read by keyword matching on this computer, not by an AI model. It is not read again after the project is created: edit the blueprint directly instead."
                  : "The description was read once, when the project was created, and is not read again: edit the blueprint directly instead."}</p>
            </>
          ) : project.origin.kind === "preset" && project.new_game?.preset ? (
            <>
              <NewGameOrigin info={project.new_game} prompt={project.origin.prompt} unsupported={project.origin.unsupported} conflicts={project.origin.conflicts} />
              <p className="small muted" data-testid="read-by">These were the starting choices. Everything in the blueprint can be changed in the next steps. {readBy === "model"
                ? `A description is read once, by ${readLabel ?? "a hosted AI model"}; the edits after that are made on this computer.`
                : readBy === "keywords" ? "A description is read once, by keyword matching on this computer, not by an AI model."
                  : "A description is read once, when the project is created."}</p>
            </>
          ) : (
            <p className="secondary">This project started from {project.origin.kind === "template" ? `the ${titleCase(project.origin.template_id ?? "")} template` : `a ${project.origin.kind}`}, so there is no description to interpret. Everything in the blueprint is editable in the next steps.</p>
          )}
          <div><Button variant="primary" shortcut={continueKey} onClick={() => setStep("Define")}>Continue to Define</Button></div>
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
            <Button shortcut={continueKey} onClick={() => setStep("Configure")}>Continue to Configure</Button>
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
            <div><Button variant="primary" shortcut={continueKey} onClick={() => setStep("Fire")}>Continue to Fire</Button></div>
          </section>
          <aside className="panel stack" aria-labelledby="validation-title">
            <div className="panel-head"><h3 id="validation-title">Validation</h3><Button variant="ghost" icon="refresh" onClick={validation.reload}>Re-check</Button></div>
            {report === null && validation.loading ? <Loading label="Validating" /> : null}
            {report === null && validation.error ? <Notice kind="error" title="The blueprint could not be checked">{validation.error}<ErrorDetails error={validation.failure ?? validation.error} /></Notice> : null}
            {report ? (
              <>
                {report.releasable
                  ? <Notice kind="success" title="No blocking problems">Checked: {report.checks.join(", ")}.</Notice>
                  : <Notice kind="error" title={`${report.errors} problem${report.errors === 1 ? "" : "s"} block the build`}>Fix these, then build the game.</Notice>}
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
            {jobError ? <Notice kind="error" title="The build didn't start">{typeof jobError === "string" ? jobError : errorMessage(jobError)}<ErrorDetails error={jobError} /></Notice> : null}
            {lost && jobLive ? <Notice kind="warning" title="Kiln is not answering right now">The build carries on by itself. This page keeps asking and will catch up when Kiln&apos;s local service answers.</Notice> : null}
            {reused === "running" ? <Notice kind="info">A build of this revision was already running, so no second one was started. This is that build.</Notice> : null}
            {job && (jobLive || jobForCurrent) ? <JobProgress job={job} stageNames={caps.data?.job_stages ?? job.stages.map((s) => s.name)} size={jobLive ? "large" : "medium"}
                tip={spec.objectives[0] ? <>First objective when it&apos;s ready: {spec.objectives[0].label}.</> : undefined} /> : null}
            {jobLive && job && job.base_revision !== project.current_revision ? (
              <Notice kind="warning">This job is building revision {job.base_revision}. The project is now at revision {project.current_revision}; build again afterwards to include the latest changes.</Notice>
            ) : null}
            <div className="row">
              {jobLive ? (
                <Button icon="stop" onClick={cancel} disabled={job?.state === "cancel_requested"}>{job?.state === "cancel_requested" ? "Cancelling…" : "Cancel build"}</Button>
              ) : built ? (
                <>
                  <Button variant="primary" icon="play" onClick={() => setStep("Play")}>Go to Play</Button>
                  <Button icon="refresh" loading={starting} disabled={report !== null && !report.releasable} onClick={() => void generate(true)}>Build again</Button>
                  <span className="small muted" data-testid="already-built">
                    {reused === "built" ? "This revision is already built, so nothing new was built. " : `Revision ${project.current_revision} is already built. `}
                    Build again only if this build looks wrong; to build something different, change the project first.
                  </span>
                </>
              ) : (
                <Button variant="primary" size="lg" icon="fire" loading={starting} disabled={report !== null && !report.releasable} shortcut={canFire ? fireKey : undefined} onClick={() => void generate()}>
                  {jobForCurrent && (job?.state === "failed" || job?.state === "cancelled") ? "Build again" : "Fire it"}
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
              <dt>How it is checked</dt><dd>Kiln Check plays the game at accelerated speed. How long that takes depends on the game and on this computer.</dd>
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
              {/* The actions come first, right under the heading, so they are on screen without scrolling. */}
              <div className="row">
                <Button variant="primary" size="lg" icon="play" loading={launch.starting} disabled={launch.active} shortcut={launch.active ? undefined : playKey}
                  onClick={() => launch.start(`/releases/${built.id}/launch`)}>
                  {launch.active ? "Playing" : "Play in Kiln"}
                </Button>
                <LinkButton href={`${base}/publish`} icon="publish">{built.listed ? "Published locally" : "Publish locally"}</LinkButton>
              </div>
              <LaunchStatus state={launch} />
              <p className="small muted">The game opens in a separate native window on this computer.</p>
              <div className="card-media play-capture"><Capture release={built} /></div>
              <details className="error-details">
                <summary>Details</summary>
                <dl>
                  <dt>Release id</dt><dd className="mono">{built.id}</dd>
                  <dt>Revision</dt><dd className="mono">{built.revision}</dd>
                  <dt>Runtime</dt><dd className="mono">{built.runtime_version}</dd>
                </dl>
              </details>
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
