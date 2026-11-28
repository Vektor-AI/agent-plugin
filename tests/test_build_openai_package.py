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


class OpenAIPackageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.preview = Path(temp.name) / "plugin"
        self.output = Path(temp.name) / "out.zip"
        self.preview.mkdir()
        for directory in (".agents", ".claude-plugin", "skills", "schemas", "scripts"):
            shutil.copytree(ROOT / directory, self.preview / directory)
        for document in ("plugin.json", "README.md", "CHANGELOG.md", "LICENSE"):
            shutil.copyfile(ROOT / document, self.preview / document)
        self.git("init", "--quiet")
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

    def build(self, *args):
        return subprocess.run(
            [sys.executable, "scripts/build_openai_package.py", *args],
            cwd=self.preview,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def build_ok(self, url=URL):
        result = self.build("--mcp-url", url, "--output", str(self.output))
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.output.read_bytes()

    def assert_refused(self, message, *args):
        result = self.build(*(args or ("--mcp-url", URL, "--output", str(self.output))))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertFalse(self.output.exists())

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
        except (OSError, UnicodeEncodeError):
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


if __name__ == "__main__":
    unittest.main()
