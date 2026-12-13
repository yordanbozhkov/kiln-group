"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { STUDIOS } from "@/lib/format";
import type { ProjectSummary } from "@/lib/types";
import { LoadFailed } from "@/components/game-ui";
import { Badge, Empty, Icon, LinkButton, Loading, useLoad } from "@/components/ui";
import { NewGameButton } from "@/components/Prefs";

export default function StudiosPage() {
  const loaded = useLoad<{ projects: ProjectSummary[] }>("studios", (signal) => api("/projects", { signal }));
  const [selected, setSelected] = useState("");
  const projects = loaded.data?.projects ?? [];
  const projectId = selected || projects[0]?.id || "";
  return (
    <div>
      <div className="page-head">
        <div><h1>Studios</h1><p>Studios are focused editors for one project. Pick a project, then open a studio.</p></div>
      </div>
      {loaded.data === null && loaded.loading ? <Loading label="Loading projects" /> : null}
      {loaded.data === null && loaded.error ? <LoadFailed error={loaded.error} onRetry={loaded.reload} what="the studios" /> : null}
      {loaded.data && projects.length === 0 ? (
        <Empty title="Create a project first" action={<NewGameButton />}>Studios open inside a project.</Empty>
      ) : null}
      {projects.length > 0 ? (
        <div className="stack-lg">
          <div className="toolbar">
            <div className="field wide">
              <label htmlFor="studio-project">Project</label>
              <select id="studio-project" className="select" value={projectId} onChange={(e) => setSelected(e.target.value)}>
                {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </div>
          </div>
          <div className="grid">
            {STUDIOS.map((studio) => (
              <Link key={studio.id} href={`/projects/${projectId}/${studio.id}`} className={`tile ${studio.planned ? "tile-planned" : ""}`}>
                <div className="spread"><span className="icon-wrap"><Icon name={studio.id} /></span>{studio.planned ? <Badge>Planned</Badge> : null}</div>
                <h3>{studio.name}</h3>
                <p>{studio.summary}</p>
              </Link>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
