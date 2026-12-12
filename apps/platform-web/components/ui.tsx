"use client";

import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState } from "react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { Diagnostic } from "@/lib/types";

// ---- icons: one consistent 20px stroke set ------------------------------------------------------------
const PATHS: Record<string, string> = {
  home: "M3 9.5 10 4l7 5.5V16a1 1 0 0 1-1 1h-3.5v-4.5h-5V17H4a1 1 0 0 1-1-1Z",
  create: "M10 3v14M3 10h14",
  projects: "M3 6a1 1 0 0 1 1-1h4l2 2h6a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z",
  studios: "M3 3h6v6H3ZM11 3h6v6h-6ZM3 11h6v6H3ZM11 11h6v6h-6Z",
  discover: "M10 2.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15ZM12.8 7.2l-1.6 4-4 1.6 1.6-4Z",
  library: "M5 3h10a1 1 0 0 1 1 1v13l-6-3.5L4 17V4a1 1 0 0 1 1-1Z",
  settings: "M10 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM10 2.5v2M10 15.5v2M2.5 10h2M15.5 10h2M4.7 4.7l1.4 1.4M13.9 13.9l1.4 1.4M4.7 15.3l1.4-1.4M13.9 6.1l1.4-1.4",
  search: "M9 3.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11ZM13.2 13.2 17 17",
  play: "M6.5 4.5v11l9-5.5Z",
  stop: "M5.5 5.5h9v9h-9Z",
  check: "M4.5 10.5 8.3 14l7.2-8",
  alert: "M10 3 2.5 16h15ZM10 8v4M10 14.2v.3",
  info: "M10 2.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15ZM10 9v5M10 6.2v.3",
  x: "M5 5l10 10M15 5 5 15",
  undo: "M7 5 3.5 8.5 7 12M3.5 8.5H12a4.5 4.5 0 0 1 0 9H9",
  redo: "M13 5l3.5 3.5L13 12M16.500 8.5H8a4.5 4.5 0 0 0 0 9h3",
  chevron: "M7.5 4.5 13 10l-5.500 5.5",
  trash: "M4 6h12M8 6V4h4v2M6 6l.7 10a1 1 0 0 0 1 1h4.600a1 1 0 0 0 1-1L14 6",
  copy: "M7 7h9v9H7ZM4 13V4h9",
  world: "M10 2.500a7.500 7.500 0 1 0 0 15 7.500 7.500 0 0 0 0-15ZM2.500 10h15M10 2.500c2.500 2.500 2.500 12.500 0 15M10 2.500c-2.500 2.500-2.500 12.500 0 15",
  gameplay: "M4 6h7M15 6h1M4 10h2M10 10h6M4 14h8M16 14h0M13 4.500v3M8 8.500v3M14 12.500v3",
  assets: "M10 2.500 16.500 6v8L10 17.500 3.500 14V6ZM3.500 6 10 9.500 16.500 6M10 9.500v8",
  characters: "M10 10a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM4 17c.500-3.500 3-5 6-5s5.500 1.500 6 5",
  sound: "M4 8v4M7 5.500v9M10 3.500v13M13 6.500v7M16 8.500v3",
  publish: "M10 13V3.500M6 7.500l4-4 4 4M4 13v3h12v-3",
  playtest: "M7.500 3h5M8.500 3v5L4 15.500A1 1 0 0 0 4.900 17h10.200a1 1 0 0 0 .900-1.500L11.500 8V3",
  usage: "M5 3h10v14l-2.500-1.500L10 17l-2.500-1.500L5 17ZM8 7h4M8 10h4",
  docs: "M5 3h7l3 3v11H5ZM12 3v3h3M8 10h4M8 13h4",
  download: "M10 3v9.500M6 8.500l4 4 4-4M4 14v3h12v-3",
  menu: "M3 6h14M3 10h14M3 14h14",
  spark: "M10 2.500 11.800 8.200 17.500 10l-5.700 1.800L10 17.500l-1.800-5.700L2.500 10l5.700-1.800Z",
  edit: "M4 16l.600-3.400L13.200 4a1.400 1.400 0 0 1 2 0l.800.800a1.400 1.400 0 0 1 0 2L7.400 15.400Z",
  game: "M6 7h8a4 4 0 0 1 4 4v1.500a2.500 2.500 0 0 1-4.600 1.400L13 13H7l-.400.900A2.500 2.500 0 0 1 2 12.500V11a4 4 0 0 1 4-4ZM6.500 9.500v3M5 11h3M13.500 10.500h0M15 12h0",
  external: "M8 4H4v12h12v-4M11 3h6v6M17 3l-7.500 7.500",
  refresh: "M16 10a6 6 0 1 1-1.800-4.300M16 3.500v3h-3",
};

