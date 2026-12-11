"""Tests for locking the user MCP server configuration (`allow_user_config`)."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from tornado.httpclient import HTTPClientError

from jupyter_mcp_manager.mcp_manager import McpServerManager


def _write_servers(path: Path, *names: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "mcp_servers": [
            {"name": name, "type": "http", "url": f"http://{name}.example.com"}
            for name in names
        ]
    }))
    return path


def _write_lab_settings(user_dir: Path, *names: str) -> Path:
    plugin_file = (
        user_dir / "lab" / "user-settings" / "jupyter-mcp-manager"
        / "plugin.jupyterlab-settings"
    )
    plugin_file.parent.mkdir(parents=True)
    plugin_file.write_text(json.dumps({"mcpSettings": {"mcp_servers": [
        {"name": name, "type": "http", "url": f"http://{name}.example.com"}
        for name in names
    ]}}))
    return plugin_file


@pytest.fixture
def config_dirs(isolate_lab_data_dir, tmp_path):
    """A user config dir (the one returned by `jupyter_config_dir`) and a system
    config dir, each with an MCP config file, plus a lab settings file."""
    user_dir = isolate_lab_data_dir
    system_dir = tmp_path / "system"
    _write_servers(user_dir / "mcp_servers.json", "user-server")
    _write_servers(system_dir / "mcp_settings.json", "system-server")
    _write_lab_settings(user_dir, "lab-server")
    with patch(
        "jupyter_mcp_manager.mcp_manager.jupyter_config_path",
        return_value=[str(user_dir), str(system_dir)],
    ):
        yield user_dir, system_dir


def _names(manager: McpServerManager) -> set:
    return {s.name for s in manager.get_servers()}


class TestAllowUserConfig:
    def test_default_loads_all_sources(self, config_dirs):
        manager = McpServerManager()
        assert manager.allow_user_config is True
        assert _names(manager) == {"user-server", "system-server", "lab-server"}

    def test_locked_ignores_user_sources(self, config_dirs):
        user_dir, system_dir = config_dirs
        manager = McpServerManager(allow_user_config=False)
        assert str(user_dir) not in manager.config_dirs
        assert str(system_dir) in manager.config_dirs
        assert _names(manager) == {"system-server"}

    def test_locked_keeps_admin_sources(self, config_dirs, tmp_path):
        extra = _write_servers(tmp_path / "extra" / "mcp.json", "extra-server")
        manager = McpServerManager(
            extra_config_paths=[str(extra)], allow_user_config=False
        )
        manager.add_server(
            {"name": "builtin", "type": "http", "url": "http://localhost:3001/mcp"}
        )
        assert _names(manager) == {"system-server", "extra-server", "builtin"}

    def test_locked_refuses_user_writes(self, config_dirs):
        user_dir, _ = config_dirs
        manager = McpServerManager(allow_user_config=False)
        assert manager.get_user_servers() == []
        assert manager.save_user_config([]) is False
        # The user file is left untouched.
        content = json.loads((user_dir / "mcp_servers.json").read_text())
        assert content["mcp_servers"][0]["name"] == "user-server"


@pytest.fixture
def jp_server_config(jp_server_config):
    return {
        "ServerApp": {"jpserver_extensions": {"jupyter_mcp_manager": True}},
        "McpManagerExtension": {"allow_user_config": False},
    }


async def test_routes_get_reports_lock(jp_fetch):
    response = await jp_fetch("jupyter-mcp-manager", "servers")
    payload = json.loads(response.body)
    assert payload["allow_user_config"] is False


@pytest.mark.parametrize(
    "method, kwargs",
    [
        ("POST", {"body": json.dumps({"mcp_servers": []})}),
        ("PUT", {"body": json.dumps({"name": "x", "type": "http", "url": "http://x"})}),
        ("DELETE", {"params": {"name": "x"}}),
    ],
)
async def test_routes_writes_forbidden(jp_fetch, method, kwargs):
    with pytest.raises(HTTPClientError) as e:
        await jp_fetch("jupyter-mcp-manager", "servers", method=method, **kwargs)
    assert e.value.code == 403


async def test_page_config_lock(jp_serverapp, jp_fetch):
    # Ensure the extension is loaded before reading the settings.
    await jp_fetch("jupyter-mcp-manager", "servers")
    page_config = jp_serverapp.web_app.settings["page_config_data"]
    assert page_config["mcpManagerLockUserConfig"] is True
