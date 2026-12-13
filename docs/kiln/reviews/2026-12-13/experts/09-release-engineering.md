# Release and platform engineering review

> Simulated review. Written by an AI reviewer acting as a release and platform engineer (Windows desktop distribution, build pipelines, software supply chain, licensing compliance), from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

## Verdict

**5 / 10** for handing to ten outside testers. The install scripts are better than most pre-alphas: pinned, checksum-verified downloads, locked dependencies, no administrator rights, and careful token and process handling. What is missing is the release layer around them. There is no artefact to hand over, a failed first setup leaves the double-click launcher stuck, there is no update path, and logs are wiped on every start. All of this can be fixed in days, and it should be fixed before anyone outside the building runs Kiln.

## What I reviewed

I read code only and ran no scripts. I covered the launchers, every script in `scripts/`, the toolchain, package and Godot configuration files, and the API's start-up and process code. I also read the licence and notice files, the README and readiness documents, `BUILD_REPORT.md` sections 4, 12 and 13, and the clean-checkout, export and environment evidence. In git I checked line endings, sizes, branches, tags and remotes, and searched for personal paths and secrets.

## Findings

1. **High: there is nothing to ship, and the exported `Kiln.exe` is not what players run.** OBSERVED: `git remote -v` is empty and there are no tags. Kiln is a writable 1.2 GB source tree with `.tools`, `.venv`, `node_modules`, `.next` and `.quanta` all inside it. Games run in the Godot *editor* binary against the project source (`bridge.py:75`). `Kiln.exe` is only checked for existence (`app.py:544`), so the export launch tests cover a binary no tester uses. **Change:** ship a tagged portable zip built with `git archive`, with a SHA-256 alongside. Either make the bridge use `Kiln.exe` or stop calling it the distribution.

2. **High: a failed first setup leaves the launcher stuck for good.** OBSERVED: `Start Kiln.cmd:4` runs setup only if `.tools\godot` is missing. `setup.ps1` unpacks Godot (lines 32–37) before `uv sync` and `npm ci` (47–68). If the network or npm fails after that, every later double-click ends with `dev.ps1`'s message "Run scripts\setup.ps1 first" (lines 14–17), which a non-developer cannot act on. **Change:** have setup's last step write `.tools\setup-complete.json` with hashes of `toolchain.json`, `uv.lock` and `package-lock.json`, and have the launcher check that file.

3. **High: there is no update path, and player data lives inside the program folder.** OBSERVED: `dev.ps1` checks only that `node_modules\next` exists (line 17) and compares the timestamps of four folders (38–42). It never re-runs `uv sync` or `npm ci`, and never picks up a toolchain bump. Projects and the database sit in `<repo>\.quanta` (`config.py:58`), so replacing the folder deletes a tester's work. INFERRED: moving the folder breaks `.venv`, whose paths are absolute. **Change:** re-run setup when the stamp's hashes differ, and default the data folder to `%LOCALAPPDATA%\Kiln`.

4. **Medium: the clean-checkout evidence never exercised a download.** OBSERVED: both `clean-checkout*.txt` files contain no "Downloading" line, although `_common.ps1:44` prints one for every fetch, and uv "Prepared 28 packages in 1.17s". The 154 s figure is a warm-cache time; real first-run, offline and proxy behaviour are unmeasured. **Change:** repeat the run on a fresh user account or VM.

5. **Medium: logs are wiped on every start, and testers cannot send them.** OBSERVED: the stdout and stderr redirects in `dev.ps1:61,67` truncate `api.*.log` and `web.*.log` on each start, and there is no rotation. With no telemetry these logs are the only crash channel, and restarting after a crash erases them. **Change:** write timestamped logs and keep the last five. Add a "Copy diagnostics" zip of logs and versions with no user content.

6. **Medium: a stale pid file blocks start-up after a crash or reboot.** OBSERVED: `dev.ps1:25` treats any live process with a recorded id as Kiln. `stop.ps1:16–18` compares start times; `dev.ps1` does not. Windows reuses process ids, so after a reboot the launcher can report a false "already running" and tell the user to run `scripts\stop.ps1`. A second double-click on a copy that really is running also fails instead of opening it. **Change:** share the start-time check between the two scripts. If Kiln is already running and healthy, open the browser and exit 0.

7. **Medium: licence notices do not match what is bundled.** OBSERVED:
   - The licences page (`page.tsx:5–13`) and `THIRD_PARTY_NOTICES.md` call Node.js and CPython development-only, but both run the product (`dev.ps1:60,66`).
   - `@img/sharp-win32-x64/lib/libvips-42.dll` (LGPL-3.0-or-later) is installed and listed on neither.
   - No licence texts ship, and the runtime has no Godot credits screen.
   - `DEPENDENCIES.md:62–63` still lists `@fontsource-variable/*`, which was removed in `6056858`.

   **Change:** regenerate the inventory in `test.ps1` and fail when it differs. Ship full texts in a `LICENSES/` folder. Consider `images.unoptimized` so sharp is not needed.

