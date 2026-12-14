"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { titleCase } from "@/lib/format";
import type { Capabilities, Entity, GameSpec, ModuleInfo, ModuleRef, Objective, Rule, TimeLimit } from "@/lib/types";
import { useProject } from "@/components/project";
import { Badge, Button, ConfirmDialog, Diagnostics, ErrorDetails, ErrorState, Field, IconButton, Loading, Notice, NumberField, SupportBadge, useLoad } from "@/components/ui";

const EVENT_TEXT: Record<string, string> = {
  "player.joined": "the player starts the game", "area.entered": "the player reaches a marker", "item.collected": "an item is collected",
  "crafting.completed": "something is crafted", "entity.destroyed": "an object is destroyed (a hostile, crate, rock or tree)", "timer.completed": "a timer runs out",
  "objective.completed": "an objective is completed",
};
const FREQUENCY_TEXT: Record<string, string> = { once_per_player: "once per player", once_per_session: "once per session", every_occurrence: "every time" };
const KIND_TEXT: Record<string, string> = { npc: "hostile", loot: "crate or cache", resource: "resource (tree, rock, bush)", marker: "marker", prop: "prop" };
/** Conditions about the entity an event is about (runtime 0.1.2): only for these events. */
const ENTITY_EVENTS = ["entity.destroyed", "area.entered"];
const OBJECTIVE_TEXT: Record<string, string> = { collect: "Hold items", craft: "Craft an item", reach: "Reach a marker", defeat: "Defeat a hostile", use: "Use something at a marker" };

function nextId(prefix: string, taken: string[]): string {
  for (let n = taken.length + 1; ; n++) {
    const id = `${prefix}_${n}`;
    if (!taken.includes(id)) return id;
  }
}

function describeRule(rule: Rule, spec: GameSpec): string {
  const item = (id?: string) => spec.items.find((i) => i.id === id)?.name ?? id ?? "?";
  const objective = (id?: string) => spec.objectives.find((o) => o.id === id)?.label ?? id ?? "?";
  const when = `When ${EVENT_TEXT[rule.event] ?? rule.event}`;
  const timer = rule.event === "timer.completed" && rule.seconds ? ` after ${rule.seconds} s${rule.frequency === "every_occurrence" ? ", and every " + rule.seconds + " s after that" : ""}` : "";
  const condition = rule.condition.type === "item_quantity_at_least" ? `, if the player holds at least ${rule.condition.quantity} ${item(rule.condition.target_id)}`
    : rule.condition.type === "objective_is" ? `, if the active objective is “${objective(rule.condition.target_id)}”`
    : rule.condition.type === "entity_is" ? `, if it is ${rule.condition.target_id}`
    : rule.condition.type === "entity_kind_is" ? `, if it is a ${KIND_TEXT[rule.condition.target_id ?? ""] ?? rule.condition.target_id}` : "";
  const a = rule.action;
  const action = a.type === "grant_item" ? `give ${a.quantity} ${item(a.target_id)}` : a.type === "remove_item" ? `take ${a.quantity} ${item(a.target_id)}`
    : a.type === "complete_objective" ? `complete “${objective(a.target_id)}”` : a.type === "notify" ? `show “${a.message}”`
    : a.type === "win_session" ? "the player wins" : a.type === "fail_session" ? `the player loses: “${a.message}”` : "end the session";
  return `${when}${timer}${condition}: ${action} (${FREQUENCY_TEXT[rule.frequency] ?? rule.frequency}).`;
}

/** Targets an objective of each type may point at, taken from the current specification. */
function objectiveTargets(spec: GameSpec, type: string): { id: string; label: string }[] {
  if (type === "collect") return spec.items.map((i) => ({ id: i.id, label: i.name }));
  if (type === "craft") return spec.recipes.map((r) => ({ id: r.output.item_id, label: spec.items.find((i) => i.id === r.output.item_id)?.name ?? r.output.item_id }))
    .filter((t, i, all) => all.findIndex((x) => x.id === t.id) === i);
  if (type === "reach") return spec.entities.filter((e) => e.kind === "marker").map((e) => ({ id: e.id, label: `Marker ${e.id}` }));
  // A "use" objective needs a marker that has a use step (light the campfire, open the gate).
  if (type === "use") return spec.entities.flatMap((e) => {
    const step = (e as { use?: { label?: string } }).use;
    return e.kind === "marker" && step ? [{ id: e.id, label: step.label ? `${step.label} (${e.id})` : `Marker ${e.id}` }] : [];
  });
  return spec.entities.filter((e) => e.kind === "npc").map((e) => ({ id: e.id, label: `Hostile ${e.id}` }));
}

