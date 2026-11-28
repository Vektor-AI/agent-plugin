# Schemas

These are unmodified Agent Plugins 1.0.0 schemas, available under Apache-2.0 ([upstream licensing](https://github.com/agentplugins/agent-plugins-spec/blob/6395e8906b30e2f333b792bfaa981d790993d56f/LICENSE.md)). They are vendored so local and CI validation use the same schemas offline.

| File | Validates | Pinned upstream | SHA-256 |
| --- | --- | --- | --- |
| `plugin.schema.json` | `plugin.json` | [plugin schema](https://github.com/agentplugins/agent-plugins-spec/blob/6395e8906b30e2f333b792bfaa981d790993d56f/schemas/1.0.0/plugin.schema.json) | `0a4aad95ce337878ad38802ebf0daa3fde76abe3f65400c86bcbb1ec0b3ab883` |
| `mcp.schema.json` | the `mcp.json` that `scripts/build_openai_package.py` writes into the OpenAI upload | [MCP schema](https://github.com/agentplugins/agent-plugins-spec/blob/6395e8906b30e2f333b792bfaa981d790993d56f/schemas/1.0.0/mcp.schema.json) | `6539175bfcdf43085855183e86da40ea94b166547a72b47ae9a0a390516d3acb` |
