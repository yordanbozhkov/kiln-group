"use client";

import { useCallback, useState } from "react";
import { api, ApiError, errorMessage, isFinal } from "@/lib/api";
import type { Launch } from "@/lib/types";
import { Firing } from "./kiln";
import { Badge, Button, ErrorDetails, Key, Notice, usePoller } from "./ui";

/**
 * Starts a native runtime window through the local bridge and tracks its real state until it exits. The watch stops
 * when the page is left, waits while the tab is hidden, and slows down while the service is not answering.
 */
export function useLaunch() {
  const [launch, setLaunch] = useState<Launch | null>(null);
  const [error, setError] = useState<unknown>(null);
  /** What failed: starting the window, or closing it. Decides the wording of the notice. */
  const [failed, setFailed] = useState<"start" | "stop">("start");
  /** True while the service is not answering the status checks. The game window itself is not affected. */
  const [lost, setLost] = useState(false);
  const [starting, setStarting] = useState(false);
  const poller = usePoller(900);

  const watch = useCallback((id: string) => {
    poller.start(async (signal) => {
      try {
        const next = await api<Launch>(`/launches/${id}`, { signal });
        setLaunch(next);
        setLost(false);
        return next.state === "starting" || next.state === "running";
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return false;
        // The record is gone or the request is wrong: asking again cannot help.
        if (isFinal(err)) { setError(err); setFailed("start"); setLost(false); return false; }
        setLost(true);
        throw err;                                               // a failed try: the poller waits longer, then asks again
      }
    });
  }, [poller]);

  const start = useCallback(async (path: string) => {
    setStarting(true);
    setError(null);
    setLost(false);
    try {
      const started = await api<Launch>(path, { method: "POST", idempotent: true });
      setLaunch(started);
      watch(started.id);
    } catch (err) {
      setFailed("start");
      setError(err);
    } finally {
      setStarting(false);
    }
  }, [watch]);

  const stop = useCallback(async () => {
    if (!launch) return;
    try {
      await api(`/launches/${launch.id}/stop`, { method: "POST" });
    } catch (err) {
      setFailed("stop");
      setError(err);
    }
  }, [launch]);

  const active = launch !== null && (launch.state === "starting" || launch.state === "running");
  return { launch, error, failed, lost, starting, active, start, stop };
}

export function LaunchStatus({ state }: { state: ReturnType<typeof useLaunch> }) {
  const { launch, error, failed, lost, stop } = state;
  if (error) {
    const code = error instanceof ApiError ? error.code : "";
    if (code === "runtime.unavailable") {
      return (
        <Notice kind="warning" title="The Kiln runtime isn't installed">
          Run <code>scripts/setup.ps1</code> in the Kiln folder to install the runtime, then try again.
        </Notice>
      );
    }
    if (code === "launch.already_running") {
      return <Notice kind="warning" title="A Kiln window is already open">Close the running game or editor window before starting another.</Notice>;
    }
    return (
      <Notice kind="error" title={failed === "stop" ? "The game window could not be closed from here" : "The game didn't start"}>
        {errorMessage(error)}{failed === "stop" ? " Close the game window itself instead." : ""}
        <ErrorDetails error={error} />
      </Notice>
    );
  }
  if (!launch) return null;
  const waiting = lost ? <p className="small muted">Kiln&apos;s local service is not answering right now, so this status may be out of date. The game window is not affected. This page keeps asking.</p> : null;
  if (launch.state === "starting") {
    return <div className="stack-sm"><Firing stage="firing" title="Starting the game" detail="Verifying the package and loading the world in a separate window." />{waiting}</div>;
  }
  if (launch.state === "running") {
    return (
      <div className="stack-sm">
        <Firing stage="ready" title="Playing in the Kiln window" detail={<>Switch to the game window to play. Press <Key>Esc</Key> in the game to pause, save or quit.</>} />
        {waiting}
        <div><Button icon="stop" onClick={stop}>Stop session</Button></div>
      </div>
    );
  }
  if (launch.state === "rejected") return <Notice kind="error" title="The runtime rejected this package">{launch.message ?? "The game's files did not pass the runtime's checks."} Fire the project again to make a fresh build.</Notice>;
  if (launch.state === "failed") return <Notice kind="error" title="The runtime stopped unexpectedly">{launch.message ?? "The game window closed with an error."} Try Play again; if it keeps happening, fire the project again.</Notice>;
  return <Notice kind="info" title="Session ended">{launch.message ?? "The runtime window was closed."}</Notice>;
}

export function LaunchBadge({ launch }: { launch: Launch | null }) {
  if (!launch) return null;
  const kind = launch.state === "running" ? "success" : launch.state === "starting" ? "info" : launch.state === "exited" ? undefined : "error";
  return <Badge kind={kind}>{launch.state === "running" ? "Running" : launch.state === "starting" ? "Starting" : launch.state === "exited" ? "Closed" : "Failed"}</Badge>;
}
