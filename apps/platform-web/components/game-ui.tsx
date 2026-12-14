"use client";

// Game-style components (docs/kiln/specs/03-game-ui-components.md, sections 2 to 6 and 11). Game wording sits on top
// of a plain label, every figure comes from the API, and nothing here animates under reduced motion.
import Link from "next/link";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent, ReactNode } from "react";
import { captureUrl, errorMessage, isFinal, isNotFound, isOffline } from "@/lib/api";
import { hasArt } from "@/lib/art";
import { formatWhen, titleCase } from "@/lib/format";
import type { BuilderBadge, KilnCheckView, Profile, ProjectSummary, QuestsView, Release, SetupQuest } from "@/lib/types";
import { Art, ConceptTag } from "./Art";
import { Capture } from "./GameCard";
import { biomeOf, FiringLoader, VoxelScene } from "./kiln";
import { Badge, Button, ErrorDetails, Icon, Key, LinkButton, useKeyHints, useShortcut, useTouchOnly } from "./ui";

// ---- GameOverScreen ------------------------------------------------------------------------------------------------
export type GameOverScene = "offline" | "service-down" | "not-found" | "generic-error" | "empty-projects" | "empty-inventory";

/**
 * A full-panel state for a page that could not load: a picture, a plain title, one sentence and one action. Pass
 * `picture={false}` for a state that should carry no placeholder art at all (the "Page not found" page).
 */
export function GameOver({ scene, title, children, action, alert = true, picture = true, details, heading = "h2" }:
  { scene: GameOverScene; title: string; children: ReactNode; action?: ReactNode; alert?: boolean; picture?: boolean; details?: ReactNode;
    /** h1 when the state is the whole page (a 404), so the page has its one main heading. */
    heading?: "h1" | "h2" }) {
  const Heading = heading;
  return (
    <section className="game-over" role={alert ? "alert" : undefined} aria-label={title} data-scene={scene}>
      {picture ? <Art id={`scene.${scene}`} decorative className="game-over-art" eager /> : null}
      <Heading className="title-s">{title}</Heading>
      <p>{children}</p>
      {action ? <div className="row-tight" style={{ justifyContent: "center" }}>{action}</div> : null}
      {details}
    </section>
  );
}

/**
 * The right screen for a failed page load. `error` is the failure itself or the sentence `useLoad` made from it. The
 * sentence says what happened and what to do; the code and request id are under "Details". "Try again" is offered
 * only when trying again can help.
 */
export function LoadFailed({ error, onRetry, what = "this page" }: { error: unknown; onRetry?: () => void; what?: string }) {
  const message = typeof error === "string" ? error : errorMessage(error);
  const retry = onRetry ? <Button variant="primary" icon="refresh" onClick={onRetry}>Try again</Button> : undefined;
  const back = <LinkButton href="/projects" variant="primary">Go to projects</LinkButton>;
  if (isOffline(error)) {
    return <GameOver scene="offline" title="Can't reach the Kiln service" action={retry}>
      Kiln&apos;s local service isn&apos;t answering, so {what} can&apos;t load. Check that Kiln is still running (open Start Kiln again if it was closed), then try again.</GameOver>;
  }
  if (isNotFound(error)) {
    return <GameOver scene="not-found" title="This isn't on this computer" action={back} details={<ErrorDetails error={error} />}>
      {message} It may have been deleted, or the address is wrong.</GameOver>;
  }
  if (isFinal(error)) {
    return <GameOver scene="generic-error" title="This address doesn't work" action={back} details={<ErrorDetails error={error} />}>
      {message} Trying again will not change that. Open the page from Projects instead.</GameOver>;
  }
  return <GameOver scene="service-down" title="The Kiln service couldn't load this" action={retry} details={<ErrorDetails error={error} />}>{message}</GameOver>;
}

// ---- more menu -----------------------------------------------------------------------------------------------------
export interface MenuItem { label: string; icon?: string; danger?: boolean; disabled?: boolean; onSelect: () => void }

