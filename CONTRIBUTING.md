# Contributing

Open a pull request for workflow instructions or package checks. Describe the operator’s task, the evidence the assistant should inspect, and what you checked. Include the assistant and version you tested.

Edit the shared skill in `skills/`. Use language an operator would use when describing the task. Describe a correct outcome and a nearby request or missing-data state that should produce a different result, using synthetic companies and loads. Update both manifests and marketplace entries if the plugin identity changes.

A change to a workflow reaches people who already installed the plugin only with a new version. Raise `version` in both manifests and add a [changelog](CHANGELOG.md) entry, as described in [the release guide](RELEASING.md).

## Check your changes

Install [uv](https://docs.astral.sh/uv/) and Claude Code. Run the checks every pull request must pass:

```sh
PLUGIN_BASE_REF=origin/master make check validate
```

`make check` covers manifest and marketplace consistency, listing details, skill frontmatter, local links, and a higher version when a skill, manifest or the icon changed since `PLUGIN_BASE_REF`. `make validate` runs Claude's plugin directory validator.

No check starts by itself when you open a pull request. A maintainer reads the change, then runs the same two commands on that commit, and the result shows on the pull request as `Check plugin source`. The branch must contain the latest `master`, and each new commit is read and checked again.

Keep customer details, conversation logs, access tokens, raw freight documents, and internal configuration out of issues and pull requests. Use the [private reporting channel](SECURITY.md) for security findings. Package publication and marketplace configuration are maintainer changes.
