"use client";

// Holds the New game choices across the step routes (/new, /new/camera ... /new/review). The choices live in
// session storage, so a reload keeps them; leaving the flow asks first once anything was picked.
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api, errorMessage } from "@/lib/api";
import {
  PROMPT_HANDOFF_KEY, REGISTRY_FAILED, STEPS, UNTITLED, buildable, checkPreset, clearState, freshState, loadRegistry,
  loadState, pick, randomPreset, saveState, setMaxPlayers, stepHref, valuesOf,
} from "@/lib/newgame";
import type { NewGameState, Preset, PresetCheck, PresetEntry, PresetList, Reading, Registry, Source, Wish } from "@/lib/newgame";
import type { Release } from "@/lib/types";
import { PickedSettingsBar, StepStrip } from "./newgame";
import { Button, Dialog, Notice, useLoad, useToast } from "./ui";
import type { Loaded } from "./ui";

interface MatchResult { matched: "gallery" | "adjusted" | "blank"; preset: Preset; interpretation?: Reading }

export interface NewGameContextValue {
  registry: Registry; offline: boolean; presets: Loaded<PresetList>;
  state: NewGameState; check: PresetCheck; step: string;
  choose: (dimension: string, value: string) => void;
  setPlayers: (count: number) => void;
  setTitle: (title: string) => void;
  setPrompt: (prompt: string) => void;
  applyPreset: (entry: PresetEntry, kind: "gallery" | "saved") => void;
  startBlank: () => void;
  startOver: () => void;
  randomise: () => void;
  makeBuildable: () => void;
  go: (step: string) => void;
  next: () => void;
  back: () => void;
  /** Ends the flow without the leave question (the game was created). */
  finish: () => void;
  record: (kind: string, subject?: string, data?: Record<string, string | number | boolean>) => void;
}

const NewGameContext = createContext<NewGameContextValue | null>(null);
export function useNewGame(): NewGameContextValue {
  const value = useContext(NewGameContext);
  if (value === null) throw new Error("useNewGame must be used inside /new");
  return value;
}

function stepFromPath(pathname: string): string {
  const part = pathname.replace(/^\/new\/?/, "").split("/")[0];
  return STEPS.some((s) => s.id === part) ? part : "start";
}

function Skeleton() {
  return (
    <div className="stack" role="status" aria-live="polite">
      <span className="sr-only">Loading the game options</span>
      <div className="skeleton" style={{ height: 44 }} />
      <div className="option-grid" data-pictures="true" aria-hidden="true">
        {Array.from({ length: 6 }, (_, i) => <div key={i} className="skeleton" style={{ height: 220, borderRadius: 16 }} />)}
      </div>
    </div>
  );
}

