"use client";

import Link from "next/link";
import { api } from "@/lib/api";
import type { Capabilities } from "@/lib/types";
import { Button, Notice, useLoad, usePageTitle } from "@/components/ui";

// A factual page for a parent or a teacher: what Kiln is, what it keeps, what it has no way to do, and how to remove
// it. It states how this build behaves. It does not decide who Kiln is for; that decision is the owner's.
export default function ParentsPage() {
  usePageTitle("For parents and teachers");
  const caps = useLoad<Capabilities>("parents-caps", (signal) => api("/capabilities", { signal }));
  const hosted = caps.data ? caps.data.provider.ai === true : null;
  return (
    <div className="stack-lg" style={{ maxWidth: 860 }}>
      <div className="page-head">
        <div>
          <h1>For parents and teachers</h1>
          <p>What Kiln is, what it keeps, what it cannot do, and how to remove it. One page, written to be printed.</p>
        </div>
        <div className="no-print"><Button icon="docs" onClick={() => window.print()}>Print this page</Button></div>
      </div>
      <Notice kind="warning" title="This is a test build, and it was not made for children">
        Kiln is a pre-alpha: an unfinished build for testing. It has no age rating and has not been tested with children or in a classroom.
        If a child uses it, an adult should set it up and stay nearby. Kiln is a working name.
      </Notice>
      <article className="prose" style={{ maxWidth: "none" }}>
        <h2>What Kiln is</h2>
        <p>
          Kiln is a program for a Windows PC. With it you make small first-person games of three kinds (survival, exploration and scavenging) by
          choosing from fixed options or starting from a preset, and then you play them on the same PC. A game is put together from ready-made
          parts. It is not written or drawn by an AI.
        </p>

        <h2>What a child will see</h2>
        <ul>
          <li>Simple worlds made of plain shapes: a forest, an island or an industrial yard. The player walks around, collects things and completes a short list of objectives.</li>
          <li><strong>Some games have combat.</strong> In those, the player can fight one guard drone at close range. There are no people or animals to fight. Presets are marked &quot;Has combat&quot; or &quot;No combat&quot;, and Combat can be unticked on the Genre step of New game.</li>
          <li>Kiln has no setting that turns combat off for every game, and no way to lock a choice. An adult has to check each game.</li>
          <li>Words such as &quot;Fire it&quot; mean &quot;build the game&quot;. A kiln is an oven for pottery. <Link className="link" href="/docs#words">The Docs page explains each word</Link>.</li>
          <li>The level and XP in the corner count what has been done in Kiln, such as games built. They are not a mark or a grade, and they are not shared with anyone.</li>
        </ul>

        <h2>What Kiln does not have</h2>
        <ul>
          <li>No chat, no messages, no friends list and no other players. Games are single-player.</li>
          <li>No accounts, no sign-in, no email address and no password.</li>
          <li>No advertising, nothing to buy and no payments.</li>
          <li>No sharing to the internet. &quot;Publish&quot; and &quot;Discover&quot; list games on this computer only, for the people who use this computer.</li>
          <li>No usage data is sent to anyone.</li>
        </ul>

        <h2>What is kept, and where</h2>
        <ul>
          <li>Everything stays on this computer: the games, every change to them, the descriptions and titles that were typed, the builder name if one was set, and the level and badges.</li>
          <li>Work is saved automatically as it is made. Nothing has to be saved by hand.</li>
          <li><strong>Typed text.</strong> A title or description can hold anything a child types, including a name. Titles and descriptions of published games are shown in Discover on this computer. Kiln does not filter or check typed text, so ask children to leave out full names.</li>
          <li><strong>One shared list.</strong> Kiln has no separate space for each child. Everyone who uses the same copy of Kiln under the same Windows sign-in sees the same projects and the same builder name.</li>
          <li>
            <strong>The one exception to &quot;nothing leaves this computer&quot;.</strong> Whoever sets Kiln up can turn on an optional AI reader for descriptions.
            Then the text of a description, with the biome, genre and time of day chosen for that game, is sent to Anthropic when the game is reviewed or created. It is off unless it was turned on with that person&apos;s own key.{" "}
            {hosted === null ? "" : hosted ? "On this computer it is on." : "On this computer it is off."}
          </li>
        </ul>
        <p>The full list is in the <Link className="link" href="/legal/privacy">Privacy notice</Link>.</p>

        <h2>What you need</h2>
        <ul>
          <li>A Windows 10 or 11 PC with a keyboard and a mouse, and a graphics card that supports Vulkan.</li>
          <li>The internet once, for the first start. After that Kiln works offline.</li>
          <li>There is no phone, tablet, Chromebook or Mac version.</li>
          <li>Kiln is in English only, and it reads descriptions in English only.</li>
        </ul>

        <h2>Removing a game, or everything</h2>
        <ul>
          <li>Deleting a project takes it off the Projects list and out of Discover. Its files stay on the computer until the data folder is deleted.</li>
          <li>To remove everything: stop Kiln, delete the Kiln program folder, then delete Kiln&apos;s data folder. <Link className="link" href="/docs#removing">Docs, Removing Kiln</Link> gives the folders. Kiln leaves nothing in the Windows registry and no copy anywhere else.</li>
        </ul>

        <h2>For teachers</h2>
        <ul>
          <li>There is no classroom mode: no pupil names or separate work for each pupil, no teacher view, and no way to turn typed text off.</li>
          <li>There are no lesson plans, worksheets or marking guides yet.</li>
          <li>Each PC runs its own copy, and each copy needs the first-start download. Kiln has not been tried on a managed school network. <Link className="link" href="/docs#networks">Docs lists what is likely to get in the way</Link>.</li>
        </ul>

        <h2>Questions</h2>
        <p>There is no contact address yet: the company behind Kiln is not registered. Ask the person who gave you this build.</p>
      </article>
    </div>
  );
}
