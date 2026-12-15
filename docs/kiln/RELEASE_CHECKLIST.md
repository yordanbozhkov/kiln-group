# Release checklist for a tester build

One page. Every step is run by a person; none is automated yet. A build that skips a step is not a tester build.
"Kiln" is a working name and this is a pre-alpha: nothing here makes a build production-ready.

## Before packaging

1. `git status` is clean and you are on the commit you mean to ship.
2. `VERSION` holds the version you mean to ship. `pyproject.toml`, `apps/platform-web/package.json` and
   `apps/game-runtime/project.godot` hold the same value (a test fails when they differ).
3. `scripts\test.ps1` passes on this commit: Python tests, runtime tests, browser tests, dependency inventory check.
4. `scripts\export.ps1` passes and `build\windows\Kiln.exe` starts a game headless (the script does this).
5. In Kiln, publish one game and use "Export to a folder". Copy the folder to a second Windows PC and start it there.
   Write down what happened. Until someone has done this, exported folders are "not tested on other computers".
6. `.venv\Scripts\python.exe scripts\inventory.py --check` passes, and `LICENSES\README.md` lists no missing text
   for anything that ships. A missing licence text blocks distribution.
7. `artifacts\evidence` holds no user name or home path (`scripts\scrub_evidence.py` runs at the end of the test and
   export scripts; a test checks it).

## Packaging

8. Tag the commit: `git tag v<version>` (for example `v0.1.0`). Until step 5 has been done on a second PC, tag a
   release candidate instead, `v<version>-rc.<n>` (for example `v0.1.0-rc.1`), with VERSION left as it is.
9. `scripts\package.ps1 -Ref v<version>` writes `build\package\Kiln-<version>-<commit>.zip` and its `.sha256`.
   The zip holds the committed files only, without `artifacts\`. It is a source tree started with
   `Start Kiln.cmd`; it is not an installer and it is not signed.
9b. `scripts\installer.ps1` writes `build\installer\Kiln-Setup-<version>-<commit>.exe` and its `.sha256`: the
    same committed files plus the exported player (`build\windows`), installed for the current user without
    administrator rights into `%LOCALAPPDATA%\Programs\Kiln`, with Start menu entries and an uninstaller that keeps
    the data folder. It refuses uncommitted changes and re-runs `scripts\export.ps1` when the player was not
    exported from the same commit. Inno Setup is downloaded once (pinned, checksum and publisher signature checked).
9c. Signing: Kiln has no certificate of its own. With one, run
    `scripts\installer.ps1 -Thumbprint <thumbprint> -TimestampUrl <your CA's timestamp address>` (or `-PfxPath`
    with the password in `KILN_SIGN_PFX_PASSWORD`): the player, Setup and the uninstaller are then signed. Without a
    certificate the installer is unsigned and Windows SmartScreen warns; tell testers so.
9d. Run the installer by hand, tick "Start Kiln now" on its last page, and wait until Kiln opens in the browser. Then
    stop Kiln, start it from the Start menu, and uninstall it. A silent install does not test this: programs started
    from Setup run under its restrictions, which is how `v0.1.0-rc.1` went out with a first start that failed.
10. Unpack the zip into an empty folder on a clean Windows account and run `Start Kiln.cmd`. Record the time to the
    first screen and whether the download step worked. A warm cache does not count.

## Handing it over

11. Send the zip and the `.sha256` together. Tell testers: Windows 10 or 11, a graphics card with Vulkan, about
    1.2 GB on disk after setup (measured on one checkout), an internet connection for the first start only.
12. Tell testers how to send a report: `Kiln Diagnostics.cmd` writes a zip of logs and versions with their
    descriptions and project names left out.

## Withdrawing a bad build

13. Tell every tester by the channel you used to send it, naming the version and commit, and what to do instead
    (stop using it; their data folder is safe to keep).
14. Delete the tag only if nothing was sent; otherwise leave it and tag the fix as the next version. Never reuse a
    version number.
15. There is no update channel and no way to reach an installed copy: withdrawal is a message to people. Keep the
    list of who received each build.
