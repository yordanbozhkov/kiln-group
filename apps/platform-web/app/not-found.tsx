import { GameOver } from "@/components/game-ui";
import { LinkButton } from "@/components/ui";

export default function NotFound() {
  return (
    <GameOver scene="not-found" alert={false} title="Page not found" action={<LinkButton href="/projects" variant="primary">Go to projects</LinkButton>}>
      There is nothing at this address.
    </GameOver>
  );
}
