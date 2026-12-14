import type { Metadata } from "next";
import { GameOver } from "@/components/game-ui";
import { LinkButton } from "@/components/ui";

export const metadata: Metadata = { title: "Page not found" };

// No picture here: the only art for this state is a placeholder, and a "Concept art" tag has no place on an error page.
export default function NotFound() {
  return (
    <GameOver scene="not-found" alert={false} picture={false} heading="h1" title="Page not found" action={<LinkButton href="/projects" variant="primary">Go to projects</LinkButton>}>
      There is nothing at this address. Check the address, or start again from Projects.
    </GameOver>
  );
}
