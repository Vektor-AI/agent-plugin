"""Build the ZIP to upload to the OpenAI plugin directory from the committed plugin.

The archive holds the committed plugin.json, the skills and the icon at its root,
plus an mcp.json generated for the MCP URL given on the command line. A review file
adds the directory's review test cases to the archive's plugin.json, with release
notes from this version's changelog entry. Nothing is read from uncommitted files,
and the same commit, URL and review file give the same bytes.
"""

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import unicodedata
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
# Review test cases, from the review metadata reference at
# https://developers.openai.com/plugins/deploy/submission. Initial review needs exactly
# five positive and three negative cases; a negative case also states the expected
# refusal or fallback.
CASE_COUNTS = {"positive": 5, "negative": 3}
CASE_FIELDS = {
    "positive": ("description", "prompt", "tools_triggered", "expected_behavior"),
    "negative": ("description", "prompt", "expected_behavior"),
}
OPTIONAL_CASE_FIELDS = ("tools_triggered",)
CASE_TEXT_LIMIT = 4000
TOOL_NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}")
MAX_REVIEW_BYTES = 1024 * 1024


class BuildError(Exception):
    pass


def git(*args: str) -> bytes:
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, timeout=30, check=False)
    if result.returncode != 0:
        raise BuildError(f"git {' '.join(args)} failed: {result.stderr.decode().strip()}")
    return result.stdout


def mcp_url(value: str) -> str:
    """The URL if it is a plain https endpoint. Errors never repeat it: it may hold a secret."""
    url = urlsplit(value)
    try:
        url.port
    except ValueError as error:
        raise BuildError("The MCP URL must have a valid port") from error
    if url.scheme != "https" or not url.hostname:
        raise BuildError("The MCP URL must be an https URL with a host")
    if any(character.isspace() or not character.isprintable() for character in value):
        raise BuildError("The MCP URL must not contain spaces or control characters")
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


def unique_keys(pairs: list[tuple[str, object]]) -> dict:
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        raise BuildError("The review file repeats a key in one object")
    return dict(pairs)


def read_review(path: Path) -> tuple[dict, str]:
    """The review file's test cases and the sha256 of its bytes.

    Errors name the case and field, never the file's text: the cases are kept private
    until they are uploaded.
    """
    if path.resolve().is_relative_to(ROOT):
        raise BuildError("Keep the review file outside this repository")
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_REVIEW_BYTES + 1)
    except OSError as error:
        raise BuildError(f"Cannot read the review file: {error.strerror}") from error
    if len(data) > MAX_REVIEW_BYTES:
        raise BuildError(f"The review file must be at most {MAX_REVIEW_BYTES} bytes")
    try:
        review = json.loads(data.decode("utf-8"), object_pairs_hook=unique_keys)
    except UnicodeDecodeError as error:
        raise BuildError("The review file must be UTF-8 JSON") from error
    except json.JSONDecodeError as error:
        raise BuildError(f"The review file is not valid JSON: {error.msg}") from error
    except (ValueError, RecursionError) as error:
        raise BuildError("The review file nests too deeply or holds an overlong number") from error
    return check_cases(review), hashlib.sha256(data).hexdigest()


def is_case_text(value, *, one_line: bool) -> bool:
    """Text the archive can carry: non-blank, within the limit and encodable as UTF-8."""
    return check_package.is_text(value, multiline=not one_line, limit=CASE_TEXT_LIMIT) and not any(
        unicodedata.category(character) == "Cs" for character in value
    )


def check_cases(review) -> dict:
    if not isinstance(review, dict) or set(review) != {"test_cases"}:
        raise BuildError('The review file must be an object with only "test_cases"')
    cases = review["test_cases"]
    if not isinstance(cases, dict) or set(cases) != set(CASE_COUNTS):
        raise BuildError('test_cases must hold only the "positive" and "negative" lists')
    prompts = set()
    for kind, count in CASE_COUNTS.items():
        entries = cases[kind]
        if not isinstance(entries, list) or len(entries) != count:
            found = len(entries) if isinstance(entries, list) else "no list"
            raise BuildError(f"The review file needs exactly {count} {kind} cases, found {found}")
        for number, case in enumerate(entries, 1):
            label = f"{kind} case {number}"
            if not isinstance(case, dict):
                raise BuildError(f"{label} must be an object")
            allowed = list(dict.fromkeys((*CASE_FIELDS[kind], *OPTIONAL_CASE_FIELDS)))
            if not set(case) <= set(allowed):
                # The unknown key is not named: it may hold case text.
                raise BuildError(f"{label} may only have the fields {', '.join(allowed)}")
            missing = [field for field in CASE_FIELDS[kind] if field not in case]
            if missing:
                raise BuildError(f"{label} needs {missing[0]}")
            for field, value in case.items():
                one_line = field == "tools_triggered"
                if not is_case_text(value, one_line=one_line):
                    shape = "one line" if one_line else "text"
                    raise BuildError(
                        f"{label} {field} must be non-blank {shape} of at most "
                        f"{CASE_TEXT_LIMIT} characters"
                    )
            if "tools_triggered" in case:
                names = [name.strip() for name in case["tools_triggered"].split(",")]
                if len(set(names)) != len(names) or not all(map(TOOL_NAME.fullmatch, names)):
                    raise BuildError(
                        f"{label} tools_triggered must list distinct tool names separated by commas"
                    )
            prompt = " ".join(unicodedata.normalize("NFKC", case["prompt"]).split()).casefold()
            if prompt in prompts:
                raise BuildError(f"{label} repeats the prompt of an earlier case")
            prompts.add(prompt)
    return cases