8. **Medium: line endings are mixed and there is no `.gitattributes`.** OBSERVED: 151 files are CRLF, 481 LF and 10 mixed. `Start Kiln.cmd` is LF-only and `Stop Kiln.cmd` is CRLF. INFERRED: cmd.exe can mis-resolve `goto` labels in LF-only batch files, and the start launcher uses `goto :failed`. **Change:** add `* text=auto` and `*.cmd *.bat *.ps1 text eol=crlf`, then renormalise.

9. **Medium: a build cannot be identified.** OBSERVED: "0.1.0" is typed by hand in `pyproject.toml`, `package.json`, `project.godot:10`, `export_presets.cfg:35–36` and the engine. `export.json` records no commit, `environment.json` shows `git_dirty: true`, and `main` is 30 commits behind `build/kiln`. **Change:** keep one `VERSION` file, show version and commit in Options and `/health`, and tag every tester build.

10. **Low: personal paths are committed in the evidence.** OBSERVED: the Windows username and home paths appear in 10 evidence files, including 46 times in `e2e-results.json` and in `clean-checkout-starter-pack.txt:79–80`. No secrets were found. **Change:** make the paths relative, and leave `artifacts/` out of the tester zip.

11. **Low: custom data folders only half work.** OBSERVED: custom ports work end to end (`config.py:60–61`, `proxy.ts:6`, `route.ts:7–9`). `-DataDir` reaches the API, but `Stop Kiln.cmd:4` passes no arguments, so such a copy cannot be stopped by double-click. A relative path also resolves differently for the pid file and for the API (`dev.ps1:60`). **Change:** resolve the path to absolute and record it where `stop.ps1` finds it.

12. **Low: re-running setup removes the hosted-AI SDK.** OBSERVED: `setup.ps1:50` runs `uv sync --locked`, which is exact by default and so uninstalls the `anthropic` package that `README.md:41` told users to add. **Change:** add a `-HostedAI` switch, or pass `--inexact`.

13. **Low: corporate environments are undocumented, and there is no release process.** INFERRED: curl.exe, uv and npm each read proxy settings and certificates differently. The npm cache lands in `%LOCALAPPDATA%` because no `npm_config_cache` is set. Browser-downloaded zips carry Mark-of-the-Web, and Group Policy overrides `-ExecutionPolicy Bypass`. OBSERVED: there is no CI configuration, no uninstall section and no way to withdraw a bad build. **Change:** write a troubleshooting page and a one-page release checklist.

## What is done well

- **Verified downloads.** They are pinned in `toolchain.json`, checked by SHA-256 or SHA-512, and deleted on a mismatch. This closes the usual supply-chain gap.
- **Locked installs.** `uv sync --locked` and `npm ci` give testers exactly the tested dependency set.
- **Per-launch token.** It is 32 random bytes, passed only through child environments and never through argv, which `test_studio.py:229` asserts.
- **Safe stop script.** `stop.ps1` checks start times and kills process trees, so it never stops the wrong program.
- **Real database migrations.** `store.py` has a migrations table, so data can survive upgrades once it lives outside the program folder.
- **Honest readiness tracker.** `LAUNCH_READINESS.md` says plainly what is not done.

## Recommended next steps

**Before the first outside tester**
1. Add the setup stamp and re-run logic (findings 2 and 3). Small.
2. Keep logs across starts and add a diagnostics zip (5). Small.
3. Add `.gitattributes` and renormalise (8). Small.
4. Keep one version source, show the commit and tag the build (9). Small.
5. Fix the pid check and open the running copy on a second start (6). Small.
6. Ship a tagged zip without `artifacts/`, with a checksum and a one-page guide to data location and uninstall (1, 10, 13). Medium.
7. Repeat the clean checkout on a cold machine (4). Small.

**Before a public download**
8. Move data to `%LOCALAPPDATA%\Kiln` and add an upgrade test (3). Medium.
9. Choose the runtime path, then build a signed installer with uninstall (1; owner items E3 and E8). Large.
10. Generate licences and full texts in CI, resolve the LGPL binary, and add runtime credits (7). Medium.
11. Run tests, export and the inventory in CI on tags (13). Medium.

## Not covered

- I did not run setup, start, stop or export.
- I did not test usernames with spaces or non-ASCII characters, proxies, antivirus or SmartScreen.
- I did not inspect the contents of `Kiln.exe` or `Kiln.pck`.
- I did not use the sandboxes.
