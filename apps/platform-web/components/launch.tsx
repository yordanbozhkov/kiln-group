"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { Launch } from "@/lib/types";
import { Firing } from "./kiln";
import { Badge, Button, Key, Notice } from "./ui";

/** Starts a native runtime window through the local bridge and tracks its real state until it exits. */
export function useLaunch() {
  const [launch, setLaunch] = useState<Launch | null>(null);
  const [error, setError] = useState<ApiError | Error | null>(null);
  const [starting, setStarting] = useState(false);
  const timer = useRef<number | null>(null);

  const stopPolling = useCallback(() => {
    if (timer.current !== null) { window.clearTimeout(timer.current); timer.current = null; }
  }, []);
  useEffect(() => stopPolling, [stopPolling]);

  const poll = useCallback((id: string) => {
    stopPolling();
    timer.current = window.setTimeout(async () => {
      try {
        const next = await api<Launch>(`/launches/${id}`);
        setLaunch(next);
        if (next.state === "starting" || next.state === "running") poll(id);
      } catch (err) {
        setError(err instanceof Error ? err : new Error("Lost contact with the runtime"));
      }
    }, 900);
  }, [stopPolling]);

  const start = useCallback(async (path: string) => {
    setStarting(true);
    setError(null);
    try {
      const started = await api<Launch>(path, { method: "POST", idempotent: true });
      setLaunch(started);
      poll(started.id);
    } catch (err) {
      setError(err instanceof Error ? err : new Error("Launch failed"));
    } finally {
      setStarting(false);
    }
  }, [poll]);

  const stop = useCallback(async () => {
    if (!launch) return;
    try {
      await api(`/launches/${launch.id}/stop`, { method: "POST" });
    } catch (err) {
      setError(err instanceof Error ? err : new Error("Could not stop the runtime"));
    }
  }, [launch]);

  const active = launch !== null && (launch.state === "starting" || launch.state === "running");
  return { launch, error, starting, active, start, stop };
}

export function LaunchStatus({ state }: { state: ReturnType<typeof useLaunch> }) {
  const { launch, error, stop } = state;
  if (error) {
    const code = error instanceof ApiError ? error.code : "";
    if (code === "runtime.unavailable") {
      return (
        <Notice kind="warning" title="The Kiln runtime isn't installed">
          Run <code>scripts/setup.ps1</code> in the repository to install the pinned Godot runtime, then try again.
        </Notice>
      );
    }
    if (code === "launch.already_running") {
      return <Notice kind="warning" title="A Kiln window is already open">Close the running game or editor window before starting another.</Notice>;
    }
    return <Notice kind="error" title="Could not start">{errorMessage(error)}</Notice>;
  }
  if (!launch) return null;
  if (launch.state === "starting") {
    return <Firing stage="firing" title="Starting the game" detail="Verifying the package and loading the world in a separate window." />;
  }
  if (launch.state === "running") {
    return (
      <div className="stack-sm">
        <Firing stage="ready" title="Playing in the Kiln window" detail={<>Switch to the game window to play. Press <Key>Esc</Key> in the game to pause, save or quit.</>} />
        <div><Button icon="stop" onClick={stop}>Stop session</Button></div>
      </div>
    );
  }
  if (launch.state === "rejected") return <Notice kind="error" title="The runtime rejected this package">{launch.message}</Notice>;
  if (launch.state === "failed") return <Notice kind="error" title="The runtime stopped unexpectedly">{launch.message}</Notice>;
  return <Notice kind="info" title="Session ended">{launch.message ?? "The runtime window was closed."}</Notice>;
}

export function LaunchBadge({ launch }: { launch: Launch | null }) {
  if (!launch) return null;
  const kind = launch.state === "running" ? "success" : launch.state === "starting" ? "info" : launch.state === "exited" ? undefined : "error";
  return <Badge kind={kind}>{launch.state === "running" ? "Running" : launch.state === "starting" ? "Starting" : launch.state === "exited" ? "Closed" : "Failed"}</Badge>;
}
