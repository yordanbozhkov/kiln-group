"use client";

import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState } from "react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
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
    <svg height={height} viewBox="0 0 323 100" role="img" aria-label="Kiln" focusable="false" style={{ display: "block", flex: "none" }}>
      <path d="M16 90 V50 A34 34 0 0 1 84 50 V90 Z" fill="#FF8A4C" />
      <path d="M34 90 V64 A16 16 0 0 1 66 64 V90 Z" fill="var(--night-sky)" />
      <polygon points="50,65 57.79,69.5 50,74 42.21,69.5" fill="#FFC940" />
      <polygon points="42.21,69.5 50,74 50,83 42.21,78.5" fill="#E39A1C" />
      <polygon points="50,74 57.79,69.5 57.79,78.5 50,83" fill="#B8720E" />
      <path d={WORDMARK} fill="var(--snow)" />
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

export function Button({ variant = "secondary", size = "md", loading = false, icon, shortcut, children, disabled, className, ...rest }: ButtonProps) {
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

export function Notice({ kind = "info", title, children, action }: { kind?: "info" | "warning" | "error" | "success"; title?: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className={`notice notice-${kind}`} role={kind === "error" ? "alert" : "status"}>
      <Icon name={kind === "success" ? "check" : kind === "info" ? "info" : "alert"} />
      <div className="stack-sm grow">
        {title ? <strong style={{ color: "var(--color-text-primary)" }}>{title}</strong> : null}
        {children ? <div>{children}</div> : null}
        {action ? <div className="row-tight">{action}</div> : null}
      </div>
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return <Notice kind="error" title="This could not be loaded" action={onRetry ? <Button onClick={onRetry} icon="refresh">Retry</Button> : undefined}>{error}</Notice>;
}

export function Loading({ label = "Loading", lines = 3 }: { label?: string; lines?: number }) {
  return (
    <div className="stack-sm" role="status" aria-label={label}>
      {Array.from({ length: lines }, (_, i) => <div key={i} className="skeleton" style={{ height: i === 0 ? 28 : 20, width: `${90 - i * 14}%` }} />)}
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

/** True when a key event should not trigger page shortcuts: typing in a field, a modifier held, or a dialog open. */
export function shortcutBlocked(e: KeyboardEvent): boolean {
  if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return true;
  const el = e.target as HTMLElement | null;
  if (el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName))) return true;
  return document.querySelector("dialog[open]") !== null;
}

/** Binds one real single-key shortcut while the component is mounted. */
export function useShortcut(key: string, handler: () => void, enabled = true) {
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      if (shortcutBlocked(e) || e.repeat) return;
      if (e.key.toLowerCase() === key.toLowerCase()) { e.preventDefault(); ref.current(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [key, enabled]);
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

// ---- dialog (native <dialog>: focus trap, Escape and focus restore come from the platform) ----------------------
export function Dialog({ open, onClose, title, children, actions, drawer = false, busy = false }:
  { open: boolean; onClose: () => void; title: string; children: ReactNode; actions?: ReactNode; drawer?: boolean; busy?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  }, [open]);
  return (
    <dialog ref={ref} className={`dialog ${drawer ? "drawer" : ""}`} aria-labelledby={titleId}
      onCancel={(e) => { e.preventDefault(); if (!busy) onClose(); }}
      onClose={() => { if (open && !busy) onClose(); }}>
      {open ? (
        <>
          <div className="dialog-body">
            <div className="spread" style={{ flexWrap: "nowrap" }}>
              <h3 id={titleId}>{title}</h3>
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

export function ConfirmDialog({ open, title, body, confirmLabel, danger = false, busy = false, onConfirm, onClose }:
  { open: boolean; title: string; body: ReactNode; confirmLabel: string; danger?: boolean; busy?: boolean; onConfirm: () => void; onClose: () => void }) {
  return (
    <Dialog open={open} onClose={onClose} title={title} busy={busy}
      actions={<>
        <Button onClick={onClose} disabled={busy}>Cancel</Button>
        <Button variant={danger ? "danger" : "primary"} loading={busy} onClick={onConfirm}>{confirmLabel}</Button>
      </>}>
      <div className="secondary">{body}</div>
    </Dialog>
  );
}

// ---- toasts (QuestToast) and the notifications list ---------------------------------------------------------------
export type ToastKind = "success" | "error" | "info" | "locked";
export interface ToastAction { label: string; href?: string; onClick?: () => void }
export interface ToastOptions { title?: string; icon?: string; action?: ToastAction }
export interface Notification { id: number; kind: ToastKind; message: string; title?: string; icon?: string; action?: ToastAction; at: number; read: boolean }
type Push = (kind: ToastKind, message: string, options?: ToastOptions) => void;
interface NotificationsValue { items: Notification[]; unread: number; markRead: () => void; clear: () => void }

const ToastContext = createContext<Push>(() => undefined);
const NotificationsContext = createContext<NotificationsValue>({ items: [], unread: 0, markRead: () => undefined, clear: () => undefined });
export const MAX_TOASTS = 3;
const MAX_NOTIFICATIONS = 30;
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

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Notification[]>([]);
  const [log, setLog] = useState<Notification[]>([]);
  const counter = useRef(0);
  const dismiss = useCallback((id: number) => setToasts((list) => list.filter((t) => t.id !== id)), []);
  const push = useCallback<Push>((kind, message, options) => {
    const id = ++counter.current;
    const entry: Notification = { id, kind, message, ...options, at: Date.now(), read: false };
    // At most three on screen: the oldest leaves the stack and stays in the notifications list.
    setToasts((list) => [...list.slice(-(MAX_TOASTS - 1)), entry]);
    setLog((list) => [entry, ...list].slice(0, MAX_NOTIFICATIONS));
    if (kind === "success") playSound("confirm"); else if (kind === "error") playSound("error");
    if (kind !== "error") window.setTimeout(() => dismiss(id), options?.action ? 9000 : 4500);   // errors persist until dismissed
  }, [dismiss]);
  const markRead = useCallback(() => setLog((list) => list.some((n) => !n.read) ? list.map((n) => ({ ...n, read: true })) : list), []);
  const clear = useCallback(() => { setLog([]); setToasts([]); }, []);
  const notifications = useMemo(() => ({ items: log, unread: log.filter((n) => !n.read).length, markRead, clear }), [log, markRead, clear]);
  return (
    <ToastContext.Provider value={push}>
      <NotificationsContext.Provider value={notifications}>
        {children}
        <div className="toasts" role="region" aria-label="Notifications" aria-live="polite">
          {toasts.map((t) => (
            <div key={t.id} className="toast" data-kind={t.kind} role={t.kind === "error" ? "alert" : "status"}>
              <span className="toast-icon" aria-hidden="true"><Icon name={t.icon && hasIcon(t.icon) ? t.icon : TOAST_ICONS[t.kind]} /></span>
              <span className="toast-text">
                {t.title ? <strong className="toast-title">{t.title}</strong> : null}
                <span className="toast-body">{t.message}</span>
              </span>
              {t.action ? <ToastActionButton action={t.action} onDone={() => dismiss(t.id)} /> : null}
              <IconButton label="Dismiss notification" icon="x" onClick={() => dismiss(t.id)} />
            </div>
          ))}
        </div>
      </NotificationsContext.Provider>
    </ToastContext.Provider>
  );
}

/** The bell: every toast from this session, including the ones that have left the stack. */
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
                <span className="small muted">
                  <span className="sr-only">{n.kind === "error" ? "Error, " : n.kind === "success" ? "Done, " : n.kind === "locked" ? "Not available, " : "Note, "}</span>
                  {new Date(n.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                </span>
              </span>
              {n.action?.href ? <Link className="btn toast-action" href={n.action.href} onClick={onClose}>{n.action.label}</Link> : null}
            </li>
          ))}
        </ul>
      )}
      <p className="small muted">Kept for this session only. Nothing here is stored or sent.</p>
    </Dialog>
  );
}

// ---- data loading ----------------------------------------------------------------------------------------------
export interface Loaded<T> { data: T | null; error: string | null; loading: boolean; reload: () => void; setData: (value: T) => void }

/** Loads once per `key`, exposes reload, never drops previously loaded data while refreshing. */
export function useLoad<T>(key: string | null, load: (signal: AbortSignal) => Promise<T>): Loaded<T> {
  const [state, setState] = useState<{ data: T | null; error: string | null; loading: boolean }>({ data: null, error: null, loading: key !== null });
  const [tick, setTick] = useState(0);
  const loader = useRef(load);
  loader.current = load;
  useEffect(() => {
    if (key === null) return;
    const controller = new AbortController();
    setState((s) => ({ ...s, loading: true, error: null }));
    loader.current(controller.signal).then(
      (data) => { if (!controller.signal.aborted) setState({ data, error: null, loading: false }); },
      (err: unknown) => {
        if (controller.signal.aborted) return;
        setState((s) => ({ data: s.data, error: err instanceof Error ? err.message : "Something went wrong", loading: false }));
      });
    return () => controller.abort();
  }, [key, tick]);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  const setData = useCallback((value: T) => setState({ data: value, error: null, loading: false }), []);
  return { ...state, reload, setData };
}

export function useDebounced<T>(value: T, ms = 250): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), ms);
    return () => window.clearTimeout(timer);
  }, [value, ms]);
  return debounced;
}
