import type { Metadata } from "next";

export const metadata: Metadata = { title: "Licences" };

// Components that run the product or ship inside it. Development-only tools are in DEPENDENCIES.md, not here.
const SHIPPED = [
  ["Godot Engine 4.7.2", "Runs every game: the game player and the scene editor", "MIT"],
  ["Jolt Physics", "Physics in the game player (bundled with Godot)", "MIT"],
  ["Node.js 26.15.0", "Runs the web app server", "MIT (bundled components under their own licences)"],
  ["CPython 3.13", "Runs the local platform API", "PSF-2.0"],
  ["Next.js, React, React DOM", "Web application", "MIT"],
  ["sharp 0.35.6 with libvips 8.18.8 (@img/sharp-win32-x64)", "Image optimisation in the web app", "Apache-2.0 AND LGPL-3.0-or-later. libvips and seven libraries bundled with it are LGPL"],
  ["FastAPI, Starlette, Pydantic, Uvicorn", "Local platform API", "MIT / BSD-3-Clause"],
  ["jsonschema, referencing, rpds-py", "Contract validation", "MIT"],
  ["Unbounded", "Display type on the web and in the game player. Self-hosted font files", "SIL Open Font License 1.1"],
  ["Rubik", "Interface type on the web and in the game player. Self-hosted font files", "SIL Open Font License 1.1"],
] as const;

export default function LicencesPage() {
  return (
    <article className="prose" style={{ maxWidth: "none" }}>
      <h1>Licences</h1>
      <p>Kiln&apos;s own code, game specifications, world generator, built-in assets and brand are original project work. These open-source components run Kiln or are included in it, under their own licences, unmodified.</p>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Open-source components table">
        <table className="table">
          <thead><tr><th scope="col">Component</th><th scope="col">Used for</th><th scope="col">Licence, as declared</th></tr></thead>
          <tbody>{SHIPPED.map(([name, use, licence]) => <tr key={name}><td>{name}</td><td>{use}</td><td>{licence}</td></tr>)}</tbody>
        </table>
      </div>
      <p>
        This page names the licences. It does not contain their texts. The complete list of pinned packages, with versions and declared licences, is
        <code> DEPENDENCIES.md</code> in the Kiln folder. The full licence texts, and the list of texts that are still missing, are in the
        <code> LICENSES</code> folder (start with <code>LICENSES/README.md</code>). <code>THIRD_PARTY_NOTICES.md</code> is the short notice.
      </p>
      <p>Licences are listed as declared in each package&apos;s own metadata. They have not been legally reviewed.</p>
    </article>
  );
}
