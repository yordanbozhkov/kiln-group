import type { Metadata } from "next";
import type { ReactNode } from "react";
import { NewGameProvider } from "@/components/NewGameProvider";

// The start page's own title. Each step sets its own in app/new/[step]/layout.tsx.
export const metadata: Metadata = { title: "Start, step 1 of 8 · New game" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <div>
      <div className="page-head">
        <div>
          <h1>New game</h1>
          <p>
            Kiln builds first-person survival, exploration and scavenging games for Windows. Start from a preset or go through the steps.
            Every choice shows whether Kiln can build it today.
          </p>
        </div>
      </div>
      <NewGameProvider>{children}</NewGameProvider>
    </div>
  );
}