def release_notes(version: str) -> str:
    """The body of the committed changelog entry for version."""
    if not committed_files(["CHANGELOG.md"]):
        raise BuildError("Commit CHANGELOG.md before building with a review file")
    try:
        changelog = git("show", "HEAD:CHANGELOG.md").decode("utf-8")
    except UnicodeDecodeError as error:
        raise BuildError("CHANGELOG.md must be UTF-8") from error
    # Read line ends as the package check reads the working copy.
    changelog = changelog.replace("\r\n", "\n").replace("\r", "\n")
    heading = re.search(rf"^## {re.escape(version)}[ \t]*$", changelog, re.MULTILINE)
    if heading is None:
        raise BuildError(f"CHANGELOG.md needs a ## {version} entry for the release notes")
    rest = changelog[heading.end() :]
    following = re.search(r"^## ", rest, re.MULTILINE)
    notes = (rest[: following.start()] if following else rest).strip()
    if not notes:
        raise BuildError(f"The CHANGELOG.md entry for {version} is empty")
    return notes


def with_review(manifest_bytes: bytes, cases: dict, notes: str) -> bytes:
    """plugin.json with the review cases and release notes in the OpenAI extension."""
    manifest = json.loads(manifest_bytes)
    openai = manifest["extensions"]["com.openai"]
    for section, field, value in (
        ("review", "test_cases", cases),
        ("publication", "release_notes", notes),
    ):
        target = openai.setdefault(section, {})
        if not isinstance(target, dict):
            raise BuildError(f"plugin.json {section} must be an object")
        if field in target:
            raise BuildError(f"plugin.json already declares {section}.{field}")
        target[field] = value
    return (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()


def committed_files(paths: list[str]) -> list[str]:
    """Regular files under paths at HEAD, refusing paths whose working copy differs.

    Ignored files count as a difference, because the package checks read the working
    tree and would otherwise accept a link to a file the package leaves out.
    """
    status = ("status", "--porcelain", "-z", "--untracked-files=all", "--ignored=matching")
    changed = git(*status, "--", *paths)
    if changed:
        entry = changed.split(b"\0")[0].decode(errors="backslashreplace")
        if entry.startswith("!! "):
            raise BuildError(f"Remove the ignored file {entry[3:]} before building")
        raise BuildError(f"Commit or discard the change to {entry[3:]} before building")
    files = []
    for entry in filter(None, git("ls-tree", "-r", "-z", "HEAD", "--", *paths).split(b"\0")):
        meta, raw_name = entry.split(b"\t", 1)
        try:
            name = raw_name.decode()
        except UnicodeDecodeError as error:
            shown = raw_name.decode(errors="backslashreplace")
            raise BuildError(f"Rename {shown}: package file names must be UTF-8") from error
        if meta.split(b" ", 1)[0] not in (b"100644", b"100755"):
            raise BuildError(f"{name} must be a regular file in the commit")
        files.append(name)
    return sorted(files)


def package_paths(manifest: dict) -> list[str]:
    openai = manifest["extensions"]["com.openai"]
    interface = openai["interface"]
    declared = {interface["logo"], interface["composerIcon"]}
    if "onboardingSkill" in openai:
        declared.add(openai["onboardingSkill"])
    return ["plugin.json", "skills", *sorted(path.removeprefix("./") for path in declared)]


def build(url: str, cases: dict | None = None) -> tuple[bytes, dict]:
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
    if cases is not None:
        notes = release_notes(manifest["version"])
        members["plugin.json"] = with_review(members["plugin.json"], cases, notes)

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
    parser.add_argument(
        "--review-file",
        type=Path,
        help="JSON review test cases to add to plugin.json, kept outside this repository",
    )
    args = parser.parse_args(argv)
    try:
        url = mcp_url(args.mcp_url)
        cases, review_sha256 = read_review(args.review_file) if args.review_file else (None, None)
        data, summary = build(url, cases)
    except BuildError as error:
        print(error, file=sys.stderr)
        return 1
    output = args.output or ROOT / "dist" / f"vektor-{summary['version']}.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.name + ".partial")
    partial.write_bytes(data)
    os.replace(partial, output)
    review = ", review cases and release notes" if cases is not None else ""
    print(
        f"Built {output}: plugin {summary['version']}, {summary['skills']} skills, "
        f"{summary['files']} files, MCP server {args.mcp_url}{review}"
    )
    print(f"ZIP sha256: {hashlib.sha256(data).hexdigest()}")
    if review_sha256 is not None:
        print(f"Review file sha256: {review_sha256}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
