import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return (
    <article className="prose">
      <h1>Privacy notice</h1>
      <p className="small muted">Draft, 13 December 2026. Applies to the local pre-alpha of Kiln.</p>

      <h2>The short version</h2>
      <p>Kiln runs entirely on your computer. It has no accounts, no advertising and no telemetry, and no usage data is sent to anyone. Nothing you create is sent anywhere unless the person who set Kiln up turned on an optional hosted AI provider.</p>
      <p>If a child will use Kiln, read <Link className="link" href="/docs/parents">For parents and teachers</Link> as well.</p>

      <h2>What is stored, and where</h2>
      <ul>
        <li><strong>Projects and revisions:</strong> every version of every game specification you create, including the descriptions you type, in a local database in Kiln&apos;s data folder on this computer. On a new install that folder is <code>%LOCALAPPDATA%\Kiln</code>; an older install may use a <code>.quanta</code> folder inside the Kiln program folder.</li>
        <li><strong>Builds and releases:</strong> compiled game packages, runtime screenshots and the logs of each build job, in the same folder.</li>
        <li><strong>Saves:</strong> your progress in each game, in the data folder. Settings made inside a game, and saves of exported games, are in <code>%APPDATA%\QuantaPreAlpha</code> on this computer.</li>
        <li><strong>Browser storage:</strong> the web app keeps a few preferences in your browser&apos;s local storage: the reduced-motion setting, whether single-key shortcuts are on, the last project you opened, the last builder level you were told about and a copy of the game options list for when the local service is offline. The notifications list under the bell is kept in memory for the open tab only. While you fill in New game, your choices and any description you typed are kept in the tab&apos;s session storage and removed when you start the game, start over or close the tab.</li>
        <li><strong>One cookie:</strong> each time Kiln starts, the web app sets a cookie named <code>kiln_session</code> holding a random value, so that only your browser can use Kiln&apos;s local service. It holds nothing about you, it is only ever sent back to Kiln on this computer, and a new value replaces it the next time Kiln starts. There are no other cookies.</li>
        <li><strong>New game notes and builder progress:</strong> the local database records which presets and options were chosen in New game, which options marked Coming were asked for, how long it took to start a game, and each game built and the result of its automatic check (Kiln Check). These notes hold no description text. They stay in the local database, are shown on the Usage page, and the New game notes can be cleared there.</li>
        <li><strong>Options and builder name:</strong> density, motion, graphics, sound and shortcut choices, and the builder name if you set one, in the same local database. The builder level, badges and setup quests are counted from the builds, launches, edits and releases already recorded there; setup quests you put away are remembered there too.</li>
        <li><strong>Service token:</strong> each start also creates a random token in memory so only the Kiln web app can reach the local service behind it. It is never written to disk or shown to the browser.</li>
      </ul>

      <h2>What leaves your computer</h2>
      <p>Nothing, by default. The servers only listen on your computer&apos;s loopback address, the web app&apos;s security policy only allows requests to itself, and fonts and images are served locally.</p>
      <p><strong>Optional hosted AI provider.</strong> If the owner of an installation turns on the hosted interpreter (it is off unless <code>QUANTA_HOSTED_AI=anthropic</code> is set and an Anthropic credential is available), the text of a new game description (up to 2,000 characters) is sent to Anthropic to interpret, together with the biome, genre and time of day chosen for that game. This happens when Review is opened with a description, when you ask for it there, and when the game is created. While you are typing, the words are read on your computer and nothing is sent. Templates and settings you chose are applied on your computer; Kiln Director edit requests, your projects and your saves are not sent. Anthropic&apos;s own privacy terms then apply to that request. Kiln records how many tokens each request used, not the description, and says on the home page, on Review and in Options whether a hosted provider is reading descriptions.</p>

      <h2>Deleting your data</h2>
      <p>Deleting a project in the app takes it off your Projects list and out of Discover, but its files stay in the data folder. To remove everything, stop Kiln and delete the data folder named above. There is no copy anywhere else. <Link className="link" href="/docs#removing">Docs, Removing Kiln</Link> lists every folder.</p>

      <h2>Children</h2>
      <p>The pre-alpha is a development build for testing. It isn&apos;t directed at children, has no age rating and has not been tested with children. Kiln has no accounts, so it does not ask for or store an age, a name or an email address; a builder name is optional. What a parent or a teacher should know before a child uses it is on <Link className="link" href="/docs/parents">For parents and teachers</Link>.</p>

      <h2>Contact</h2>
      <p>A contact address will be added once the operating company is registered.</p>
    </article>
  );
}
