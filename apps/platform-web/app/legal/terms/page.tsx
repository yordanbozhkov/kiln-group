import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Terms" };

export default function TermsPage() {
  return (
    <article className="prose">
      <h1>Pre-alpha terms of use</h1>
      <p className="small muted">Draft, 13 December 2026. To be replaced by terms issued by the operating company.</p>

      <h2>What this is</h2>
      <p>Kiln is an unfinished, local pre-alpha build provided for testing and evaluation. Features may change or be removed, and data formats may change between builds. Kiln is a working name.</p>

      <h2>Your content</h2>
      <p>The games, descriptions and changes you make are yours. Kiln doesn&apos;t claim any rights in them. Games you build stay on your computer; &quot;publish&quot; only lists them in Discover on the same computer.</p>

      <h2>Built-in assets</h2>
      <p>The built-in catalogue is original work made for Kiln from simple shapes. You may use it inside games made with Kiln, including remixes, as shown on each asset&apos;s provenance record in Asset Studio.</p>

      <h2>Acceptable use</h2>
      <ul>
        <li>Don&apos;t use Kiln to make content that is unlawful or that infringes someone else&apos;s rights.</li>
        <li>Don&apos;t try to bypass the package validation or the local security checks, except to report a problem responsibly.</li>
      </ul>

      <h2>No warranty</h2>
      <p>The pre-alpha is provided as is, without warranty of any kind. Your work is saved on your computer as you go, but an unfinished build can lose it, and a newer build may not read older data. Keep copies of anything important: stop Kiln and copy its data folder (<Link className="link" href="/docs#saved">Docs, Where your work is kept</Link> says where it is). To the extent the law allows, there is no liability for loss of data or other damage arising from its use.</p>

      <h2>Third-party software</h2>
      <p>Kiln includes open-source software under its own licences. See <Link className="link" href="/legal/licences">Licences</Link>.</p>
    </article>
  );
}
