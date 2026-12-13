"use client";

import { GameOver } from "@/components/game-ui";
import { Button } from "@/components/ui";

// Next 16 passes `retry`; older releases passed `reset`. Accept either.
export default function ErrorPage({ error, retry, reset }: { error: unknown; retry?: () => void; reset?: () => void }) {
  const again = retry ?? reset;
  const message = error instanceof Error && error.message ? error.message : "Something went wrong while showing this page.";
  return (
    <GameOver scene="generic-error" title="This page hit an unexpected error"
      action={again ? <Button variant="primary" onClick={() => again()} icon="refresh">Try again</Button> : undefined}>
      {message} Your saved projects are not affected.
    </GameOver>
  );
}
