"use client";

import Link from "next/link";
import { useState } from "react";
import { captureUrl } from "@/lib/api";
import { titleCase } from "@/lib/format";
import type { Release } from "@/lib/types";
import { Badge, Icon } from "./ui";

/** Shows the release's actual runtime screenshot, or an explicit fallback when none was captured. */
export function Capture({ release, alt }: { release: Release; alt?: string }) {
  const [broken, setBroken] = useState(false);
  if (!release.capture || broken) {
    return (
      <div className="fallback" role="img" aria-label={`No screenshot captured for ${release.summary.title}`}>
        <Icon name="world" size={22} />
        <span>No runtime screenshot captured</span>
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
      <Badge>{titleCase(release.summary.biome)} · {release.summary.size_m} m</Badge>
      {release.runtime_validated ? <Badge kind="success"><Icon name="check" size={12} />Game Check passed</Badge> : <Badge kind="warning">Not runtime-checked</Badge>}
    </div>
  );
}

export function GameCard({ release }: { release: Release }) {
  return (
    <article className="card">
      <div className="card-media"><Capture release={release} /></div>
      <div className="card-body">
        <h3><Link className="card-link" href={`/games/${release.id}`}>{release.summary.title}</Link></h3>
        <ReleaseBadges release={release} />
        <p>{release.summary.description || "No description."}</p>
        <span className="small muted">{release.summary.objectives.length} objectives · revision {release.revision}</span>
      </div>
    </article>
  );
}
