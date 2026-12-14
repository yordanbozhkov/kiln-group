"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api, errorMessage } from "@/lib/api";
import { configureSound, playSound } from "@/lib/sound";
import type { KilnSettings, SettingsResponse } from "@/lib/types";
import { Key, LinkButton, applySingleKeyShortcuts, bindKey, setSingleKeyShortcuts, useSingleKeys } from "./ui";

/**
 * Every shortcut that has an action name. The first six can be rebound: the server holds the same defaults and refuses
 * a clash (quanta_api/app.py). Continue, Fire it and Publish have fixed keys until the server knows their names; when
 * its `shortcut_defaults` lists them they become rebindable here with no other change.
 */
export const SHORTCUT_ACTIONS = [
  { id: "new_game", label: "New game", where: "Anywhere" },
  { id: "search", label: "Search projects and games", where: "Anywhere" },
  { id: "play", label: "Play", where: "On a game page or in Game Studio" },
  { id: "director", label: "Open Kiln Director", where: "In a project" },
  { id: "notifications", label: "Open notifications", where: "Anywhere" },
  { id: "shortcuts", label: "Show keyboard shortcuts", where: "Anywhere" },
  { id: "continue", label: "Continue", where: "On Projects: open the newest project. In Game Studio: the next step" },
  { id: "fire", label: "Fire it", where: "In Game Studio" },
  { id: "publish", label: "Publish", where: "In a project" },
] as const;
export type ShortcutAction = typeof SHORTCUT_ACTIONS[number]["id"];

/** Keys that are not named actions. Listed once, here, for both the shortcuts dialog and Options (WEB-4): the true keys,
 * so building on Review is Ctrl+Enter and plain Enter only builds from the prompt on the home page. */
export function FixedShortcutRows() {
  return (
    <>
      <span className="keys"><Key>1</Key>–<Key>6</Key></span><span>Open a studio, in a project (5 and 6 are planned). In New game, number keys pick a card</span>
      <span className="keys"><Key>E</Key></span><span>Place the selected asset, in Asset Studio</span>
      <span className="keys"><Key>Enter</Key></span><span>Fire it, in the prompt on the home page</span>
      <span className="keys"><Key>Ctrl</Key>+<Key>Enter</Key></span><span>Fire it, on Review in New game</span>
      <span className="keys"><Key>Esc</Key></span><span>Close a dialog, a menu or Kiln Director</span>
      <span className="keys"><Key>Ctrl</Key>+<Key>Z</Key></span><span>Undo the last change to a project. <Key>Ctrl</Key>+<Key>Shift</Key>+<Key>Z</Key> redoes it</span>
      <span className="keys"><Key>F6</Key></span><span>Go to the newest notification on screen</span>
      <span className="keys">Arrows</span><span>Move between cards, slots, tabs and menu items once one of them has focus</span>
    </>
  );
}
export const SHORTCUT_DEFAULTS: Record<ShortcutAction, string> = {
  new_game: "n", search: "/", play: "p", director: "d", notifications: "b", shortcuts: "?", continue: "c", fire: "f", publish: "u",
};
/** Actions the server stores a key for today. The rest are fixed unless the server's defaults name them. */
const CORE_ACTIONS: ShortcutAction[] = ["new_game", "search", "play", "director", "notifications", "shortcuts"];
export const SHORTCUT_RESERVED = ["1", "2", "3", "4", "5", "6", "7", "8", "9"];

interface PrefsValue {
  settings: KilnSettings | null;
  loading: boolean;
  error: string | null;
  reload: () => void;
  /** Saves one or more settings. Resolves to an error message, or null when saved. */
  save: (patch: Partial<KilnSettings>) => Promise<string | null>;
  reset: () => Promise<string | null>;
  /** The key an action is bound to, or "" when its fixed key has been given to another action. */
  keyFor: (action: ShortcutAction) => string;
  /** Whether the key of this action can be changed in Options (the server stores it). */
  rebindable: (action: ShortcutAction) => boolean;
  /** Single-key shortcuts on or off. Kept in this browser; off means no single key does anything. */
  singleKeys: boolean;
  setSingleKeys: (on: boolean) => void;
}

const PrefsContext = createContext<PrefsValue>({
  settings: null, loading: false, error: null, reload: () => undefined, save: async () => "Settings are not loaded",
  reset: async () => "Settings are not loaded", keyFor: (action) => SHORTCUT_DEFAULTS[action],
  rebindable: (action) => CORE_ACTIONS.includes(action), singleKeys: true, setSingleKeys: () => undefined,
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
  try { window.localStorage.setItem("quanta.reduced_motion", settings.reduced_motion); } catch { /* storage blocked: applies to this page only */ }
  window.dispatchEvent(new CustomEvent("quanta:motion", { detail: settings.reduced_motion }));
  configureSound({ enabled: settings.ui_sounds === "on", volume: settings.ui_volume });
}

/** Loads the saved preferences once, applies them to the page and keeps every screen's shortcuts in step. */
export function PrefsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<KilnSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const [serverActions, setServerActions] = useState<string[]>(CORE_ACTIONS);
  const singleKeys = useSingleKeys();
  useEffect(() => { applySingleKeyShortcuts(); }, [singleKeys]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api<SettingsResponse>("/settings").then((res) => {
      if (cancelled) return;
      setSettings(res.settings); setError(null); setLoading(false); apply(res.settings);
      if (res.shortcut_defaults) setServerActions(Object.keys(res.shortcut_defaults));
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
      setSingleKeyShortcuts(true);
      return null;
    } catch (err) { return errorMessage(err); }
  }, []);
  const rebindable = useCallback((action: ShortcutAction) => serverActions.includes(action), [serverActions]);
  const keyFor = useCallback((action: ShortcutAction) => {
    const saved = settings?.shortcuts ?? {};
    if (rebindable(action)) return saved[action] ?? SHORTCUT_DEFAULTS[action];
    // A fixed key gives way when a builder has bound that key to something else.
    const fixed = SHORTCUT_DEFAULTS[action];
    const taken = SHORTCUT_ACTIONS.some((a) => a.id !== action && rebindable(a.id) && (saved[a.id] ?? SHORTCUT_DEFAULTS[a.id]) === fixed);
    return taken ? "" : fixed;
  }, [rebindable, settings]);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  const value = useMemo(() => ({ settings, loading, error, reload, save, reset, keyFor, rebindable, singleKeys, setSingleKeys: setSingleKeyShortcuts }),
    [settings, loading, error, reload, save, reset, keyFor, rebindable, singleKeys]);
  return <PrefsContext.Provider value={value}>{children}<SoundHooks /></PrefsContext.Provider>;
}

/**
 * Binds an action's shortcut while the component is mounted, through the one shortcut registry (components/ui.tsx).
 * Returns the keycap to show, or undefined when the action has no working key right now.
 */
export function useAction(action: ShortcutAction, handler: () => void, enabled = true) {
  const { keyFor } = usePrefs();
  const key = keyFor(action);
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => {
    if (!enabled || key === "") return;
    return bindKey({ key, handler: () => ref.current() });
  }, [key, enabled]);
  return key === "" ? undefined : keyLabel(key);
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
