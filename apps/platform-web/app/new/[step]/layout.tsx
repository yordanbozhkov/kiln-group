import type { Metadata } from "next";
import type { ReactNode } from "react";

// One title per step ("Players, step 6 of 8 · New game · Kiln"), so tabs, history and screen readers can tell the
// steps apart. Keep the names and their order in step with STEPS in lib/newgame.ts (that module is client-side, so
// its values cannot be read here).
const STEP_NAMES = ["Start", "Camera", "Genre", "Look", "World", "Players", "Platform", "Review"];

export async function generateMetadata({ params }: { params: Promise<{ step: string }> }): Promise<Metadata> {
  const { step } = await params;
  const index = STEP_NAMES.findIndex((name) => name.toLowerCase() === step);
  return { title: index > 0 ? `${STEP_NAMES[index]}, step ${index + 1} of ${STEP_NAMES.length} · New game` : "New game" };
}

export default function StepLayout({ children }: { children: ReactNode }) {
  return children;
}
