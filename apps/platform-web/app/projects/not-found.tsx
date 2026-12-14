import type { Metadata } from "next";
import { GameOver } from "@/components/game-ui";
import { LinkButton } from "@/components/ui";

export const metadata: Metadata = { title: "Project not found" };

export default function ProjectNotFound() {
  return (
    <GameOver scene="not-found" heading="h1" title="This project doesn't exist" action={<LinkButton href="/projects" variant="primary">Open another project</LinkButton>}>
      It may have been deleted, or the link is wrong. Deleted projects can be restored from the Projects page.
    </GameOver>
  );
}
