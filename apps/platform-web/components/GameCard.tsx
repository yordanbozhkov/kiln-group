"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { captureUrl, errorMessage } from "@/lib/api";
import { titleCase } from "@/lib/format";
import { sizeName } from "@/lib/newgame";
import type { Release } from "@/lib/types";
import { biomeOf, VoxelScene } from "./kiln";
import { useLaunch } from "./launch";
import { Badge, Button, Icon, LinkButton, useToast } from "./ui";

/**
 * Shows the release's actual runtime screenshot. Without one, a voxel diorama of its biome is shown and tagged
 * "Concept art" so it is never mistaken for the game.
 */
export function Capture({ release, alt, tag = true }: { release: Release; alt?: string; tag?: boolean }) {
  const [broken, setBroken] = useState(false);
  if (!release.capture || broken) {
    return (
      <div className="fallback">
        <VoxelScene biome={biomeOf(release.summary.biome)} label={`Concept art of a ${release.summary.biome} world. No runtime screenshot was captured for ${release.summary.title}.`} />
        {tag ? <span className="card-tag">Concept art</span> : null}
      </div>
    );
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- served by the local API relay, not a static asset
    <img src={captureUrl(release.id)} loading="lazy" onError={() => setBroken(true)}
      alt={alt ?? `Runtime screenshot of ${release.summary.title}: ${release.summary.biome} world, ${release.summary.lighting} lighting`} />
  );
}

export function ReleaseBadges({ release }: { release: Release }) {
  return (
    <div className="row-tight">
      <Badge>{titleCase(release.summary.genre)}</Badge>
      <Badge>{titleCase(release.summary.biome)} · {sizeName(release.summary.size_m)}</Badge>
      {release.runtime_validated ? <Badge kind="success"><Icon name="check" size={12} />Kiln Check passed</Badge> : <Badge kind="warning">Not checked by playing</Badge>}
    </div>
  );
}

/** Play straight from a card: starts the real runtime through the local bridge and reports what happened. */
function CardPlay({ release }: { release: Release }) {
  const launch = useLaunch();
  const toast = useToast();
  const playable = release.installed !== false && release.compatible;
  useEffect(() => {
    // The sentence the API client wrote for people (what happened, what to try), never a bare status number.
    if (launch.error) toast("error", `The game didn't start. ${errorMessage(launch.error)}`);
  }, [launch.error, toast]);
  useEffect(() => {
    const l = launch.launch;
    if (l && (l.state === "rejected" || l.state === "failed")) toast("error", l.message ?? "The game stopped unexpectedly. Try Play again.");
  }, [launch.launch, toast]);
  const label = launch.launch?.state === "starting" ? "Starting" : launch.active ? "Playing" : "Play";
  return (
    // Cards come in grids, so their Play is a plain button: one primary action per view (WEB-7).
    <Button icon="play" disabled={!playable || launch.active} loading={launch.starting}
      aria-label={`${label} ${release.summary.title}`} onClick={() => launch.start(`/releases/${release.id}/launch`)}>{label}</Button>
  );
}

export function GameCard({ release, play = true }: { release: Release; play?: boolean }) {
  return (
    <article className="card">
      <div className="card-media"><Capture release={release} /></div>
      <div className="card-body">
        <h3><Link className="card-link" href={`/games/${release.id}`}>{release.summary.title}</Link></h3>
        <ReleaseBadges release={release} />
        <p>{release.summary.description || "No description."}</p>
        <span className="small muted">{release.summary.objectives.length} {release.summary.objectives.length === 1 ? "objective" : "objectives"}</span>
      </div>
      {play ? (
        <div className="card-actions">
          <CardPlay release={release} />
          {release.new_game?.preset ? (
            <LinkButton href={`/new/review?remix=${release.id}`} variant="ghost" icon="refresh">Remix<span className="sr-only"> {release.summary.title}</span></LinkButton>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}
