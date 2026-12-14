# mcp-call

A command-line tool for **debugging deployed MCP servers**. It caches a
server's tool schemas into a local spec file, then lets you list tools and
invoke them from the shell — without needing a full MCP client. Handy for
inspecting a running server and poking at individual tools.

## Installation

Recommended via [uv](https://docs.astral.sh/uv/):

```bash
# Install as a global CLI command
uv tool install mcp-call

# Or run it without installing
uvx mcp-call --help
```

With pip:

```bash
pip install mcp-call
```

## Usage

### 1. Generate a spec (connect to the target MCP server, cache tool schemas)

```bash
mcp-call generate-spec --url http://localhost:8080/mcp --spec ./spec.json
```

Connects over the Streamable HTTP transport, fetches every tool the server
exposes along with its `inputSchema`, and writes them to a spec file.

### 2. List tools (reads the cached spec, no network required)

```bash
mcp-call list --spec ./spec.json
```

### 3. Call a tool

Tool arguments are turned into command-line options based on the JSON schema in
the spec:

```bash
mcp-call --spec ./spec.json call diagnose
mcp-call --spec ./spec.json call get_info --url "https://www.youtube.com/watch?v=..."
```

`mcp-call call --help` lists all tools in the current spec along with their
arguments.

## Configuration

Options and environment variables are interchangeable; flags take precedence:

| Environment variable | Flag   | Description            |
| -------------------- | ------ | ---------------------- |
| `MCP_CALL_URL`       | `--url`  | MCP server URL       |
| `MCP_CALL_SPEC`      | `--spec` | Spec file path       |

## Commands

| Command          | Description                                                          |
| ---------------- | ------------------------------------------------------------------- |
| `generate-spec`  | Fetch tool schemas from an MCP server and save them to a spec file |
| `list`           | List the tools in a cached spec                                     |
| `call <tool>`    | Call a tool                                                          |

## Requirements

- Python >= 3.11
- [mcp](https://pypi.org/project/mcp/) >= 2.1 (uses its high-level `Client` API)

## License

[MIT](LICENSE)
