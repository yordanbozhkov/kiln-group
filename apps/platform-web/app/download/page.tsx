"use client";

import { api } from "@/lib/api";
import type { Capabilities, DiagnosticsReport } from "@/lib/types";
import { Badge, ErrorState, Loading, Notice, useLoad } from "@/components/ui";

export default function DownloadPage() {
  const caps = useLoad<Capabilities>("caps", (signal) => api("/capabilities", { signal }));
  const diag = useLoad<DiagnosticsReport>("diag", (signal) => api("/diagnostics", { signal }));
  return (
    <div className="stack-lg">
      <div className="page-head"><div><h1>Native runtime</h1><p>Games and the scene editor run in the Quanta native runtime, a Godot-based application on this computer.</p></div></div>
      <Notice kind="info" title="There is no installer to download in this pre-alpha">
        The runtime is installed into the repository by the setup script and started from this app. Nothing is distributed publicly.
      </Notice>
      {caps.data === null && caps.loading ? <Loading label="Checking the runtime" /> : null}
      {caps.data === null && caps.error ? <ErrorState error={caps.error} onRetry={caps.reload} /> : null}
      {caps.data ? (
        <section className="panel stack">
          <div className="row"><h2>Status on this computer</h2>{caps.data.runtime_available ? <Badge kind="success">Runtime installed</Badge> : <Badge kind="warning">Runtime not installed</Badge>}</div>
          <dl className="kv">
            <dt>Runtime version</dt><dd>{caps.data.runtime_version}</dd>
            <dt>World generator</dt><dd>{caps.data.generator_version}</dd>
            <dt>Asset catalogue</dt><dd>{caps.data.catalogue_version}</dd>
            <dt>Standalone Windows player</dt><dd>{diag.data ? (diag.data.native_build.windows_player ? <>Built at <code>build/windows/QuantaPlayer.exe</code></> : "Not built on this machine. Games run through the installed runtime instead.") : "Checking…"}</dd>
            <dt>Linux dedicated server</dt><dd>{diag.data ? (diag.data.native_build.linux_server ? <>Built at <code>build/linux-server/</code></> : "Not built. Multiplayer is not part of this pre-alpha.") : "Checking…"}</dd>
          </dl>
          {!caps.data.runtime_available ? (
            <div className="prose">
              <h3>Install the runtime</h3>
              <p>Open PowerShell in the repository folder and run:</p>
              <pre className="log">.\scripts\setup.ps1</pre>
              <p>The script downloads the pinned Godot build, verifies its checksum and unpacks it into <code>.tools/</code> inside the repository. Then restart Quanta with <code>.\scripts\dev.ps1</code>.</p>
            </div>
          ) : null}
        </section>
      ) : null}
      <section className="panel stack">
        <h2>System requirements</h2>
        <dl className="kv">
          <dt>Operating system</dt><dd>Windows 10 or 11, 64-bit. Other systems are untested.</dd>
          <dt>Graphics</dt><dd>A GPU with Vulkan support (the runtime uses the Forward+ renderer).</dd>
          <dt>Memory</dt><dd>8 GB recommended. Tested on a machine with 6 GB.</dd>
          <dt>Disk</dt><dd>About 1.5 GB for the toolchain and dependencies; game packages are well under 1 MB each.</dd>
          <dt>Input</dt><dd>Mouse and keyboard.</dd>
        </dl>
        <p className="small muted">Measured performance on the development machine is recorded in <code>BUILD_REPORT.md</code>. No performance claims are made for other hardware.</p>
      </section>
    </div>
  );
}
