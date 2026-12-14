# Where Kiln keeps your data, how it works offline, and how to remove it

## Where things are

| What | Where | Notes |
|---|---|---|
| Projects, versions, built games, captures, exports, logs | The data folder | See "Which folder is the data folder" below |
| Saves of games played from Kiln | `saves` in the data folder | One folder per game version |
| In-game settings, and saves of exported game folders | `%APPDATA%\QuantaPreAlpha` | Kept by the game player. The folder keeps its pre-rename name so nothing is lost |
| Downloaded tools (Godot, Node.js, Python, uv) | `.tools` in the program folder | Downloaded once by setup; safe to delete, setup downloads them again |
| Python packages | `.venv` in the program folder | Rebuilt by setup |
| Web packages and web build | `apps\platform-web\node_modules` and `.next` | Rebuilt by setup and at start |

### Which folder is the data folder

- If you start Kiln with `-DataDir <folder>`, it is that folder.
- Otherwise, if the program folder has a `.quanta` folder with a database in it, that is the data folder. Kiln never
  moves existing data by itself.
- Otherwise (a new install) it is `%LOCALAPPDATA%\Kiln`, outside the program folder, so replacing the program
  folder with a newer version cannot delete your work.

The start window prints the data folder on its "Data" line. `Kiln Diagnostics.cmd` records it too.

### Moving data out of the program folder

If your data is in `.quanta` inside the program folder and you want it safe from a folder replacement:

1. Stop Kiln (`Stop Kiln.cmd`).
2. Run `scripts\move-data.ps1`. It copies everything to `%LOCALAPPDATA%\Kiln`, checks every file arrived, and then
   renames the old folder to `.quanta.moved-<time>`. Nothing is deleted.
3. Start Kiln and check your projects are there. Then delete the renamed folder yourself.

The script has been run on test folders only. It refuses to run while Kiln is running or when the destination is
not empty, and changes nothing if the copy is incomplete.

### Updating to a newer version

Unpack the new version into a new folder and start it. If your data is in `%LOCALAPPDATA%\Kiln`, the new version
finds it. If your data is inside the old program folder, move it first (above), or start the new version with
`-DataDir <old folder>\.quanta`. Before the database is changed by a newer version, Kiln copies it to
`<data folder>\backups` and keeps the newest three copies.

If you move or rename the program folder itself, the Python environment still points at the old place. The next
start notices and rebuilds it (this needs the internet unless the packages are still in the local cache). The check
was tried on test folders; a rebuild after a real move has not been tried.

## Offline use

- Kiln runs on this computer only. The web pages you see are served from this computer to this computer.
- The first start needs the internet once, to download the pinned tools and packages. After that Kiln starts and
  works with no connection: making, building, playing, exporting.
- Kiln sends no usage data anywhere. There is no account and no sign-in.
- The one feature that uses the internet is the optional hosted description reader, which is off unless you turn
  it on with your own API key. When it is on, the text of a description is sent to that provider when you open
  Review or create the game, and nothing else is.
- An exported game folder never connects to the internet.

## Removing Kiln

1. Stop Kiln (`Stop Kiln.cmd`).
2. Delete the program folder. This removes the program, its tools and packages.
3. To remove your projects and built games as well, delete the data folder (see above).
4. To remove in-game settings and the saves of exported games, delete `%APPDATA%\QuantaPreAlpha`.
5. Exported game folders you copied elsewhere are yours; delete them where you put them.

Kiln writes nothing to the registry and installs no service or start-up entry.