/** A small "more" menu. Arrow keys move, Enter chooses, Esc closes and gives focus back to the button. */
export function MoreMenu({ label, items }: { label: string; items: MenuItem[] }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    box.current?.querySelector<HTMLButtonElement>("[role='menuitem']:not(:disabled)")?.focus();
    const onDown = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);
  const onKey = (e: ReactKeyboardEvent) => {
    if (!open) return;
    const entries = [...(box.current?.querySelectorAll<HTMLButtonElement>("[role='menuitem']:not(:disabled)") ?? [])];
    const at = entries.indexOf(document.activeElement as HTMLButtonElement);
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setOpen(false); button.current?.focus(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); entries[(at + 1) % entries.length]?.focus(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); entries[(at - 1 + entries.length) % entries.length]?.focus(); }
    else if (e.key === "Home") { e.preventDefault(); entries[0]?.focus(); }
    else if (e.key === "End") { e.preventDefault(); entries[entries.length - 1]?.focus(); }
    else if (e.key === "Tab") setOpen(false);
  };
  return (
    <div className="more-menu above" ref={box} onKeyDown={onKey}>
      <button ref={button} type="button" className="btn btn-ghost btn-icon" aria-label={label} title={label} aria-haspopup="menu"
        aria-expanded={open} aria-controls={open ? id : undefined} onClick={() => setOpen((v) => !v)}><Icon name="more" /></button>
      {open ? (
        <div id={id} className="menu" role="menu" aria-label={label}>
          {items.map((item) => (
            <button key={item.label} type="button" role="menuitem" className={item.danger ? "menu-item is-danger" : "menu-item"} disabled={item.disabled}
              onClick={() => { setOpen(false); button.current?.focus(); item.onSelect(); }}>
              {item.icon ? <Icon name={item.icon} size={16} /> : null}{item.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

// ---- SaveSlotCard --------------------------------------------------------------------------------------------------
function SlotThumb({ project }: { project: ProjectSummary }) {
  const [broken, setBroken] = useState(false);
  const build = project.latest_build;
  if (build?.capture && !broken) {
    // eslint-disable-next-line @next/next/no-img-element -- served by the local API relay
    return <img src={captureUrl(build.id)} loading="lazy" onError={() => setBroken(true)}
      alt={`Runtime screenshot of ${project.name}, revision ${build.revision}`} />;
  }
  const cover = project.new_game?.preset_id ? `cover.${project.new_game.preset_id}` : "";
  if (cover && hasArt(cover)) return <Art id={cover} alt={`Concept art for ${project.name}. No runtime screenshot yet.`} />;
  return (
    <div className="fallback">
      <VoxelScene biome={biomeOf(project.biome)} label={`Concept art of a ${project.biome} world. No runtime screenshot of ${project.name} yet.`} />
      <span className="card-tag">Concept art</span>
    </div>
  );
}

/** A project as a save slot: picture, what it is, when it was last played, setup quests, and what to do next. */
export function SaveSlotCard({ project, busy = false, playing = false, continueKey, onPlay, onRename, onDuplicate, onDelete }: {
  project: ProjectSummary; busy?: boolean; playing?: boolean;
  /** The keycap of the Continue shortcut, on the one card the shortcut opens. */
  continueKey?: string;
  onPlay?: (project: ProjectSummary) => void; onRename: (project: ProjectSummary) => void;
  onDuplicate: (project: ProjectSummary) => void; onDelete: (project: ProjectSummary) => void;
}) {
  const quests = project.quests;
  const build = project.latest_build;
  return (
    <article className="card save-slot" data-testid="save-slot" data-project={project.id}>
      <div className="card-media"><SlotThumb project={project} /></div>
      <div className="card-body">
        <h3 className="truncate"><Link className="card-link" href={`/projects/${project.id}`}>{project.name}</Link></h3>
        <div className="row-tight">
          <Badge>{titleCase(project.genre)}</Badge><Badge>{titleCase(project.biome)}</Badge><Badge>Revision {project.current_revision}</Badge>
          {project.origin.kind === "showcase" ? <Badge kind="accent">Showcase</Badge> : null}
          {!build ? <Badge kind="warning">Not built yet</Badge> : !build.current ? <Badge>Changed since revision {build.revision} was built</Badge> : null}
        </div>
        <span className="small muted">
          {project.last_played ? `Last played ${formatWhen(project.last_played).toLowerCase()}` : "Not played yet"} · edited {formatWhen(project.updated_at).toLowerCase()}
        </span>
        {quests && quests.total > 0 && !quests.dismissed ? (
          <div className="slot-quests">
            <span className="small">{quests.done === quests.total
              ? <><Icon name="check" size={12} /> Setup quests done</>
              : `${quests.done} of ${quests.total} setup quests`}</span>
            <span className="meter" aria-hidden="true"><span style={{ width: `${(quests.done / Math.max(1, quests.total)) * 100}%` }} /></span>
          </div>
        ) : null}
      </div>
      <div className="card-actions">
        <LinkButton href={`/projects/${project.id}/game`} shortcut={continueKey}>Continue</LinkButton>
        {build && onPlay ? <Button icon="play" loading={playing} disabled={busy} onClick={() => onPlay(project)}>Play</Button> : null}
        <span className="grow" />
        <MoreMenu label={`More actions for ${project.name}`} items={[
          { label: "Rename", icon: "edit", onSelect: () => onRename(project) },
          { label: "Duplicate", icon: "copy", disabled: busy, onSelect: () => onDuplicate(project) },
          { label: "Delete", icon: "delete", danger: true, onSelect: () => onDelete(project) },
        ]} />
      </div>
    </article>
  );
}

/** The empty slot at the end of the row: start a new game. The keycap is shown only where a key would work. */
export function EmptySlot({ shortcut = "N" }: { shortcut?: string }) {
  const key = useKeyHints() ? shortcut : undefined;
  return (
    <Link href="/new" className="empty-slot" aria-keyshortcuts={key} data-testid="empty-slot">
      <Icon name="kiln" size={40} />
      <span className="label-display">New game</span>
      {key ? <Key>{key}</Key> : null}
    </Link>
  );
}

// ---- QuestLog ------------------------------------------------------------------------------------------------------
function QuestRow({ quest, current }: { quest: SetupQuest; current: boolean }) {
  return (
    <li className={`quest-row${quest.done ? " is-done" : ""}${current ? " is-current" : ""}`}>
      <span className="quest-box" aria-hidden="true">{quest.done ? <Icon name="check" size={12} /> : null}</span>
      <div className="grow">
        <div className="quest-row-title">{quest.title}{quest.done ? <span className="sr-only"> (done)</span> : null}</div>
        <div className="small muted">{quest.done && quest.done_at ? `Done ${formatWhen(quest.done_at).toLowerCase()}` : quest.description}</div>
      </div>
      {!quest.done ? <Link className={current ? "btn btn-primary" : "btn"} href={quest.action.href}>{quest.action.label}</Link> : null}
    </li>
  );
}

function CheckObjectives({ check, fixHref }: { check: KilnCheckView; fixHref: string }) {
  if (check.state === "none") return null;
  const failed = check.state === "failed";
  return (
    <div className={`quest-check${failed ? " is-failed" : ""}`} data-testid="quest-check">
      <div className="spread" style={{ gap: 8 }}>
        <span className="quest-row-title"><Icon name="kiln-check" size={16} /> Kiln Check, revision {check.revision}</span>
        {check.state === "passed" ? <Badge kind="success">Passed</Badge> : failed ? <Badge kind="error">Failed</Badge> : <Badge kind="warning">Not run</Badge>}
      </div>
      {failed ? <p className="small">{check.message ?? "The scripted player could not finish every objective."}</p> : null}
      {check.state === "not_run" ? <p className="small muted">This revision was built without the runtime, so nobody has played it through yet.</p> : null}
      {check.objectives.length > 0 ? (
        <ul className="quest-steps">
          {check.objectives.map((o) => (
            <li key={o.id} className={`quest-step${o.ok ? " is-done" : ""}`}>
              <span className="quest-box" aria-hidden="true">{o.ok ? <Icon name="check" size={12} /> : null}</span>
              <span>{o.label}<span className="sr-only">{o.ok ? " (completed by the scripted player)" : " (not completed)"}</span></span>
            </li>
          ))}
        </ul>
      ) : null}
      {(check.errors ?? []).map((line) => <p key={line} className="small mono">{line}</p>)}
      {failed ? <div><Link className="btn btn-primary" href={fixHref}>Fix</Link></div> : null}
    </div>
  );
}

/** Setup quests and Kiln Check results for one project, as Active, Next and Done. Nothing here blocks anything. */
export function QuestLog({ view, busy = false, onDismiss, onRestore, headingLevel = 2 }:
  { view: QuestsView; busy?: boolean; onDismiss?: () => void; onRestore?: () => void; headingLevel?: 2 | 3 }) {
  const Heading = `h${headingLevel}` as "h2" | "h3";
  const open = view.quests.filter((q) => !q.done);
  const done = view.quests.filter((q) => q.done);
  const fixHref = `/projects/${view.project_id}/gameplay`;
  const checkOpen = view.check.state === "failed" || view.check.state === "not_run";
  if (view.dismissed || view.total === 0) {
    return (
      <section className="quest-log" aria-label="Quests" data-testid="quest-log">
        <div className="spread"><Heading className="quest-title">Quests</Heading>
          {view.total > 0 && onRestore ? <Button variant="ghost" disabled={busy} onClick={onRestore}>Show setup quests</Button> : null}</div>
        <CheckObjectives check={view.check} fixHref={fixHref} />
        {view.total === 0 ? <p className="small muted">Setup quests are for games you make. This one was installed with Kiln.</p>
          : view.check.state === "none" ? <p className="small muted">Setup quests are put away. Kiln Check results appear here after you fire this revision.</p> : null}
      </section>
    );
  }
  return (
    <section className="quest-log" aria-label="Quests" data-testid="quest-log">
      <div className="spread">
        <Heading className="quest-title">Quests</Heading>
        <span className="quest-meta">{view.done} of {view.total} setup quests</span>
      </div>
      {open.length > 0 || checkOpen ? (
        <div className="quest-section">
          <h4 className="eyebrow">Active</h4>
          {checkOpen ? <CheckObjectives check={view.check} fixHref={fixHref} /> : null}
          {open.length > 0 ? <ul className="quest-rows"><QuestRow quest={open[0]} current={view.check.state !== "failed"} /></ul> : null}
        </div>
      ) : <p className="small secondary">Every setup quest is done.</p>}
      {open.length > 1 ? (
        <div className="quest-section">
          <h4 className="eyebrow">Next</h4>
          <ul className="quest-rows">{open.slice(1).map((q) => <QuestRow key={q.id} quest={q} current={false} />)}</ul>
        </div>
      ) : null}
      {done.length > 0 || view.check.state === "passed" ? (
        <details className="quest-section quest-done">
          <summary><span className="eyebrow">Done</span> <span className="small muted">{done.length + (view.check.state === "passed" ? 1 : 0)}</span></summary>
          {view.check.state === "passed" ? <CheckObjectives check={view.check} fixHref={fixHref} /> : null}
          <ul className="quest-rows">{done.map((q) => <QuestRow key={q.id} quest={q} current={false} />)}</ul>
        </details>
      ) : null}
      {onDismiss && open.length > 0 ? (
        <div className="spread"><span className="small muted">Quests never block anything.</span>
          <Button variant="ghost" disabled={busy} onClick={onDismiss}>Put setup quests away</Button></div>
      ) : null}
    </section>
  );
}

// ---- EditionCard ---------------------------------------------------------------------------------------------------
export type EditionStatus = "draft" | "checking" | "ready" | "unchecked" | "failed";
const EDITION_LABEL: Record<EditionStatus, string> = { draft: "Draft", checking: "Checking", ready: "Ready to play", unchecked: "Built, not checked", failed: "Failed check" };

/** One release as a boxed edition: cover, name, date, what changed, its status and what you can do with it. */
export function EditionCard({ title, revision, status, release = null, reason, changes = [], current = false, actions, menu }: {
  title: string; revision: number; status: EditionStatus; release?: Release | null; reason?: string | null;
  changes?: string[]; current?: boolean; actions?: ReactNode; menu?: MenuItem[];
}) {
  const name = `${title}, revision ${revision}`;
  return (
    <article className="edition" data-status={status} data-testid="edition" aria-label={name}>
      <div className="edition-box">
        {release ? <Capture release={release} /> : (
          <div className="fallback"><Icon name="release" size={36} /><span>No build of this revision yet</span></div>
        )}
      </div>
      <div className="edition-body">
        <div className="spread" style={{ gap: 8, alignItems: "flex-start" }}>
          <h3 className="label-display">{name}</h3>
          {menu && menu.length > 0 ? <MoreMenu label={`More actions for revision ${revision}`} items={menu} /> : null}
        </div>
        <div className="row-tight">
          {status === "checking"
            ? <FiringLoader size="small" stage="firing" title="Checking" />
            : <span className={`badge edition-status edition-${status}`}>{status === "ready" ? <Icon name="check" size={12} /> : null}{EDITION_LABEL[status]}</span>}
          {current ? <Badge kind="accent">Current</Badge> : null}
          {release?.listed ? <Badge kind="info">In Discover</Badge> : null}
        </div>
        {release ? <span className="small muted">Built {formatWhen(release.created_at).toLowerCase()}{release.files ? ` · ${release.files} data files` : ""} · {release.summary.objectives.length} objectives</span> : null}
        {status === "failed" && reason ? <p className="small edition-reason">{reason}</p> : null}
        {status === "draft" ? <p className="small muted">Changes are saved. Fire this revision to make an edition of it.</p> : null}
        {status === "unchecked" ? <p className="small muted">It was compiled without the runtime, so Kiln Check has not played it.</p> : null}
        {changes.length > 0 ? (
          <ul className="edition-changes" aria-label="What changed">
            {changes.slice(0, 4).map((line, i) => <li key={i}>{line}</li>)}
            {changes.length > 4 ? <li className="muted">and {changes.length - 4} more</li> : null}
          </ul>
        ) : null}
        {actions ? <div className="row-tight edition-actions">{actions}</div> : null}
      </div>
    </article>
  );
}

// ---- PlayerCard ----------------------------------------------------------------------------------------------------
function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "K") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

export function BadgeTile({ badge, small = false }: { badge: BuilderBadge; small?: boolean }) {
  const text = badge.earned
    ? `${badge.name}: earned${badge.earned_at ? ` ${formatWhen(badge.earned_at).toLowerCase()}` : ""}`
    : `${badge.name}: not earned yet, ${badge.have} of ${badge.need}`;
  return (
    <li className={`badge-tile${badge.earned ? " is-earned" : ""}${small ? " is-small" : ""}`} title={`${text}. ${badge.description}`}>
      <Art id={badge.art} decorative tag={false} className="badge-art art-contain" />
      {!badge.earned ? <span className="badge-lock" aria-hidden="true"><Icon name="lock" size={12} /></span> : null}
      {small ? <span className="sr-only">{text}</span> : (
        <span className="badge-text"><strong>{badge.name}</strong>
          <span className="small muted">{badge.earned ? `Earned${badge.earned_at ? ` ${formatWhen(badge.earned_at).toLowerCase()}` : ""}` : `${badge.have} of ${badge.need}`}</span>
          <span className="small muted">{badge.description}</span></span>
      )}
    </li>
  );
}

/** Builder name, level, progress to the next level, badges and counts. Every figure comes from GET /profile. */
export function PlayerCard({ profile, compact = false, action }: { profile: Profile; compact?: boolean; action?: ReactNode }) {
  const span = Math.max(1, profile.next.at_xp - profile.next.from_xp);
  const into = profile.xp - profile.next.from_xp;
  const earned = profile.badges.filter((b) => b.earned);
  const shown = (compact ? earned : profile.badges).slice(0, 6);
  const extra = (compact ? earned.length : profile.badges.length) - shown.length;
  return (
    <section className={`player-card${compact ? " is-compact" : ""}`} aria-label="Builder card" data-testid="player-card">
      <span className="avatar" aria-hidden="true">{initials(profile.name)}</span>
      <div className="player-main">
        <div className="spread" style={{ gap: 8 }}>
          <div>
            <div className="label-display">{profile.name}</div>
            <div className="small secondary" data-testid="player-level">Level {profile.level} · {profile.title}</div>
          </div>
          {action}
        </div>
        <div className="xp">
          <div className="xp-bar" role="progressbar" aria-label={`Progress to level ${profile.next.level}`} aria-valuemin={0} aria-valuemax={span} aria-valuenow={into}
            aria-valuetext={`${into} of ${span} experience`}><span style={{ width: `${Math.min(100, (into / span) * 100)}%` }} /></div>
          <span className="small muted">{profile.xp} XP · {profile.next.remaining} to level {profile.next.level}</span>
        </div>
        <dl className="player-counts">
          <div><dt>Worlds fired</dt><dd>{profile.counts.worlds_fired}</dd></div>
          <div><dt>Releases shipped</dt><dd>{profile.counts.releases_shipped}</dd></div>
          {profile.plays_tracked && profile.counts.plays_received !== null ? <div><dt>Plays received</dt><dd>{profile.counts.plays_received}</dd></div> : null}
        </dl>
        {shown.length > 0 ? (
          <div className="row-tight">
            <ul className="badge-row" aria-label={compact ? "Badges earned" : "Badges"}>
              {shown.map((b) => <BadgeTile key={b.id} badge={b} small />)}
            </ul>
            {extra > 0 ? <span className="small muted">+{extra}</span> : null}
            <ConceptTag inline />
          </div>
        ) : compact ? <span className="small muted">No badges yet. The first comes with your first world.</span> : null}
      </div>
    </section>
  );
}

/** The builder in one line, for the top of Projects: name, level, experience and the way to the full profile. */
export function BuilderLine({ profile, action }: { profile: Profile; action?: ReactNode }) {
  return (
    <section className="player-card is-line" aria-label="Builder" data-testid="player-card">
      <span className="avatar" aria-hidden="true">{initials(profile.name)}</span>
      <span className="label-display truncate">{profile.name}</span>
      <span className="small secondary" data-testid="player-level">Builder level {profile.level} · {profile.title}</span>
      <span className="small muted">{profile.xp} XP · {profile.next.remaining} to level {profile.next.level}</span>
      <span className="grow" />
      {action}
    </section>
  );
}

// ---- InventoryGrid -------------------------------------------------------------------------------------------------
export const INVENTORY_TABS = ["all", "props", "buildings", "nature", "characters", "audio"] as const;
export type InventoryType = Exclude<typeof INVENTORY_TABS[number], "all">;
const TAB_LABEL: Record<typeof INVENTORY_TABS[number], string> = { all: "All", props: "Props", buildings: "Buildings", nature: "Nature", characters: "Characters", audio: "Audio" };
export interface InventoryItem {
  id: string; name: string; type: InventoryType; thumb?: ReactNode; meta?: string; tags?: string[];
  /** Why the slot is locked. A locked slot can be focused and read, never used. */
  locked?: string;
}

/**
 * The asset library as an inventory: type tabs, search, a grid or list of slots framed by type, and a detail strip
 * for the selected slot. The slots are a listbox with one selected option. Arrow keys move between slots; Enter or
 * Space selects; `useKey` uses the selected one (through the shortcut registry, so it follows the Options switch).
 */
export function InventoryGrid({ items, selectedId, onSelect, onUse, useLabel = "Place in world", useKey = "E", useDisabled = false, detail }: {
  items: InventoryItem[]; selectedId: string | null; onSelect: (id: string | null) => void; onUse?: (item: InventoryItem) => void;
  useLabel?: string; useKey?: string; useDisabled?: boolean; detail?: (item: InventoryItem) => ReactNode;
}) {
  const [tab, setTab] = useState<typeof INVENTORY_TABS[number]>("all");
  const [query, setQuery] = useState("");
  const [view, setView] = useState<"grid" | "list">("grid");
  const grid = useRef<HTMLDivElement>(null);
  const needle = query.trim().toLowerCase();
  const visible = useMemo(() => items.filter((item) => (tab === "all" || item.type === tab) &&
    (needle === "" || `${item.name} ${item.type} ${(item.tags ?? []).join(" ")}`.toLowerCase().includes(needle))), [items, tab, needle]);
  const selected = visible.find((item) => item.id === selectedId) ?? null;
  const focusId = selected?.id ?? visible[0]?.id ?? null;

  const touch = useTouchOnly();
  const hints = useKeyHints();
  const usable = Boolean(onUse && selected && !selected.locked && !useDisabled);
  useShortcut(useKey, () => { if (onUse && selected) onUse(selected); }, usable);

  const move = (e: ReactKeyboardEvent) => {
    const slots = [...(grid.current?.querySelectorAll<HTMLButtonElement>(".inv-slot") ?? [])];
    const at = slots.indexOf(document.activeElement as HTMLButtonElement);
    if (at < 0 || slots.length === 0) return;
    const top = slots[0].offsetTop;
    const columns = view === "list" ? 1 : Math.max(1, slots.filter((s) => s.offsetTop === top).length);
    const next = e.key === "ArrowRight" ? at + 1 : e.key === "ArrowLeft" ? at - 1 : e.key === "ArrowDown" ? at + columns
      : e.key === "ArrowUp" ? at - columns : e.key === "Home" ? 0 : e.key === "End" ? slots.length - 1 : -1;
    if (next < 0 || next >= slots.length || next === at) { if (["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) e.preventDefault(); return; }
    e.preventDefault();
    slots[next].focus();
  };
  const tabKey = (e: ReactKeyboardEvent) => {
    const at = INVENTORY_TABS.indexOf(tab);
    const next = e.key === "ArrowRight" ? (at + 1) % INVENTORY_TABS.length : e.key === "ArrowLeft" ? (at - 1 + INVENTORY_TABS.length) % INVENTORY_TABS.length
      : e.key === "Home" ? 0 : e.key === "End" ? INVENTORY_TABS.length - 1 : -1;
    if (next < 0) return;
    e.preventDefault();
    setTab(INVENTORY_TABS[next]);
    (e.currentTarget.parentElement?.children[next] as HTMLElement | undefined)?.focus();
  };

  return (
    <div className="inventory" data-testid="inventory">
      <div className="inventory-bar">
        <div className="inv-tabs" role="tablist" aria-label="Asset type">
          {INVENTORY_TABS.map((t) => (
            <button key={t} type="button" role="tab" id={`inv-tab-${t}`} aria-selected={tab === t} aria-controls="inv-panel" tabIndex={tab === t ? 0 : -1}
              className="inv-tab" data-type={t} onClick={() => setTab(t)} onKeyDown={tabKey}>
              {TAB_LABEL[t]} <span className="inv-count">{t === "all" ? items.filter((i) => !i.locked).length : items.filter((i) => i.type === t && !i.locked).length}</span>
            </button>
          ))}
        </div>
        <div className="row-tight">
          <label className="sr-only" htmlFor="inv-search">Search assets</label>
          <input id="inv-search" className="input" type="search" placeholder="Search assets" value={query} onChange={(e) => setQuery(e.target.value)} style={{ width: 200 }} />
          <div className="row-tight" role="group" aria-label="View">
            <button type="button" className="btn btn-ghost btn-icon" aria-label="Grid view" title="Grid view" aria-pressed={view === "grid"} onClick={() => setView("grid")}><Icon name="view-grid" /></button>
            <button type="button" className="btn btn-ghost btn-icon" aria-label="List view" title="List view" aria-pressed={view === "list"} onClick={() => setView("list")}><Icon name="view-list" /></button>
          </div>
        </div>
      </div>
      <div id="inv-panel" role="tabpanel" aria-labelledby={`inv-tab-${tab}`} className="inv-panel">
        {visible.length === 0 ? (
          <GameOver scene="empty-inventory" title="Nothing in this tab" alert={false}
            action={needle ? <Button onClick={() => setQuery("")}>Clear search</Button> : undefined}>
            {needle ? `No asset matches “${query}”.` : `There are no ${TAB_LABEL[tab].toLowerCase()} in the catalogue.`}
          </GameOver>
        ) : (
          // oxlint-disable-next-line jsx-a11y/interactive-supports-focus -- focus is on the options (roving tabindex), as the listbox pattern asks
          <div ref={grid} className={view === "grid" ? "inv-grid" : "inv-list"} role="listbox" aria-label={`${TAB_LABEL[tab]} assets`}
            aria-orientation={view === "list" ? "vertical" : undefined} onKeyDown={move}>
            {visible.map((item) => {
              const label = `${item.name}, ${TAB_LABEL[item.type]}${item.locked ? `, locked: ${item.locked}` : ""}`;
              return (
                <button key={item.id} type="button" role="option" className="inv-slot" data-type={item.type} data-locked={item.locked ? "true" : undefined}
                  aria-label={label} aria-selected={item.id === selectedId} aria-disabled={item.locked ? true : undefined}
                  title={`${item.name} · ${TAB_LABEL[item.type]}${item.locked ? ` · ${item.locked}` : ""}`}
                  tabIndex={item.id === focusId ? 0 : -1} onClick={() => onSelect(item.id === selectedId ? null : item.id)}
                  onDoubleClick={() => { if (onUse && !item.locked && !useDisabled) onUse(item); }}>
                  <span className="inv-thumb" aria-hidden="true">{item.locked ? <Icon name="lock" size={22} /> : item.thumb}</span>
                  <span className="inv-name">{item.name}</span>
                  {view === "list" ? <span className="inv-meta small muted">{TAB_LABEL[item.type]}{item.locked ? ` · ${item.locked}` : item.meta ? ` · ${item.meta}` : ""}</span> : null}
                </button>
              );
            })}
          </div>
        )}
      </div>
      <div className="inv-detail" role="status">
        {selected ? (
          <>
            <div className="grow">
              <div className="label-display">{selected.name}</div>
              <div className="small muted">{TAB_LABEL[selected.type]}{selected.locked ? ` · Locked: ${selected.locked}` : selected.meta ? ` · ${selected.meta}` : ""}</div>
              {detail && !selected.locked ? detail(selected) : null}
            </div>
            {onUse && !selected.locked ? <Button variant="primary" shortcut={useKey} disabled={useDisabled} onClick={() => onUse(selected)}>{useLabel}</Button> : null}
          </>
        ) : <span className="small muted">{touch ? "Tap a slot to see what it is." : hints ? "Select a slot to see what it is. Arrow keys move between slots." : "Select a slot to see what it is."}</span>}
      </div>
    </div>
  );
}