export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d={PATHS[name] ?? PATHS.info} />
    </svg>
  );
}

export function Logo({ height = 26 }: { height?: number }) {
  // Vector reconstruction of assets/brand/logo-horizontal.svg with the wordmark set in the display face.
  return (
    <span className="row-tight" style={{ gap: 10 }}>
      <svg height={height} viewBox="0 0 68 68" role="img" aria-label="Quanta">
        <g fill="#F4D451">
          <path d="M26 5 43 0 57 8 57 25 40 31 26 23Z" />
          <path d="M4 28 20 22 32 30 32 47 16 53 4 45Z" />
          <path d="M36 40 52 34 64 42 64 59 48 65 36 57Z" />
        </g>
      </svg>
      <span aria-hidden="true" style={{ fontFamily: "var(--font-display)", fontWeight: 700, fontSize: height * 0.82, letterSpacing: "-0.03em", lineHeight: 1 }}>
        Quanta
      </span>
    </span>
  );
}

// ---- buttons --------------------------------------------------------------------------------------------
interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "md" | "lg";
  loading?: boolean;
  icon?: string;
}

export function Button({ variant = "secondary", size = "md", loading = false, icon, children, disabled, className, ...rest }: ButtonProps) {
  const classes = ["btn", variant === "primary" ? "btn-primary" : variant === "ghost" ? "btn-ghost" : variant === "danger" ? "btn-danger" : "",
    size === "lg" ? "btn-lg" : "", className ?? ""].join(" ").trim();
  return (
    <button type="button" {...rest} className={classes} disabled={disabled || loading} aria-busy={loading || undefined}>
      {loading ? <span className="spinner" aria-hidden="true" /> : icon ? <Icon name={icon} size={16} /> : null}
      {children}
    </button>
  );
}

export function IconButton({ label, icon, ...rest }: { label: string; icon: string } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" {...rest} className={`btn btn-ghost btn-icon ${rest.className ?? ""}`} aria-label={label} title={label}>
      <Icon name={icon} />
    </button>
  );
}

export function LinkButton({ href, variant = "secondary", size = "md", icon, children }:
  { href: string; variant?: "primary" | "secondary" | "ghost"; size?: "md" | "lg"; icon?: string; children: ReactNode }) {
  const classes = ["btn", variant === "primary" ? "btn-primary" : variant === "ghost" ? "btn-ghost" : "", size === "lg" ? "btn-lg" : ""].join(" ").trim();
  return <Link href={href} className={classes}>{icon ? <Icon name={icon} size={16} /> : null}{children}</Link>;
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
export function Badge({ kind, children }: { kind?: "success" | "warning" | "error" | "info" | "accent"; children: ReactNode }) {
  return <span className={`badge ${kind ? "badge-" + kind : ""}`}>{children}</span>;
}

export function SupportBadge({ support }: { support: "supported" | "experimental" | "planned" }) {
  if (support === "supported") return <Badge kind="success"><Icon name="check" size={12} />Supported</Badge>;
  if (support === "experimental") return <Badge kind="warning"><Icon name="alert" size={12} />Experimental</Badge>;
  return <Badge>Planned</Badge>;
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
      <div className="row"><h2>{name}</h2><Badge>Planned</Badge></div>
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

// ---- toasts --------------------------------------------------------------------------------------------------
interface Toast { id: number; kind: "success" | "error" | "info"; message: string }
const ToastContext = createContext<(kind: Toast["kind"], message: string) => void>(() => undefined);

export function useToast() {
  return useContext(ToastContext);
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const counter = useRef(0);
  const dismiss = useCallback((id: number) => setToasts((list) => list.filter((t) => t.id !== id)), []);
  const push = useCallback((kind: Toast["kind"], message: string) => {
    const id = ++counter.current;
    setToasts((list) => [...list.slice(-3), { id, kind, message }]);
    if (kind !== "error") window.setTimeout(() => dismiss(id), 4500);   // errors persist until dismissed
  }, [dismiss]);
  const value = useMemo(() => push, [push]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toasts" role="region" aria-label="Notifications" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className="toast" data-kind={t.kind} role={t.kind === "error" ? "alert" : "status"}>
            <Icon name={t.kind === "success" ? "check" : t.kind === "error" ? "alert" : "info"} />
            <span className="grow">{t.message}</span>
            <IconButton label="Dismiss notification" icon="x" onClick={() => dismiss(t.id)} />
          </div>
        ))}
      </div>
    </ToastContext.Provider>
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
