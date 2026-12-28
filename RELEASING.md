# Releasing the plugin

People get the plugin from this repository or from a plugin directory that serves its own copy. A merge reaches existing installs only when the version changes.

## Release a change

1. Raise `version` in `.claude-plugin/plugin.json` and `plugin.json` together. Raise the patch version for each release, such as 0.2.0 to 0.2.1. Raise the minor version only for a larger planned release that groups several changes, such as a weekly release.
2. Add a `## <version>` entry to [the changelog](CHANGELOG.md) that says what changes for operators.
3. Run `PLUGIN_BASE_REF=origin/master make check validate`. The check fails when a skill, manifest or the icon changed since the branch you merge into without a higher version.
4. If another release merged after the checks ran, update the branch from `master` and have `Check plugin source` run again on the new commit. It compares with `master` as it was when it ran.
5. Merge. Installs from this repository pick up the new version the next time the assistant updates its plugins.

## Copies served by a directory

A directory listing follows the branch or tag chosen when the plugin was submitted. Check that the listing shows the new version after its review. Installs from a directory update from that copy, not from this repository.

## Check an update

In a clean Claude Code profile, install the previous release. Refresh the marketplace with `claude plugin marketplace update vektor-plugins`, because `claude plugin update` reads the cached marketplace, then run `claude plugin update vektor@vektor-plugins`. Confirm the new version and its workflows with `claude plugin details vektor`.

## Package for the OpenAI plugin directory

The [OpenAI plugin directory](https://developers.openai.com/plugins/deploy/submission) takes a ZIP upload. From the merged release commit, build it with the MCP URL the listing uses:

```sh
uv run --locked python scripts/build_openai_package.py --mcp-url <listed MCP URL>
```

The script writes `dist/vektor-<version>.zip` with `plugin.json`, the skills, the icon and an `mcp.json` generated for that URL. It refuses uncommitted changes to shipped files, so the ZIP matches the commit, and prints the ZIP's sha256. Upload it through **With MCP** on the Plugins page of the OpenAI platform. The first upload must include the MCP server; each later release uploads a new ZIP with a higher version.

To include the review test cases, add `--review-file <path>` with a JSON file kept outside this repository. It holds `test_cases` with exactly five `positive` and three `negative` cases in the fields of OpenAI's review metadata, as in the sample `tests/fixtures/review-cases.json`. The script adds the cases to the ZIP's `plugin.json`, takes the release notes from this version's changelog entry, and prints the review file's sha256.
