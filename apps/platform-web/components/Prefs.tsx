"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api, errorMessage } from "@/lib/api";
import { configureSound, playSound } from "@/lib/sound";
import type { KilnSettings, SettingsResponse } from "@/lib/types";
import { LinkButton, shortcutBlocked } from "./ui";

/** Shortcuts a builder can rebind. The server holds the same defaults and refuses a clash (quanta_api/app.py). */
export const SHORTCUT_ACTIONS = [
  { id: "new_game", label: "New game", where: "Anywhere" },
  { id: "search", label: "Search projects and games", where: "Anywhere" },
  { id: "play", label: "Play", where: "On a game page or in Game Studio" },
  { id: "director", label: "Open Kiln Director", where: "In a project" },
  { id: "notifications", label: "Open notifications", where: "Anywhere" },
  { id: "shortcuts", label: "Show keyboard shortcuts", where: "Anywhere" },
] as const;
export type ShortcutAction = typeof SHORTCUT_ACTIONS[number]["id"];
export const SHORTCUT_DEFAULTS: Record<ShortcutAction, string> = { new_game: "n", search: "/", play: "p", director: "d", notifications: "b", shortcuts: "?" };
export const SHORTCUT_RESERVED = ["1", "2", "3", "4", "5", "6", "7", "8", "9"];

interface PrefsValue {
  settings: KilnSettings | null;
  loading: boolean;
  error: string | null;
  reload: () => void;
  /** Saves one or more settings. Resolves to an error message, or null when saved. */
  save: (patch: Partial<KilnSettings>) => Promise<string | null>;
  reset: () => Promise<string | null>;
  keyFor: (action: ShortcutAction) => string;
}

const PrefsContext = createContext<PrefsValue>({
  settings: null, loading: false, error: null, reload: () => undefined, save: async () => "Settings are not loaded",
  reset: async () => "Settings are not loaded", keyFor: (action) => SHORTCUT_DEFAULTS[action],
});

export function usePrefs(): PrefsValue {
  return useContext(PrefsContext);
}

/** How a key is shown on a keycap: letters upper case, everything else as typed. */
export function keyLabel(key: string): string {
  return key.length === 1 && /[a-z]/.test(key) ? key.toUpperCase() : key;
}

function apply(settings: KilnSettings) {
  const root = document.documentElement;
  if (settings.density === "compact") root.dataset.density = "compact"; else delete root.dataset.density;
  window.localStorage.setItem("quanta.reduced_motion", settings.reduced_motion);
  window.dispatchEvent(new CustomEvent("quanta:motion", { detail: settings.reduced_motion }));
  configureSound({ enabled: settings.ui_sounds === "on", volume: settings.ui_volume });
}

/** Loads the saved preferences once, applies them to the page and keeps every screen's shortcuts in step. */
export function PrefsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<KilnSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api<SettingsResponse>("/settings").then((res) => {
      if (cancelled) return;
      setSettings(res.settings); setError(null); setLoading(false); apply(res.settings);
    }, (err: unknown) => { if (!cancelled) { setError(errorMessage(err)); setLoading(false); } });
    return () => { cancelled = true; };
  }, [tick]);

  const save = useCallback(async (patch: Partial<KilnSettings>) => {
    try {
      const res = await api<SettingsResponse>("/settings", { method: "PUT", body: patch });
      setSettings(res.settings); apply(res.settings);
      return null;
    } catch (err) { return errorMessage(err); }
  }, []);
  const reset = useCallback(async () => {
    try {
      const res = await api<SettingsResponse>("/settings", { method: "DELETE" });
      setSettings(res.settings); apply(res.settings);
      return null;
    } catch (err) { return errorMessage(err); }
  }, []);
  const keyFor = useCallback((action: ShortcutAction) => settings?.shortcuts?.[action] ?? SHORTCUT_DEFAULTS[action], [settings]);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  const value = useMemo(() => ({ settings, loading, error, reload, save, reset, keyFor }), [settings, loading, error, reload, save, reset, keyFor]);
  return <PrefsContext.Provider value={value}>{children}<SoundHooks /></PrefsContext.Provider>;
}

/** Binds a rebindable shortcut while the component is mounted. The key comes from Options, Controls. */
export function useAction(action: ShortcutAction, handler: () => void, enabled = true) {
  const { keyFor } = usePrefs();
  const key = keyFor(action);
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.repeat || e.key.toLowerCase() !== key) return;
      // "?" and "/" are typed with Shift on many layouts, so Shift is only refused for letters and digits.
      if (shortcutBlocked(e) || (e.shiftKey && /^[a-z0-9]$/.test(key))) return;
      e.preventDefault(); ref.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [key, enabled]);
  return keyLabel(key);
}

/** Hover and press hooks for every control, wired once for the whole page. */
function SoundHooks() {
  useEffect(() => {
    const target = (e: Event) => (e.target instanceof Element ? e.target.closest("button, a.btn, a.slot, [role='tab'], [role='radio'], [role='checkbox']") : null);
    let last: Element | null = null;
    const onOver = (e: Event) => {
      const el = target(e);
      if (el !== last) { last = el; if (el && !(el as HTMLButtonElement).disabled) playSound("hover"); }
    };
    const onClick = (e: Event) => { const el = target(e); if (el && !(el as HTMLButtonElement).disabled) playSound("press"); };
    document.addEventListener("pointerover", onOver, { passive: true });
    document.addEventListener("click", onClick, { passive: true });
    return () => { document.removeEventListener("pointerover", onOver); document.removeEventListener("click", onClick); };
  }, []);
  return null;
}

/** The "New game" button with the keycap of whichever key New game is bound to. */
export function NewGameButton({ size = "md" }: { size?: "md" | "lg" }) {
  const key = keyLabel(usePrefs().keyFor("new_game"));
  return <LinkButton href="/new" variant="primary" size={size} icon="create" shortcut={key}>New game</LinkButton>;
}
