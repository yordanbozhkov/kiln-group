import type { Metadata } from "next";

export const metadata: Metadata = { title: "Licences" };

const SHIPPED = [
  ["Godot Engine 4.7.2", "Native runtime and Kiln Studio", "MIT (bundles components listed in Godot's COPYRIGHT.txt)"],
  ["Jolt Physics", "Physics in the native runtime (bundled with Godot)", "MIT"],
  ["Unbounded", "Display type on the web and in the native runtime", "SIL Open Font License 1.1"],
  ["Rubik", "Interface type on the web and in the native runtime", "SIL Open Font License 1.1"],
  ["Next.js, React, React DOM", "Web application", "MIT"],
  ["FastAPI, Starlette, Pydantic, Uvicorn", "Local platform API", "MIT / BSD-3-Clause"],
  ["jsonschema, referencing, rpds-py", "Contract validation", "MIT"],
] as const;

export default function LicencesPage() {
  return (
    <article className="prose" style={{ maxWidth: "none" }}>
      <h1>Licences</h1>
      <p>Kiln&apos;s own code, game specifications, world generator, built-in assets and brand are original project work. These open-source components are included under their own licences, unmodified.</p>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Open-source components table">
        <table className="table">
          <thead><tr><th scope="col">Component</th><th scope="col">Used for</th><th scope="col">Licence</th></tr></thead>
          <tbody>{SHIPPED.map(([name, use, licence]) => <tr key={name}><td>{name}</td><td>{use}</td><td>{licence}</td></tr>)}</tbody>
        </table>
      </div>
      <p>The complete list of pinned packages, with versions and declared licences, is in <code>DEPENDENCIES.md</code> and <code>THIRD_PARTY_NOTICES.md</code> in the installation folder. The font licence texts ship next to the font files in <code>apps/game-runtime/assets/fonts/</code>.</p>
      <p>Licences were read from package metadata and have not yet been legally reviewed.</p>
    </article>
  );
}
