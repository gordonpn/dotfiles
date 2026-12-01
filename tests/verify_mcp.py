import argparse
import asyncio
import json
import os
import tomllib
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER_NAME: str = "codebase-memory-mcp"
EXPECTED_MINIMAL_SERVERS: frozenset[str] = frozenset(
    {
        "ai-memory",
        "brave-search",
        "cclsp",
        "codebase-memory-mcp",
        "context7",
        "fetch",
    }
)
EXPECTED_TOOLS: frozenset[str] = frozenset(
    {
        "check_index_coverage",
        "compare_graphs",
        "delete_project",
        "detect_changes",
        "get_architecture",
        "get_code_snippet",
        "get_file_outline",
        "get_graph_schema",
        "index_repository",
        "index_status",
        "ingest_traces",
        "list_projects",
        "manage_adr",
        "query_graph",
        "search_code",
        "search_graph",
        "trace_path",
    }
)


def server_entry(config: object, section_name: str) -> object:
    """Extract server entry from a configuration dictionary section.

    Args:
        config: Configuration dictionary object.
        section_name: Name of the configuration section.

    Returns:
        The server entry object if present, or None.

    Raises:
        AssertionError: If config or the requested section is not a dictionary.
    """
    assert isinstance(config, dict), "Configuration must be an object"
    section: object = config.get(section_name)
    assert isinstance(section, dict), f"Missing {section_name} section"
    return section.get(SERVER_NAME)