function ModuleCard({ info, enabled }: { info: ModuleInfo; enabled: ModuleRef | undefined }) {
  const { project, command, busy } = useProject();
  const [config, setConfig] = useState<ModuleRef["config"]>(enabled?.config ?? {});
  const [confirmOff, setConfirmOff] = useState(false);
  useEffect(() => { setConfig(enabled?.config ?? {}); }, [enabled]);
  const dirty = enabled !== undefined && JSON.stringify(config) !== JSON.stringify(enabled.config);
  const missing = info.dependencies.filter((d) => !project.spec.modules.some((m) => m.id === d.id));
  const dependants = project.spec.modules.filter((m) => m.id !== info.id).map((m) => m.id);
  const fields = Object.entries(info.config_fields);

  return (
    <article className="panel stack-sm" style={{ padding: 16 }}>
      <div className="spread">
        <div className="row-tight"><h3>{titleCase(info.id)}</h3><SupportBadge support={info.support} />{enabled ? <Badge kind="accent">Enabled</Badge> : null}</div>
        {enabled ? (
          <Button variant="ghost" disabled={busy} onClick={() => setConfirmOff(true)}>Disable</Button>
        ) : info.support === "planned" ? null : (
          <Button disabled={busy || missing.length > 0} onClick={() => command("module.enable", { id: info.id, version: info.version, config: info.default_config })}>Enable</Button>
        )}
      </div>
      <p className="secondary">{info.description}</p>
      <p className="small muted">Requires: {info.dependencies.length > 0 ? info.dependencies.map((d) => titleCase(d.id)).join(", ") : "nothing"}</p>
      {!enabled && info.support === "planned" ? <p className="small muted">That mechanic isn&apos;t ready for the kiln yet, so it can&apos;t be enabled.</p> : null}
      {!enabled && info.support !== "planned" && missing.length > 0 ? <Notice kind="warning">Enable {missing.map((d) => titleCase(d.id)).join(" and ")} first.</Notice> : null}
      {info.support === "experimental" && enabled ? <Notice kind="warning">Experimental: sentry drones that patrol and chase in straight lines, and a sentry turret that fires from range. Behaviour may change.</Notice> : null}
      {enabled && fields.length > 0 ? (
        <form className="stack-sm" onSubmit={(e) => { e.preventDefault(); if (dirty) void command("module.configure", { id: info.id, version: enabled.version, config }); }}>
          <div className="form-grid">
            {fields.map(([key, spec]) => spec.type === "boolean" ? (
              <label key={key} className="checkbox">
                <input type="checkbox" checked={Boolean(config[key])} onChange={(e) => setConfig((c) => ({ ...c, [key]: e.target.checked }))} />{titleCase(key)}
              </label>
            ) : (
              <NumberField key={key} label={titleCase(key)} value={Number(config[key] ?? spec.minimum ?? 0)} min={spec.minimum ?? 0} max={spec.maximum ?? 100}
                onChange={(v) => setConfig((c) => ({ ...c, [key]: v }))} />
            ))}
          </div>
          <div className="row-tight">
            <Button variant="primary" type="submit" loading={busy} disabled={!dirty}>Save {titleCase(info.id)} settings</Button>
            {dirty ? <Button variant="ghost" onClick={() => setConfig(enabled.config)}>Discard</Button> : null}
          </div>
        </form>
      ) : null}
      <ConfirmDialog open={confirmOff} title={`Disable ${titleCase(info.id)}?`} confirmLabel="Disable module" busy={busy} onClose={() => setConfirmOff(false)}
        onConfirm={async () => { await command("module.disable", { id: info.id }); setConfirmOff(false); }}
        body={<>The change is validated first. If other enabled modules ({dependants.map(titleCase).join(", ")}) or objectives depend on it, it will be refused with the reason and nothing changes.</>} />
    </article>
  );
}

