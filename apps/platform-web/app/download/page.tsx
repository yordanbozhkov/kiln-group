"use client";

import { api } from "@/lib/api";
import type { Capabilities, DiagnosticsReport } from "@/lib/types";
import { Badge, ErrorState, Loading, Notice, useLoad } from "@/components/ui";

export default function DownloadPage() {
  const caps = useLoad<Capabilities>("caps", (signal) => api("/capabilities", { signal }));
  const diag = useLoad<DiagnosticsReport>("diag", (signal) => api("/diagnostics", { signal }));
  return (
    <div className="stack-lg">
      <div className="page-head"><div><h1>The Kiln player</h1><p>Games and the scene editor open in the Kiln player, a separate program on this computer built on the Godot engine. This page says what it needs and whether it is installed here.</p></div></div>
      <Notice kind="info" title="There is nothing to download in this pre-alpha">
        The player is installed together with Kiln by its setup, and it is started from this app. There is no installer, and no version for a phone, a tablet or a browser.
      </Notice>
      {caps.data === null && caps.loading ? <Loading label="Checking the runtime" /> : null}
      {caps.data === null && caps.error ? <ErrorState error={caps.error} onRetry={caps.reload} /> : null}
      {caps.data ? (
        <section className="panel stack">
          <div className="row"><h2>Status on this computer</h2>{caps.data.runtime_available ? <Badge kind="success">Player installed</Badge> : <Badge kind="warning">Player not installed</Badge>}</div>
          <dl className="kv">
            <dt>Player version</dt><dd>{caps.data.runtime_version}</dd>
            <dt>World generator</dt><dd>{caps.data.generator_version}</dd>
            <dt>Asset catalogue</dt><dd>{caps.data.catalogue_version}</dd>
            <dt>Standalone Windows player</dt><dd>{diag.data ? (diag.data.native_build.windows_player ? <>Built at <code>build/windows/Kiln.exe</code></> : "Not built on this computer. Games open in the installed player instead.") : "Checking…"}</dd>
            <dt>Linux dedicated server</dt><dd>{diag.data ? (diag.data.native_build.linux_server ? <>Built at <code>build/linux-server/</code></> : "Not built. Multiplayer is not part of this pre-alpha.") : "Checking…"}</dd>
          </dl>
          {!caps.data.runtime_available ? (
            <div className="prose">
              <h3>Install the player</h3>
              <p>Open PowerShell in the Kiln folder and run:</p>
              <pre className="log">.\scripts\setup.ps1</pre>
              <p>The script downloads the Godot build that Kiln is tested with, checks that the file is the expected one and unpacks it into <code>.tools/</code> inside the Kiln folder. Then stop Kiln and start it again.</p>
            </div>
          ) : null}
        </section>
      ) : null}
      <section className="panel stack">
        <h2>What you need</h2>
        <dl className="kv">
          <dt>Operating system</dt><dd>Windows 10 or 11, 64-bit. Other systems are untested.</dd>
          <dt>Graphics</dt><dd>A graphics card and driver that support Vulkan.</dd>
          <dt>Memory</dt><dd>8 GB recommended. Tested on a machine with 6 GB.</dd>
          <dt>Disk</dt><dd>About 1.5 GB for Kiln and the tools it downloads. Each game you build is well under 1 MB.</dd>
          <dt>Input</dt><dd>Mouse and keyboard.</dd>
          <dt>Internet</dt><dd>Needed once, for the first start. Not needed after that.</dd>
          <dt>Phones and tablets</dt><dd>Not supported. Kiln and its games run only on the PC that Kiln is installed on.</dd>
        </dl>
        <p className="small muted">Measured performance on the development machine is recorded in <code>BUILD_REPORT.md</code>. No performance claims are made for other hardware.</p>
      </section>
    </div>
  );
}
