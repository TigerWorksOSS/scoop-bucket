"""Verify upstream release assets and generate Scoop manifests from them."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import urllib.request
import zipfile

REPOSITORY = "TigerWorksOSS/whychanged"
API = f"https://api.github.com/repos/{REPOSITORY}/releases"
ASSET = "whychanged-x86_64-pc-windows-msvc.zip"
MANIFEST = Path(__file__).resolve().parents[1] / "bucket" / "whychanged.json"


def fetch(url):
    headers = {"User-Agent": "TigerWorksOSS-scoop-bucket"}
    if url.startswith("https://api.github.com/") and os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GH_TOKEN']}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def version_number(version):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError(f"Unexpected version: {version}")
    return tuple(map(int, version.split(".")))


def previous_windows_release(current):
    current_number = version_number(current)
    previous = None
    page = 1
    while True:
        releases = json.loads(fetch(f"{API}?per_page=100&page={page}"))
        for release in releases:
            tag = release["tag_name"]
            if release["draft"] or release["prerelease"] or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
                continue
            version = version_number(tag[1:])
            assets = {asset["name"] for asset in release["assets"]}
            if version < current_number and {ASSET, f"{ASSET}.sha256"} <= assets:
                if previous is None or version > version_number(previous):
                    previous = tag[1:]
        if len(releases) < 100:
            return previous
        page += 1


def verified_manifest(manifest, tag):
    endpoint = f"{API}/tags/v{tag}" if tag else f"{API}/latest"
    release = json.loads(fetch(endpoint))
    if release["draft"] or release["prerelease"] or not release["tag_name"].startswith("v"):
        raise ValueError("Expected a published stable v-prefixed release")
    version = release["tag_name"][1:]
    version_number(version)
    if tag and version != tag:
        raise ValueError("GitHub returned an unexpected tag")

    url = manifest["autoupdate"]["architecture"]["64bit"]["url"].replace("$version", version)
    assets = {asset["name"]: asset["browser_download_url"] for asset in release["assets"]}
    if assets.get(ASSET) != url or assets.get(f"{ASSET}.sha256") != f"{url}.sha256":
        raise ValueError("Expected Windows ZIP and its matching release checksum")
    checksum = fetch(f"{url}.sha256").decode("ascii").strip()
    match = re.fullmatch(r"([a-fA-F0-9]{64})[ \t]+\*?" + re.escape(ASSET), checksum)
    if not match:
        raise ValueError("Invalid published SHA-256 sidecar")
    archive = fetch(url)
    digest = hashlib.sha256(archive).hexdigest()
    if digest != match[1].lower():
        raise ValueError("Windows ZIP does not match the published SHA-256")
    with zipfile.ZipFile(io.BytesIO(archive)) as package:
        executable = package.read("whychanged.exe")
    pe_offset = int.from_bytes(executable[60:64], "little")
    if executable[:2] != b"MZ" or executable[pe_offset:pe_offset + 6] != b"PE\0\0\x64\x86":
        raise ValueError("Expected a Windows x64 PE executable at the ZIP root")

    manifest["version"] = version
    manifest["architecture"]["64bit"].update(url=url, hash=digest)
    print(f"Verified v{version} Windows x64 ZIP and published SHA-256 {digest}")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["validate", "update", "historical", "previous"])
    parser.add_argument("--version", type=str)
    parser.add_argument("--output", type=Path, default=MANIFEST)
    args = parser.parse_args()
    original = json.loads(MANIFEST.read_text(encoding="utf-8"))
    current = original["version"]
    if args.mode == "previous":
        previous = previous_windows_release(current)
        if previous is not None:
            print(previous)
        return
    if args.mode == "historical":
        if not args.version or not version_number(args.version) < version_number(current):
            parser.error("historical mode requires an older stable --version")
        if args.output.resolve() == MANIFEST:
            parser.error("historical mode requires a separate --output path")
    elif args.version:
        parser.error("--version is only supported in historical mode")

    tag = current if args.mode == "validate" else args.version
    candidate = verified_manifest(json.loads(json.dumps(original)), tag)
    if args.mode == "validate":
        if candidate != original:
            raise ValueError("Manifest does not match the published release")
    elif args.mode == "historical" or version_number(candidate["version"]) > version_number(current):
        args.output.write_text(json.dumps(candidate, indent=4) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