function ObjectivesEditor({ types }: { types: string[] }) {
  const { project, command, busy } = useProject();
  const spec = project.spec;
  const [draft, setDraft] = useState<Objective[]>(spec.objectives);
  useEffect(() => { setDraft(spec.objectives); }, [spec.objectives]);
  const dirty = JSON.stringify(draft) !== JSON.stringify(spec.objectives);
  const [type, setType] = useState("collect");
  const targets = objectiveTargets(spec, type);
  const [target, setTarget] = useState("");
  const [quantity, setQuantity] = useState(1);
  const [label, setLabel] = useState("");
  const targetId = targets.some((t) => t.id === target) ? target : targets[0]?.id ?? "";
  const fixedQuantity = type === "reach" || type === "defeat" || type === "use";

  const move = (index: number, delta: number) => setDraft((list) => {
    const next = [...list];
    const [moved] = next.splice(index, 1);
    next.splice(index + delta, 0, moved);
    return next;
  });
  const add = () => {
    const name = targets.find((t) => t.id === targetId)?.label ?? targetId;
    const text = label.trim() || (type === "collect" ? `Collect ${quantity} ${name}` : type === "craft" ? `Craft ${name}` : type === "reach" ? `Reach ${name}` : type === "use" ? name.replace(/ \([^)]*\)$/, "") : `Defeat ${name}`);
    setDraft((list) => [...list, { id: nextId("objective", list.map((o) => o.id)), type: type as Objective["type"], target_id: targetId, quantity: fixedQuantity ? 1 : quantity, label: text.slice(0, 100) }]);
    setLabel("");
  };
  const emptyLabel = draft.some((o) => o.label.trim().length === 0);

  return (
    <section className="panel stack" aria-labelledby="objectives-title">
      <div className="panel-head"><h2 id="objectives-title">Objectives</h2>{dirty ? <Badge kind="warning">Unsaved changes</Badge> : null}</div>
      <p className="small muted">Completed in order. The session ends when the last one is done. Kiln Check must be able to complete every objective before a release is created.</p>
      <ol className="list">
        {draft.map((o, i) => (
          <li key={o.id} className="list-item">
            <span className="mono muted" aria-hidden="true">{i + 1}</span>
            <div className="grow stack-sm">
              <label className="sr-only" htmlFor={`objective-${o.id}`}>Label for objective {i + 1}</label>
              <input id={`objective-${o.id}`} className="input" maxLength={100} value={o.label} aria-invalid={o.label.trim() === "" ? true : undefined}
                onChange={(e) => setDraft((list) => list.map((x) => x.id === o.id ? { ...x, label: e.target.value } : x))} />
              <span className="small muted">{OBJECTIVE_TEXT[o.type]} · target <span className="mono">{o.target_id}</span>{o.type === "collect" || o.type === "craft" ? ` · quantity ${o.quantity}` : ""}</span>
            </div>
            <IconButton label={`Move objective ${i + 1} up`} icon="chevron" style={{ transform: "rotate(-90deg)" }} disabled={i === 0} onClick={() => move(i, -1)} />
            <IconButton label={`Move objective ${i + 1} down`} icon="chevron" style={{ transform: "rotate(90deg)" }} disabled={i === draft.length - 1} onClick={() => move(i, 1)} />
            <IconButton label={`Delete objective ${i + 1}`} icon="trash" disabled={draft.length === 1} onClick={() => setDraft((list) => list.filter((x) => x.id !== o.id))} />
          </li>
        ))}
      </ol>
      <fieldset className="stack-sm">
        <legend className="field-label">Add an objective</legend>
        <div className="form-grid">
          <Field label="Type">
            {(id) => <select id={id} className="select" value={type} onChange={(e) => setType(e.target.value)}>{types.map((t) => <option key={t} value={t}>{OBJECTIVE_TEXT[t] ?? t}</option>)}</select>}
          </Field>
          <Field label="Target" error={targets.length === 0 ? `This project has nothing a “${OBJECTIVE_TEXT[type]}” objective can target.` : null}>
            {(id, describedBy) => <select id={id} aria-describedby={describedBy} className="select" value={targetId} disabled={targets.length === 0} onChange={(e) => setTarget(e.target.value)}>
              {targets.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}</select>}
          </Field>
          {!fixedQuantity ? <NumberField label="Quantity" value={quantity} min={1} max={10000} onChange={(v) => setQuantity(Math.round(v))} /> : null}
          <Field label="Label (optional)" hint="Shown to the player.">
            {(id, describedBy) => <input id={id} aria-describedby={describedBy} className="input" maxLength={100} value={label} onChange={(e) => setLabel(e.target.value)} />}
          </Field>
        </div>
        <div><Button icon="create" disabled={targets.length === 0} onClick={add}>Add to list</Button></div>
      </fieldset>
      <div className="row">
        <Button variant="primary" loading={busy} disabled={!dirty || emptyLabel} onClick={() => command("content.replace", { objectives: draft.map((o) => ({ ...o, label: o.label.trim() })) })}>Save objectives</Button>
        {dirty ? <Button variant="ghost" onClick={() => setDraft(spec.objectives)}>Discard</Button> : null}
        {emptyLabel ? <span className="field-error">Every objective needs a label.</span> : null}
      </div>
    </section>
  );
}

