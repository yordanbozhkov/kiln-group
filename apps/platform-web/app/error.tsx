"use client";

import { useEffect } from "react";
import { GameOver } from "@/components/game-ui";
import { Button, LinkButton } from "@/components/ui";

// Next 16 passes `retry`; older releases passed `reset`. Accept either.
export default function ErrorPage({ error, retry, reset }: { error: unknown; retry?: () => void; reset?: () => void }) {
  const again = retry ?? reset;
  useEffect(() => { document.title = "Something went wrong · Kiln"; }, []);
  // The error's own text is written for developers, so it is kept out of the sentence and shown under Details.
  const technical = error instanceof Error && error.message ? error.message : "";
  const digest = error instanceof Error ? (error as Error & { digest?: string }).digest : undefined;
  return (
    <GameOver scene="generic-error" title="This page hit an unexpected error"
      action={again ? <Button variant="primary" onClick={() => again()} icon="refresh">Try again</Button> : <LinkButton href="/projects" variant="primary">Go to projects</LinkButton>}
      details={technical || digest ? (
        <details className="error-details">
          <summary>Details</summary>
          <dl>
            {technical ? <><dt>Message</dt><dd className="mono">{technical}</dd></> : null}
            {digest ? <><dt>Reference</dt><dd className="mono">{digest}</dd></> : null}
          </dl>
        </details>
      ) : undefined}>
      Something went wrong while showing this page. Try again; if it happens again, reload the page. Your saved projects are not affected.
    </GameOver>
  );
}
