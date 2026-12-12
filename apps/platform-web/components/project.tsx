"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api, ApiError, errorMessage, newKey } from "@/lib/api";
import type { MutationResult, Project } from "@/lib/types";
import { Button, Dialog, useToast } from "./ui";

interface ProjectContextValue {
  project: Project;
  busy: boolean;
  reload: () => void;
  /** Sends one typed authoring command against the revision on screen. Resolves null when it was rejected. */
  command: (name: string, parameters: Record<string, unknown>, successMessage?: string) => Promise<MutationResult | null>;
  /** Other revision-creating requests (undo, redo, blueprint, world). */
  mutate: (path: string, body: Record<string, unknown>, successMessage?: string) => Promise<MutationResult | null>;
  lastError: ApiError | null;
  clearError: () => void;
}

const ProjectContext = createContext<ProjectContextValue | null>(null);

export function useProject(): ProjectContextValue {
  const value = useContext(ProjectContext);
  if (!value) throw new Error("useProject must be used inside a project workspace");
  return value;
}

export function ProjectProvider({ project, setProject, reload, children }:
  { project: Project; setProject: (p: Project) => void; reload: () => void; children: ReactNode }) {
  const toast = useToast();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [duplicating, setDuplicating] = useState(false);
  const [lastError, setLastError] = useState<ApiError | null>(null);
  // The revision the next request must be based on. A ref so several commands sent in a row each see the newest one.
  const revision = useRef(project.current_revision);
  revision.current = Math.max(revision.current, project.current_revision);

  const run = useCallback(async (path: string, body: Record<string, unknown>, successMessage?: string) => {
    setBusy(true);
    setLastError(null);
    try {
      const result = await api<MutationResult>(path, { method: "POST", body: { ...body, expected_revision: revision.current } });
      revision.current = result.revision;
      // The server answers with the new immutable revision; nothing is assumed locally.
      setProject({ ...project, spec: result.spec, current_revision: result.revision, history: result.history,
        current_build: null, updated_at: new Date().toISOString() });
      reload();
      toast("success", successMessage ?? `${result.summary} · revision ${result.revision} saved`);
      return result;
    } catch (err) {
      if (err instanceof ApiError && err.code === "revision.conflict") {
        setConflict(true);
      } else {
        if (err instanceof ApiError) setLastError(err);
        toast("error", errorMessage(err));
      }
      return null;
    } finally {
      setBusy(false);
    }
  }, [project, reload, setProject, toast]);

  const command = useCallback((name: string, parameters: Record<string, unknown>, successMessage?: string) =>
    run(`/projects/${project.id}/commands`, {
      command: name, command_version: 1, project_id: project.id, idempotency_key: newKey("cmd"), parameters,
    }, successMessage), [project.id, run]);

  const mutate = useCallback((path: string, body: Record<string, unknown>, successMessage?: string) =>
    run(path, { ...body, idempotency_key: newKey("edit") }, successMessage), [run]);

  const duplicate = async () => {
    setDuplicating(true);
    try {
      const copy = await api<Project>(`/projects/${project.id}/duplicate`, { method: "POST", idempotent: true });
      setConflict(false);
      router.push(`/projects/${copy.id}`);
    } catch (err) {
      toast("error", errorMessage(err));
    } finally {
      setDuplicating(false);
    }
  };

  return (
    <ProjectContext.Provider value={{ project, busy, reload, command, mutate, lastError, clearError: () => setLastError(null) }}>
      {children}
      <Dialog open={conflict} onClose={() => setConflict(false)} title="This project changed somewhere else" busy={duplicating}
        actions={<>
          <Button onClick={duplicate} loading={duplicating} icon="copy">Duplicate latest as a new project</Button>
          <Button variant="primary" onClick={() => { setConflict(false); revision.current = 0; reload(); }}>Reload latest</Button>
        </>}>
        <p className="secondary">
          “{project.name}” has a newer revision than the one on this page, probably from the native editor or another tab.
          Your change was not applied and nothing was overwritten. Reload to continue from the latest revision, or duplicate it and work on a copy.
        </p>
      </Dialog>
    </ProjectContext.Provider>
  );
}