function RulesEditor({ options }: { options: Capabilities["rule_options"] }) {
  const { project, command, busy } = useProject();
  const spec = project.spec;
  const [event, setEvent] = useState(options.event[0]);
  const [condition, setCondition] = useState("always");
  const [conditionTarget, setConditionTarget] = useState("");
  const [conditionQuantity, setConditionQuantity] = useState(1);
  const [action, setAction] = useState("notify");
  const [actionTarget, setActionTarget] = useState("");
  const [actionQuantity, setActionQuantity] = useState(1);
  const [message, setMessage] = useState("");
  const [frequency, setFrequency] = useState("once_per_session");
  const [seconds, setSeconds] = useState(120);
  const items = spec.items.map((i) => ({ id: i.id, label: i.name }));
  const objectives = spec.objectives.map((o) => ({ id: o.id, label: o.label }));
  const pick = (list: { id: string }[], value: string) => list.some((x) => x.id === value) ? value : list[0]?.id ?? "";
  const entities = spec.entities.filter((e) => e.kind !== "prop").map((e) => ({ id: e.id, label: `${e.id} (${KIND_TEXT[e.kind] ?? e.kind})` }));
  const kinds = Object.keys(KIND_TEXT).filter((k) => spec.entities.some((e) => e.kind === k)).map((k) => ({ id: k, label: KIND_TEXT[k] }));
  const entityCondition = condition === "entity_is" || condition === "entity_kind_is";
  const conditionList = condition === "item_quantity_at_least" ? items : condition === "objective_is" ? objectives
    : condition === "entity_is" ? entities : condition === "entity_kind_is" ? kinds : [];
  const actionList = action === "grant_item" || action === "remove_item" ? items : action === "complete_objective" ? objectives : [];
  const needsMessage = action === "notify" || action === "fail_session";
  const problem = (condition !== "always" && conditionList.length === 0) ? "This condition has nothing to refer to in this project."
    : entityCondition && !ENTITY_EVENTS.includes(event) ? "“Which one” conditions work with “an object is destroyed” and “the player reaches a marker”."
    : (!["notify", "end_session", "win_session", "fail_session"].includes(action) && actionList.length === 0) ? "This action has nothing to refer to in this project."
    : needsMessage && message.trim().length === 0 ? (action === "notify" ? "Enter the message to show." : "Enter what the player is told when they lose.") : null;

  const create = async () => {
    const rule: Rule = {
      id: nextId("rule", spec.rules.map((r) => r.id)), event,
      condition: condition === "always" ? { type: "always" } : condition === "item_quantity_at_least" ? { type: condition, target_id: pick(items, conditionTarget), quantity: conditionQuantity }
        : { type: condition, target_id: pick(conditionList, conditionTarget) },
      action: needsMessage ? { type: action, message: message.trim() } : action === "end_session" || action === "win_session" ? { type: action }
        : action === "complete_objective" ? { type: action, target_id: pick(objectives, actionTarget) } : { type: action, target_id: pick(items, actionTarget), quantity: actionQuantity },
      frequency, ...(event === "timer.completed" ? { seconds } : {}),
    };
    if (await command("rule.create", rule as unknown as Record<string, unknown>)) setMessage("");
  };

  return (
    <section className="panel stack" aria-labelledby="rules-title">
      <div className="panel-head"><h2 id="rules-title">Rules</h2><Badge>{spec.rules.length} rule{spec.rules.length === 1 ? "" : "s"}</Badge></div>
      <p className="small muted">Rules are typed data: one event, one condition, one action. They are validated for unknown references and loops before saving, and the runtime limits how many can fire per tick.</p>
      {spec.rules.length === 0 ? <p className="muted">No rules yet.</p> : (
        <ul className="list">
          {spec.rules.map((rule) => (
            <li key={rule.id} className="list-item">
              <div className="grow"><div>{describeRule(rule, spec)}</div><div className="small muted mono">{rule.id}</div></div>
              <IconButton label={`Delete rule ${rule.id}`} icon="trash" disabled={busy} onClick={() => command("rule.delete", { id: rule.id })} />
            </li>
          ))}
        </ul>
      )}
      <fieldset className="stack-sm">
        <legend className="field-label">Add a rule</legend>
        <div className="form-grid">
          <Field label="When">
            {(id) => <select id={id} className="select" value={event} onChange={(e) => setEvent(e.target.value)}>{options.event.map((x) => <option key={x} value={x}>{EVENT_TEXT[x] ?? x}</option>)}</select>}
          </Field>
          <Field label="Only if">
            {(id) => <select id={id} className="select" value={condition} onChange={(e) => setCondition(e.target.value)}>
              <option value="always">always</option><option value="item_quantity_at_least">the player holds at least…</option><option value="objective_is">the active objective is…</option>
              <option value="entity_is">it is this one…</option><option value="entity_kind_is">it is a kind of thing…</option></select>}
          </Field>
          {event === "timer.completed" ? <NumberField label="After seconds" value={seconds} min={1} max={14400} onChange={(v) => setSeconds(Math.round(v))} /> : null}
          {condition !== "always" ? (
            <Field label={condition === "objective_is" ? "Objective" : condition === "entity_is" ? "Which one" : condition === "entity_kind_is" ? "Kind" : "Item"}>
              {(id) => <select id={id} className="select" value={pick(conditionList, conditionTarget)} onChange={(e) => setConditionTarget(e.target.value)}>{conditionList.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}</select>}
            </Field>
          ) : null}
          {condition === "item_quantity_at_least" ? <NumberField label="At least" value={conditionQuantity} min={1} max={10000} onChange={(v) => setConditionQuantity(Math.round(v))} /> : null}
          <Field label="Then">
            {(id) => <select id={id} className="select" value={action} onChange={(e) => setAction(e.target.value)}>
              <option value="notify">show a message</option><option value="grant_item">give an item</option><option value="remove_item">take an item</option>
              <option value="complete_objective">complete an objective</option><option value="win_session">the player wins</option>
              <option value="fail_session">the player loses</option><option value="end_session">end the session</option></select>}
          </Field>
          {needsMessage ? (
            <Field label={action === "notify" ? "Message" : "What the player is told"} hint="Up to 100 characters.">
              {(id, describedBy) => <input id={id} aria-describedby={describedBy} className="input" maxLength={100} value={message} onChange={(e) => setMessage(e.target.value)} />}
            </Field>
          ) : null}
          {actionList.length > 0 ? (
            <Field label={action === "complete_objective" ? "Objective" : "Item"}>
              {(id) => <select id={id} className="select" value={pick(actionList, actionTarget)} onChange={(e) => setActionTarget(e.target.value)}>{actionList.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}</select>}
            </Field>
          ) : null}
          {action === "grant_item" || action === "remove_item" ? <NumberField label="Quantity" value={actionQuantity} min={1} max={10000} onChange={(v) => setActionQuantity(Math.round(v))} /> : null}
          <Field label="How often">
            {(id) => <select id={id} className="select" value={frequency} onChange={(e) => setFrequency(e.target.value)}>{options.frequency.map((x) => <option key={x} value={x}>{FREQUENCY_TEXT[x] ?? x}</option>)}</select>}
          </Field>
        </div>
        {problem ? <p className="small muted">{problem}</p> : null}
        <div><Button variant="primary" icon="create" loading={busy} disabled={problem !== null} onClick={create}>Add rule</Button></div>
      </fieldset>
    </section>
  );
}

