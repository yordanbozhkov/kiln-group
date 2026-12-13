import type { Metadata } from "next";

export const metadata: Metadata = { title: "Terms" };

export default function TermsPage() {
  return (
    <article className="prose">
      <h1>Pre-alpha terms of use</h1>
      <p className="small muted">Draft, 13 December 2026. To be replaced by terms issued by the operating company.</p>

      <h2>What this is</h2>
      <p>Kiln is an unfinished, local pre-alpha build provided for testing and evaluation. Features may change or be removed, and data formats may change between builds.</p>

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
      <p>The pre-alpha is provided as is, without warranty of any kind. Keep copies of anything important. To the extent the law allows, there is no liability for loss of data or other damage arising from its use.</p>

      <h2>Third-party software</h2>
      <p>Kiln includes open-source software under its own licences. See <a href="/legal/licences">Licences</a>.</p>
    </article>
  );
}
