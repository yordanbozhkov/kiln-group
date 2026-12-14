"use client";

import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import type { ButtonHTMLAttributes, KeyboardEvent as ReactKeyboardEvent, ReactNode } from "react";
import { errorMessage, failureDetails, isFinal } from "@/lib/api";
import type { Diagnostic } from "@/lib/types";
import { KILN_ICONS } from "@/lib/kiln-icons";
import { playSound } from "@/lib/sound";

// ---- icons ---------------------------------------------------------------------------------------------
// Kiln icons (assets/icons: 24 px grid, 2 px stroke, square caps) are used wherever one exists. ALIASES maps the
// names the app has always used onto them. The few concepts with no Kiln icon yet keep a legacy 20 px path.
const ALIASES: Record<string, string> = {
  game: "studio-game", world: "studio-world", gameplay: "studio-gameplay", assets: "studio-assets",
  characters: "studio-characters", sound: "studio-sound", create: "add", x: "close", chevron: "chevron-right",
  trash: "delete", external: "external-link", spark: "director", shield: "kiln-check", heart: "favorite",
  publish: "upload", keyboard: "controls",
};
const LEGACY: Record<string, string> = {
  library: "M5 3h10a1 1 0 0 1 1 1v13l-6-3.5L4 17V4a1 1 0 0 1 1-1Z",
  playtest: "M7.500 3h5M8.500 3v5L4 15.500A1 1 0 0 0 4.900 17h10.200a1 1 0 0 0 .900-1.500L11.500 8V3",
  usage: "M5 3h10v14l-2.500-1.500L10 17l-2.500-1.500L5 17ZM8 7h4M8 10h4",
  docs: "M5 3h7l3 3v11H5ZM12 3v3h3M8 10h4M8 13h4",
  studios: "M3 3h6v6H3ZM11 3h6v6h-6ZM3 11h6v6H3ZM11 11h6v6h-6Z",
};

export function hasIcon(name: string): boolean {
  return (ALIASES[name] ?? name) in KILN_ICONS || name in LEGACY;
}

export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  const kiln = KILN_ICONS[ALIASES[name] ?? name];
  if (kiln !== undefined) {
    // The markup comes from the generated module (our own files, checked at generation), never from user input.
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
        strokeLinecap="square" strokeLinejoin="miter" aria-hidden="true" focusable="false" dangerouslySetInnerHTML={{ __html: kiln }} />
    );
  }
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7"
      strokeLinecap="square" strokeLinejoin="miter" aria-hidden="true" focusable="false">
      <path d={LEGACY[name] ?? ""} />
    </svg>
  );
}

/** The kiln mark: an arched kiln mouth in fire with a lantern voxel inside. The mouth takes the ground colour. */
export function Mark({ size = 28, ground = "var(--night-sky)", title }: { size?: number; ground?: string; title?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" role={title ? "img" : undefined} aria-label={title} aria-hidden={title ? undefined : true} focusable="false">
      <path d="M16 90 V50 A34 34 0 0 1 84 50 V90 Z" fill="#FF8A4C" />
      <path d="M34 90 V64 A16 16 0 0 1 66 64 V90 Z" fill={ground} />
      <polygon points="50,65 57.79,69.5 50,74 42.21,69.5" fill="#FFC940" />
      <polygon points="42.21,69.5 50,74 50,83 42.21,78.5" fill="#E39A1C" />
      <polygon points="50,74 57.79,69.5 57.79,78.5 50,83" fill="#B8720E" />
    </svg>
  );
}

/** Kiln lockup, drawn from assets/brand/logo/kiln-lockup-snow.svg: the wordmark is outlined, so it never waits for a font. */
const WORDMARK = "M122.0176181640625 90.0V43.5H136.35192431640624V78.65406811523438L132.63194323730468 75.61609082031251L157.35764086914062 43.5H172.52274475097656L135.08713037109374 90.0ZM144.30041589355469 68.21317578125 154.87754248046875 59.69441967773437 173.1551455078125 90.0H156.79965222167968Z M179.18161816406248 43.5H193.61512280273436V90.0H179.18161816406248Z M218.53912280273437 43.5V83.61404162597657L212.0539659423828 77.15368627929688H246.73677124023436V90.0H204.1056181640625V43.5Z M297.5396181640625 79.68328173828125 293.3980302734375 80.60087341308594V43.5H307.3851379394531V90.0H289.28125524902345L264.30753869628904 52.948725830078125L268.4367258300781 52.031134155273435V90.0H254.44961816406249V43.5H273.09909631347654Z";
export function Logo({ height = 28 }: { height?: number }) {
  return (
    <svg className="logo" height={height} viewBox="0 0 323 100" role="img" aria-label="Kiln" focusable="false" style={{ display: "block", flex: "none" }}>
      <path d="M16 90 V50 A34 34 0 0 1 84 50 V90 Z" fill="#FF8A4C" />
      <path className="logo-ground" d="M34 90 V64 A16 16 0 0 1 66 64 V90 Z" fill="var(--night-sky)" />
      <polygon points="50,65 57.79,69.5 50,74 42.21,69.5" fill="#FFC940" />
      <polygon points="42.21,69.5 50,74 50,83 42.21,78.5" fill="#E39A1C" />
      <polygon points="50,74 57.79,69.5 57.79,78.5 50,83" fill="#B8720E" />
      <path className="logo-word" d={WORDMARK} fill="var(--snow)" />
    </svg>
  );
}

