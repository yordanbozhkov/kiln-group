"use client";

// Interface sound hooks (docs/kiln/specs/03-game-ui-components.md, section 12). The hooks are wired; the sound set
// does not exist yet, so every entry below is null and Kiln is silent. Adding a file path here is all a sound needs.
export const UI_SOUNDS = ["hover", "press", "confirm", "error", "level_up", "fire_start", "fire_ready"] as const;
export type UiSound = typeof UI_SOUNDS[number];

const SOUND_FILES: Record<UiSound, string | null> = {
  hover: null, press: null, confirm: null, error: null, level_up: null, fire_start: null, fire_ready: null,
};
export const SOUND_SET_READY = Object.values(SOUND_FILES).some((file) => file !== null);
export const DEFAULT_VOLUME = 40;

let enabled = true;
let volume = DEFAULT_VOLUME;

export function configureSound(next: { enabled?: boolean; volume?: number }) {
  if (next.enabled !== undefined) enabled = next.enabled;
  if (next.volume !== undefined) volume = Math.max(0, Math.min(100, Math.round(next.volume)));
}

/** True when motion is reduced: by the Kiln setting, or by the system setting when Kiln follows it. */
export function motionReduced(): boolean {
  if (typeof window === "undefined") return true;
  const choice = document.documentElement.dataset.motion;
  if (choice === "reduce") return true;
  if (choice === "full") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** Why sounds are off right now, or null when a hook would fire. */
export function soundMutedBy(): "setting" | "volume" | "reduced_motion" | null {
  if (!enabled) return "setting";
  if (volume === 0) return "volume";
  return motionReduced() ? "reduced_motion" : null;
}

/**
 * Fires one interface sound hook. Returns whether it fired. Listeners (and tests) can watch the "kiln:sound" event;
 * audio only plays once the sound set has a file for the event.
 */
export function playSound(event: UiSound): boolean {
  if (typeof window === "undefined" || soundMutedBy() !== null) return false;
  window.dispatchEvent(new CustomEvent("kiln:sound", { detail: { event, volume: volume / 100 } }));
  const file = SOUND_FILES[event];
  if (file) {
    const audio = new Audio(file);
    audio.volume = volume / 100;
    void audio.play().catch(() => undefined);
  }
  return true;
}
