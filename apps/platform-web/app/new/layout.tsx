import type { Metadata } from "next";
import type { ReactNode } from "react";
import { NewGameProvider } from "@/components/NewGameProvider";

export const metadata: Metadata = { title: "New game" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <div>
      <div className="page-head">
        <div><h1>New game</h1><p>Pick how your game plays and looks, then describe it. Every choice shows whether Kiln can build it today.</p></div>
      </div>
      <NewGameProvider>{children}</NewGameProvider>
    </div>
  );
}