/** A keycap. Only render one for a shortcut that actually works. */
export function Key({ children, large = false, label }: { children: ReactNode; large?: boolean; label?: string }) {
  return <kbd className={large ? "key-l" : undefined} aria-label={label}>{children}</kbd>;
}

// ---- buttons --------------------------------------------------------------------------------------------
interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "md" | "lg";
  loading?: boolean;
  icon?: string;
  /** Keycap for the button's real keyboard shortcut. */
  shortcut?: string;
}

export function Button({ variant = "secondary", size = "md", loading = false, icon, shortcut: key, children, disabled, className, ...rest }: ButtonProps) {
  const shortcut = useKeyHints() ? key : undefined;      // no keycap when single-key shortcuts are off or there is no keyboard
  const classes = ["btn", variant === "primary" ? "btn-primary" : variant === "ghost" ? "btn-ghost" : variant === "danger" ? "btn-danger" : "",
    size === "lg" ? "btn-lg" : "", className ?? ""].join(" ").trim();
  return (
    <button type="button" {...rest} className={classes} disabled={disabled || loading} aria-busy={loading || undefined}
      aria-keyshortcuts={shortcut ? shortcutAria(shortcut) : undefined}>
      {loading ? <span className="spinner" aria-hidden="true" /> : icon ? <Icon name={icon} size={18} /> : null}
      {children}
      {shortcut ? <kbd aria-hidden="true">{shortcut}</kbd> : null}
    </button>
  );
}

function shortcutAria(shortcut: string): string {
  return shortcut.replace("Ctrl", "Control").replace(/\s*\+\s*/g, "+");
}

export function IconButton({ label, icon, ...rest }: { label: string; icon: string } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" {...rest} className={`btn btn-ghost btn-icon ${rest.className ?? ""}`} aria-label={label} title={label}>
      <Icon name={icon} />
    </button>
  );
}

export function LinkButton({ href, variant = "secondary", size = "md", icon, shortcut, className, children }:
  { href: string; variant?: "primary" | "secondary" | "ghost"; size?: "md" | "lg"; icon?: string; shortcut?: string; className?: string; children: ReactNode }) {
  if (!useKeyHints()) shortcut = undefined;
  const classes = ["btn", variant === "primary" ? "btn-primary" : variant === "ghost" ? "btn-ghost" : "", size === "lg" ? "btn-lg" : "", className ?? ""].join(" ").trim();
  return (
    <Link href={href} className={classes} aria-keyshortcuts={shortcut ? shortcutAria(shortcut) : undefined}>
      {icon ? <Icon name={icon} size={18} /> : null}{children}{shortcut ? <kbd aria-hidden="true">{shortcut}</kbd> : null}
    </Link>
  );
}

// ---- fields ----------------------------------------------------------------------------------------------
export function Field({ label, hint, error, children }: { label: string; hint?: string; error?: string | null; children: (id: string, describedBy: string | undefined) => ReactNode }) {
  const id = useId();
  const describedBy = error ? `${id}-error` : hint ? `${id}-hint` : undefined;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children(id, describedBy)}
      {error ? <span className="field-error" id={`${id}-error`} role="alert">{error}</span> : hint ? <span className="hint" id={`${id}-hint`}>{hint}</span> : null}
    </div>
  );
}

