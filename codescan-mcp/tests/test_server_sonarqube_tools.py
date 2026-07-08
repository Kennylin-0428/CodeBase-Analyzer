# tests/test_server_sonarqube_tools.py
import pytest


def test_sonarqube_tools_registered():
    from codescan_mcp import server
    tool_names = {t.name for t in server.mcp._tool_manager.list_tools()}
    expected = {
        "sonarqube_scan", "sonarqube_task_status", "sonarqube_measures",
        "sonarqube_issues", "sonarqube_quality_gate", "sonarqube_summary",
        "sonarqube_diff",
    }
    assert expected.issubset(tool_names)
