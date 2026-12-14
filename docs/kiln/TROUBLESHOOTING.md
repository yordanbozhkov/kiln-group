# Troubleshooting

Start with `Kiln Diagnostics.cmd`: it writes a zip of logs and versions (your descriptions and project names are
left out) that you can read or send to whoever gave you the build.

Most of this page describes behaviour that follows from how the scripts work. Items marked "not tried" have not been
reproduced on a managed or corporate computer.

## Setup does not finish

- **No internet, or a proxy.** Setup downloads pinned files into `.tools\downloads` and checks each against a
  SHA-256 in `toolchain.json`. Behind a proxy, set `HTTPS_PROXY` (and `HTTP_PROXY`) in the same window before
  running `scripts\setup.ps1`; `uv` and `npm` read them. Not tried.
- **A company certificate that inspects HTTPS.** Downloads can fail with a certificate error. `npm` reads
  `NODE_EXTRA_CA_CERTS=<path to your company's root certificate .pem>`; `uv` reads `SSL_CERT_FILE`. Never turn
  certificate checking off. Not tried.
- **Files already downloaded.** Put the files named in `toolchain.json` into `.tools\downloads` yourself; setup uses
  a file whose checksum matches and does not download it again.
- **It stopped half way.** Run it again. Setup writes `.tools\setup-complete.json` as its last step, and
  `Start Kiln.cmd` runs setup again whenever that file is missing.
- **npm cache location.** npm keeps its cache in `%LOCALAPPDATA%\npm-cache` by default. To keep it elsewhere set
  `npm_config_cache=<folder>` before setup.

## Windows blocks the scripts

- **"This file came from another computer" (Mark of the Web).** A zip downloaded with a browser is marked, and so
  are the files unpacked from it. Right-click the zip, choose Properties, tick Unblock, then unpack it again.
- **"Running scripts is disabled on this system".** `Start Kiln.cmd` starts PowerShell with
  `-ExecutionPolicy Bypass` for that one run. A Group Policy set by an administrator overrides this, and then only
  the administrator can allow the scripts. Not tried.
- **SmartScreen or antivirus warns about `Kiln.exe` or an exported game.** The player is not signed. Nothing can be
  done about the warning from inside Kiln.

## Kiln does not start

- **"Kiln is already running on this data folder".** Another copy holds it. Use `Stop Kiln.cmd`, or start the
  second copy with its own `-DataDir`, `-ApiPort` and `-WebPort`.
- **A port is in use.** Start with other ports: `scripts\dev.ps1 -ApiPort 8781 -WebPort 3011`.
- **It was running before a crash or restart.** A leftover process record no longer blocks a start: the record is
  checked against the processes' start times.
- **After moving or renaming the program folder.** The next start rebuilds the Python environment by itself. If it
  does not, run `scripts\setup.ps1 -Only python`.

## A game does not start

- **"Could not start" from Play in Kiln.** Only one game window can be open at a time; close the other one. If no
  window is open, look at `logs\api.log` and `logs\api.err.log` in the data folder for the line with the same request id.
- **A black or closing window.** The game needs a graphics card and driver with Vulkan support. Update the
  graphics driver.
- **"This release needs runtime X".** The game was built by a newer Kiln than the one playing it. Build it again
  here, or use the newer Kiln.

## Export to a folder is refused

- **"The Windows player has not been built on this computer yet".** Run `scripts\export.ps1` once.
- **"The Windows player on this computer is older than this game".** Run `scripts\export.ps1` again.

## Where the logs are

`<data folder>\logs`: `api.log` (one JSON line per request and event, with a request id), `api.out.log`,
`api.err.log`, `web.out.log`, `web.err.log`, and the last five of each from earlier starts.
