import type { Metadata } from "next";
import { notFound } from "next/navigation";
import type { ReactNode } from "react";
import { serverGet } from "@/lib/server-api";
import ProjectShell from "./project-shell";

type Params = { params: Promise<{ id: string }> };

/** The tab title comes from the server, so it is right before any script runs (review WEB-15). */
export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { id } = await params;
  const found = await serverGet<{ name?: unknown }>(`/projects/${encodeURIComponent(id)}`);
  const name = found?.status === 200 && typeof found.body?.name === "string" ? found.body.name : null;
  return { title: name ?? "Project" };
}

/** An address for a project that does not exist answers 404, with the page that says so (app/projects/not-found.tsx).
 *  When the service cannot be asked, the browser side shows what went wrong instead. */
export default async function ProjectLayout({ children, params }: { children: ReactNode } & Params) {
  const { id } = await params;
  const found = await serverGet(`/projects/${encodeURIComponent(id)}`);
  if (found?.status === 404) notFound();
  return <ProjectShell>{children}</ProjectShell>;
}
