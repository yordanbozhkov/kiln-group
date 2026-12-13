import type { CSSProperties } from "react";
import { art } from "@/lib/art";

/** The tag every placeholder picture carries until final art replaces it. */
export function ConceptTag({ inline = false }: { inline?: boolean }) {
  return <span className={inline ? "art-tag art-tag-inline" : "art-tag"}>Concept art</span>;
}

/**
 * Platform art by manifest id. A placeholder shows the "Concept art" tag in its corner. Pass `tag={false}` only for
 * pictures too small to carry it (under about 96 px); the same view must then show a <ConceptTag inline /> once.
 * `decorative` hides the picture from assistive technology (empty alt), for art that repeats nearby text.
 */
export function Art({ id, alt, decorative = false, tag = true, eager = false, className, style }:
  { id: string; alt?: string; decorative?: boolean; tag?: boolean; eager?: boolean; className?: string; style?: CSSProperties }) {
  const item = art(id);
  if (item === null) return null;
  return (
    <span className={className ? `art ${className}` : "art"} style={style} data-art={item.id} data-placeholder={item.placeholder || undefined}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={item.src} width={item.width} height={item.height} alt={decorative ? "" : alt ?? item.alt}
        aria-hidden={decorative || undefined} loading={eager ? "eager" : "lazy"} decoding="async" draggable={false} />
      {item.placeholder && tag ? <ConceptTag /> : null}
    </span>
  );
}
