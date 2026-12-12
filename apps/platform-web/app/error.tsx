"use client";

import { Button, Notice } from "@/components/ui";

// Next 16 passes `retry`; older releases passed `reset`. Accept either.
export default function ErrorPage({ error, retry, reset }: { error: unknown; retry?: () => void; reset?: () => void }) {
  const again = retry ?? reset;
  const message = error instanceof Error && error.message ? error.message : "Something went wrong while rendering this page.";
  return (
    <Notice kind="error" title="This page hit an unexpected error" action={again ? <Button onClick={() => again()} icon="refresh">Try again</Button> : undefined}>
      {message} Your saved projects are not affected.
    </Notice>
  );
}
