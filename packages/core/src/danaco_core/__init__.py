# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/__init__.py
# Responsibility:   Wspólny rdzeń narzędzi MCP Danaco (core v1).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólny rdzeń narzędzi MCP Danaco (core v1).

Pakiet nie importuje podmodułów przy imporcie (moduły rdzenia wzajemnie się wołają, część importów jest leniwa).
Publiczne nazwy rdzenia wymienia `API_V1`: wykaz bazowy `API_V0`, uzupełnienia `API_V1_EXTRA` i moduły `naming`, `registry`,
`assignment`, `preview` i `mcp_detach`. Test `packages/core/tests/test_public_api.py` sprawdza, że każda nazwa istnieje. Usunięcie
albo zmiana znaczenia nazwy wymaga nowej wartości `CORE_VERSION` i aktualizacji `packages/core/README.md`.
"""
from __future__ import annotations

CORE_VERSION = "1"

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
        "code_cli_session_id", "core_enabled", "writable_session_dir", "owns_session_dir", "is_credential_name", "server_environment", "command_environment",
        "restart_with_allowed_environment",
    ),
    "mcp_resources": (
        "ResourceError", "Provider", "register", "providers", "list_resources", "list_templates", "read",
        "subscribe", "unsubscribe", "notify_updated", "notify_list_changed", "register_core", "is_session_uri",
    ),
    "mcp_notify": (
        "CallContext", "open_call", "close_call", "current", "progress", "ticker", "attach", "detach", "channel_enabled",
        "set_level", "effective_level", "log", "register_call", "cancel", "unregister_call", "cancelled", "response_suppressed",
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

#: Wykaz zawiera nazwy modułów API_V0 używane przez programy od core v1.2 (dopisane bez zmiany zachowania).
API_V1_EXTRA: dict[str, tuple[str, ...]] = {
    "activity": ("plural", "clip", "format_duration"),
    "mcp_environment": ("platform_directory", "programs_root"),
    "mcp_core": ("session_id", "MARK_FULL", "short_name", "RESOURCE_METHODS", "resources_enabled", "structured_output", "READ_TOOL",
                 "detach_after_s", "host_background_s"),
    "mcp_resources": ("SESSION_PREFIX", "is_registered", "session_changed", "watched_path", "CODE_INTERNAL", "LIST_LIMIT", "SMALL_PROVIDER"),
    "session_summary": ("tasks_state_path", "READER_MODULES"),
}

#: Pakiet core v1 obejmuje API_V0, agregację programów (`registry`), reguły nazw (`naming`) i kanał podglądu operatora (`preview`).
API_V1: dict[str, tuple[str, ...]] = {
    **{module: names + API_V1_EXTRA.get(module, ()) for module, names in API_V0.items()},
    "naming": ("SERVER_NAME", "PREFIX", "FAMILIES", "BARE", "NamingError", "build_name", "full_name", "family", "legacy_short",
               "problems", "check", "require"),
    "registry": ("ProgramInfo", "AggregateServer", "register", "programs", "readers", "status_renderer", "names_by_program", "owner",
                 "dump_tools_list"),
    "assignment": ("Assignment", "fold", "category_key", "load", "from_environment", "signature", "changed_since"),
    "preview": ("KINDS", "STATES", "URI", "enabled", "directory", "emit", "store_diff", "latest", "render_markdown", "register_resource", "prune_diffs"),
    "mcp_detach": ("Handle", "register", "enabled_for", "open", "capture", "close", "result_text", "detached_notice"),
}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