def verify_configs(require_minimal: bool = False) -> Path:
    """Validate client configuration files, permissions, and server enablement.

    Args:
        require_minimal: Whether to assert strict adherence to the minimal profile.

    Returns:
        Path to the codebase-memory-mcp executable.

    Raises:
        AssertionError: If configurations, permissions, or server assertions fail.
    """
    home = Path.home()
    xdg_config_home = Path(os.environ.get("XDG_CONFIG_HOME", str(home / ".config")))
    executable = home / ".local/share/codebase-memory-mcp/codebase-memory-mcp"
    agy: object = json.loads((home / ".gemini/config/mcp_config.json").read_text())
    codex: object = tomllib.loads((home / ".codex/config.toml").read_text())
    opencode_path = xdg_config_home / "opencode/opencode.json"
    opencode: object = json.loads(opencode_path.read_text())
    copilot_dir = Path(
        os.environ.get("COPILOT_DIR")
        or os.environ.get("COPILOT_HOME")
        or str(home / ".copilot")
    )
    copilot_path = copilot_dir / "mcp-config.json"
    copilot: object = json.loads(copilot_path.read_text())
    grok_dir = Path(os.environ.get("GROK_HOME") or str(home / ".grok"))
    grok_path = grok_dir / "config.toml"
    grok: object = tomllib.loads(grok_path.read_text())
    expected: dict[str, object] = {"command": str(executable), "args": []}
    expected_opencode: dict[str, object] = {
        "type": "local",
        "command": [str(executable)],
        "enabled": True,
    }
    expected_copilot: dict[str, object] = {
        "type": "local",
        "command": str(executable),
        "args": [],
        "tools": ["*"],
    }

    assert server_entry(agy, "mcpServers") == expected
    assert server_entry(codex, "mcp_servers") == expected
    assert server_entry(opencode, "mcp") == expected_opencode
    assert server_entry(copilot, "mcpServers") == expected_copilot
    assert server_entry(grok, "mcp_servers") == expected

    # Verify codebase-memory-mcp is present and enabled in Codex and Grok
    assert isinstance(codex, dict)
    codex_servers: object = codex.get("mcp_servers")
    assert isinstance(codex_servers, dict)
    cbm = codex_servers.get(SERVER_NAME)
    assert isinstance(cbm, dict) and cbm.get("enabled", True), f"{SERVER_NAME} must be enabled in Codex"

    assert isinstance(grok, dict)
    grok_servers: object = grok.get("mcp_servers")
    assert isinstance(grok_servers, dict)
    cbm_grok = grok_servers.get(SERVER_NAME)
    assert isinstance(cbm_grok, dict) and cbm_grok.get("enabled", True), f"{SERVER_NAME} must be enabled in Grok"

    assert isinstance(opencode, dict)
    opencode_servers: object = opencode.get("mcp")
    assert isinstance(opencode_servers, dict)

    assert isinstance(copilot, dict)
    copilot_servers: object = copilot.get("mcpServers")
    assert isinstance(copilot_servers, dict)

    # Verify minimal profile expectations when explicitly requested
    if require_minimal:
        enabled_codex: set[str] = {
            name
            for name, entry in codex_servers.items()
            if isinstance(entry, dict) and entry.get("enabled", True)
        }
        managed_enabled: frozenset[str] = frozenset(enabled_codex - {"node_repl"})
        assert managed_enabled == EXPECTED_MINIMAL_SERVERS, (
            f"Minimal profile mismatch. Missing: {sorted(EXPECTED_MINIMAL_SERVERS - managed_enabled)}, "
            f"Unexpected: {sorted(managed_enabled - EXPECTED_MINIMAL_SERVERS)}"
        )

        enabled_opencode: frozenset[str] = frozenset(
            name
            for name, entry in opencode_servers.items()
            if isinstance(entry, dict) and entry.get("enabled", True)
        )
        assert enabled_opencode == EXPECTED_MINIMAL_SERVERS, (
            f"OpenCode minimal profile mismatch. Missing: {sorted(EXPECTED_MINIMAL_SERVERS - enabled_opencode)}, "
            f"Unexpected: {sorted(enabled_opencode - EXPECTED_MINIMAL_SERVERS)}"
        )

        enabled_copilot: frozenset[str] = frozenset(
            name
            for name, entry in copilot_servers.items()
            if isinstance(entry, dict) and not entry.get("disabled", False)
        )
        assert not any(
            isinstance(entry, dict) and entry.get("disabled", False)
            for entry in copilot_servers.values()
        ), "Copilot config must omit disabled managed entries instead of setting disabled=true"
        assert enabled_copilot == EXPECTED_MINIMAL_SERVERS, (
            f"Copilot minimal profile mismatch. Missing: {sorted(EXPECTED_MINIMAL_SERVERS - enabled_copilot)}, "
            f"Unexpected: {sorted(enabled_copilot - EXPECTED_MINIMAL_SERVERS)}"
        )

        enabled_grok: frozenset[str] = frozenset(
            name
            for name, entry in grok_servers.items()
            if isinstance(entry, dict) and entry.get("enabled", True)
        )
        assert enabled_grok == EXPECTED_MINIMAL_SERVERS, (
            f"Grok minimal profile mismatch. Missing: {sorted(EXPECTED_MINIMAL_SERVERS - enabled_grok)}, "
            f"Unexpected: {sorted(enabled_grok - EXPECTED_MINIMAL_SERVERS)}"
        )

    configs = [
        home / ".gemini/config/mcp_config.json",
        home / ".codex/config.toml",
        opencode_path,
        copilot_path,
        grok_path,
    ]

    for config in configs:
        assert config.stat().st_mode & 0o777 == 0o600, f"Unsafe permissions: {config}"
    print("Client registrations match; config permissions are 0600")
    return executable


async def verify_handshake(executable: Path) -> None:
    """Perform MCP handshake and tool catalog verification against executable.

    Args:
        executable: Path to codebase-memory-mcp binary.

    Raises:
        AssertionError: If tool catalog does not match expected tools.
    """
    parameters = StdioServerParameters(command=str(executable), args=[])
    async with (
        stdio_client(parameters) as (read, write),
        ClientSession(read, write) as session,
    ):
        initialized = await session.initialize()
        catalog = await session.list_tools()
        names = {tool.name for tool in catalog.tools}

        assert names == EXPECTED_TOOLS, f"Unexpected v0.11.0 catalog: {sorted(names)}"
        print(f"MCP handshake passed: {initialized.serverInfo.name}")
        print(f"Tools: {', '.join(sorted(names))}")


def main() -> None:
    """Parse command-line arguments and run verification checks."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--configs-only", action="store_true")
    parser.add_argument("--require-minimal", action="store_true")
    options = parser.parse_args()
    executable = verify_configs(require_minimal=options.require_minimal)
    if not options.configs_only:
        asyncio.run(asyncio.wait_for(verify_handshake(executable), timeout=45))


if __name__ == "__main__":
    main()
