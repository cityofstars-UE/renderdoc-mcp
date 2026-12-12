# Architecture

The server exposes RenderDoc frame evidence to an MCP client. It never performs analysis:
classification, judgment, and report writing live in the skill
(`.claude/skills/renderdoc-analysis`).

## Layers

| Layer | Code | Runs in | Responsibility |
| --- | --- | --- | --- |
| MCP server | `src/renderdoc_mcp/server/runtime.py`, `app.py` | standalone process | FastMCP tool surface, argument schemas, routing, envelope policy |
| Bridge client | `src/renderdoc_mcp/integration/` | same process | window discovery, request/response files, timeouts |
| Offline bootstrap | `src/renderdoc_mcp/offline/` | same process | capture discovery, thumbnail/state, sidecar reads, artifact diffs |
| qrenderdoc extension | `bridge_extension/renderdoc_mcp_bridge/` | inside RenderDoc | replay controller, packet shaping, exports |

The extension is the only component that touches `renderdoc` replay APIs. Keeping it inside
the RenderDoc process is required: the installed Python bindings are not importable from an
external interpreter.

## Live call path

```
MCP tool
  → LiveToolRegistry.require()          picks the target window
  → LiveBridgeClient.call()             writes requests/<uuid>.json
  → BridgeServer poll thread (50 ms)    never the Qt timer, so a background window is not throttled
  → InvokeOntoUIThread                  handler body still runs on the qrenderdoc UI thread
  → responses/<uuid>.json               client polls (10 ms, then 50 ms) until the deadline
  → compact envelope returned to MCP client
```

Bridge internals are detailed in [bridge.md](bridge.md).

## Routing rules

| Class | Tools | Behavior |
| --- | --- | --- |
| Offline only | `list_captures`, `compare_pass_lists`, `compare_packet_artifacts`, `compare_draw_packets`, `compare_texture_usage_artifacts` | Always local; never contacts RenderDoc |
| Hybrid | `get_capture_status`, `open_capture`, `find_latest_capture`, `load_latest_capture`, `wait_for_new_capture`, `get_capture_context`, `get_capture_hints`, `compare_capture_contexts` | Uses the live bridge when a window is reachable, otherwise local state/sidecars |
| Live only | everything else | Returns `live_bridge_unavailable` with the current window list when no bridge answers |

Hybrid tools never silently downgrade when a `window_id` was given explicitly: an explicit
target that is not reachable is an error, not a fallback.

With more than one live window and no `window_id`, live tools fail with `window_id_required`
instead of letting an arbitrary qrenderdoc window consume the request.

The mechanical per-tool mapping — direct, composite, offline-only, bridge-internal — is
generated into [mcp-bridge-map.md](mcp-bridge-map.md).

## Working modes

- **Live**: a capture is already open in `qrenderdoc` (or RenderDuck). All evidence tools work.
- **Offline**: only capture bookkeeping and saved artifacts. `.rdc` content is *not* replayed
  outside RenderDoc; see [offline.md](offline.md).

## Process and state

- One MCP process can serve many RenderDoc windows; requests are isolated per window.
- Local CLI state lives in `.state/` (gitignored): `active_capture.json`, `thumbs/`.
- `RENDERDOC_MCP_WINDOW_ID` / `RENDERDOC_MCP_BRIDGE_ID` pin a default window for scripts.
- RenderDoc discovery order: `RENDERDOC_PATH`, `C:\Program Files\RenderDoc`,
  `C:\Program Files (x86)\RenderDoc` (see `integration/installation.py`).

## Hard constraints

- Python ≥ 3.11; `fastmcp` is the only runtime dependency.
- Bridge extension requires RenderDoc ≥ 1.41 (`extension_api: 1`).
- Extension code is not hot-reloaded: installing or updating it requires a frontend restart.
- Capture lifecycle calls (`LoadCapture`, `CloseCapture`) and camera commands are marshalled
  onto the UI thread; replay work uses `BlockInvoke`.
- Fixed-function blend/depth/rasterizer extraction is D3D11-only and flagged with
  `state.limited_to_source_api` on other APIs.
- Large payloads never travel through the protocol; they are written to files and referenced
  by path (see [contracts.md](contracts.md)).

## Non-goals

- pass classification, pass family naming, material interpretation
- resource-flow judgment and evidence-to-conclusion rules
- report or bundle generation
- performance profiling beyond RenderDoc's own counters
- engine-specific semantics (owned by the UE side, delivered as a sidecar)
