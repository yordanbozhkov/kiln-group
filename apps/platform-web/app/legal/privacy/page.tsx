import type { Metadata } from "next";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return (
    <article className="prose">
      <h1>Privacy notice</h1>
      <p className="small muted">Draft, 13 December 2026. Applies to the local pre-alpha of Kiln.</p>

      <h2>The short version</h2>
      <p>Kiln runs entirely on your computer. It has no accounts, no analytics, no advertising and no telemetry. Nothing you create is sent anywhere unless you turn on an optional hosted AI provider yourself.</p>

      <h2>What is stored, and where</h2>
      <ul>
        <li><strong>Projects and revisions:</strong> every version of every game specification you create, including the descriptions you type, in a local SQLite database in the <code>.quanta</code> folder of the installation.</li>
        <li><strong>Builds and releases:</strong> compiled game packages, runtime screenshots and the logs of each build job, in the same folder.</li>
        <li><strong>Saves:</strong> your progress in each game, in the runtime&apos;s user data folder on this computer.</li>
        <li><strong>Browser storage:</strong> the web app keeps a few preferences in your browser&apos;s local storage: an unsent description draft, the reduced-motion setting and the last project you opened. No cookies are set.</li>
        <li><strong>Session token:</strong> each start creates a random token in memory so only the Kiln web app can reach the local API. It is never written to disk or shown to the browser.</li>
      </ul>

      <h2>What leaves your computer</h2>
      <p>Nothing, by default. The servers only listen on your computer&apos;s loopback address, the web app&apos;s security policy only allows requests to itself, and fonts and images are served locally.</p>
      <p><strong>Optional hosted AI provider.</strong> If the owner of an installation configures a hosted AI provider (switched off unless an API key is set in the environment), the text of a description or Director request and a summary of the project it applies to are sent to that provider to interpret. The provider&apos;s own privacy terms then apply to that request. Kiln shows which provider is active wherever it is used.</p>

      <h2>Deleting your data</h2>
      <p>Delete a project or release in the app, or stop Kiln and delete the <code>.quanta</code> folder to remove everything. There is no copy anywhere else.</p>

      <h2>Children</h2>
      <p>The pre-alpha is a development build for testing and isn&apos;t directed at children.</p>

      <h2>Contact</h2>
      <p>A contact address will be added once the operating company is registered.</p>
    </article>
  );
}
