"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, errorMessage } from "@/lib/api";
import { formatWhen, titleCase } from "@/lib/format";
import type { Interpretation, Project, ProjectSummary, Template, Provider } from "@/lib/types";
import { Badge, Button, ErrorState, Field, Icon, LinkButton, Loading, Notice, useLoad, useToast } from "@/components/ui";

const EXAMPLES = [
  "A forest survival game at dusk where I gather wood and stone and craft a camp",
  "Explore a large tropical island and recover the parts of a rescue signal",
  "Scavenge supplies from an abandoned industrial yard guarded by a hostile drone",
];
const DRAFT_KEY = "quanta.create.draft";

export default function CreatePage() {
  const router = useRouter();
  const toast = useToast();
  const [prompt, setPrompt] = useState("");
  const [name, setName] = useState("");
  const [choices, setChoices] = useState<Record<string, string>>({});
  const [interpretation, setInterpretation] = useState<Interpretation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [working, setWorking] = useState<"interpret" | "create" | string | null>(null);
  const templates = useLoad<{ templates: Template[]; provider: Provider }>("templates", (signal) => api("/templates", { signal }));
  const recent = useLoad<{ projects: ProjectSummary[] }>("recent", (signal) => api("/projects", { signal }));

  // The draft survives navigation and reloads; it is cleared only when a project is actually created.
  // Arriving from the home prompt console (?interpret=1) interprets the draft straight away.
  const [autoInterpret, setAutoInterpret] = useState(false);
  useEffect(() => {
    try {
      const saved = JSON.parse(window.localStorage.getItem(DRAFT_KEY) ?? "{}") as { prompt?: string; name?: string };
      if (saved.prompt) setPrompt(saved.prompt);
      if (saved.name) setName(saved.name);
      if (saved.prompt && new URLSearchParams(window.location.search).get("interpret") === "1") setAutoInterpret(true);
    } catch { /* ignore a corrupt draft */ }
  }, []);
  useEffect(() => {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ prompt, name }));
  }, [prompt, name]);

  const interpret = async (nextChoices: Record<string, string> = choices) => {
    setWorking("interpret"); setError(null);
    try {
      setInterpretation(await api<Interpretation>("/director/interpret", { method: "POST", body: { prompt, choices: nextChoices } }));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setWorking(null);
    }
  };

  const create = async (body: Record<string, unknown>, key: string) => {
    setWorking(key); setError(null);
    try {
      const project = await api<Project>("/projects", { method: "POST", body, idempotent: true });
      window.localStorage.removeItem(DRAFT_KEY);
      toast("success", `Blueprint created for “${project.name}”`);
      router.push(`/projects/${project.id}/game`);
    } catch (err) {
      if (err instanceof ApiError && err.code === "director.choice_required" && err.details) {
        setInterpretation(err.details as unknown as Interpretation);
      } else {
        setError(errorMessage(err));
      }
      setWorking(null);
    }
  };

  useEffect(() => {
    if (!autoInterpret || prompt.trim().length === 0) return;
    setAutoInterpret(false);
    window.history.replaceState(null, "", "/create");
    void interpret({});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoInterpret, prompt]);

  const choose = (field: string, value: string) => {
    const next = { ...choices, [field]: value };
    setChoices(next);
    void interpret(next);
  };
  const cleanName = name.trim();
  return (
    <div className="stack-lg">
      <div className="page-head">
        <div><h1>New project</h1><p>Describe a small first-person game, or start from a template. You&apos;ll review an editable blueprint before anything is built.</p></div>
        {templates.data ? <Badge kind="info">{templates.data.provider.label}{templates.data.provider.ai ? " · AI" : " · not AI"}</Badge> : null}
      </div>

      <form className="panel stack" onSubmit={(e) => { e.preventDefault(); if (prompt.trim()) void interpret(); }}>
        <Field label="Describe your game" hint="Supported today: forest, island or industrial worlds; survival, exploration or scavenging; day, dusk or overcast. Up to 2000 characters.">
          {(id, describedBy) => <textarea id={id} aria-describedby={describedBy} className="textarea" maxLength={2000} value={prompt}
            placeholder="A forest survival game at dusk where I gather resources and craft a camp"
            onChange={(e) => { setPrompt(e.target.value); setInterpretation(null); setChoices({}); }} />}
        </Field>
        <div className="chips" aria-label="Example descriptions">
          {EXAMPLES.map((example) => <button key={example} type="button" className="chip" onClick={() => { setPrompt(example); setInterpretation(null); setChoices({}); }}>{example}</button>)}
        </div>
        <div className="form-grid">
          <Field label="Project name (optional)" hint="Leave blank to name it after the world and game type.">
            {(id, describedBy) => <input id={id} aria-describedby={describedBy} className="input" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />}
          </Field>
        </div>
        <div className="row">
          <Button variant={interpretation?.status === "ok" ? "secondary" : "primary"} size="lg" type="submit" loading={working === "interpret"} disabled={prompt.trim().length === 0}>Interpret description</Button>
          <span className="small muted">Keyword and template matching only. No model is called and nothing leaves this computer.</span>
        </div>

        {error ? <Notice kind="error" title="That didn't work" action={<Button onClick={() => interpret()} icon="refresh">Retry</Button>}>{error} Your text is still here.</Notice> : null}

        {interpretation ? (
          <div className="stack" aria-live="polite">
            <hr className="divider" />
            <h3>How this was understood</h3>
            {interpretation.provider.ai ? <p className="small muted">Interpreted by {interpretation.provider.label}{interpretation.provider.model ? ` (${interpretation.provider.model})` : ""}. It can only choose supported settings; the blueprint is built and checked locally.</p> : null}
            {interpretation.fallback ? <Notice kind="warning" title="The hosted interpreter wasn't used">{interpretation.fallback.reason} The deterministic interpreter was used instead.</Notice> : null}
            {interpretation.interpreted.length > 0 ? (
              <dl className="kv">
                {interpretation.interpreted.map((i) => (
                  <div key={i.field} style={{ display: "contents" }}>
                    <dt>{titleCase(i.field)}</dt>
                    <dd>{String(i.value)} <span className="small muted">· {i.source === "keyword" ? `matched “${i.matched}”` : i.source === "default" ? "default" : i.source === "hosted_ai" ? "chosen by Claude" : i.source}</span></dd>
                  </div>
                ))}
              </dl>
            ) : null}
            {interpretation.unsupported.map((u) => (
              <Notice key={u.term} kind="warning" title={`“${u.term}” isn't ready for the kiln yet`}>{u.message} It will be left out of the blueprint.</Notice>
            ))}
            {interpretation.choices.map((choice) => (
              <fieldset key={choice.field} className="panel stack-sm" style={{ padding: 16 }}>
                <legend className="field-label" style={{ padding: "0 6px" }}>Choose a {choice.field}</legend>
                <p className="secondary">{choice.reason}</p>
                <div className="row-tight">
                  {choice.options.map((option) => (
                    <Button key={option} aria-pressed={choices[choice.field] === option} onClick={() => choose(choice.field, option)}
                      variant={choices[choice.field] === option ? "primary" : "secondary"}>
                      {templates.data?.templates.find((t) => t.id === option)?.name ?? titleCase(option)}
                    </Button>
                  ))}
                </div>
              </fieldset>
            ))}
            {interpretation.status === "ok" ? (
              <div className="row">
                <Button variant="primary" size="lg" icon="spark" loading={working === "create"}
                  onClick={() => create({ prompt, choices, ...(cleanName ? { name: cleanName } : {}) }, "create")}>Create blueprint</Button>
                <span className="small muted">Creates a project and opens Game Studio. Nothing is built yet.</span>
              </div>
            ) : null}
          </div>
        ) : null}
      </form>

      <section aria-labelledby="templates-title" className="stack" id="templates">
        <h2 id="templates-title">Start from a template</h2>
        {templates.data === null && templates.loading ? <Loading label="Loading templates" /> : null}
        {templates.data === null && templates.error ? <ErrorState error={templates.error} onRetry={templates.reload} /> : null}
        <div className="grid">
          {templates.data?.templates.map((t) => (
            <article key={t.id} className="tile">
              <div className="row-tight"><Badge>{titleCase(t.biome)}</Badge><Badge>{titleCase(t.genre)}</Badge></div>
              <h3>{t.name}</h3>
              <p>{t.summary}</p>
              <div style={{ marginTop: "auto" }}>
                <Button loading={working === t.id} disabled={working !== null && working !== t.id}
                  onClick={() => create({ template_id: t.id, ...(cleanName ? { name: cleanName } : {}) }, t.id)}>Use this template</Button>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section aria-labelledby="recent-title" className="stack">
        <div className="spread"><h2 id="recent-title">Recent projects</h2><LinkButton href="/projects" variant="ghost">All projects</LinkButton></div>
        {recent.data && recent.data.projects.length === 0 ? <p className="muted">No projects yet.</p> : null}
        <div className="grid">
          {recent.data?.projects.slice(0, 4).map((p) => (
            <Link key={p.id} href={`/projects/${p.id}`} className="tile" style={{ minHeight: 0 }}>
              <h3 className="truncate">{p.name}</h3>
              <p className="small">{titleCase(p.genre)} · {titleCase(p.biome)} · revision {p.current_revision}</p>
              <span className="small muted">Edited {formatWhen(p.updated_at)}</span>
            </Link>
          ))}
        </div>
      </section>

      <section aria-labelledby="shortcuts-title" className="stack">
        <h2 id="shortcuts-title">Studios</h2>
        <p className="secondary">Studios open inside a project. <Link className="link" href="/studios">See what each studio does</Link>.</p>
        <div className="row-tight"><Icon name="info" size={16} /><span className="small muted">Character Studio and Sound Studio are planned and not available in this pre-alpha.</span></div>
      </section>
    </div>
  );
}
