import type { ReactNode } from "react";
import { Notice } from "@/components/ui";

export default function LegalLayout({ children }: { children: ReactNode }) {
  return (
    <div className="stack-lg" style={{ maxWidth: 860 }}>
      <Notice kind="warning" title="Draft for legal review">
        This text describes how this pre-alpha actually behaves, written by the build team. It has not been reviewed by a lawyer,
        and the operating company is not yet registered. Kiln is a working name.
      </Notice>
      {children}
    </div>
  );
}
