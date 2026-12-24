#!/usr/bin/env python3
"""VoidChrome WhoUsingChromePenceresi resources.pak (v5) yaması."""

from __future__ import annotations

import argparse
import gzip
import os
import struct
import sys
from pathlib import Path

DEFAULT_PAK = "/opt/google/chrome/resources.pak"

PATCHES: list[tuple[int, list[tuple[str, str]]]] = [
    (
        23251,
        [
            (
                "onCustomizeButtonClick_(){this.manageProfilesBrowserProxy_.openManageProfileSettingsSubPage(this.profileState.profilePath);this.$.actionMenu.close()}",
                'onCustomizeButtonClick_(){this.$.actionMenu.close();this.dispatchEvent(new CustomEvent("edit-profile-name",{bubbles:true,composed:true}))}',
            ),
            (
                '<profile-card-menu .profileState="${this.profileState}"\n      ?hidden="${isGlicVersion()}">\n  </profile-card-menu>',
                '<profile-card-menu .profileState="${this.profileState}"\n      ?hidden="${isGlicVersion()}"\n      @edit-profile-name="${this.onEditProfileName_}">\n  </profile-card-menu>',
            ),
            (
                "event.target.blur()}}onProfileNameInputBlur_(){if(this.$.nameInput.invalid){this.$.nameInput.value=this.profileState.localProfileName}}",
                "event.target.blur()}}onEditProfileName_(){setTimeout((()=>{this.$.nameInput.focus();this.$.nameInput.inputElement.select()}),0)}onProfileNameInputBlur_(){if(this.$.nameInput.invalid){this.$.nameInput.value=this.profileState.localProfileName}}",
            ),
            (
                "disableAllPickerButtons_(){this.pickerButtonsDisabled_=true;if(this.dragDelegate_){this.dragDelegate_.toggleDrag(false)}}",
                "disableAllPickerButtons_(){this.pickerButtonsDisabled_=false}",
            ),
            (
                'onProfileClick_(){this.fire("disable-all-picker-buttons");this.manageProfilesBrowserProxy_.launchSelectedProfile(this.profileState.profilePath)}',
                "onProfileClick_(){this.manageProfilesBrowserProxy_.launchSelectedProfile(this.profileState.profilePath)}",
            ),
            (
                'onAddProfileClick_(){if(!isProfileCreationAllowed()){return}this.disableAllPickerButtons_();chrome.metricsPrivate.recordUserAction("ProfilePicker_AddClicked")',
                'onAddProfileClick_(){if(!isProfileCreationAllowed()){return}chrome.metricsPrivate.recordUserAction("ProfilePicker_AddClicked")',
            ),
            (
                "if(this.profileCreationInProgress){return}this.profileCreationInProgress=true;",
                "this.profileCreationInProgress=false;",
            ),
            (
                '?disabled="${isGlicVersion()||this.profileState.hasEnterpriseLabel}" required',
                '?disabled="${false}"',
            ),
            (
                '.disabled="${this.pickerButtonsDisabled_}"',
                '.disabled="${false}"',
            ),
            (
                '?disabled="${this.pickerButtonsDisabled_}"',
                '?disabled="${false}"',
            ),
            (
                'if(step===ProfileCreationSteps.LOCAL_PROFILE_CUSTOMIZATION){this.profileCreationInProgress=false;this.initializeNewProfileThemeInfo_().then((()=>this.manageProfilesBrowserProxy_.continueWithoutAccount(this.newProfileThemeInfo.color)));return}',
                'if(step===ProfileCreationSteps.LOCAL_PROFILE_CUSTOMIZATION){this.profileCreationInProgress=false;this.initializeNewProfileThemeInfo_().then((()=>{this.manageProfilesBrowserProxy_.continueWithoutAccount(this.newProfileThemeInfo.color);this.currentRoute_=Routes.MAIN;document.title=this.getDocumentTitle_("mainView");this.$.viewManager.switchView("mainView","fade-in","no-animation")}));return}',
            ),
        ],
    ),
    (
        23253,
        [
            (
                'openManageProfileSettingsSubPage(profilePath){chrome.send("openManageProfileSettingsSubPage",[profilePath])}',
                "openManageProfileSettingsSubPage(profilePath){}",
            ),
            (
                "onSignInClick_(){assert(!this.profileCreationInProgress);this.profileCreationInProgress=true;",
                "onSignInClick_(){this.profileCreationInProgress=false;",
            ),
            (
                '?disabled="${this.profileCreationInProgress}"',
                '?disabled="${false}"',
            ),
            (
                '?disabled="${!this.isProfileStateInitialized_}"',
                '?disabled="${false}"',
            ),
        ],
    ),
    (
        23356,
        [
            (
                '?disabled="${this.isDoneButtonDisabled_()}"',
                '?disabled="${false}"',
            ),
            (
                '?disabled="${this.hasEnterpriseLabel}"',
                '?disabled="${false}"',
            ),
            (
                'required spellcheck="false"',
                'spellcheck="false"',
            ),
        ],
    ),
    (
        23357,
        [
            (
                "isDoneButtonDisabled_(){return!this.profileName_||!this.$.nameInput.validate()}",
                "isDoneButtonDisabled_(){return false}",
            ),
            (
                "onDoneCustomizationClick_(){this.profileCustomizationBrowserProxy_.done(this.profileName_)}",
                'onDoneCustomizationClick_(){this.profileCustomizationBrowserProxy_.done((this.profileName_||"").trim()||loadTimeData.getString("profileName")||"Person")}',
            ),
        ],
    ),
]