/** Locks and keys, caches, pickups and use steps (improvement plan 3.5). Where a thing stands is World Studio's. */
function ThingsEditor() {
  const { project, command, busy } = useProject();
  const spec = project.spec;
  const things = spec.entities.filter((e) => e.kind !== "prop" && e.kind !== "building");
  const [pickedId, setPickedId] = useState(things[0]?.id ?? "");
  const picked = things.find((e) => e.id === pickedId) ?? things[0];
  const [draft, setDraft] = useState<Entity | null>(picked ?? null);
  useEffect(() => { setDraft(picked ?? null); }, [picked?.id, project.current_revision]);   // eslint-disable-line react-hooks/exhaustive-deps
  if (!picked || !draft) {
    return <section className="panel stack" aria-labelledby="things-title"><h2 id="things-title">Things in the world</h2><p className="muted">This game has nothing to set up.</p></section>;
  }
  const set = (patch: Partial<Entity>) => setDraft((d) => {
    const next = { ...(d as Entity), ...patch };
    for (const key of Object.keys(patch) as (keyof Entity)[]) if (patch[key] === undefined) delete next[key];
    return next;
  });
  const holds = draft.kind === "resource" || draft.kind === "loot";
  const dirty = JSON.stringify(draft) !== JSON.stringify(picked);
  const itemName = (id?: string) => spec.items.find((i) => i.id === id)?.name ?? id ?? "";
  const useLabelEmpty = draft.use !== undefined && draft.use.label.trim().length === 0;
  return (
    <section className="panel stack" aria-labelledby="things-title">
      <div className="panel-head"><h2 id="things-title">Things in the world</h2><Badge>{things.length}</Badge></div>
      <p className="small muted">What a thing gives, what it needs and what the player can do with it. Move things in World Studio.</p>
      <Field label="Thing">
        {(id) => <select id={id} className="select" value={picked.id} onChange={(e) => setPickedId(e.target.value)}>
          {things.map((e) => <option key={e.id} value={e.id}>{e.id} ({KIND_TEXT[e.kind] ?? e.kind}{e.item_id ? ", " + itemName(e.item_id) : ""})</option>)}</select>}
      </Field>
      <div className="form-grid">
        {holds ? <>
          <Field label="Gives">
            {(id) => <select id={id} className="select" value={draft.item_id ?? ""} onChange={(e) => set({ item_id: e.target.value })}>
              {spec.items.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</select>}
          </Field>
          <NumberField label="How many" value={draft.quantity ?? 1} min={1} max={10000} onChange={(v) => set({ quantity: Math.round(v) })} />
          <Field label="Needs a tool" hint="The player must hold this item to take it.">
            {(id, describedBy) => <select id={id} aria-describedby={describedBy} className="select" value={draft.requires_item ?? ""} onChange={(e) => set({ requires_item: e.target.value || undefined })}>
              <option value="">No tool needed</option>{spec.items.filter((i) => i.id !== draft.item_id).map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</select>}
          </Field>
        </> : null}
        {draft.kind === "loot" ? <>
          <NumberField label="Health it gives back" value={draft.heal ?? 0} min={0} max={10000} onChange={(v) => set({ heal: Math.round(v) > 0 ? Math.round(v) : undefined })} />
          <label className="checkbox"><input type="checkbox" checked={draft.optional === true} onChange={(e) => set({ optional: e.target.checked ? true : undefined })} /> Optional: the game can be finished without it</label>
        </> : null}
        {draft.kind === "marker" ? <>
          <label className="checkbox"><input type="checkbox" checked={draft.use !== undefined} onChange={(e) => set({ use: e.target.checked ? { label: "Use", effect: "none" } : undefined })} /> The player can use it</label>
          {draft.use ? <>
            <Field label="What the prompt says" hint="Up to 60 characters, for example “Light the campfire”.">
              {(id, describedBy) => <input id={id} aria-describedby={describedBy} className="input" maxLength={60} value={draft.use?.label ?? ""} onChange={(e) => set({ use: { ...(draft.use as NonNullable<Entity["use"]>), label: e.target.value } })} />}
            </Field>
            <Field label="What happens">
              {(id) => <select id={id} className="select" value={draft.use?.effect ?? "none"} onChange={(e) => set({ use: { ...(draft.use as NonNullable<Entity["use"]>), effect: e.target.value as "none" | "light" } })}>
                <option value="none">nothing you can see</option><option value="light">it lights up</option></select>}
            </Field>
            <Field label="Needs a tool" hint="The player must hold this item to use it.">
              {(id, describedBy) => <select id={id} aria-describedby={describedBy} className="select" value={draft.requires_item ?? ""} onChange={(e) => set({ requires_item: e.target.value || undefined })}>
                <option value="">No tool needed</option>{spec.items.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</select>}
            </Field>
          </> : null}
        </> : null}
        {draft.kind === "npc" ? <p className="small muted">Hostiles are set up in the Combat and NPC modules below.</p> : null}
      </div>
      {useLabelEmpty ? <p className="small muted">Enter what the prompt says.</p> : null}
      <div className="row-tight">
        <Button variant="primary" loading={busy} disabled={!dirty || useLabelEmpty} onClick={() => command("entity.update", { ...draft, use: draft.use ? { ...draft.use, label: draft.use.label.trim() } : undefined } as unknown as Record<string, unknown>)}>Save {picked.id}</Button>
        <Button disabled={!dirty || busy} onClick={() => setDraft(picked)}>Discard changes</Button>
      </div>
    </section>
  );
}

/** The game's clock (improvement plan 3.5). Time limits need runtime 0.1.1, which every current player has. */
function TimeLimitEditor() {
  const { project, command, busy } = useProject();
  const session = project.spec.session;
  const fallback: TimeLimit = { seconds: 900, label: "Time left", message: "Time ran out." };
  const [on, setOn] = useState(session.time_limit !== undefined);
  const [limit, setLimit] = useState<TimeLimit>(session.time_limit ?? fallback);
  useEffect(() => { setOn(session.time_limit !== undefined); setLimit(session.time_limit ?? fallback); }, [project.current_revision]);   // eslint-disable-line react-hooks/exhaustive-deps
  const untimed = { ...session };
  delete untimed.time_limit;
  const next = on ? { ...session, time_limit: { ...limit, label: limit.label.trim(), message: limit.message.trim() } } : untimed;
  const dirty = JSON.stringify(next) !== JSON.stringify(session);
  const empty = on && (limit.label.trim().length === 0 || limit.message.trim().length === 0);
  return (
    <section className="panel stack" aria-labelledby="time-title">
      <h2 id="time-title">Time limit</h2>
      <p className="small muted">With a time limit the HUD counts down and the player loses when it reaches zero.</p>
      <label className="checkbox"><input type="checkbox" checked={on} onChange={(e) => setOn(e.target.checked)} /> This game has a time limit</label>
      {on ? (
        <div className="form-grid">
          <NumberField label="Minutes" value={Math.round(limit.seconds / 60)} min={1} max={240} onChange={(v) => setLimit({ ...limit, seconds: Math.max(60, Math.round(v) * 60) })} />
          <Field label="What the countdown says" hint="Up to 40 characters, for example “Nightfall in”.">
            {(id, describedBy) => <input id={id} aria-describedby={describedBy} className="input" maxLength={40} value={limit.label} onChange={(e) => setLimit({ ...limit, label: e.target.value })} />}
          </Field>
          <Field label="What the player is told at zero" hint="Up to 160 characters.">
            {(id, describedBy) => <input id={id} aria-describedby={describedBy} className="input" maxLength={160} value={limit.message} onChange={(e) => setLimit({ ...limit, message: e.target.value })} />}
          </Field>
        </div>
      ) : null}
      {empty ? <p className="small muted">Enter what the countdown says and what the player is told.</p> : null}
      <div><Button variant="primary" loading={busy} disabled={!dirty || empty} onClick={() => command("session.configure", next as unknown as Record<string, unknown>)}>Save time limit</Button></div>
    </section>
  );
}

export default function GameplayStudioPage() {
  const { project, lastError, clearError } = useProject();
  const caps = useLoad<Capabilities>("caps", (signal) => api("/capabilities", { signal }));
  const spec = project.spec;
  if (caps.data === null) {
    return caps.loading ? <Loading label="Loading gameplay modules" lines={5} /> : <ErrorState error={caps.error ?? "The gameplay modules could not be loaded. Try again."} onRetry={caps.reload} />;
  }
  const blocked = (lastError?.details as { diagnostics?: Parameters<typeof Diagnostics>[0]["items"] } | undefined)?.diagnostics;
  return (
    <div className="stack">
      {lastError ? (
        <Notice kind="error" title="The last change was not saved" action={<Button onClick={clearError}>Dismiss</Button>}>
          <p>{lastError.message}. The project is as it was. Fix what the message names, then make the change again.</p>
          {blocked && blocked.length > 0 ? <Diagnostics items={blocked.filter((d) => d.severity === "error")} /> : null}
          <ErrorDetails error={lastError} />
        </Notice>
      ) : null}
      <div className="split-2">
        <ObjectivesEditor types={caps.data.objective_types} />
        <RulesEditor options={caps.data.rule_options} />
      </div>
      <div className="split-2">
        <ThingsEditor />
        <TimeLimitEditor />
      </div>
      <section className="stack" aria-labelledby="modules-title">
        <div><h2 id="modules-title">Modules</h2><p className="secondary">Gameplay comes from versioned modules in the shared runtime. Every game uses the same module code with its own settings.</p></div>
        <div className="grid-wide">
          {caps.data.modules.map((info) => <ModuleCard key={info.id} info={info} enabled={spec.modules.find((m) => m.id === info.id)} />)}
        </div>
      </section>
      <div className="split-2">
        <section className="panel stack" aria-labelledby="items-title">
          <h2 id="items-title">Items</h2>
          {spec.items.length === 0 ? <p className="muted">This game has no items.</p> : (
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Items table"><table className="table">
              <thead><tr><th scope="col">Item</th><th scope="col">Stack</th><th scope="col">Weight</th><th scope="col">Tags</th></tr></thead>
              <tbody>{spec.items.map((i) => <tr key={i.id}><td>{i.name}<div className="small muted mono">{i.id}</div></td><td>{i.max_stack}</td><td>{i.weight_kg} kg</td><td className="small">{i.tags.join(", ") || "none"}</td></tr>)}</tbody>
            </table></div>
          )}
        </section>
        <section className="panel stack" aria-labelledby="recipes-title">
          <h2 id="recipes-title">Recipes</h2>
          {spec.recipes.length === 0 ? <p className="muted">This game has no crafting recipes.</p> : (
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Recipes table"><table className="table">
              <thead><tr><th scope="col">Makes</th><th scope="col">Needs</th></tr></thead>
              <tbody>{spec.recipes.map((r) => (
                <tr key={r.id}><td>{r.output.quantity} × {spec.items.find((i) => i.id === r.output.item_id)?.name ?? r.output.item_id}</td>
                  <td>{r.inputs.map((x) => `${x.quantity} × ${spec.items.find((i) => i.id === x.item_id)?.name ?? x.item_id}`).join(", ")}</td></tr>
              ))}</tbody>
            </table></div>
          )}
          <p className="small muted">Items and recipes come from the template. Editing them here is not available in this pre-alpha.</p>
        </section>
      </div>
    </div>
  );
}
