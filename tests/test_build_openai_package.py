import copy
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = "https://mcp.example.com/listed/mcp"
# A synthetic review file: invented prompts and tool names, outside the built repository.
SAMPLE_REVIEW = ROOT / "tests/fixtures/review-cases.json"


class OpenAIPackageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.preview = Path(temp.name) / "plugin"
        self.output = Path(temp.name) / "out.zip"
        self.review = Path(temp.name) / "review.json"
        self.preview.mkdir()
        for directory in (".agents", ".claude-plugin", "skills", "schemas", "scripts"):
            shutil.copytree(ROOT / directory, self.preview / directory)
        for document in ("plugin.json", "README.md", "CHANGELOG.md", "LICENSE"):
            shutil.copyfile(ROOT / document, self.preview / document)
        self.git("init", "--quiet")
        # Commit files byte for byte, whatever the user's Git configuration or attributes
        # convert: the repository's own attributes take precedence over global ones.
        self.git("config", "core.autocrlf", "false")
        attributes = self.preview / ".git/info/attributes"
        attributes.parent.mkdir(exist_ok=True)
        attributes.write_text("* -text\n", "utf-8")
        self.commit()

    def git(self, *args):
        identity = {
            "GIT_AUTHOR_NAME": "Package test",
            "GIT_AUTHOR_EMAIL": "package-test@example.com",
            "GIT_COMMITTER_NAME": "Package test",
            "GIT_COMMITTER_EMAIL": "package-test@example.com",
        }
        return subprocess.run(
            ["git", *args],
            cwd=self.preview,
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
            env={**os.environ, **identity},
        ).stdout.strip()

    def commit(self):
        """Commit the working tree without running commit hooks."""
        self.git("add", "--all")
        head = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", "HEAD"],
            cwd=self.preview,
            capture_output=True,
            timeout=15,
            check=False,
        )
        parent = ("-p", "HEAD") if head.returncode == 0 else ()
        commit = self.git("commit-tree", self.git("write-tree"), *parent, "-m", "release")
        self.git("update-ref", "HEAD", commit)

    def build(self, *args, env=None):
        return subprocess.run(
            [sys.executable, "scripts/build_openai_package.py", *args],
            cwd=self.preview,
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, **(env or {})},
        )

    def build_ok(self, url=URL):
        result = self.build("--mcp-url", url, "--output", str(self.output))
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.output.read_bytes()

    def assert_refused(self, message, *args, env=None):
        result = self.build(*(args or ("--mcp-url", URL, "--output", str(self.output))), env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertFalse(self.output.exists())
        return result

    def build_with_review(self, review=SAMPLE_REVIEW):
        result = self.build("--mcp-url", URL, "--output", str(self.output), "--review-file", review)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = self.output.read_bytes()
        return data, json.loads(zipfile.ZipFile(io.BytesIO(data)).read("plugin.json")), result

    def test_package_layout(self):
        archive = zipfile.ZipFile(io.BytesIO(self.build_ok()))
        names = archive.namelist()
        skills = sorted(
            str(path.relative_to(self.preview)).replace(os.sep, "/")
            for path in (self.preview / "skills").rglob("*")
            if path.is_file()
        )
        self.assertEqual(
            names, sorted(["plugin.json", "mcp.json", ".claude-plugin/icon.png", *skills])
        )
        self.assertEqual(archive.read("plugin.json"), (self.preview / "plugin.json").read_bytes())
        self.assertEqual(
            json.loads(archive.read("mcp.json")),
            {
                "$schema": "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
                "mcpServers": {"vektor": {"type": "streamable-http", "url": URL}},
            },
        )
        self.assertNotIn(".claude-plugin/plugin.json", names)

    def test_same_commit_gives_same_bytes(self):
        first = self.build_ok()
        self.output.unlink()
        os.utime(self.preview / "plugin.json", (0, 0))
        self.assertEqual(self.build_ok(), first)

    def test_default_output_path(self):
        result = self.build("--mcp-url", URL)
        self.assertEqual(result.returncode, 0, result.stderr)
        version = json.loads((self.preview / "plugin.json").read_text("utf-8"))["version"]
        self.assertTrue((self.preview / f"dist/vektor-{version}.zip").is_file())

    def test_rejects_unsafe_urls(self):
        for url in (
            "http://mcp.example.com/mcp",
            "https:///mcp",
            "https://user:secret@mcp.example.com/mcp",
            "https://mcp.example.com/mcp?token=secret",
            "https://mcp.example.com/mcp#part",
        ):
            with self.subTest(url=url):
                self.assert_refused("The MCP URL must", "--mcp-url", url)

    def test_rejects_malformed_urls_without_repeating_them(self):
        for url in (
            "https://mcp.example.com:bad/mcp",
            "https://mcp.example.com/m cp",
            "https://mcp.example.com/mcp\n",
        ):
            with self.subTest(url=url):
                result = self.build("--mcp-url", url, "--output", str(self.output))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("The MCP URL must", result.stderr)
                self.assertFalse(self.output.exists())
        result = self.build("--mcp-url", "https://mcp.example.com/mcp?token=secret-value")
        self.assertNotIn("secret-value", result.stderr + result.stdout)

    def test_refuses_uncommitted_skill_change(self):
        skill = self.preview / "skills/setup/SKILL.md"
        skill.write_text(skill.read_text("utf-8") + "\nCheck the company.\n", "utf-8")
        self.assert_refused("Commit or discard the change to skills/setup/SKILL.md")

    def test_refuses_untracked_skill_file(self):
        (self.preview / "skills/setup/notes.md").write_text("Draft.\n", "utf-8")
        self.assert_refused("Commit or discard the change to skills/setup/notes.md")

    def test_refuses_ignored_skill_file(self):
        exclude = self.preview / ".git/info/exclude"
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text("local-*.md\n", "utf-8")
        (self.preview / "skills/setup/local-notes.md").write_text("Draft.\n", "utf-8")
        self.assert_refused("Remove the ignored file skills/setup/local-notes.md")

    def test_reports_ignored_file_with_a_non_utf8_name(self):
        exclude = self.preview / ".git/info/exclude"
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text("local-*\n", "utf-8")
        name = os.fsencode(self.preview / "skills/setup") + b"/local-\xff.md"
        try:
            Path(os.fsdecode(name)).write_text("Draft.\n", "utf-8")
        except (OSError, UnicodeError):
            self.skipTest("the file system refuses non-UTF-8 names")
        self.assert_refused("Remove the ignored file skills/setup/local-")

    def test_refuses_symlinked_icon(self):
        icon = self.preview / ".claude-plugin/icon.png"
        shutil.copyfile(icon, self.preview / ".claude-plugin/icon-source.png")
        icon.unlink()
        icon.symlink_to("icon-source.png")
        self.commit()
        self.assert_refused(".claude-plugin/icon.png must be a regular file in the commit")

    def test_refuses_uncommitted_claude_manifest(self):
        path = self.preview / ".claude-plugin/plugin.json"
        manifest = json.loads(path.read_text("utf-8"))
        manifest["description"] = "Changed."
        path.write_text(json.dumps(manifest), "utf-8")
        self.assert_refused("Commit or discard the change to .claude-plugin/plugin.json")

    def test_uses_committed_content_only(self):
        expected = zipfile.ZipFile(io.BytesIO(self.build_ok())).read("plugin.json")
        self.output.unlink()
        (self.preview / "README.md").write_text("Unrelated edit.\n", "utf-8")
        archive = zipfile.ZipFile(io.BytesIO(self.build_ok()))
        self.assertEqual(archive.read("plugin.json"), expected)
        self.assertNotIn("README.md", archive.namelist())

    def test_refuses_committed_mcp_configuration_or_hooks(self):
        for path in ("mcp.json", ".mcp.json", "hooks/hooks.json"):
            with self.subTest(path=path):
                target = self.preview / path
                target.parent.mkdir(exist_ok=True)
                target.write_text("{}\n", "utf-8")
                self.commit()
                self.assert_refused(f"The OpenAI package cannot carry {path}")
                target.unlink()
                self.commit()

    def test_refuses_modified_mcp_schema(self):
        schema = self.preview / "schemas/mcp.schema.json"
        schema.write_text(schema.read_text("utf-8") + "\n", "utf-8")
        self.commit()
        self.assert_refused("Vendored MCP schema differs from the pinned upstream revision")

    def test_refuses_invalid_package(self):
        path = self.preview / "plugin.json"
        manifest = json.loads(path.read_text("utf-8"))
        manifest["extensions"]["com.openai"]["interface"]["shortDescription"] = "x" * 31
        path.write_text(json.dumps(manifest), "utf-8")
        self.commit()
        self.assert_refused("OpenAI shortDescription must be one line of at most 30")

    def sample_review(self):
        return json.loads(SAMPLE_REVIEW.read_text("utf-8"))

    def write_review(self, review):
        self.review.write_text(json.dumps(review), "utf-8")
        return self.review

    def assert_review_refused(self, message, review, env=None):
        path = review if isinstance(review, Path) else self.write_review(review)
        args = ("--mcp-url", URL, "--output", str(self.output), "--review-file", str(path))
        return self.assert_refused(message, *args, env=env)

    def set_changelog(self, text):
        (self.preview / "CHANGELOG.md").write_bytes(text.encode("utf-8"))
        self.commit()

    def version(self):
        return json.loads((self.preview / "plugin.json").read_text("utf-8"))["version"]

    def test_without_review_file_the_package_is_unchanged(self):
        result = self.build("--mcp-url", URL, "--output", str(self.output))
        self.assertEqual(result.returncode, 0, result.stderr)
        data = self.output.read_bytes()
        archive = zipfile.ZipFile(io.BytesIO(data))
        self.assertEqual(archive.read("plugin.json"), (self.preview / "plugin.json").read_bytes())
        openai = json.loads(archive.read("plugin.json"))["extensions"]["com.openai"]
        self.assertNotIn("review", openai)
        self.assertNotIn("publication", openai)
        self.assertIn(f"ZIP sha256: {hashlib.sha256(data).hexdigest()}\n", result.stdout)
        self.assertNotIn("Review file sha256", result.stdout)
        self.assertNotIn("review cases", result.stdout)

    def test_review_file_adds_cases_and_release_notes(self):
        data, packaged, result = self.build_with_review()
        committed = json.loads((self.preview / "plugin.json").read_text("utf-8"))
        changelog = (self.preview / "CHANGELOG.md").read_text("utf-8")
        entry = changelog.split(f"\n## {self.version()}\n", 1)[1].split("\n## ", 1)[0].strip()
        openai = packaged["extensions"]["com.openai"]
        self.assertEqual(openai.pop("review"), self.sample_review())
        self.assertEqual(openai.pop("publication"), {"release_notes": entry})
        self.assertEqual(packaged, committed)
        names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        self.assertEqual(names, zipfile.ZipFile(io.BytesIO(self.build_ok())).namelist())
        review_sha256 = hashlib.sha256(SAMPLE_REVIEW.read_bytes()).hexdigest()
        self.assertIn(f"ZIP sha256: {hashlib.sha256(data).hexdigest()}\n", result.stdout)
        self.assertIn(f"Review file sha256: {review_sha256}\n", result.stdout)

    def test_same_review_file_gives_same_bytes(self):
        first, _, _ = self.build_with_review()
        self.output.unlink()
        self.assertEqual(self.build_with_review()[0], first)

    def test_release_notes_are_the_version_changelog_entry(self):
        version = self.version()
        self.set_changelog(
            "# Changelog\n\nIntro.\n\n"
            f"## {version} \n\n- First change.\n\n### Workflows\n\n- Second change.\n\n"
            "## 0.0.1\n\n- Older change.\n"
        )
        _, packaged, _ = self.build_with_review()
        self.assertEqual(
            packaged["extensions"]["com.openai"]["publication"]["release_notes"],
            "- First change.\n\n### Workflows\n\n- Second change.",
        )
        self.output.unlink()
        self.set_changelog(f"# Changelog\n\n## {version}\n\n- Last entry in the file.\n")
        _, packaged, _ = self.build_with_review()
        self.assertEqual(
            packaged["extensions"]["com.openai"]["publication"]["release_notes"],
            "- Last entry in the file.",
        )
        self.output.unlink()
        self.set_changelog(f"# Changelog\r\n\r\n## {version}\r\n\r\n- One.\r\n- Two.\r\n")
        committed = subprocess.run(
            ["git", "show", "HEAD:CHANGELOG.md"], cwd=self.preview, capture_output=True, check=True
        ).stdout
        self.assertIn(b"- One.\r\n", committed)
        _, packaged, _ = self.build_with_review()
        self.assertEqual(
            packaged["extensions"]["com.openai"]["publication"]["release_notes"], "- One.\n- Two."
        )

    def test_refuses_missing_empty_or_uncommitted_changelog_entry(self):
        version = self.version()
        self.set_changelog("# Changelog\n\n## 0.0.1\n\n- Older change.\n")
        self.assert_review_refused(
            f"CHANGELOG.md needs a ## {version} entry for the release notes", SAMPLE_REVIEW
        )
        self.set_changelog(f"# Changelog\n\n## {version}\n\n## 0.0.1\n\n- Older change.\n")
        self.assert_review_refused(f"The CHANGELOG.md entry for {version} is empty", SAMPLE_REVIEW)
        self.set_changelog(f"# Changelog\n\n## {version}\n\n- Committed change.\n")
        (self.preview / "CHANGELOG.md").write_text(f"## {version}\n\n- Draft.\n", "utf-8")
        self.assert_review_refused("Commit or discard the change to CHANGELOG.md", SAMPLE_REVIEW)

    def test_keeps_other_review_fields_and_refuses_declared_cases(self):
        path = self.preview / "plugin.json"
        manifest = json.loads(path.read_text("utf-8"))
        openai = manifest["extensions"]["com.openai"]
        openai["review"] = {"demo_recording_url": "https://example.com/demo"}
        openai["publication"] = {"countries": ["US"]}
        path.write_text(json.dumps(manifest, indent=2) + "\n", "utf-8")
        self.commit()
        _, packaged, _ = self.build_with_review()
        packaged_openai = packaged["extensions"]["com.openai"]
        self.assertEqual(
            packaged_openai["review"]["demo_recording_url"], "https://example.com/demo"
        )
        self.assertEqual(
            packaged_openai["review"]["test_cases"], self.sample_review()["test_cases"]
        )
        self.assertEqual(packaged_openai["publication"]["countries"], ["US"])
        self.output.unlink()
        for section, field in (("review", "test_cases"), ("publication", "release_notes")):
            with self.subTest(field=field):
                declared = copy.deepcopy(manifest)
                declared["extensions"]["com.openai"][section][field] = "declared"
                path.write_text(json.dumps(declared, indent=2) + "\n", "utf-8")
                self.commit()
                self.assert_review_refused(
                    f"plugin.json already declares {section}.{field}", SAMPLE_REVIEW
                )

    def test_rejects_wrong_case_counts(self):
        sample = self.sample_review()
        for kind, count, expected in (
            ("positive", 4, 5),
            ("positive", 6, 5),
            ("positive", 0, 5),
            ("negative", 2, 3),
            ("negative", 4, 3),
        ):
            with self.subTest(kind=kind, count=count):
                review = copy.deepcopy(sample)
                cases = review["test_cases"][kind]
                review["test_cases"][kind] = [
                    {**cases[index % len(cases)], "prompt": f"Synthetic prompt {index}?"}
                    for index in range(count)
                ]
                self.assert_review_refused(
                    f"The review file needs exactly {expected} {kind} cases, found {count}", review
                )
        review = copy.deepcopy(sample)
        review["test_cases"]["negative"] = {"case": "one"}
        self.assert_review_refused("needs exactly 3 negative cases, found no list", review)

    def test_rejects_malformed_cases(self):
        def change(kind, index, **fields):
            review = copy.deepcopy(self.sample_review())
            case = review["test_cases"][kind][index]
            for field, value in fields.items():
                if value is None:
                    case.pop(field)
                else:
                    case[field] = value
            return review

        sample = self.sample_review()
        positive_prompt = sample["test_cases"]["positive"][0]["prompt"]
        not_an_object = copy.deepcopy(sample)
        not_an_object["test_cases"]["positive"][0] = "A prompt without fields."
        for review, message in (
            (change("positive", 1, prompt=None), "positive case 2 needs prompt"),
            (change("positive", 2, tools_triggered=None), "positive case 3 needs tools_triggered"),
            (
                change("negative", 0, expected_behavior=None),
                "negative case 1 needs expected_behavior",
            ),
            (change("negative", 2, description=None), "negative case 3 needs description"),
            (
                change("positive", 0, expected_tools="example_Loads_Search"),
                "positive case 1 may only have the fields description, prompt, tools_triggered, "
                "expected_behavior",
            ),
            (
                change("negative", 0, file_attachment_urls=["https://example.com/file"]),
                "negative case 1 may only have the fields description, prompt, expected_behavior, "
                "tools_triggered",
            ),
            (
                change("positive", 3, tools_triggered=["example_Loads_Search"]),
                "positive case 4 tools_triggered must be non-blank one line",
            ),
            (
                change("positive", 3, tools_triggered="find the loads"),
                "positive case 4 tools_triggered must list distinct tool names",
            ),
            (
                change("positive", 3, tools_triggered="example_A, example_A"),
                "positive case 4 tools_triggered must list distinct tool names",
            ),
            (
                change("negative", 1, tools_triggered="example_Loads_Search,"),
                "negative case 2 tools_triggered must list distinct tool names",
            ),
            (
                change("positive", 4, expected_behavior="  "),
                "positive case 5 expected_behavior must be non-blank text",
            ),
            (
                change("positive", 0, description="x" * 4001),
                "positive case 1 description must be non-blank text of at most 4000",
            ),
            (
                change("negative", 1, prompt="Tab\tseparated"),
                "negative case 2 prompt must be non-blank text",
            ),
            (
                change("negative", 2, expected_behavior="Unpaired \ud800 surrogate"),
                "negative case 3 expected_behavior must be non-blank text",
            ),
            (
                change("negative", 1, prompt=f"  {positive_prompt.upper()} "),
                "negative case 2 repeats the prompt of an earlier case",
            ),
            (not_an_object, "positive case 1 must be an object"),
            ({**sample, "demo_recording_url": "https://example.com/demo"}, 'only "test_cases"'),
            ([sample], 'only "test_cases"'),
            (
                {"test_cases": {**sample["test_cases"], "extra": []}},
                'test_cases must hold only the "positive" and "negative" lists',
            ),
        ):
            with self.subTest(message=message):
                self.assert_review_refused(message, review)

    def test_rejects_unreadable_review_files(self):
        for content, message in (
            (b"{", "The review file is not valid JSON"),
            (b'{"test_cases": {}, "test_cases": {}}', "The review file repeats a key"),
            (b'{"test_cases": "\xff"}', "The review file must be UTF-8 JSON"),
            (b" " * (1024 * 1024 + 1), "The review file must be at most 1048576 bytes"),
            (b'{"test_cases": ' + b"1" * 5000 + b"}", "holds an overlong number"),
            (b"[" * 200000 + b"]" * 200000, "The review file nests too deeply"),
        ):
            with self.subTest(message=message):
                self.review.write_bytes(content)
                # Python's default limit on integer digits, which an environment can lift.
                limit = {"PYTHONINTMAXSTRDIGITS": "4300"}
                self.assert_review_refused(message, self.review, env=limit)
        self.assert_review_refused(
            "Cannot read the review file: No such file or directory", self.review.with_name("none")
        )

    def test_review_errors_do_not_repeat_case_text(self):
        review = self.sample_review()
        review["test_cases"]["positive"][1]["prompt"] = "Private case text\tthat is malformed"
        result = self.assert_review_refused("positive case 2 prompt", review)
        self.assertNotIn("Private case text", result.stderr + result.stdout)
        review = self.sample_review()
        review["test_cases"]["negative"][0]["Private case text as a key"] = "Private case text"
        result = self.assert_review_refused("negative case 1 may only have the fields", review)
        self.assertNotIn("Private case text", result.stderr + result.stdout)
        self.review.write_text('{"test_cases": "Private case text', "utf-8")
        result = self.assert_review_refused("not valid JSON", self.review)
        self.assertNotIn("Private case text", result.stderr + result.stdout)

    def test_refuses_review_file_inside_the_repository(self):
        inside = self.preview / "review.json"
        shutil.copyfile(SAMPLE_REVIEW, inside)
        self.assert_review_refused("Keep the review file outside this repository", inside)


if __name__ == "__main__":
    unittest.main()