def _read_pak(path: Path) -> tuple[bytes, list[tuple[int, bytes]], bytes]:
    raw = path.read_bytes()
    ver = struct.unpack_from("<I", raw, 0)[0]
    if ver != 5:
        raise ValueError(f"Desteklenmeyen pak sürümü {ver}: {path}")
    header_8 = raw[:8]
    rcount, acount = struct.unpack_from("<HH", raw, 8)
    tbl_off = 12
    meta = [struct.unpack_from("<HI", raw, tbl_off + i * 6) for i in range(rcount + 1)]
    alias_off = tbl_off + (rcount + 1) * 6
    alias_bytes = raw[alias_off : alias_off + acount * 4]
    items = [(meta[i][0], raw[meta[i][1] : meta[i + 1][1]]) for i in range(rcount)]
    return header_8, items, alias_bytes


def _write_pak_atomic(path: Path, header_8: bytes, items: list[tuple[int, bytes]], alias_bytes: bytes) -> None:
    rcount = len(items)
    acount = len(alias_bytes) // 4
    cur = 12 + (rcount + 1) * 6 + len(alias_bytes)
    table = bytearray()
    chunks: list[bytes] = []
    for rid, blob in items:
        table += struct.pack("<HI", rid, cur)
        chunks.append(blob)
        cur += len(blob)
    table += struct.pack("<HI", 0, cur)
    out = header_8 + struct.pack("<HH", rcount, acount) + bytes(table) + alias_bytes + b"".join(chunks)
    st = os.stat(path)
    tmp = f"{path}.who.tmp.{os.getpid()}"
    with open(tmp, "wb") as f:
        f.write(out)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, st.st_mode & 0o7777)
    os.chown(tmp, st.st_uid, st.st_gid)
    os.replace(tmp, path)


def run_action(pak_path: Path, action: str) -> int:
    header_8, items, alias_bytes = _read_pak(pak_path)
    patch_map = dict(PATCHES)
    stats = {"applied": 0, "reverted": 0, "already": 0, "original": 0, "mismatch": 0}
    changed = False
    new_items: list[tuple[int, bytes]] = []
    for rid, blob in items:
        rules = patch_map.get(rid)
        if not rules:
            new_items.append((rid, blob))
            continue
        is_gz = blob[:2] == b"\x1f\x8b"
        text = (gzip.decompress(blob) if is_gz else blob).decode("utf-8")
        rid_changed = False
        for old, new in rules:
            co = text.count(old)
            cn = text.count(new)
            if action == "status":
                if cn > 0 and co == 0:
                    stats["already"] += 1
                elif co > 0 and cn == 0:
                    stats["original"] += 1
                else:
                    stats["mismatch"] += 1
            elif action == "apply":
                if co > 0:
                    text = text.replace(old, new)
                    stats["applied"] += 1
                    rid_changed = True
                elif cn > 0:
                    stats["already"] += 1
                else:
                    stats["mismatch"] += 1
                    print(f"[UYUSMAZLIK] RID {rid}: {old[:64]!r}", file=sys.stderr)
            elif action == "revert":
                if cn > 0:
                    text = text.replace(new, old)
                    stats["reverted"] += 1
                    rid_changed = True
                elif co > 0:
                    stats["already"] += 1
                else:
                    stats["mismatch"] += 1
        if rid_changed:
            raw_new = text.encode("utf-8")
            blob = gzip.compress(raw_new, compresslevel=9, mtime=0) if is_gz else raw_new
            changed = True
        new_items.append((rid, blob))
    if changed and action in ("apply", "revert"):
        _write_pak_atomic(pak_path, header_8, new_items, alias_bytes)
    print(f"[PAK] {pak_path}: {stats}")
    return 1 if stats["mismatch"] > 0 else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="VoidChrome WhoUsingChromePenceresi resources.pak yamacısı")
    ap.add_argument("action", choices=["status", "apply", "revert"])
    ap.add_argument("--pak", default=DEFAULT_PAK)
    args = ap.parse_args()
    return run_action(Path(args.pak), args.action)


if __name__ == "__main__":
    raise SystemExit(main())
