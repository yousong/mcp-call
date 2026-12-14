"""CLI tool for debugging deployed MCP servers."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mcp import Client


def get_default_spec_path() -> Path | None:
    """Get default spec path from environment variable."""
    spec_env = os.environ.get("MCP_CALL_SPEC")
    return Path(spec_env) if spec_env else None


def get_default_url() -> str | None:
    """Get default URL from environment variable."""
    return os.environ.get("MCP_CALL_URL")


def load_spec(spec_path: Path) -> dict[str, Any]:
    """Load spec from file."""
    if not spec_path.exists():
        print(f"Error: Spec file not found: {spec_path}", file=sys.stderr)
        print(f"Run 'mcp-call generate-spec' first.", file=sys.stderr)
        sys.exit(1)
    return json.loads(spec_path.read_text())


def save_spec(spec_path: Path, data: dict[str, Any]) -> None:
    """Save spec to file."""
    spec_path.parent.mkdir(parents=True, exist_ok=True)
    spec_path.write_text(json.dumps(data, indent=2, ensure_ascii=False))


def json_schema_to_argparse(
    schema: dict[str, Any],
    parser: argparse.ArgumentParser,
) -> None:
    """Convert JSON schema properties to argparse arguments."""
    properties = schema.get("properties", {})
    required = set(schema.get("required", []))

    for prop_name, prop_def in properties.items():
        prop_type = prop_def.get("type", "string")
        description = prop_def.get("description", "")
        is_required = prop_name in required

        arg_name = f"--{prop_name}"

        if prop_type == "boolean":
            parser.add_argument(
                arg_name,
                action="store_true",
                default=False,
                help=description or f"Enable {prop_name}",
            )
        elif prop_type == "integer":
            parser.add_argument(
                arg_name,
                type=int,
                help=description or f"{prop_name} (integer)",
                required=is_required,
            )
        elif prop_type == "number":
            parser.add_argument(
                arg_name,
                type=float,
                help=description or f"{prop_name} (number)",
                required=is_required,
            )
        elif prop_type == "array":
            parser.add_argument(
                arg_name,
                nargs="+",
                help=description or f"{prop_name} (list)",
                required=is_required,
            )
        elif prop_type == "object":
            parser.add_argument(
                arg_name,
                type=json.loads,
                help=f"{description or prop_name} (JSON object)",
                required=is_required,
            )
        else:  # string or default
            parser.add_argument(
                arg_name,
                type=str,
                help=description or f"{prop_name} (string)",
                required=is_required,
            )


# =============================================================================
# generate-spec subcommand
# =============================================================================

def extract_error_message(exc: BaseException) -> str:
    """Extract meaningful error message from exception, including ExceptionGroup."""
    if isinstance(exc, BaseExceptionGroup):
        # Extract the first meaningful error from the group
        for sub_exc in exc.exceptions:
            msg = extract_error_message(sub_exc)
            if msg:
                return msg
    # Get the error message
    if hasattr(exc, '__cause__') and exc.__cause__:
        return str(exc.__cause__)
    return str(exc)


async def cmd_generate_spec(url: str, output: Path) -> None:
    """Connect to MCP server and save tool spec to file."""
    print(f"Connecting to {url}...")

    try:
        async with Client(url) as client:
            # Get server info
            server_info = client.server_info
            tools_result = await client.list_tools()

            spec = {
                "url": url,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "server_info": {
                    "name": server_info.name if server_info else "unknown",
                    "version": server_info.version if server_info else "unknown",
                },
                "tools": [
                    {
                        "name": tool.name,
                        "description": tool.description or "",
                        "input_schema": tool.inputSchema if hasattr(tool, "inputSchema") else tool.input_schema,
                    }
                    for tool in tools_result.tools
                ],
            }

        save_spec(output, spec)
        print(f"Saved spec with {len(spec['tools'])} tools to {output}")
        print(f"\nServer: {spec['server_info']['name']} v{spec['server_info']['version']}")
        print(f"\nTools:")
        for tool in spec["tools"]:
            desc = tool["description"].split("\n")[0] if tool["description"] else ""
            print(f"  {tool['name']}: {desc[:60]}...")
    except Exception as e:
        error_msg = extract_error_message(e)
        print(f"Error connecting to {url}: {error_msg}", file=sys.stderr)
        sys.exit(1)


# =============================================================================
# list subcommand
# =============================================================================

def cmd_list(spec_path: Path) -> None:
    """List tools from cached spec."""
    spec = load_spec(spec_path)

    print(f"Spec: {spec_path}")
    print(f"URL: {spec['url']}")
    print(f"Generated: {spec['generated_at']}")
    print(f"Server: {spec['server_info']['name']} v{spec['server_info']['version']}")
    print(f"\nTools ({len(spec['tools'])}):")

    for tool in spec["tools"]:
        print(f"\n  {tool['name']}")
        if tool["description"]:
            first_line = tool["description"].split("\n")[0]
            print(f"    {first_line}")
        required = tool["input_schema"].get("required", [])
        if required:
            print(f"    Required: {', '.join(required)}")


# =============================================================================
# call subcommand
# =============================================================================

async def cmd_call_tool(
    url: str,
    tool_name: str,
    tool_schema: dict[str, Any],
    args: dict[str, Any],
) -> None:
    """Call a tool on the MCP server."""
    try:
        async with Client(url) as client:
            result = await client.call_tool(tool_name, args)

            if result.is_error:
                print("Error:", file=sys.stderr)
                for content in result.content:
                    if hasattr(content, "text"):
                        print(content.text, file=sys.stderr)
                sys.exit(1)
            else:
                for content in result.content:
                    if hasattr(content, "text"):
                        try:
                            data = json.loads(content.text)
                            print(json.dumps(data, indent=2, ensure_ascii=False))
                        except (json.JSONDecodeError, TypeError):
                            print(content.text)
                    else:
                        print(content)
    except Exception as e:
        error_msg = extract_error_message(e)
        print(f"Error calling {tool_name}: {error_msg}", file=sys.stderr)
        sys.exit(1)


def build_call_parser(spec: dict[str, Any]) -> argparse.ArgumentParser:
    """Build parser for 'call' subcommand with dynamic tool subcommands."""
    parser = argparse.ArgumentParser(
        prog="mcp-call call",
        description="Call a tool on the MCP server",
    )
    parser.add_argument(
        "--url",
        default=None,
        help="Override MCP server URL (default: from spec file)",
    )

    # Add subcommands for each tool
    subparsers = parser.add_subparsers(dest="tool", help="Tool to call")
    subparsers.required = True

    for tool in spec["tools"]:
        desc = tool["description"].split("\n")[0] if tool["description"] else ""
        tool_parser = subparsers.add_parser(
            tool["name"],
            help=desc,
            description=tool["description"],
        )
        json_schema_to_argparse(tool["input_schema"], tool_parser)

    return parser


# =============================================================================
# Main entry point
# =============================================================================

def _find_spec_path(argv: list[str]) -> Path | None:
    """Extract --spec from argv before full parsing, fallback to env var."""
    for i, arg in enumerate(argv):
        if arg == "--spec" and i + 1 < len(argv):
            return Path(argv[i + 1])
        if arg.startswith("--spec="):
            return Path(arg[len("--spec="):])
    return get_default_spec_path()


def main() -> None:
    """Main entry point."""
    # Two-pass parsing: first determine command and spec path,
    # then for 'call', build dynamic parser from spec.

    # Pass 1: find command and spec path
    spec_path = _find_spec_path(sys.argv[1:])

    # Minimal top-level parser (no subcommand details)
    top_parser = argparse.ArgumentParser(
        prog="mcp-call",
        description="CLI tool for debugging MCP servers",
        add_help=False,
    )
    top_parser.add_argument("--spec", type=Path)
    top_args, _ = top_parser.parse_known_args()

    # Use --spec from args if provided, otherwise use the one from env
    if top_args.spec is not None:
        spec_path = top_args.spec

    # Determine command
    command = None
    command_idx = None
    for i, arg in enumerate(sys.argv[1:], 1):
        if arg in ("generate-spec", "list", "call"):
            command = arg
            command_idx = i
            break
        if arg in ("-h", "--help"):
            command = None
            break

    if command is None:
        # Show help
        parser = argparse.ArgumentParser(
            prog="mcp-call",
            description="CLI tool for debugging MCP servers",
        )
        subparsers = parser.add_subparsers(dest="command")
        gen_parser = subparsers.add_parser("generate-spec", help="Fetch tool schemas from MCP server")
        gen_parser.add_argument("--url", help="MCP server URL (or set MCP_CALL_URL)")
        gen_parser.add_argument("--spec", type=Path, help="Output spec file path (or set MCP_CALL_SPEC)")
        subparsers.add_parser("list", help="List tools from cached spec")
        subparsers.add_parser("call", help="Call a tool (use 'call --help' for tools)")
        parser.print_help()
        return

    if command == "generate-spec":
        gen_parser = argparse.ArgumentParser(
            prog="mcp-call generate-spec",
            description="Fetch tool schemas from MCP server and save to file",
        )
        gen_parser.add_argument("--url", help="MCP server URL (or set MCP_CALL_URL)")
        gen_parser.add_argument("--spec", type=Path, help="Output spec file path (or set MCP_CALL_SPEC)")
        gen_args = gen_parser.parse_args(sys.argv[command_idx + 1:])

        # Resolve URL from args or env
        url = gen_args.url or get_default_url()
        if not url:
            print("Error: --url is required (or set MCP_CALL_URL)", file=sys.stderr)
            sys.exit(1)

        # Resolve spec path from args or env
        spec_output = gen_args.spec or get_default_spec_path()
        if not spec_output:
            print("Error: --spec is required (or set MCP_CALL_SPEC)", file=sys.stderr)
            sys.exit(1)

        asyncio.run(cmd_generate_spec(url, spec_output))
        return

    if command == "list":
        if spec_path is None:
            print("Error: --spec is required (or set MCP_CALL_SPEC)", file=sys.stderr)
            sys.exit(1)
        cmd_list(spec_path)
        return

    if command == "call":
        if spec_path is None:
            print("Error: --spec is required (or set MCP_CALL_SPEC)", file=sys.stderr)
            sys.exit(1)
        # Load spec and build dynamic parser
        spec = load_spec(spec_path)

        # Check for bare --help
        call_remaining = sys.argv[command_idx + 1:]
        if not call_remaining or call_remaining == ["--help"] or call_remaining == ["-h"]:
            # Show call help with tool list
            call_parser = build_call_parser(spec)
            call_parser.print_help()
            return

        # Find tool name in args - it's the first arg that matches a tool name
        tool_names = {t["name"] for t in spec["tools"]}
        tool_name = None
        tool_idx = None
        for i, arg in enumerate(call_remaining):
            if arg in tool_names:
                tool_name = arg
                tool_idx = i
                break

        if tool_name is None:
            print("Error: No tool name found", file=sys.stderr)
            print("Available tools:", ", ".join(sorted(tool_names)), file=sys.stderr)
            sys.exit(1)

        # Split args: before tool name is for call command, after is for tool
        call_argv = call_remaining[:tool_idx]
        tool_argv = call_remaining[tool_idx + 1:]

        # Parse call command args
        call_parser = argparse.ArgumentParser(
            prog="mcp-call call",
            description="Call a tool on the MCP server",
        )
        call_parser.add_argument(
            "--url",
            default=None,
            help="Override MCP server URL (default: from spec file)",
        )
        call_args = call_parser.parse_args(call_argv)

        # Find tool info
        tool_info = next(t for t in spec["tools"] if t["name"] == tool_name)

        # Build tool-specific parser and parse tool args
        tool_parser = argparse.ArgumentParser(
            prog=f"mcp-call call {tool_name}",
            description=tool_info["description"],
        )
        json_schema_to_argparse(tool_info["input_schema"], tool_parser)
        tool_args_parsed = tool_parser.parse_args(tool_argv)
        tool_args = {k: v for k, v in vars(tool_args_parsed).items() if v is not None}

        # Determine URL
        url = call_args.url or spec["url"]

        asyncio.run(cmd_call_tool(url, tool_name, tool_info, tool_args))
        return


if __name__ == "__main__":
    main()
