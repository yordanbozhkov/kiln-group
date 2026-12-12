"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useState } from "react";
import type { ReactNode } from "react";
import { api } from "@/lib/api";
import type { Project } from "@/lib/types";
import { DirectorDrawer } from "@/components/DirectorDrawer";
import { ProjectProvider, useProject } from "@/components/project";
import { Badge, Button, Empty, ErrorState, Icon, IconButton, LinkButton, Loading, useLoad } from "@/components/ui";

const TABS = [
  { slug: "", label: "Overview", icon: "home" },
  { slug: "game", label: "Game", icon: "game" },
  { slug: "world", label: "World", icon: "world" },
  { slug: "gameplay", label: "Gameplay", icon: "gameplay" },
  { slug: "assets", label: "Assets", icon: "assets" },
  { slug: "characters", label: "Characters", icon: "characters", planned: true },
  { slug: "sound", label: "Sound", icon: "sound", planned: true },
  { slug: "playtest", label: "Playtest", icon: "playtest" },
  { slug: "publish", label: "Publish", icon: "publish" },
];

function WorkspaceHead() {
  const { project, mutate, busy } = useProject();
  const pathname = usePathname();
  const [directorOpen, setDirectorOpen] = useState(false);
  const base = `/projects/${project.id}`;
  return (
    <div className="workspace-head">
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link href="/projects">Projects</Link><Icon name="chevron" size={12} /><span className="secondary">{project.name}</span>
      </nav>
      <div className="spread">
        <div className="row">
          <h1>{project.name}</h1>
          <Badge>Revision {project.current_revision}</Badge>
          {project.current_build
            ? <Badge kind="success"><Icon name="check" size={12} />Generated</Badge>
            : <Badge kind="warning">Not generated</Badge>}
        </div>
        <div className="row-tight">
          <IconButton label="Undo last change" icon="undo" disabled={!project.history.can_undo || busy}
            onClick={() => mutate(`${base}/undo`, {}, "Undone. A new revision was saved.")} />
          <IconButton label="Redo" icon="redo" disabled={!project.history.can_redo || busy}
            onClick={() => mutate(`${base}/redo`, {}, "Redone. A new revision was saved.")} />
          <Button icon="spark" onClick={() => setDirectorOpen(true)}>Game Director</Button>
        </div>
      </div>
      <nav className="tabs" aria-label="Project workspace">
        {TABS.map((tab) => {
          const href = tab.slug ? `${base}/${tab.slug}` : base;
          return (
            <Link key={tab.slug} href={href} aria-current={pathname === href ? "page" : undefined}>
              <Icon name={tab.icon} size={16} />{tab.label}{tab.planned ? <Badge>Planned</Badge> : null}
            </Link>
          );
        })}
      </nav>
      <DirectorDrawer open={directorOpen} onClose={() => setDirectorOpen(false)} />
    </div>
  );
}

export default function ProjectLayout({ children }: { children: ReactNode }) {
  const { id } = useParams<{ id: string }>();
  const loaded = useLoad<Project>(id, (signal) => api<Project>(`/projects/${id}`, { signal }));
  if (loaded.data === null) {
    if (loaded.loading) return <Loading label="Loading project" lines={5} />;
    if (loaded.error?.startsWith("No such")) {
      return <Empty title="This project doesn't exist" action={<LinkButton href="/projects" variant="primary">Back to projects</LinkButton>}>
        It may have been deleted, or the link is wrong.</Empty>;
    }
    return <ErrorState error={loaded.error ?? "Unknown error"} onRetry={loaded.reload} />;
  }
  return (
    <ProjectProvider project={loaded.data} setProject={loaded.setData} reload={loaded.reload}>
      <WorkspaceHead />
      {children}
    </ProjectProvider>
  );
}
