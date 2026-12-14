"use client";

import Link from "next/link";
import { api } from "@/lib/api";
import { titleCase } from "@/lib/format";
import type { Capabilities } from "@/lib/types";
import { ErrorState, Loading, SupportBadge, useLoad } from "@/components/ui";

// The same names New game uses, so a setting has one name on every page.
const GROUP_NAMES: Record<string, string> = { biome: "Biome", genre: "Genre", lighting: "Time of day", modifiers: "Terrain and plants", themes: "Themes" };

export default function DocsPage() {
  const caps = useLoad<Capabilities>("docs-caps", (signal) => api("/capabilities", { signal }));
  const c = caps.data;
  const hosted = c?.provider.ai === true;
  return (
    <div className="stack-lg">
      <div className="page-head"><div><h1>Docs</h1><p>What Kiln can do today, read from the running program, plus the words it uses, the controls, where your work is kept and the known limits.</p></div></div>
      {c === null && caps.loading ? <Loading label="Loading capabilities" lines={6} /> : null}
      {c === null && caps.error ? <ErrorState error={caps.error} onRetry={caps.reload} /> : null}
      <div className="prose" style={{ maxWidth: "none" }}>
        <p>
          New here with a child or a class? Read <Link className="link" href="/docs/parents">For parents and teachers</Link> first.
        </p>

        <h2 id="words">Words Kiln uses</h2>
        <dl className="kv">
          <dt>Fire it</dt><dd>Build the game. Kiln puts the game together from your choices, then checks it. Nothing is published or shared.</dd>
          <dt>Kiln Check</dt><dd>An automatic play-through. After a build, a scripted player plays the game to make sure every objective can be completed.</dd>
          <dt>Preset</dt><dd>A full set of New game choices with a name, such as Forest camp. You can start from one and change any choice.</dd>
          <dt>Biome</dt><dd>The kind of place the game is set in: forest, island or industrial.</dd>
          <dt>World size</dt><dd>Small is 256 m across. Medium is 512 m across. Some pages show only the metres.</dd>
          <dt>Time of day</dt><dd>Day, overcast or dusk. It sets the light in the game, so some pages call it lighting. It does not change while you play.</dd>
          <dt>Revision</dt><dd>One saved change to a project. Every change makes a new revision, and you can go back to an earlier one.</dd>
          <dt>Publish</dt><dd>List a built game in Discover on this computer. Nothing is sent to the internet.</dd>
          <dt>Published version</dt><dd>The copy of a game that was published. Some pages call it a release or an edition. Later changes to the project do not change it until you publish again.</dd>
          <dt>Kiln Director</dt><dd>The panel inside a project where you type a change in words and approve it before it is made.</dd>
        </dl>

        <h2 id="descriptions">How a description is read</h2>
        {c === null ? <p>The way descriptions are read on this computer is shown here once Kiln answers.</p> : hosted ? (
          <p>
            On this computer a hosted AI model is turned on: <strong>{c.provider.label}</strong>. When you open Review or create a game, the text of
            your description is sent to Anthropic, with the biome, genre and time of day you chose, and the model picks from the same fixed settings listed below. While you type, and whenever the
            model cannot be reached, the words are matched on this computer against the keyword lists below instead.
          </p>
        ) : (
          <p>
            Your words are matched on this computer against the keyword lists below. No AI model is used, and nothing you type is sent anywhere.
            Kiln recognises these words, close misspellings of them, and nothing else.
          </p>
        )}
        <ul>
          <li><strong>English only.</strong> Kiln reads descriptions in English, and all of its pages are in English, including dates and numbers. Other languages are not read yet, and Review says so when it happens.</li>
          <li><strong>The choices decide the game.</strong> A game&apos;s objectives, items and rules come from its genre and the other New game choices. A description helps pick the closest preset, and on Review it can change how hilly the land is and how much grows on it. It can also pick a theme from a short fixed list: what a collecting walk gathers, and what guards a game that has enemies. It cannot add new things to a game.</li>
          <li><strong>Review shows what was read.</strong> It lists each thing Kiln took from your words, the words that did not change anything, and anything you asked for that is not built yet.</li>
        </ul>
        {c ? (
          <div className="grid">
            {(["biome", "genre", "lighting", "modifiers", "themes"] as const).filter((group) => c.intents[group]).map((group) => (
              <div key={group} className="panel stack-sm" style={{ padding: 16 }}>
                <h3 style={{ marginTop: 0 }}>{GROUP_NAMES[group]}</h3>
                <dl className="kv" style={{ gridTemplateColumns: "minmax(90px, auto) 1fr" }}>
                  {Object.entries(c.intents[group] ?? {}).map(([value, words]) => (
                    <div key={value} style={{ display: "contents" }}><dt>{titleCase(value)}</dt><dd className="small">{words.join(", ")}</dd></div>
                  ))}
                </dl>
              </div>
            ))}
          </div>
        ) : null}

        <h2>What a game can contain</h2>
        {c ? (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Game features table">
            <table className="table">
              <thead><tr><th scope="col">Feature</th><th scope="col">Status</th><th scope="col">What it does</th><th scope="col">Needs</th></tr></thead>
              <tbody>{c.modules.map((m) => (
                <tr key={m.id}><td>{titleCase(m.id)}</td><td><SupportBadge support={m.support} /></td><td>{m.description}</td>
                  <td className="small">{m.dependencies.map((d) => titleCase(d.id)).join(", ") || "Nothing"}</td></tr>
              ))}</tbody>
            </table>
          </div>
        ) : null}

        <h2>Not supported yet</h2>
        <p>Kiln knows these words so that it can tell you plainly that they will be left out.</p>
        {c ? <ul>{c.unsupported.map((u) => <li key={u.message}>{u.message} <span className="small muted">(words: {u.terms.join(", ")})</span></li>)}</ul> : null}

        <h2>Kiln Director instructions</h2>
        <p>Inside a project, Kiln Director reads these instructions by matching their words. It shows the change it would make, and you approve or decline it:</p>
        {c ? <ul className="mono small">{c.edit_commands.map((e) => <li key={e}>{e}</li>)}</ul> : null}

        <h2>Controls in a game</h2>
        <ul>
          <li><kbd>W</kbd> <kbd>A</kbd> <kbd>S</kbd> <kbd>D</kbd> move, mouse to look</li>
          <li><kbd>Shift</kbd> sprint, <kbd>Space</kbd> jump, <kbd>Ctrl</kbd> crouch</li>
          <li><kbd>E</kbd> interact: gather a resource, open a container</li>
          <li><kbd>Tab</kbd> inventory and crafting (when the game has an inventory)</li>
          <li>Left mouse button: melee attack (when the game has combat)</li>
          <li><kbd>F5</kbd> save, <kbd>Esc</kbd> pause, save and quit</li>
        </ul>

        <h2>Controls in the scene editor</h2>
        <ul>
          <li>Hold right mouse button and use <kbd>W</kbd> <kbd>A</kbd> <kbd>S</kbd> <kbd>D</kbd> <kbd>Q</kbd> <kbd>E</kbd> to fly; scroll to change speed</li>
          <li>Left click selects an object in the view or the list; <kbd>F</kbd> focuses it</li>
          <li><kbd>W</kbd> move, <kbd>E</kbd> rotate, <kbd>R</kbd> scale (when not flying); drag to preview, release to keep the change</li>
          <li><kbd>Ctrl</kbd>+<kbd>Z</kbd> undo, <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd> redo, <kbd>Esc</kbd> cancel a drag, <kbd>Delete</kbd> remove the selection</li>
        </ul>

        <h2 id="saved">Where your work is kept</h2>
        <ul>
          <li>Everything you make is saved on this computer as you go: projects, every revision, built games, screenshots and game saves. There is no Save button to forget, and no copy anywhere else.</li>
          <li>It is kept in Kiln&apos;s data folder. On a new install that is <code>%LOCALAPPDATA%\Kiln</code>. An older install may keep it in a <code>.quanta</code> folder inside the Kiln program folder. The window that starts Kiln prints the folder on its &quot;Data&quot; line.</li>
          <li>Settings made inside a game, and saves of exported games, are kept in <code>%APPDATA%\QuantaPreAlpha</code>.</li>
          <li>Deleting a project takes it off your Projects list and takes its published versions out of Discover. Its files stay in the data folder. To remove everything for good, delete the data folder (see Removing Kiln).</li>
          <li>To keep a copy, stop Kiln and copy the data folder somewhere safe.</li>
        </ul>

        <h2 id="offline">Working offline</h2>
        <ul>
          <li>Kiln runs on this computer only. The pages you see are served from this computer to this computer.</li>
          <li>The first start needs the internet once, to download the tools Kiln is built on. After that, making, building and playing games work with no connection.</li>
          <li>Kiln sends no usage data anywhere. There is no account and no sign-in.</li>
          <li>The one feature that uses the internet is the optional hosted AI reader for descriptions. When it is on, a description and the biome, genre and time of day chosen with it are sent to Anthropic. It is off unless the person who set Kiln up turned it on with their own key. {c ? (hosted ? "It is on, on this computer." : "It is off on this computer.") : ""}</li>
        </ul>

        <h2 id="removing">Removing Kiln</h2>
        <ol>
          <li>Stop Kiln (<code>Stop Kiln.cmd</code> in the Kiln folder).</li>
          <li>Delete the Kiln program folder. This removes the program and the tools it downloaded.</li>
          <li>To remove your projects and built games as well, delete the data folder (see above).</li>
          <li>To remove in-game settings and the saves of exported games, delete <code>%APPDATA%\QuantaPreAlpha</code>.</li>
        </ol>
        <p>Kiln writes nothing to the Windows registry and installs no service or start-up entry. The full guide is <code>docs\kiln\DATA_AND_UNINSTALL.md</code> in the Kiln folder.</p>

        <h2 id="starting">Starting, stopping and getting help</h2>
        <ul>
          <li><code>Start Kiln.cmd</code> starts Kiln and opens this app. The first time, it also runs setup. <code>Stop Kiln.cmd</code> stops it.</li>
          <li><code>Kiln Diagnostics.cmd</code> writes a zip of logs and version numbers on this computer. Your descriptions and project names are left out. Nothing is sent; you choose whether to pass the file on.</li>
          <li>If something does not start, <code>docs\kiln\TROUBLESHOOTING.md</code> in the Kiln folder lists the usual causes.</li>
        </ul>

        <h2 id="networks">On a school or company computer</h2>
        <p>Kiln has not been tried on a managed school or company computer. These are the things most likely to get in the way, and what the scripts allow for:</p>
        <ul>
          <li><strong>A proxy.</strong> Setup downloads its tools once. Behind a proxy, set <code>HTTPS_PROXY</code> and <code>HTTP_PROXY</code> in the same window before running setup.</li>
          <li><strong>A certificate that inspects secure traffic.</strong> Downloads can fail with a certificate error. Set <code>NODE_EXTRA_CA_CERTS</code> and <code>SSL_CERT_FILE</code> to your organisation&apos;s root certificate file. Do not turn certificate checking off.</li>
          <li><strong>&quot;This file came from another computer&quot;.</strong> A zip downloaded with a browser is marked by Windows. Right-click the zip, choose Properties, tick Unblock, then unpack it again.</li>
          <li><strong>&quot;Running scripts is disabled on this system&quot;.</strong> If an administrator has set this by policy, only the administrator can allow Kiln&apos;s scripts.</li>
          <li><strong>A warning about the game player.</strong> The player is not signed, so Windows SmartScreen or antivirus software may warn about it.</li>
        </ul>

        <h2>Known limitations</h2>
        <ul>
          <li>Single-player and offline only. {c ? `Maximum players: ${c.limits.max_players}.` : ""} There is no multiplayer, account system, billing or publishing to the internet.</li>
          <li>Games play on a Windows 10 or 11 PC with a keyboard and mouse. There is no phone, tablet or browser version.</li>
          <li>Worlds are {c ? c.limits.world_sizes_m.join(" m or ") : "256 or 512"} m across, in three biomes, built from simple original low-polygon shapes. There are no textures or character animation.</li>
          <li>{hosted ? "Descriptions are read by the hosted AI model named above, limited to the settings on this page, with keyword matching as the fallback."
            : "Descriptions are read by keyword matching against the lists on this page. No AI model is used."} English only.</li>
          <li>You cannot bring in your own models, pictures or sounds: {c?.asset_import.reason ?? "checking files from outside safely is not built yet."}</li>
          <li>Enemies are one experimental sentry drone that moves in straight lines. Survival needs and building shelters are planned, not built.</li>
          <li>The scene editor can select, move, rotate, scale, add and delete objects, with undo and redo. It cannot reshape the ground.</li>
        </ul>
        <p className="small muted">Building Kiln itself? The <Link className="link" href="/docs/components">component preview</Link> shows every game-style component in each state, on sample data.</p>
      </div>
    </div>
  );
}
