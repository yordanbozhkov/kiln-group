import type { Metadata } from "next";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return (
    <article className="prose">
      <h1>Privacy notice</h1>
      <p className="small muted">Draft, 13 December 2026. Applies to the local pre-alpha of Kiln.</p>

      <h2>The short version</h2>
      <p>Kiln runs entirely on your computer. It has no accounts, no advertising and no telemetry, and no usage data is sent to anyone. Nothing you create is sent anywhere unless you turn on an optional hosted AI provider yourself.</p>

      <h2>What is stored, and where</h2>
      <ul>
        <li><strong>Projects and revisions:</strong> every version of every game specification you create, including the descriptions you type, in a local SQLite database in the <code>.quanta</code> folder of the installation.</li>
        <li><strong>Builds and releases:</strong> compiled game packages, runtime screenshots and the logs of each build job, in the same folder.</li>
        <li><strong>Saves:</strong> your progress in each game, in the runtime&apos;s user data folder on this computer.</li>
        <li><strong>Browser storage:</strong> the web app keeps a few preferences in your browser&apos;s local storage: the reduced-motion setting, the last project you opened, the last builder level you were told about and a copy of the game options list for when the local service is offline. The notifications list under the bell is kept in memory for the open tab only. While you fill in New game, your choices and any description you typed are kept in the tab&apos;s session storage and removed when you start the game, start over or close the tab. No cookies are set.</li>
        <li><strong>New game notes and builder progress:</strong> the local database records which presets and options were chosen in New game, which options marked Coming were asked for, how long it took to start a game, and each world fired and Kiln Check result. These notes hold no description text. They stay in the local database, are shown on the Usage page, and the New game notes can be cleared there.</li>
        <li><strong>Options and builder name:</strong> density, motion, graphics, sound and shortcut choices, and the builder name if you set one, in the same local database. The builder level, badges and setup quests are counted from the builds, launches, edits and releases already recorded there; setup quests you put away are remembered there too.</li>
        <li><strong>Session token:</strong> each start creates a random token in memory so only the Kiln web app can reach the local API. It is never written to disk or shown to the browser.</li>
      </ul>

      <h2>What leaves your computer</h2>
      <p>Nothing, by default. The servers only listen on your computer&apos;s loopback address, the web app&apos;s security policy only allows requests to itself, and fonts and images are served locally.</p>
      <p><strong>Optional hosted AI provider.</strong> If the owner of an installation turns on the hosted interpreter (it is off unless <code>QUANTA_HOSTED_AI=anthropic</code> is set and an Anthropic credential is available), the text of each new game description (up to 2,000 characters) is sent to Anthropic to interpret. Templates and settings you chose are applied on your computer; Kiln Director edit requests, your projects and your saves are not sent. Anthropic&apos;s own privacy terms then apply to that request. Kiln records how many tokens each request used, not the description, and shows the active provider on the home page, in New project and in Settings.</p>

      <h2>Deleting your data</h2>
      <p>Delete a project or release in the app, or stop Kiln and delete the <code>.quanta</code> folder to remove everything. There is no copy anywhere else.</p>

      <h2>Children</h2>
      <p>The pre-alpha is a development build for testing and isn&apos;t directed at children.</p>

      <h2>Contact</h2>
      <p>A contact address will be added once the operating company is registered.</p>
    </article>
  );
}