/** Slider paired with an editable number. Commits a clamped value; invalid text stays visible with a reason. */
export function NumberField({ label, value, min, max, step = 1, unit, hint, slider = false, onChange }:
  { label: string; value: number; min: number; max: number; step?: number; unit?: string; hint?: string; slider?: boolean; onChange: (value: number) => void }) {
  const [text, setText] = useState(String(value));
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { setText(String(value)); setError(null); }, [value]);
  const commit = (raw: string) => {
    const parsed = Number(raw);
    if (raw.trim() === "" || !Number.isFinite(parsed)) { setError("Enter a number"); return; }
    if (parsed < min || parsed > max) { setError(`Must be between ${min} and ${max}`); return; }
    setError(null);
    if (parsed !== value) onChange(parsed);
  };
  return (
    <Field label={label} hint={hint ?? `${min} to ${max}${unit ? " " + unit : ""}`} error={error}>
      {(id, describedBy) => (
        <div className="input-unit">
          {slider ? <input type="range" min={min} max={max} step={step} value={Number.isFinite(Number(text)) ? Number(text) : value} aria-label={`${label} slider`}
            onChange={(e) => { setText(e.target.value); commit(e.target.value); }} /> : null}
          <input id={id} className="input" inputMode="decimal" value={text} aria-invalid={error ? true : undefined} aria-describedby={describedBy}
            onChange={(e) => setText(e.target.value)} onBlur={(e) => commit(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") commit((e.target as HTMLInputElement).value); }} />
          {unit ? <span>{unit}</span> : null}
        </div>
      )}
    </Field>
  );
}

// ---- status ------------------------------------------------------------------------------------------------
export function Badge({ kind, children }: { kind?: "success" | "warning" | "error" | "info" | "accent" | "locked"; children: ReactNode }) {
  return <span className={`badge ${kind ? "badge-" + kind : ""}`}>{children}</span>;
}

export function SupportBadge({ support }: { support: "supported" | "experimental" | "planned" }) {
  if (support === "supported") return <Badge kind="success"><Icon name="check" size={12} />Supported</Badge>;
  if (support === "experimental") return <Badge kind="warning"><Icon name="alert" size={12} />Experimental</Badge>;
  return <Badge kind="locked"><Icon name="lock" size={12} />Planned</Badge>;
}

/** A notice. Pass `live={false}` when it sits inside something that is already announced (a log, a status), so it is read once. */
export function Notice({ kind = "info", title, children, action, live = true }: { kind?: "info" | "warning" | "error" | "success"; title?: string; children?: ReactNode; action?: ReactNode; live?: boolean }) {
  return (
    <div className={`notice notice-${kind}`} role={!live ? undefined : kind === "error" ? "alert" : "status"}>
      <Icon name={kind === "success" ? "check" : kind === "info" ? "info" : "alert"} />
      <div className="stack-sm grow">
        {title ? <strong style={{ color: "var(--color-text-primary)" }}>{title}</strong> : null}
        {children ? <div>{children}</div> : null}
        {action ? <div className="row-tight">{action}</div> : null}
      </div>
    </div>
  );
}

/** The code, request id and status of a failure, behind a disclosure. The sentence above it is what people read. */
export function ErrorDetails({ error }: { error: unknown }) {
  const details = failureDetails(error);
  if (!details) return null;
  return (
    <details className="error-details">
      <summary>Details</summary>
      <dl>
        <dt>Code</dt><dd className="mono">{details.code}</dd>
        {details.requestId ? <><dt>Request id</dt><dd className="mono">{details.requestId}</dd></> : null}
        {details.status > 0 ? <><dt>HTTP status</dt><dd className="mono">{details.status}</dd></> : null}
        {details.path ? <><dt>Field</dt><dd className="mono">{details.path}</dd></> : null}
      </dl>
    </details>
  );
}

/** A failed load inside a panel. `error` is the sentence from `useLoad`; Retry is left out when retrying cannot help. */
export function ErrorState({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return (
    <Notice kind="error" title="This could not be loaded" action={onRetry && !isFinal(error) ? <Button onClick={onRetry} icon="refresh">Retry</Button> : undefined}>
      {error}<ErrorDetails error={error} />
    </Notice>
  );
}

/** Placeholder lines while something loads. The label is real text inside the status, so it is announced. */
export function Loading({ label = "Loading", lines = 3, minHeight }: { label?: string; lines?: number; minHeight?: number }) {
  return (
    <div className="stack-sm" role="status" style={minHeight ? { minHeight } : undefined}>
      <span className="sr-only">{label}…</span>
      {Array.from({ length: lines }, (_, i) => <div key={i} className="skeleton" aria-hidden="true" style={{ height: i === 0 ? 28 : 20, width: `${90 - i * 14}%` }} />)}
    </div>
  );
}

/** Placeholder cards with the same footprint as real cards, so the page does not jump when the data arrives. */
export function LoadingCards({ label = "Loading", count = 6 }: { label?: string; count?: number }) {
  return (
    <div className="grid-wide" role="status">
      <span className="sr-only">{label}…</span>
      {Array.from({ length: count }, (_, i) => <div key={i} className="skeleton skeleton-card" aria-hidden="true" />)}
    </div>
  );
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="empty"><h3>{title}</h3>{children ? <p style={{ maxWidth: "52ch" }}>{children}</p> : null}{action}</div>;
}

/** Goals, objectives and setup steps as a quest. Done steps get a meadow box and a screen-reader "(done)". */
export interface QuestStep { label: ReactNode; done: boolean; key?: string }
export function Quest({ title, description, steps, active = false, footer, headingLevel = 3 }:
  { title: string; description?: ReactNode; steps: QuestStep[]; active?: boolean; footer?: ReactNode; headingLevel?: 2 | 3 | 4 }) {
  const Heading = `h${headingLevel}` as "h2" | "h3" | "h4";
  const firstOpen = steps.findIndex((s) => !s.done);
  const done = steps.filter((s) => s.done).length;
  return (
    <section className={`quest${active ? " is-active" : ""}`} aria-label={title}>
      <div className="spread" style={{ gap: 8 }}>
        <Heading className="quest-title">{title}</Heading>
        <span className="quest-meta">{done} of {steps.length} done</span>
      </div>
      {description ? <p className="quest-desc">{description}</p> : null}
      <ul className="quest-steps">
        {steps.map((step, i) => (
          <li key={step.key ?? i} className={`quest-step${step.done ? " is-done" : ""}${i === firstOpen && active ? " is-current" : ""}`}>
            <span className="quest-box" aria-hidden="true">{step.done ? <Icon name="check" size={12} /> : null}</span>
            <span>{step.label}{step.done ? <span className="sr-only"> (done)</span> : null}</span>
          </li>
        ))}
      </ul>
      {footer}
    </section>
  );
}

// ---- keyboard shortcuts: one registry and one window listener for the whole app -------------------------------------
// Single-key shortcuts can be turned off in Options, Controls. The choice is kept in this browser under a `quanta.*`
// key, like the motion preference, because it is about this keyboard and screen reader, not about the builder.
const SINGLE_KEYS_STORAGE = "quanta.single_key_shortcuts";
let singleKeys = true;
if (typeof window !== "undefined") {
  try { singleKeys = window.localStorage.getItem(SINGLE_KEYS_STORAGE) !== "off"; } catch { singleKeys = true; }
}
const singleKeyWatchers = new Set<() => void>();

export function setSingleKeyShortcuts(on: boolean) {
  singleKeys = on;
  try { window.localStorage.setItem(SINGLE_KEYS_STORAGE, on ? "on" : "off"); } catch { /* kept for this page only */ }
  applySingleKeyShortcuts();
  singleKeyWatchers.forEach((notify) => notify());
}
/** Marks <html> so styles can hide keycaps while single-key shortcuts are off. */
export function applySingleKeyShortcuts() {
  const root = document.documentElement;
  if (singleKeys) delete root.dataset.keys; else root.dataset.keys = "off";
}
function watchSingleKeys(notify: () => void) {
  singleKeyWatchers.add(notify);
  return () => { singleKeyWatchers.delete(notify); };
}
/** Whether single-key shortcuts are on. Re-renders when the option changes. */
export function useSingleKeys(): boolean {
  return useSyncExternalStore(watchSingleKeys, () => singleKeys, () => true);
}

const TOUCH_ONLY = "(hover: none) and (pointer: coarse)";
function watchTouch(notify: () => void) {
  const query = window.matchMedia(TOUCH_ONLY);
  query.addEventListener("change", notify);
  return () => query.removeEventListener("change", notify);
}
/** True on a device whose only pointer is a finger. Hints there talk about tapping, not keys. */
export function useTouchOnly(): boolean {
  return useSyncExternalStore(watchTouch, () => window.matchMedia(TOUCH_ONLY).matches, () => false);
}
/** True when a keycap is worth showing: shortcuts are on and there is likely a keyboard. */
export function useKeyHints(): boolean {
  const on = useSingleKeys();
  return !useTouchOnly() && on;
}

/** True when the key event is aimed at something a person types or picks in. */
export function editingText(target: EventTarget | null): boolean {
  const el = target instanceof HTMLElement ? target : null;
  if (!el) return false;
  if (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)) return true;
  const role = el.getAttribute("role") ?? "";
  return ["textbox", "searchbox", "combobox", "slider", "spinbutton"].includes(role);
}

/** True while something that owns the keyboard is open: a dialog, a menu, or a panel such as Kiln Director with focus in it. */
export function keyboardLayerOpen(): boolean {
  if (document.querySelector("dialog[open], [role='menu']") !== null) return true;
  const active = document.activeElement;
  return active instanceof Element && active.closest("[data-keyboard-layer]") !== null;
}

/**
 * True when a key event must not trigger a single-key shortcut: they are turned off, a modifier is held, the person is
 * typing or choosing in a field, or a dialog, menu or Kiln Director has the keyboard.
 */
export function shortcutBlocked(e: KeyboardEvent): boolean {
  if (!singleKeys || e.defaultPrevented || e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return true;
  return editingText(e.target) || keyboardLayerOpen();
}

export interface KeyBinding {
  /** `KeyboardEvent.key`, lower case: "n", "?", "f6", "z". */
  key: string;
  /** With Ctrl (or Cmd). These are not single-key shortcuts, so the Options switch does not turn them off. */
  ctrl?: boolean;
  shift?: boolean;
  handler: () => void;
}
const bindings: KeyBinding[] = [];

function onShortcutKey(e: KeyboardEvent) {
  if (e.repeat) return;
  const key = e.key.toLowerCase();
  const withCtrl = e.ctrlKey || e.metaKey;
  for (let i = bindings.length - 1; i >= 0; i--) {            // the binding made last wins
    const binding = bindings[i];
    if (binding.key !== key || Boolean(binding.ctrl) !== withCtrl) continue;
    if (binding.ctrl) {
      if (e.defaultPrevented || e.altKey || Boolean(binding.shift) !== e.shiftKey || editingText(e.target) || document.querySelector("dialog[open]")) continue;
    } else if (key.length > 1) {
      // A named key such as F6 is not a character, so it works with single-key shortcuts off and from inside a field.
      if (e.defaultPrevented || e.altKey || document.querySelector("dialog[open]")) continue;
    } else {
      // "?" and "/" are typed with Shift on many layouts, so Shift is only refused for letters and digits.
      if (shortcutBlocked(e) || (e.shiftKey && /^[a-z0-9]$/.test(key))) return;
    }
    e.preventDefault();
    binding.handler();
    return;
  }
}

/** Adds a shortcut to the registry. Returns the function that removes it. */
export function bindKey(binding: KeyBinding): () => void {
  bindings.push(binding);
  if (bindings.length === 1) window.addEventListener("keydown", onShortcutKey);
  return () => {
    const at = bindings.indexOf(binding);
    if (at >= 0) bindings.splice(at, 1);
    if (bindings.length === 0) window.removeEventListener("keydown", onShortcutKey);
  };
}

/** Binds one real shortcut while the component is mounted. */
export function useShortcut(key: string, handler: () => void, enabled = true, modifiers: { ctrl?: boolean; shift?: boolean } = {}) {
  const ref = useRef(handler);
  ref.current = handler;
  const { ctrl = false, shift = false } = modifiers;
  useEffect(() => {
    if (!enabled || key === "") return;
    return bindKey({ key: key.toLowerCase(), ctrl, shift, handler: () => ref.current() });
  }, [key, enabled, ctrl, shift]);
}

const ARROWS = ["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp", "Home", "End"];
/**
 * Arrow keys, Home and End move focus between the items of a group (cards in a grid, links in a bar). Put it on the
 * group's `onKeyDown`. Tab order is unchanged, and keys pressed inside a field in the group are left alone.
 */
export function moveFocusByArrows(e: ReactKeyboardEvent<HTMLElement>, selector: string) {
  if (!ARROWS.includes(e.key) || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
  const items = Array.from(e.currentTarget.querySelectorAll<HTMLElement>(selector)).filter((el) => el.getClientRects().length > 0);
  const at = items.indexOf(document.activeElement as HTMLElement);
  if (at < 0) return;
  const top = items[0].getBoundingClientRect().top;
  const columns = Math.max(1, items.filter((el) => Math.abs(el.getBoundingClientRect().top - top) < 8).length);
  const next = e.key === "ArrowRight" ? at + 1 : e.key === "ArrowLeft" ? at - 1 : e.key === "ArrowDown" ? at + columns
    : e.key === "ArrowUp" ? at - columns : e.key === "Home" ? 0 : items.length - 1;
  e.preventDefault();
  if (next >= 0 && next < items.length && next !== at) items[next].focus();
}

/** Sets the browser tab's title for a page whose name is only known in the browser, as "Name · Kiln". */
export function usePageTitle(title: string | null) {
  useEffect(() => {
    if (title) document.title = `${title} · Kiln`;
  }, [title]);
}

export function Diagnostics({ items }: { items: Diagnostic[] }) {
  if (items.length === 0) return <p className="muted">No problems found.</p>;
  return (
    <ul>
      {items.map((d, i) => (
        <li key={`${d.code}-${i}`} className="diag" data-severity={d.severity}>
          <Icon name="alert" size={16} />
          <div>
            <div>{d.message}</div>
            <div className="small muted mono">{d.severity === "error" ? "Blocks release" : "Warning"} · {d.code}{d.path ? ` · ${d.path}` : ""}</div>
          </div>
        </li>
      ))}
    </ul>
  );
}

export function PlannedPage({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="panel stack">
      <div className="row"><h2>{name}</h2><Badge kind="locked"><Icon name="lock" size={12} />Planned</Badge></div>
      <div className="prose">{children}</div>
    </div>
  );
}

// ---- dialog (native <dialog>: the page behind it is inert and Escape closes it) --------------------------------------
const FOCUSABLE = "a[href], button:not([disabled]), input:not([disabled]):not([type='hidden']), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex='-1'])";
function focusables(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((el) => el.getClientRects().length > 0);
}

/**
 * A modal dialog. On opening, focus goes to the control marked `data-autofocus`, else to the first field (its text is
 * selected, ready to be replaced), else to Close. Tab stays inside. Escape closes it and focus returns to whatever
 * opened it; if that is gone (a deleted card), focus goes to the page heading rather than nowhere.
 */
export function Dialog({ open, onClose, title, children, actions, drawer = false, busy = false }:
  { open: boolean; onClose: () => void; title: string; children: ReactNode; actions?: ReactNode; drawer?: boolean; busy?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const opener = useRef<Element | null>(null);
  const titleId = useId();
  const setToastHost = useContext(ToastHostContext);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) {
      opener.current = document.activeElement;
      el.showModal();
      setToastHost(el);          // toasts raised now (a failed delete, rename, publish) show inside the dialog (WEB-2)
      const target = el.querySelector<HTMLElement>("[data-autofocus]:not([disabled])")
        ?? el.querySelector<HTMLElement>(".dialog-body input:not([disabled]):not([type='hidden']), .dialog-body textarea:not([disabled]), .dialog-body select:not([disabled])");
      if (target) {
        target.focus();
        if (target instanceof HTMLInputElement && /^(text|search|url|tel|email|)$/.test(target.type)) target.select();
      }
    }
    if (!open && el.open) { el.close(); setToastHost(null); }
    if (!open && opener.current) {
      const back = opener.current;
      opener.current = null;
      // The browser gives focus back to the opener. When the opener no longer exists, put focus somewhere useful.
      window.requestAnimationFrame(() => {
        if (document.activeElement && document.activeElement !== document.body) return;
        if (back instanceof HTMLElement && back.isConnected) back.focus(); else focusPageHeading();
      });
    }
  }, [open, setToastHost]);
  useEffect(() => { const el = ref.current; return () => { if (el?.open) setToastHost(null); }; }, [setToastHost]);
  const trap = (e: ReactKeyboardEvent<HTMLDialogElement>) => {
    if (e.key !== "Tab") return;
    const items = focusables(e.currentTarget);
    if (items.length === 0) { e.preventDefault(); return; }
    const active = document.activeElement;
    const outside = !(active instanceof Node) || !e.currentTarget.contains(active);
    if (e.shiftKey && (outside || active === items[0])) { e.preventDefault(); items[items.length - 1].focus(); }
    else if (!e.shiftKey && (outside || active === items[items.length - 1])) { e.preventDefault(); items[0].focus(); }
  };
  return (
    <dialog ref={ref} className={`dialog ${drawer ? "drawer" : ""}`} aria-labelledby={titleId} onKeyDown={trap}
      onCancel={(e) => { e.preventDefault(); if (!busy) onClose(); }}
      onClose={() => { if (open && !busy) onClose(); }}>
      {open ? (
        <>
          <div className="dialog-body">
            <div className="spread" style={{ flexWrap: "nowrap" }}>
              <h2 id={titleId}>{title}</h2>
              <IconButton label="Close" icon="x" onClick={onClose} disabled={busy} />
            </div>
            {children}
          </div>
          {actions ? <div className="dialog-actions">{actions}</div> : null}
        </>
      ) : null}
    </dialog>
  );
}

/** Moves focus to the page's main heading (or to the main region when there is none yet). */
export function focusPageHeading(): boolean {
  const main = document.getElementById("main");
  const heading = main?.querySelector<HTMLElement>("h1");
  const target = heading ?? main;
  if (!target) return false;
  if (!target.hasAttribute("tabindex")) target.setAttribute("tabindex", "-1");
  target.focus({ preventScroll: true });
  return heading !== null && heading !== undefined;
}

export function ConfirmDialog({ open, title, body, confirmLabel, danger = false, busy = false, onConfirm, onClose }:
  { open: boolean; title: string; body: ReactNode; confirmLabel: string; danger?: boolean; busy?: boolean; onConfirm: () => void; onClose: () => void }) {
  return (
    <Dialog open={open} onClose={onClose} title={title} busy={busy}
      actions={<>
        <Button onClick={onClose} disabled={busy} data-autofocus={danger ? true : undefined}>Cancel</Button>
        <Button variant={danger ? "danger" : "primary"} loading={busy} onClick={onConfirm} data-autofocus={danger ? undefined : true}>{confirmLabel}</Button>
      </>}>
      <div className="secondary">{body}</div>
    </Dialog>
  );
}

// ---- toasts (QuestToast) and the notifications list ---------------------------------------------------------------
export type ToastKind = "success" | "error" | "info" | "locked";
export interface ToastAction { label: string; href?: string; onClick?: () => void }
export interface ToastOptions { title?: string; icon?: string; action?: ToastAction; /** The failure behind an error toast, for its "Details". */ error?: unknown }
export interface Notification { id: number; kind: ToastKind; message: string; title?: string; icon?: string; action?: ToastAction; error?: unknown; at: number; read: boolean }
type Push = (kind: ToastKind, message: string, options?: ToastOptions) => void;
interface NotificationsValue { items: Notification[]; unread: number; markRead: () => void; clear: () => void }

const ToastContext = createContext<Push>(() => undefined);
/** An open modal dialog makes the rest of the page inert and covers it, so toasts are moved into the dialog while
 * it is open (a dialog registers itself here), where they can be seen, read out and acted on. */
const ToastHostContext = createContext<(host: HTMLElement | null) => void>(() => undefined);
const NotificationsContext = createContext<NotificationsValue>({ items: [], unread: 0, markRead: () => undefined, clear: () => undefined });
export const MAX_TOASTS = 3;
const MAX_NOTIFICATIONS = 30;
/** How long a toast with nothing to act on stays. Errors and toasts with an action stay until dismissed. */
export const TOAST_MS = 6000;
const TOAST_ICONS: Record<ToastKind, string> = { success: "check", error: "alert", info: "info", locked: "lock" };

/** Shows a toast: `toast("success", "Body text", { title: "Release ready", action: { label: "Play", href } })`. */
export function useToast() {
  return useContext(ToastContext);
}

/** Everything shown as a toast this session, newest first. Toasts that left the stack are still listed here. */
export function useNotifications() {
  return useContext(NotificationsContext);
}

function ToastActionButton({ action, onDone }: { action: ToastAction; onDone: () => void }) {
  if (action.href) return <Link className="btn toast-action" href={action.href} onClick={onDone}>{action.label}</Link>;
  return <button type="button" className="btn toast-action" onClick={() => { action.onClick?.(); onDone(); }}>{action.label}</button>;
}

/** One toast. A passing toast leaves after TOAST_MS, but never while the pointer is over it or focus is inside it. */
function ToastItem({ toast, onDismiss }: { toast: Notification; onDismiss: (id: number) => void }) {
  const stays = toast.kind === "error" || toast.action !== undefined;
  const [held, setHeld] = useState(false);
  useEffect(() => {
    if (stays || held) return;
    const timer = window.setTimeout(() => onDismiss(toast.id), TOAST_MS);
    return () => window.clearTimeout(timer);
  }, [stays, held, toast.id, onDismiss]);
  return (
    <div className="toast" data-kind={toast.kind} role="group" aria-label={toast.title ?? (toast.kind === "error" ? "Error" : "Notification")}
      onMouseEnter={() => setHeld(true)} onMouseLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setHeld(false); }}
      onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); onDismiss(toast.id); } }}>
      <span className="toast-icon" aria-hidden="true"><Icon name={toast.icon && hasIcon(toast.icon) ? toast.icon : TOAST_ICONS[toast.kind]} /></span>
      <span className="toast-text">
        {toast.title ? <strong className="toast-title">{toast.title}</strong> : null}
        <span className="toast-body">{toast.message}</span>
        {toast.kind === "error" ? <ErrorDetails error={toast.error ?? toast.message} /> : null}
      </span>
      {toast.action ? <ToastActionButton action={toast.action} onDone={() => onDismiss(toast.id)} /> : null}
      <IconButton label="Dismiss notification" icon="x" onClick={() => onDismiss(toast.id)} />
    </div>
  );
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Notification[]>([]);
  const [log, setLog] = useState<Notification[]>([]);
  const counter = useRef(0);
  const region = useRef<HTMLDivElement>(null);
  const [host, setHost] = useState<HTMLElement | null>(null);
  // Toasts are announced through two live regions that are always on the page: a region inserted together with its
  // text is often not read out (WEB-10). The text is cleared first so the same message twice is read twice.
  const [said, setSaid] = useState<{ polite: string; assertive: string }>({ polite: "", assertive: "" });
  const dismiss = useCallback((id: number) => {
    // Dismissing the toast that holds focus must not drop focus on the page body.
    const hadFocus = region.current?.contains(document.activeElement) ?? false;
    setToasts((list) => list.filter((t) => t.id !== id));
    if (hadFocus) window.requestAnimationFrame(() => { if (!document.activeElement || document.activeElement === document.body) focusPageHeading(); });
  }, []);
  const push = useCallback<Push>((kind, message, options) => {
    const id = ++counter.current;
    const entry: Notification = { id, kind, message, ...options, at: Date.now(), read: false };
    // At most three on screen: the oldest leaves the stack and stays in the notifications list.
    setToasts((list) => [...list.slice(-(MAX_TOASTS - 1)), entry]);
    setLog((list) => [entry, ...list].slice(0, MAX_NOTIFICATIONS));
    const words = options?.title ? `${options.title}. ${message}` : message;
    setSaid({ polite: "", assertive: "" });
    window.setTimeout(() => setSaid(kind === "error" ? { polite: "", assertive: words } : { polite: words, assertive: "" }), 50);
    if (kind === "success") playSound("confirm"); else if (kind === "error") playSound("error");
  }, []);
  const markRead = useCallback(() => setLog((list) => list.some((n) => !n.read) ? list.map((n) => ({ ...n, read: true })) : list), []);
  const clear = useCallback(() => { setLog([]); setToasts([]); }, []);
  const notifications = useMemo(() => ({ items: log, unread: log.filter((n) => !n.read).length, markRead, clear }), [log, markRead, clear]);
  // F6 jumps to the newest toast, so its action can be reached without tabbing through the page.
  useShortcut("f6", () => {
    const newest = Array.from(region.current?.querySelectorAll<HTMLElement>(".toast") ?? []).pop();
    (newest?.querySelector<HTMLElement>("a, button") ?? region.current)?.focus();
  }, toasts.length > 0);
  useEffect(() => {
    // Leaves room at the end of the page while toasts are up, so whatever they cover can be scrolled clear of them.
    document.body.classList.toggle("has-toasts", toasts.length > 0);
    return () => document.body.classList.remove("has-toasts");
  }, [toasts.length]);
  // Not a live region itself: each toast is its own status or alert, so each is announced once.
  const stack = (
    <div className="toasts" role="region" aria-label="Notifications" aria-keyshortcuts="F6" tabIndex={-1} ref={region}>
      {toasts.map((t) => <ToastItem key={t.id} toast={t} onDismiss={dismiss} />)}
      <span className="sr-only" role="status" aria-live="polite">{said.polite}</span>
      <span className="sr-only" role="alert" aria-live="assertive">{said.assertive}</span>
    </div>
  );
  return (
    <ToastContext.Provider value={push}>
      <ToastHostContext.Provider value={setHost}>
        <NotificationsContext.Provider value={notifications}>
          {children}
          {host && host.isConnected ? createPortal(stack, host) : stack}
        </NotificationsContext.Provider>
      </ToastHostContext.Provider>
    </ToastContext.Provider>
  );
}

