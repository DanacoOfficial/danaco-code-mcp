# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Wspólny rdzeń narzędzi MCP Danaco (core v0).

Pakiet nie importuje podmodułów przy imporcie (moduły rdzenia wzajemnie się wołają, część importów jest leniwa).
`API_V0` to zamrożony wykaz publicznych nazw; zmiana wymaga nowej wersji (`CORE_VERSION`) i aktualizacji README rdzenia.
"""
from __future__ import annotations

CORE_VERSION = "0"

API_V0: dict[str, tuple[str, ...]] = {
    "mcp_core": (
        "Server", "ServerOptions", "ToolSpec", "ToolResult", "Context", "ToolError", "ArgumentError",
        "schema", "text_argument", "number_argument", "integer_argument", "boolean_argument", "choice_argument",
        "setting", "area_enabled", "allowed_tools", "mask_results_enabled", "result_limit",
        "begin_links", "note_link", "add_call_link", "take_links", "link_item", "result_link_blocks", "append_result_links",
        "deliver", "store_overflow", "finalize_text", "strip_mark", "stamp_text",
        "render_pairs", "render_rows", "render_json", "render_text", "lint_text", "check_against_schema", "select_fields",
    ),
    "mcp_guard": (
        "PolicyDenied", "status", "check_path", "filter_paths", "partition_paths", "is_protected", "canonical",
        "mask", "mask_result", "audit", "audit_file", "protected_entries", "exclusion_globs",
    ),
    "mcp_environment": (
        "env_names", "env_get", "env_int", "temp_dir", "server_name", "config_root", "session_id",
        "resolve_session_dir", "ensure_session_env", "ensure_session_directory", "find_session_dirs", "session_bases",
        "code_cli_session_id", "core_enabled", "is_credential_name", "server_environment", "command_environment",
        "restart_with_allowed_environment",
    ),
    "mcp_resources": (
        "ResourceError", "Provider", "register", "providers", "list_resources", "list_templates", "read",
        "subscribe", "unsubscribe", "notify_updated", "notify_list_changed", "register_core", "is_session_uri",
    ),
    "mcp_notify": (
        "CallContext", "open_call", "close_call", "current", "progress", "ticker", "attach", "detach", "channel_enabled",
        "set_level", "effective_level", "log",
    ),
    "activity": (
        "record", "record_structured", "make_event", "EventOptions", "format_row", "digest_for", "iter_events",
        "activity_level", "view_enabled", "should_record", "prune_once",
    ),
    "cache": (
        "ContentCache", "SnapshotStore", "CursorExpired", "etag", "etag_length", "is_unchanged", "file_validator", "cache_dir",
    ),
    "results_output": (
        "SaveError", "save_text", "resolve_save_target", "save_roots", "results_dir", "session_dir", "safe_session", "size_text",
    ),
    "session_summary": ("build", "refresh", "flush", "set_server", "enabled"),
}
