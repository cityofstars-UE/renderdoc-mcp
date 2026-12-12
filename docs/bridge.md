# qrenderdoc Extension Bridge

Live analysis runs through a Python extension inside the RenderDoc process. RenderDoc's
installed Python modules cannot be imported from an external interpreter, so the extension
is the only place where replay data exists.

## Install

```powershell
uv run python scripts/install_ext.py                    # qrenderdoc
uv run python scripts/install_ext.py --incremental      # update files, keep the tree
uv run python scripts/install_ext.py --frontend renderduck --incremental --skip-decompiler
```

The installer copies `bridge_extension/renderdoc_mcp_bridge` to
`%APPDATA%\qrenderdoc\extensions\renderdoc_mcp_bridge` (or `%APPDATA%\qriderduck\extensions\...`
for RenderDuck), bundles the Ruri shader decompiler under the extension's `tools/`, adds
`Ruri DXBC/DXIL/SPIR-V -> HLSL` entries to the shader processors, and appends the extension to
`AlwaysLoad_Extensions` in `UI.config`.

`--incremental` keeps existing files (so obsolete files survive) and is required when using
`--skip-decompiler`. Restart the frontend after any install or update; extension code is loaded
once per process. The MCP client must reconnect afterwards to see new tools.

Manual alternative: copy the extension folder yourself and add it to `AlwaysLoad_Extensions`.

## Transport

Local file IPC under the temp directory; no sockets, no shared queue between windows.

```
%TEMP%/renderdoc_mcp_bridge/
  instances/<window_id>/
    requests/<uuid>.json      client → extension
    responses/<uuid>.json     extension → client
    heartbeat                 unix timestamp, rewritten every poll (~100 ms)
    info.json                 window_id, pid, loaded, capture_path, api, timestamps
```

Request: `{"id": "<uuid>", "method": "<name>", "params": {...}}`.
Response: `{"id": "<uuid>", "result": <envelope>}` or `{"id": "<uuid>", "error": {"code", "message"}}`.

Properties the design relies on:

- writes are atomic (`tmp` + `os.replace`), so a reader never sees a partial file
- the extension consumes requests oldest-first and one at a time; a long replay export blocks
  the next request rather than interleaving
- the legacy root-level layout (pre-instances) is still recognized as `legacy`, so an older
  running window keeps working until it is restarted
- the client treats a heartbeat older than 2 s as a dead window; the extension removes instance
  directories that have been silent for 60 s

Client-side defaults: 20 s response deadline, 100 ms polling. Calls that legitimately take
longer (capture load with `wait`, recipe scanning, large exports) complete inside the extension
and are observed with status polling tools rather than by extending the deadline.

## Discovery and window selection

- `list_live_windows` returns `count` plus one entry per live instance:
  `window_id`, `pid`, `loaded`, `capture_path`, `api`, `started_at`, `updated_at`,
  `heartbeat_age_seconds`, and `status_error` when the status query itself failed.
- `window_id` is `<pid>-<random suffix>`; it is stable for the lifetime of the process.
- One window → `window_id` may be omitted. Several windows → it is required, otherwise the tool
  returns `window_id_required` and the window list.
- `RENDERDOC_MCP_WINDOW_ID` supplies a default for `scripts/bridge_req.py` and bundled skill
  scripts; MCP tool calls should pass `window_id` explicitly.

## Lifecycle behavior

- The polling timer runs on the Qt main thread when PySide2 is available; otherwise a daemon
  worker thread polls. Replay work always goes through `BlockInvoke`.
- `open_capture` / `close_capture` and RenderDuck camera commands are marshalled onto the UI
  thread because they create or destroy Qt widgets.
- `open_capture` waits for the requested path to become the active capture, then returns a full
  capture status; a timeout returns status plus `requested_path`.
- State queries during long operations return queue/scan status; completion is confirmed by
  polling (`busy`, `pending_update`, `scanning`, `last_error`), not by assuming the queued call
  already ran on the GPU.

## Dispatch surface

Bridge methods are a superset of the MCP tools: the MCP layer curates names, descriptions and
schemas, while the extension additionally exposes internals such as `ping`, `debug_resource_ctx`,
`debug_resource_info`, and `export_texture_raw` that no MCP tool calls directly.

To inspect or script the raw surface:

```powershell
uv run python scripts/bridge_req.py list_live_windows
$env:RENDERDOC_MCP_WINDOW_ID = "105880-420776f9"
uv run python scripts/bridge_req.py list_passes --params '{"limit":3}'
uv run python scripts/bridge_req.py get_capture_status --params-file fixtures\requests\cap_status.json
```

## Failure codes

| Code | Meaning |
| --- | --- |
| `live_bridge_unavailable` | No reachable window; response carries `window_count`, `windows`, `next_actions` |
| `window_id_required` | Several windows are live and the call did not choose one |
| `capture_not_loaded` | Window is alive but no capture is open |
| `method_not_found` | Extension is older than the client and lacks the method |
| `request_failed` | Service raised; message is the Python exception text |
| `internal_error` | Unhandled exception in the polling loop |

`method_not_found` and missing-method behavior in general mean the installed extension is stale:
reinstall with `--incremental` and restart the frontend.

## RenderDuck replay camera

The five camera tools use the frontend's public TextureViewer JSON API on the UI thread; MCP
never synthesizes input or runs arbitrary Python inside RenderDoc. They require an updated local
D3D11 RenderDuck build and return `unsupported_frontend` on older builds. Setup, recipe format,
and polling rules are documented in the root [README](../README.md#renderduck-free-camera).
