import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def package_script():
    spec = importlib.util.spec_from_file_location(
        "check_package", ROOT / "scripts" / "check_package.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PackageCheckTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.preview = Path(temp.name)
        for directory in (".agents", ".claude-plugin", "skills", "schemas", "scripts"):
            shutil.copytree(ROOT / directory, self.preview / directory)
        for document in (
            "plugin.json",
            "README.md",
            "CONTRIBUTING.md",
            "SECURITY.md",
            "CHANGELOG.md",
            "RELEASING.md",
            "LICENSE",
        ):
            shutil.copyfile(ROOT / document, self.preview / document)

    def check_package(self, base=None):
        env = {key: value for key, value in os.environ.items() if key != "PLUGIN_BASE_REF"}
        if base:
            env["PLUGIN_BASE_REF"] = base
        return subprocess.run(
            [sys.executable, "scripts/check_package.py"],
            cwd=self.preview,
            capture_output=True,
            text=True,
            timeout=30,
            env=env,
        )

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

    def snapshot(self):
        """Record the copied package as a base commit without running commit hooks."""
        if not (self.preview / ".git").exists():
            self.git("init", "--quiet")
        self.git("add", "--all")
        return self.git("commit-tree", self.git("write-tree"), "-m", "base")

    def edit_skill(self, name="dispatch-exceptions"):
        skill = self.preview / f"skills/{name}/SKILL.md"
        skill.write_text(skill.read_text(encoding="utf-8") + "\nCheck the stop.\n", "utf-8")

    def set_version(self, version):
        for manifest in ("plugin.json", ".claude-plugin/plugin.json"):
            self.edit_json(manifest, lambda value: value.update(version=version))
        with (self.preview / "CHANGELOG.md").open("a", encoding="utf-8") as changelog:
            changelog.write(f"\n## {version}\n\n- Test release.\n")

    def edit_json(self, relative_path, edit):
        path = self.preview / relative_path
        value = json.loads(path.read_text(encoding="utf-8"))
        edit(value)
        path.write_text(json.dumps(value), encoding="utf-8")

    def test_valid_shared_package(self):
        result = self.check_package()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Validated manifests, marketplaces", result.stdout)

    def test_disagreeing_manifest_versions(self):
        self.edit_json("plugin.json", lambda manifest: manifest.update(version="9.9.0"))
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Manifests disagree on version", result.stderr)

    def test_invalid_portable_manifest(self):
        self.edit_json("plugin.json", lambda manifest: manifest.update(version=1))
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("plugin.json: 1 is not of type", result.stderr)

    def test_marketplace_entry_points_elsewhere(self):
        self.edit_json(
            ".agents/plugins/marketplace.json",
            lambda marketplace: marketplace["plugins"][0]["source"].update(path="../"),
        )
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "marketplace entry must point to this plugin's repository root", result.stderr
        )

    def test_invalid_codex_marketplace_policy(self):
        self.edit_json(
            ".agents/plugins/marketplace.json",
            lambda marketplace: marketplace["plugins"][0]["policy"].update(
                authentication="ON_INSTALL_TYPO"
            ),
        )
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("with ON_INSTALL authentication", result.stderr)

    def test_missing_claude_marketplace_owner(self):
        self.edit_json(
            ".claude-plugin/marketplace.json", lambda marketplace: marketplace.pop("owner")
        )
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("expected Vektor TMS as marketplace owner", result.stderr)

    def test_modified_vendored_schema(self):
        self.edit_json("schemas/plugin.schema.json", lambda schema: schema.pop("required"))
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("schema differs from the pinned upstream revision", result.stderr)

    def test_missing_readme_link(self):
        with (self.preview / "README.md").open("a", encoding="utf-8") as readme:
            readme.write("\n[Invalid](missing.md)\n")
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing or out-of-scope reference missing.md in README.md", result.stderr)

    def test_duplicate_skill_frontmatter(self):
        skill = self.preview / "skills/dispatch-exceptions/SKILL.md"
        original = skill.read_text(encoding="utf-8")
        skill.write_text(original.replace("---\n", "---\nname: duplicate\n", 1), encoding="utf-8")
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("invalid or duplicate key 'name'", result.stderr)

    def test_missing_skill_reference(self):
        (self.preview / "skills/dispatch-exceptions/references/shift-handoff.md").unlink()
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "Missing or out-of-scope reference references/shift-handoff.md", result.stderr
        )

    def test_missing_listing_url(self):
        self.edit_json(".claude-plugin/plugin.json", lambda manifest: manifest.pop("supportUrl"))
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("supportUrl must be an https URL", result.stderr)

    def test_icon_must_be_png(self):
        (self.preview / ".claude-plugin/icon.png").write_bytes(b"not an image")
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must be a PNG image", result.stderr)

    def test_disagreeing_keywords(self):
        self.edit_json("plugin.json", lambda manifest: manifest["keywords"].append("extra"))
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Manifests disagree on keywords", result.stderr)

    def test_disagreeing_codex_privacy_link(self):
        self.edit_json(
            "plugin.json",
            lambda manifest: manifest["extensions"]["com.openai"]["interface"].update(
                privacyPolicyURL="https://example.com/privacy"
            ),
        )
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("disagree on the privacy policy or terms URL", result.stderr)

    def test_unsupported_skill_frontmatter_key(self):
        skill = self.preview / "skills/analytics/SKILL.md"
        original = skill.read_text(encoding="utf-8")
        skill.write_text(original.replace("---\n", "---\nargument-hint: week\n", 1), "utf-8")
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unsupported frontmatter key argument-hint in analytics", result.stderr)

    def test_angle_brackets_in_description(self):
        skill = self.preview / "skills/analytics/SKILL.md"
        original = skill.read_text(encoding="utf-8")
        skill.write_text(original.replace("description: ", "description: <b>Bold</b> ", 1), "utf-8")
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Angle brackets in the description for analytics", result.stderr)

    def test_reference_links_another_file(self):
        reference = self.preview / "skills/dispatch-exceptions/references/shift-handoff.md"
        with reference.open("a", encoding="utf-8") as handle:
            handle.write("\nSee [the skill](../SKILL.md).\n")
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Reference files must not link to other files", result.stderr)

    def test_changelog_needs_current_version(self):
        changelog = self.preview / "CHANGELOG.md"
        version = json.loads((self.preview / "plugin.json").read_text(encoding="utf-8"))["version"]
        changelog.write_text(
            changelog.read_text(encoding="utf-8").replace(f"## {version}", "## Unreleased"),
            "utf-8",
        )
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"CHANGELOG.md needs a ## {version} entry", result.stderr)

    def test_release_requires_a_new_version(self):
        base = self.snapshot()
        self.edit_skill()
        result = self.check_package(base)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "Raise the plugin version: skills/dispatch-exceptions/SKILL.md", result.stderr
        )

    def test_release_with_a_new_version(self):
        base = self.snapshot()
        self.edit_skill()
        self.set_version("9.0.0")
        result = self.check_package(base)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("-> 9.0.0", result.stdout)

    def test_release_compares_the_target_branch_tip(self):
        # Another change already released 9.0.0 on the target branch. A branch that
        # also chose 9.0.0 for its own workflow change must raise the version again.
        self.set_version("9.0.0")
        tip = self.snapshot()
        self.edit_skill()
        result = self.check_package(tip)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("version 9.0.0 is not above 9.0.0", result.stderr)

    def test_documentation_change_needs_no_new_version(self):
        base = self.snapshot()
        with (self.preview / "README.md").open("a", encoding="utf-8") as readme:
            readme.write("\nMore help.\n")
        result = self.check_package(base)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no shipped changes", result.stdout)

    def replace_in(self, relative_path, old, new):
        path = self.preview / relative_path
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), "utf-8")

    def test_missing_compatibility(self):
        skill = "skills/analytics/SKILL.md"
        text = (self.preview / skill).read_text(encoding="utf-8")
        line = next(item for item in text.splitlines() if item.startswith("compatibility:"))
        self.replace_in(skill, line + "\n", "")
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid compatibility for analytics", result.stderr)

    def test_long_compatibility(self):
        self.replace_in(
            "skills/analytics/SKILL.md", "compatibility: ", "compatibility: " + "x" * 500
        )
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid compatibility for analytics", result.stderr)

    def test_company_check_drift(self):
        self.replace_in(
            "skills/document-readiness/SKILL.md",
            "- **Company first.** ",
            "- **Company first.** Ask the user. ",
        )
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Company first paragraphs differ between skills", result.stderr)

    def test_manifest_change_needs_a_new_version(self):
        base = self.snapshot()
        for manifest in ("plugin.json", ".claude-plugin/plugin.json"):
            self.edit_json(
                manifest,
                lambda value: value.update(description=value["description"] + " Changed."),
            )
        result = self.check_package(base)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Raise the plugin version: .claude-plugin/plugin.json changed", result.stderr)

    def test_file_moved_out_of_a_skill_needs_a_new_version(self):
        (self.preview / "skills/analytics/notes.md").write_text("Notes.\n", "utf-8")
        base = self.snapshot()
        shutil.move(self.preview / "skills/analytics/notes.md", self.preview / "notes.md")
        result = self.check_package(base)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Raise the plugin version: skills/analytics/notes.md changed", result.stderr)

    def test_added_file_with_a_non_ascii_name_needs_a_new_version(self):
        base = self.snapshot()
        (self.preview / "skills/analytics/caf\u00e9.md").write_text("Notes.\n", "utf-8")
        result = self.check_package(base)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "Raise the plugin version: skills/analytics/caf\u00e9.md changed", result.stderr
        )

    def test_changelog_heading_must_match_exactly(self):
        changelog = self.preview / "CHANGELOG.md"
        version = json.loads((self.preview / "plugin.json").read_text(encoding="utf-8"))["version"]
        changelog.write_text(
            changelog.read_text(encoding="utf-8").replace(f"## {version}", f"## {version}-rc.1"),
            "utf-8",
        )
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"CHANGELOG.md needs a ## {version} entry", result.stderr)

    def test_moved_icon_change_needs_a_new_version(self):
        (self.preview / "assets").mkdir()
        shutil.move(self.preview / ".claude-plugin/icon.png", self.preview / "assets/icon.png")
        self.edit_json(
            ".claude-plugin/plugin.json", lambda value: value.update(icon="./assets/icon.png")
        )
        self.edit_json(
            "plugin.json",
            lambda value: value["extensions"]["com.openai"]["interface"].update(
                logo="./assets/icon.png", composerIcon="./assets/icon.png"
            ),
        )
        self.assertEqual(self.check_package().returncode, 0)
        base = self.snapshot()
        with (self.preview / "assets/icon.png").open("ab") as icon:
            icon.write(b"\0")
        result = self.check_package(base)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Raise the plugin version: assets/icon.png changed", result.stderr)

    def test_compatibility_must_be_text(self):
        skill = "skills/analytics/SKILL.md"
        text = (self.preview / skill).read_text(encoding="utf-8")
        line = next(item for item in text.splitlines() if item.startswith("compatibility:"))
        self.replace_in(skill, line, "compatibility: [a, b]")
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid compatibility for analytics", result.stderr)

    def test_metadata_values_must_be_text(self):
        skill = self.preview / "skills/analytics/SKILL.md"
        original = skill.read_text(encoding="utf-8")
        skill.write_text(original.replace("---\n", "---\nmetadata:\n  owner: [a]\n", 1), "utf-8")
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid metadata for analytics", result.stderr)

    def test_reference_style_link_between_reference_files(self):
        reference = self.preview / "skills/dispatch-exceptions/references/shift-handoff.md"
        with reference.open("a", encoding="utf-8") as handle:
            handle.write("\nSee [the skill][skill].\n\n[skill]: ../SKILL.md\n")
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Reference files must not link to other files", result.stderr)

    def test_reference_definition_on_the_next_line(self):
        reference = self.preview / "skills/dispatch-exceptions/references/shift-handoff.md"
        with reference.open("a", encoding="utf-8") as handle:
            handle.write("\nSee [the skill][skill].\n\n[skill]:\n  ../SKILL.md\n")
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Reference files must not link to other files", result.stderr)

    def test_composer_icon_must_use_the_plugin_icon(self):
        self.edit_json(
            "plugin.json",
            lambda value: value["extensions"]["com.openai"]["interface"].update(
                composerIcon="./assets/missing.png"
            ),
        )
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("The Codex logo and composerIcon must use the plugin icon", result.stderr)

    def test_every_company_check_is_listed(self):
        script = package_script()
        with_check = {
            path.parent.name
            for path in (ROOT / "skills").glob("*/SKILL.md")
            if any(
                line.startswith(script.COMPANY_CHECK)
                for line in path.read_text(encoding="utf-8").splitlines()
            )
        }
        self.assertEqual(with_check, set(script.COMPANY_CHECK_SKILLS))

    def test_finance_reviews_check_the_company(self):
        script = package_script()
        for skill in (
            "carrier-payable-review",
            "staff-settlement-review",
            "truck-settlement-review",
        ):
            with self.subTest(skill=skill):
                self.assertIn(skill, script.COMPANY_CHECK_SKILLS)

    def test_missing_company_check(self):
        script = package_script()
        for skill in script.COMPANY_CHECK_SKILLS:
            with self.subTest(skill=skill):
                path = self.preview / "skills" / skill / "SKILL.md"
                text = path.read_text(encoding="utf-8")
                line = next(
                    item for item in text.splitlines() if item.startswith(script.COMPANY_CHECK)
                )
                path.write_text(text.replace(line + "\n", "", 1), "utf-8")
                try:
                    result = self.check_package()
                finally:
                    path.write_text(text, "utf-8")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"Missing the company check in {skill}", result.stderr)

    def edit_openai(self, edit):
        self.edit_json("plugin.json", lambda value: edit(value["extensions"]["com.openai"]))

    def assert_check_fails(self, message):
        result = self.check_package()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)

    def test_openai_short_description_limit(self):
        self.edit_openai(lambda openai: openai["interface"].update(shortDescription="x" * 31))
        self.assert_check_fails("OpenAI shortDescription must be one line of at most 30")

    def test_openai_developer_name_one_line(self):
        self.edit_openai(lambda openai: openai["interface"].update(developerName="Vektor\nTMS"))
        self.assert_check_fails("OpenAI developerName must be one line of at most 80")

    def test_openai_unknown_category(self):
        self.edit_openai(lambda openai: openai["interface"].update(category="Logistics"))
        self.assert_check_fails("OpenAI category must be one of")

    def test_openai_missing_support_url(self):
        self.edit_openai(lambda openai: openai["interface"].pop("supportURL"))
        self.assert_check_fails("OpenAI supportURL must be an https URL")

    def test_openai_support_url_disagrees(self):
        self.edit_openai(
            lambda openai: openai["interface"].update(supportURL="https://example.com/help")
        )
        self.assert_check_fails("Manifests disagree on the support or website URL")

    def test_openai_prompts_must_differ(self):
        def duplicate(openai):
            prompts = openai["interface"]["defaultPrompt"]
            prompts[1] = "  " + prompts[0].replace(" ", "  ")

        self.edit_openai(duplicate)
        self.assert_check_fails("OpenAI defaultPrompt entries must differ")

    def test_openai_prompt_mention(self):
        def mention(openai):
            openai["interface"]["defaultPrompt"][0] = "Ask @vektor for loads"

        self.edit_openai(mention)
        self.assert_check_fails("OpenAI defaultPrompt must be at most 3 lines")

    def test_openai_at_most_three_prompts(self):
        self.edit_openai(lambda openai: openai["interface"]["defaultPrompt"].append("List loads"))
        self.assert_check_fails("OpenAI defaultPrompt must be at most 3 lines")

    def test_openai_onboarding_skill_must_exist(self):
        for value in ("./skills/missing/SKILL.md", "./skills/setup", "skills/setup/SKILL.md", 5):
            with self.subTest(value=value):
                self.edit_openai(lambda openai, value=value: openai.update(onboardingSkill=value))
                self.assert_check_fails("OpenAI onboardingSkill must be ./skills/<name>/SKILL.md")

    def set_descriptions(self, edit):
        for manifest in ("plugin.json", ".claude-plugin/plugin.json"):
            self.edit_json(
                manifest, lambda value: value.update(description=edit(value["description"]))
            )

    def set_long_description(self, edit):
        def update(openai):
            interface = openai["interface"]
            interface["longDescription"] = edit(interface["longDescription"])

        self.edit_openai(update)

    def test_description_must_not_name_an_access_level(self):
        self.set_descriptions(lambda description: "Read-only " + description)
        self.assert_check_fails("description must not name an access level")

    def test_description_must_say_vektor_permissions_bound_the_access(self):
        self.set_descriptions(
            lambda description: description.replace(
                ", and your Vektor permissions decide which records and actions it can reach", ""
            )
        )
        self.assert_check_fails("description must say: The consent screen in Vektor")

    def test_description_must_say_how_to_disconnect(self):
        self.set_descriptions(
            lambda description: description.replace(
                " Select Disconnect there to remove the connection.", ""
            )
        )
        self.assert_check_fails("description must say: Select Disconnect there")

    def test_openai_short_description_must_not_name_an_access_level(self):
        for text in ("Read only workflows", "Read/write freight workflows"):
            with self.subTest(text=text):
                self.edit_openai(
                    lambda openai, text=text: openai["interface"].update(shortDescription=text)
                )
                self.assert_check_fails("OpenAI shortDescription must not name an access level")

    def test_openai_long_description_must_not_name_an_access_level(self):
        manifest = json.loads((self.preview / "plugin.json").read_text(encoding="utf-8"))
        original = manifest["extensions"]["com.openai"]["interface"]["longDescription"]
        for claim in (
            "New connections get full access.",
            "New connections have write access.",
            "New connections have write\naccess.",
            "New connections are read\u00a0only.",
            "New connections are read\n  only.",
            "New connections are read - write.",
        ):
            with self.subTest(claim=claim):
                self.set_long_description(lambda _, claim=claim: f"{original} {claim}")
                self.assert_check_fails("OpenAI longDescription must not name an access level")

    def test_openai_capability_must_not_name_an_access_level(self):
        for capability in ("Full access", "Write access", "Read/write records"):
            with self.subTest(capability=capability):
                self.edit_openai(
                    lambda openai, capability=capability: openai["interface"].update(
                        capabilities=[capability]
                    )
                )
                self.assert_check_fails("OpenAI capabilities[0] must not name an access level")

    def test_openai_capability_must_name_a_task(self):
        for capability in ("Read", "write", "Read/Write", "READ-ONLY"):
            with self.subTest(capability=capability):
                self.edit_openai(
                    lambda openai, capability=capability: openai["interface"].update(
                        capabilities=["Check freight paperwork", capability]
                    )
                )
                self.assert_check_fails("OpenAI capabilities[1] must name a task")

    def test_openai_long_description_must_say_where_to_change_access(self):
        self.set_long_description(
            lambda description: description.replace("Settings > MCP", "MCP settings")
        )
        self.assert_check_fails("OpenAI longDescription must say: To change that access later")

    def test_openai_long_description_must_say_vektor_permissions_bound_the_access(self):
        self.set_long_description(
            lambda description: description.replace(
                ", and your Vektor permissions decide which records and actions it can reach", ""
            )
        )
        self.assert_check_fails("OpenAI longDescription must say: The consent screen in Vektor")

    def test_icon_must_be_square(self):
        icon = self.preview / ".claude-plugin/icon.png"
        header = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR"
        icon.write_bytes(header + (64).to_bytes(4, "big") + (32).to_bytes(4, "big") + b"\x08")
        self.assert_check_fails("must be square, from 48 to 4096 pixels, not 64x32")


if __name__ == "__main__":
    unittest.main()
