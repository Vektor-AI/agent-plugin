"""Build the ZIP to upload to the OpenAI plugin directory from the committed plugin.

The archive holds the committed plugin.json, the skills and the icon at its root,
plus an mcp.json generated for the MCP URL given on the command line. Nothing is
read from uncommitted files, and the same commit and URL give the same bytes.
"""

import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

import check_package
from jsonschema import Draft202012Validator

ROOT = check_package.ROOT
MCP_SCHEMA = "schemas/mcp.schema.json"
MCP_SCHEMA_SHA256 = "6539175bfcdf43085855183e86da40ea94b166547a72b47ae9a0a390516d3acb"
SERVER_NAME = "vektor"
# Shipped paths the OpenAI package cannot carry: it accepts no hooks, and its MCP
# configuration is generated here, never committed.
REFUSED_PATHS = ("hooks", "mcp.json", ".mcp.json")
# A fixed timestamp keeps the archive identical for the same content.
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
MAX_ENTRIES = 5000
MAX_BYTES = 100 * 1024 * 1024
MAX_SEGMENTS = 20


class BuildError(Exception):
    pass


def git(*args: str) -> bytes:
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, timeout=30, check=False)
    if result.returncode != 0:
        raise BuildError(f"git {' '.join(args)} failed: {result.stderr.decode().strip()}")
    return result.stdout


def mcp_url(value: str) -> str:
    url = urlsplit(value)
    if url.scheme != "https" or not url.hostname:
        raise BuildError(f"The MCP URL must be an https URL with a host, not {value!r}")
    if url.username is not None or url.password is not None or url.query or url.fragment:
        raise BuildError("The MCP URL must carry no credentials, query or fragment")
    return value


def mcp_config(url: str) -> bytes:
    schema_bytes = (ROOT / MCP_SCHEMA).read_bytes()
    if hashlib.sha256(schema_bytes).hexdigest() != MCP_SCHEMA_SHA256:
        raise BuildError("Vendored MCP schema differs from the pinned upstream revision")
    schema = json.loads(schema_bytes)
    config = {
        "$schema": schema["$id"],
        "mcpServers": {SERVER_NAME: {"type": "streamable-http", "url": url}},
    }
    error = next(Draft202012Validator(schema).iter_errors(config), None)
    if error is not None:
        raise BuildError(f"mcp.json: {error.message}")
    return (json.dumps(config, indent=2) + "\n").encode()


def committed_files(paths: list[str]) -> list[str]:
    """Tracked files under paths at HEAD, refusing uncommitted changes to them."""
    changed = git("status", "--porcelain", "-z", "--untracked-files=all", "--", *paths)
    if changed:
        first = changed.split(b"\0")[0][3:].decode()
        raise BuildError(f"Commit or discard the change to {first} before building")
    listed = git("ls-tree", "-r", "-z", "--name-only", "HEAD", "--", *paths)
    return sorted(filter(None, listed.decode().split("\0")))


def package_paths(manifest: dict) -> list[str]:
    openai = manifest["extensions"]["com.openai"]
    interface = openai["interface"]
    declared = {interface["logo"], interface["composerIcon"]}
    if "onboardingSkill" in openai:
        declared.add(openai["onboardingSkill"])
    return ["plugin.json", "skills", *sorted(path.removeprefix("./") for path in declared)]


def build(url: str) -> tuple[bytes, dict]:
    manifest = json.loads(git("show", "HEAD:plugin.json"))
    paths = package_paths(manifest)
    # The checks below read the working tree, so every shipped file must match HEAD.
    committed_files([*check_package.SHIPPED_PATHS, *paths])
    refused = committed_files(list(REFUSED_PATHS))
    if refused:
        raise BuildError(f"The OpenAI package cannot carry {refused[0]}")
    check_package.check_manifests()
    skills = check_package.check_skills()
    files = committed_files(paths)
    members = {name: git("show", f"HEAD:{name}") for name in files}
    members["mcp.json"] = mcp_config(url)

    openai = manifest["extensions"]["com.openai"]
    interface = openai["interface"]
    for field, path in (
        ("logo", interface["logo"]),
        ("composerIcon", interface["composerIcon"]),
        ("onboardingSkill", openai.get("onboardingSkill")),
    ):
        if path is not None and path.removeprefix("./") not in members:
            raise BuildError(f"{field} {path} is not in the package")
    if len(members) > MAX_ENTRIES:
        raise BuildError(f"The package has {len(members)} files; the limit is {MAX_ENTRIES}")
    for name in members:
        if len(name.split("/")) > MAX_SEGMENTS or "\\" in name:
            raise BuildError(f"Unsupported archive path {name}")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in sorted(members):
            info = zipfile.ZipInfo(name, date_time=ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, members[name])
    data = buffer.getvalue()
    if len(data) > MAX_BYTES:
        raise BuildError(f"The package is {len(data)} bytes; the limit is {MAX_BYTES}")
    summary = {"version": manifest["version"], "files": len(members), "skills": len(skills)}
    return data, summary


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mcp-url", required=True, help="the listed MCP server URL")
    parser.add_argument("--output", type=Path, help="ZIP path, default dist/vektor-<version>.zip")
    args = parser.parse_args(argv)
    try:
        data, summary = build(mcp_url(args.mcp_url))
    except BuildError as error:
        print(error, file=sys.stderr)
        return 1
    output = args.output or ROOT / "dist" / f"vektor-{summary['version']}.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.name + ".partial")
    partial.write_bytes(data)
    os.replace(partial, output)
    print(
        f"Built {output}: plugin {summary['version']}, {summary['skills']} skills, "
        f"{summary['files']} files, MCP server {args.mcp_url}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