/** The bell: every toast from this session, including the ones that have left the stack, with their actions. */
export function NotificationsList({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { items, markRead, clear } = useNotifications();
  useEffect(() => { if (open) markRead(); }, [open, markRead, items.length]);
  return (
    <Dialog open={open} onClose={onClose} title="Notifications" drawer
      actions={items.length > 0 ? <Button variant="ghost" onClick={clear}>Clear list</Button> : undefined}>
      {items.length === 0 ? <p className="muted">Nothing yet. Notices from this session are listed here.</p> : (
        <ul className="notification-list">
          {items.map((n) => (
            <li key={n.id} className="notification" data-kind={n.kind}>
              <span className="toast-icon" aria-hidden="true"><Icon name={n.icon && hasIcon(n.icon) ? n.icon : TOAST_ICONS[n.kind]} /></span>
              <span className="toast-text">
                {n.title ? <strong className="toast-title">{n.title}</strong> : null}
                <span className="toast-body">{n.message}</span>
                {n.kind === "error" ? <ErrorDetails error={n.error ?? n.message} /> : null}
                <span className="small muted">
                  <span className="sr-only">{n.kind === "error" ? "Error, " : n.kind === "success" ? "Done, " : n.kind === "locked" ? "Not available, " : "Note, "}</span>
                  {new Date(n.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                </span>
              </span>
              {n.action ? <ToastActionButton action={n.action} onDone={onClose} /> : null}
            </li>
          ))}
        </ul>
      )}
      <p className="small muted">Kept for this session only. Nothing here is stored or sent.</p>
    </Dialog>
  );
}

// ---- data loading ----------------------------------------------------------------------------------------------
export interface Loaded<T> {
  data: T | null; error: string | null; loading: boolean; reload: () => void; setData: (value: T) => void;
  /** The failure itself, for code that needs its status or code. `error` is the sentence to show. */
  failure: unknown;
}

/** Loads once per `key`, exposes reload, never drops previously loaded data while refreshing. */
export function useLoad<T>(key: string | null, load: (signal: AbortSignal) => Promise<T>): Loaded<T> {
  const [state, setState] = useState<{ data: T | null; error: string | null; failure: unknown; loading: boolean }>({ data: null, error: null, failure: null, loading: key !== null });
  const [tick, setTick] = useState(0);
  const loader = useRef(load);
  loader.current = load;
  useEffect(() => {
    if (key === null) return;
    const controller = new AbortController();
    setState((s) => ({ ...s, loading: true, error: null, failure: null }));
    loader.current(controller.signal).then(
      (data) => { if (!controller.signal.aborted) setState({ data, error: null, failure: null, loading: false }); },
      (err: unknown) => {
        if (controller.signal.aborted) return;
        setState((s) => ({ data: s.data, error: errorMessage(err), failure: err, loading: false }));
      });
    return () => controller.abort();
  }, [key, tick]);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  const setData = useCallback((value: T) => setState({ data: value, error: null, failure: null, loading: false }), []);
  return { ...state, reload, setData };
}

export interface Poller {
  /** Starts (or restarts) polling. `run` answers true to be asked again; throwing counts as a failed try. */
  start: (run: (signal: AbortSignal) => Promise<boolean>) => void;
  stop: () => void;
}
/** The longest wait between tries after repeated failures. */
export const POLL_MAX_MS = 10_000;

/**
 * Polls until told to stop. One request at a time, never two in flight. It stops when the component leaves the page,
 * waits while the browser tab is hidden and picks up at once when it is shown again, and after a failed try it waits
 * twice as long each time (up to ten seconds) until a try succeeds.
 */
export function usePoller(intervalMs: number): Poller {
  const state = useRef<{ generation: number; timer: number | null; controller: AbortController | null; wake: (() => void) | null }>(
    { generation: 0, timer: null, controller: null, wake: null });
  const stop = useCallback(() => {
    const s = state.current;
    s.generation += 1;
    if (s.timer !== null) { window.clearTimeout(s.timer); s.timer = null; }
    if (s.wake) { document.removeEventListener("visibilitychange", s.wake); s.wake = null; }
    s.controller?.abort();
    s.controller = null;
  }, []);
  const start = useCallback((run: (signal: AbortSignal) => Promise<boolean>) => {
    stop();
    const s = state.current;
    const generation = s.generation;
    let failures = 0;
    const tick = async () => {
      s.timer = null;
      if (generation !== s.generation) return;
      if (document.hidden) {
        const wake = () => {
          if (document.hidden) return;
          document.removeEventListener("visibilitychange", wake);
          s.wake = null;
          if (generation === s.generation) void tick();
        };
        s.wake = wake;
        document.addEventListener("visibilitychange", wake);
        return;
      }
      const controller = new AbortController();
      s.controller = controller;
      let again: boolean;
      try { again = await run(controller.signal); failures = 0; } catch { again = true; failures += 1; }
      if (generation !== s.generation) return;
      s.controller = null;
      if (again) s.timer = window.setTimeout(() => { void tick(); }, failures === 0 ? intervalMs : Math.min(intervalMs * 2 ** failures, POLL_MAX_MS));
    };
    s.timer = window.setTimeout(() => { void tick(); }, intervalMs);
  }, [intervalMs, stop]);
  useEffect(() => stop, [stop]);
  return useMemo(() => ({ start, stop }), [start, stop]);
}

export function useDebounced<T>(value: T, ms = 250): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), ms);
    return () => window.clearTimeout(timer);
  }, [value, ms]);
  return debounced;
}
