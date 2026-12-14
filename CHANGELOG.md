# Changelog

All notable changes to this project are documented here.
This project adheres to [Semantic Versioning](https://semver.org/).

## 0.1.1

Initial release.

`mcp-call` is a command-line tool for debugging deployed MCP servers. It caches
a server's tool schemas into a local spec file, then lets you list tools and
invoke them from the shell — without a full MCP client.

- `mcp-call generate-spec` — connect to a running MCP server over Streamable
  HTTP and cache its tool schemas to a spec file.
- `mcp-call list` — list tools from a cached spec file.
- `mcp-call call <tool> ...` — invoke a tool, with arguments derived from the
  cached JSON schema as `--flag` options.
- Configuration via `MCP_CALL_URL` / `MCP_CALL_SPEC` environment variables or
  `--url` / `--spec` flags.
