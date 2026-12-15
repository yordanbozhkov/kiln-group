"""The Windows installer and signing scripts (scripts/installer.ps1, scripts/installer/kiln.iss, scripts/sign.ps1).

Building and running the installer needs Inno Setup and a Windows desktop, so it is done by hand (see
docs/kiln/RELEASE_CHECKLIST.md). These tests hold the properties that must never change by accident: it installs for
one user without administrator rights, it never deletes the data folder, Inno Setup is pinned and its signature
checked, and a signing password is never taken on the command line.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISS = (ROOT / "scripts" / "installer" / "kiln.iss").read_text(encoding="utf-8")
INSTALLER = (ROOT / "scripts" / "installer.ps1").read_text(encoding="utf-8")
SIGN = (ROOT / "scripts" / "sign.ps1").read_text(encoding="utf-8")
COMMON = (ROOT / "scripts" / "_common.ps1").read_text(encoding="utf-8")


def setting(name: str) -> str:
    found = re.search(r"^%s=(.*)$" % re.escape(name), ISS, re.MULTILINE)
    assert found, name
    return found.group(1).strip()


def test_installs_for_one_user_without_administrator_rights():
    assert setting("PrivilegesRequired") == "lowest"
    assert setting("DefaultDirName") == r"{localappdata}\Programs\Kiln"
    assert "{commonpf" not in ISS and "{autopf" not in ISS


def test_kiln_started_from_setup_can_follow_the_python_folder_link():
    # v0.1.0-rc.1 failed here: what Setup starts inherits RedirectionGuard, which blocks the link uv makes for Python.
    assert "{app}\\Start Kiln.cmd" in ISS.split("[Run]", 1)[1].split("\n[", 1)[0]
    assert setting("RedirectionGuard") == "no"


def test_uninstall_removes_only_what_setup_and_first_start_put_in_the_program_folder():
    section = ISS.split("[UninstallDelete]", 1)[1]
    targets = re.findall(r'Name: "([^"]+)"', section)
    assert targets, "nothing is cleaned up"
    for package in ("engine\\quanta_engine", "services\\platform-api\\quanta_api"):      # Python writes these when Kiln runs
        assert "{app}\\%s\\__pycache__" % package in targets, package
    for target in targets:
        assert target.startswith("{app}\\"), target
        assert ".quanta" not in target, "an old install may keep its data in .quanta: never delete it"
    assert "{localappdata}\\Kiln" not in ISS.replace("{localappdata}\\Programs\\Kiln", "")


def test_uninstall_stops_only_kilns_own_processes():
    assert re.search(r'stop\.ps1', ISS.split("[UninstallRun]", 1)[1])
    assert "taskkill" not in ISS.lower() and "Stop-Process" not in ISS


def test_the_installer_holds_committed_files_and_a_player_from_the_same_commit():
    assert "git archive" in INSTALLER and "':(exclude)artifacts'" in INSTALLER
    assert "export.json" in INSTALLER and "git_commit -eq $commit" in INSTALLER and "-not $export.git_dirty" in INSTALLER
    assert "-and $launchesOk" in INSTALLER, "a player whose launch tests failed must be exported again"
    export = (ROOT / "scripts" / "export.ps1").read_text(encoding="utf-8")
    assert "Remove-Item -LiteralPath $scratch -Recurse -Force" in export, "each launch test starts from an empty folder"
    assert "There are uncommitted changes" in INSTALLER


def test_inno_setup_is_pinned_checksummed_and_its_signature_checked():
    pin = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))["innosetup"]
    assert re.fullmatch(r"[0-9a-f]{64}", pin["sha256"])
    assert pin["url"].startswith("https://github.com/jrsoftware/issrc/releases/download/")
    assert pin["signer"]
    body = COMMON.split("function Install-InnoSetup", 1)[1].split("\nfunction ", 1)[0]
    assert "Get-VerifiedDownload" in body and "Get-AuthenticodeSignature" in body and "'Valid'" in body
    assert "/PORTABLE=1" in body and "/CURRENTUSER" in body


def test_signing_never_takes_a_password_on_the_command_line():
    params = SIGN.split("param(", 1)[1].split(")\n", 1)[0] if "param(" in SIGN else ""
    assert "Password" not in params and "password" not in params
    assert "KILN_SIGN_PFX_PASSWORD" in SIGN
    assert "'1.3.6.1.5.5.7.3.3'" in SIGN, "only code-signing certificates are accepted"
    assert "HashAlgorithm = 'SHA256'" in SIGN


def test_signing_is_optional_and_untrusted_certificates_need_an_explicit_switch():
    assert "[switch]$AllowUntrusted" in SIGN
    assert re.search(r"if \(\$AllowUntrusted -and \$signedByThis", SIGN)
    assert "#ifdef Sign" in ISS and "SignedUninstaller=yes" in ISS