export function NewGameProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const toast = useToast();
  const step = stepFromPath(pathname);
  const [loaded, setLoaded] = useState<{ registry: Registry; offline: boolean } | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<NewGameState | null>(null);
  const [leaveTo, setLeaveTo] = useState<string | null>(null);
  const finished = useRef(false);
  const toastRef = useRef(toast);
  useEffect(() => { toastRef.current = toast; }, [toast]);
  const presets = useLoad<PresetList>(loaded ? `presets:${attempt}` : null, (signal) => api("/presets", { signal }));

  const record = useCallback((kind: string, subject?: string, data?: Record<string, string | number | boolean>) => {
    // Local usage counts only (the API keeps them in the local database). A failure here never interrupts the builder.
    void api("/events", { method: "POST", body: { kind, ...(subject ? { subject } : {}), ...(data ? { data } : {}) } }).catch(() => undefined);
  }, []);

  // ---- load the registry, then restore or start the choices ---------------------------------------------------
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    loadRegistry(controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      setLoaded(result);
      const params = new URLSearchParams(window.location.search);
      const remix = params.get("remix");
      let handoff: string | null = null;
      try { handoff = window.sessionStorage.getItem(PROMPT_HANDOFF_KEY); window.sessionStorage.removeItem(PROMPT_HANDOFF_KEY); } catch { handoff = null; }
      const saved = remix || handoff ? null : loadState();
      // A preset match that was still under way when the page was left can no longer arrive.
      const restored = saved && saved.source.match === "pending" ? { ...saved, source: { ...saved.source, match: "failed" as const } } : saved;
      setState(restored ?? freshState(result.registry));
      if (!restored) record("newgame.opened", remix ? "remix" : handoff ? "prompt" : "direct");
      if (remix) {
        api<Release & { new_game?: { preset: Preset | null } }>(`/releases/${encodeURIComponent(remix)}`, { signal: controller.signal }).then((release) => {
          const preset = release.new_game?.preset ?? null;
          if (preset === null) { toastRef.current("info", "That game wasn't made from New game choices, so there is nothing to start from."); return; }
          setState({ ...freshState(result.registry), preset, title: `${release.summary.title} remix`.slice(0, 48),
            source: { kind: "remix", preset, release_id: release.id, game_title: release.summary.title }, touched: true });
        }, (err: unknown) => { if (!controller.signal.aborted) toastRef.current("error", errorMessage(err)); });
      } else if (handoff) {
        const text = handoff.slice(0, 2000);
        setState({ ...freshState(result.registry), prompt: text, source: { kind: "prompt", preset: null, match: "pending" }, touched: true });
        api<MatchResult>("/presets/match", { method: "POST", body: { prompt: text }, signal: controller.signal }).then((found) => {
          // Only while the choices are still the untouched starting ones: a pick made in the meantime is not overwritten.
          setState((s) => s && s.source.kind === "prompt" && s.source.match === "pending" && s.picked.length === 0
            ? { ...s, preset: found.preset, source: { kind: "prompt", preset: found.matched === "gallery" ? found.preset : null, match: found.matched } } : s);
        }, () => {
          // Without a match the default choices stand and the text is kept. Review says that nothing was matched.
          if (!controller.signal.aborted) setState((s) => s && s.source.match === "pending" ? { ...s, source: { ...s.source, match: "failed" } } : s);
        });
      }
    }, (err: unknown) => {
      if (controller.signal.aborted) return;
      void err;
      setFailed(true);
    });
    return () => controller.abort();
  }, [attempt, record]);

  useEffect(() => { if (state && !finished.current) saveState(state); }, [state]);

  // A step counts as opened once the builder is on it. Only opened steps are ticked in the strip.
  useEffect(() => {
    if (state && !state.visited.includes(step)) setState((s) => s && !s.visited.includes(step) ? { ...s, visited: [...s.visited, step] } : s);
  }, [state, step]);

  // After moving to another step, focus goes to that step's heading, so a keyboard or screen-reader user starts at
  // the new content instead of at the top of the page. A page that was just loaded keeps the browser's own start.
  const ready = loaded !== null && state !== null;
  const focusedStep = useRef<string | null>(null);
  useEffect(() => {
    if (!ready || focusedStep.current === step) return;
    const first = focusedStep.current === null;
    focusedStep.current = step;
    if (first) return;
    // On the next frame, so this is the last word after any app-wide focus handling for the same navigation.
    const frame = window.requestAnimationFrame(() => document.getElementById("step-title")?.focus());
    return () => window.cancelAnimationFrame(frame);
  }, [ready, step]);

  // ---- leaving: ask once anything was picked ----------------------------------------------------------------------
  const touched = state?.touched ?? false;
  useEffect(() => {
    if (!touched) return;
    const onClick = (e: MouseEvent) => {
      if (finished.current || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const anchor = (e.target as HTMLElement | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!anchor || anchor.target === "_blank") return;
      const url = new URL(anchor.href, window.location.href);
      if (url.origin !== window.location.origin || url.pathname === "/new" || url.pathname.startsWith("/new/")) return;
      e.preventDefault();
      e.stopPropagation();
      setLeaveTo(url.pathname + url.search + url.hash);
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, [touched]);

  const go = useCallback((to: string) => router.push(stepHref(to)), [router]);
  const index = STEPS.findIndex((s) => s.id === step);
  const next = useCallback(() => { if (index < STEPS.length - 1) go(STEPS[index + 1].id); }, [go, index]);
  const back = useCallback(() => { if (index > 0) go(STEPS[index - 1].id); }, [go, index]);

  const value = useMemo<NewGameContextValue | null>(() => {
    if (!loaded || !state) return null;
    const { registry } = loaded;
    const update = (change: (s: NewGameState) => NewGameState) => setState((s) => s ? change(s) : s);
    const changedStep = (s: NewGameState, id: string): string[] => s.steps_changed.includes(id) ? s.steps_changed : [...s.steps_changed, id];
    return {
      registry, offline: loaded.offline, presets, state, check: checkPreset(registry, state.preset), step,
      choose: (dimension, value) => {
        const picked = pick(registry, state.preset, dimension, value);
        if (picked === null) return;
        const multiple = registry.dimensions.find((d) => d.id === dimension)?.multiple === true;
        if (!state.steps_changed.includes(step)) record("newgame.step_changed", step);
        update((s) => ({
          ...s, preset: picked, touched: true, steps_changed: changedStep(s, step),
          picked: s.picked.includes(dimension) ? s.picked : [...s.picked, dimension],
          // A wish noted earlier no longer applies once the builder picks in that place again.
          wishes: s.wishes.filter((w) => w.dimension !== dimension || (multiple && w.value !== value)),
        }));
      },
      setPlayers: (count) => update((s) => ({ ...s, preset: setMaxPlayers(s.preset, count), touched: true,
        picked: s.picked.includes("player_mode") ? s.picked : [...s.picked, "player_mode"] })),
      setTitle: (title) => update((s) => ({ ...s, title: title.slice(0, 48), touched: true })),
      setPrompt: (prompt) => update((s) => ({ ...s, prompt: prompt.slice(0, 2000), touched: true })),
      applyPreset: (entry, kind) => {
        record("newgame.preset_chosen", entry.preset.preset_id);
        const source: Source = { kind, preset: entry.preset };
        setState((s) => ({ ...(s ?? freshState(registry)), preset: entry.preset, title: "", wishes: [], source, touched: true, picked: [] }));
        router.push("/new/review");
      },
      startBlank: () => {
        record("newgame.preset_chosen", "blank");
        setState((s) => ({ ...freshState(registry), opened_at: s?.opened_at ?? Date.now(), touched: true, visited: ["start"] }));
        router.push("/new/camera");
      },
      startOver: () => { setState((s) => ({ ...freshState(registry), opened_at: s?.opened_at ?? Date.now() })); router.push("/new"); },
      randomise: () => update((s) => ({ ...s, preset: randomPreset(registry), wishes: [], source: { kind: "random", preset: null }, touched: true, picked: [] })),
      makeBuildable: () => update((s) => {
        const swapped = buildable(registry, s.preset);
        const wishes: Wish[] = [...s.wishes];
        for (const wish of swapped.wishes) if (!wishes.some((w) => w.dimension === wish.dimension && w.value === wish.value)) wishes.push(wish);
        // A choice that was swapped out is no longer the builder's pick: it is shown as swapped in, or as a default.
        const replaced = new Set(registry.dimensions.filter((d) => JSON.stringify(valuesOf(s.preset, d.id)) !== JSON.stringify(valuesOf(swapped.preset, d.id))).map((d) => d.id));
        return { ...s, preset: swapped.preset, wishes, touched: true, picked: s.picked.filter((d) => !replaced.has(d)) };
      }),
      go, next, back,
      finish: () => { finished.current = true; clearState(); },
      record,
    };
  }, [loaded, state, presets, step, go, next, back, record, router]);

  const leave = () => {
    const to = leaveTo;
    if (to === null) return;
    record("newgame.left", step);
    finished.current = true;
    clearState();
    setLeaveTo(null);
    router.push(to);
  };

  if (failed) {
    return (
      <Notice kind="error" title="Couldn't load the game options" action={<Button icon="refresh" onClick={() => setAttempt((n) => n + 1)}>Try again</Button>}>
        {REGISTRY_FAILED.replace("Couldn't load the game options. ", "")}
      </Notice>
    );
  }
  if (value === null) return <Skeleton />;
  return (
    <NewGameContext.Provider value={value}>
      <div className="stack">
        <StepStrip current={step} check={value.check} visited={value.state.visited} />
        {value.offline ? <Notice kind="warning">Offline: options may be out of date</Notice> : null}
        {step !== "start" && step !== "review" ? <PickedSettingsBar registry={value.registry} check={value.check} state={value.state} /> : null}
        <div className="step-body" key={step}>{children}</div>
      </div>
      <Dialog open={leaveTo !== null} onClose={() => setLeaveTo(null)} title="Leave without starting this game?"
        actions={<><Button onClick={() => setLeaveTo(null)}>Keep choosing</Button><Button variant="danger" onClick={leave}>Leave</Button></>}>
        <p className="secondary">Your choices will be lost.</p>
      </Dialog>
    </NewGameContext.Provider>
  );
}

export { UNTITLED };
