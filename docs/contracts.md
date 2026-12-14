# Response Contracts

Every tool returns one plain JSON dictionary. There is no dataclass wrapper at runtime
(`contracts/common.py` is a typing reference only).

## Envelope

```json
{
  "ok": true,
  "mode": "summary",
  "data": {},
  "err": null,
  "meta": {"cap": "active", "truncated": false}
}
```

```json
{
  "ok": false,
  "mode": "summary",
  "data": null,
  "err": {"code": "capture_not_loaded", "msg": "No capture loaded"},
  "meta": {"cap": null, "truncated": false}
}
```

| Field | Rule |
| --- | --- |
| `ok` | Success flag. False whenever `err` is set |
| `mode` | Always `"summary"` today. There is no `full` mode; expand detail with the dedicated deep tools instead |
| `data` | Payload, or `null` on failure |
| `err` | `{code, msg}` or `null` |
| `meta` | `cap` (capture id or `null`), `truncated`, optional `count` / `next` |

Live bridge responses use the same envelope inside `result`; the client unwraps it unchanged, so
tool callers never see the transport layer.

## Error codes

| Code | Source | Meaning |
| --- | --- | --- |
| `live_bridge_unavailable` | runtime | No live window; `data` lists windows and `next_actions` |
| `window_id_required` | runtime | Several live windows; choose one |
| `capture_not_loaded` | bridge | Window alive, no capture open |
| `capture_not_found` | bridge / offline | Path missing |
| `invalid_capture_type` | bridge / offline | Not a `.rdc` |
| `load_failed` | bridge | `LoadCapture` failed |
| `missing_args` | bridge | Required parameter absent |
| `bad_stage` | bridge | Stage not in `vs/hs/ds/gs/ps/cs` |
| `bad_encoding` | bridge | Unsupported `source_encoding` |
| `bad_overlay` | bridge | Unsupported overlay name |
| `unsupported_topology` | bridge | `export_mesh` got a non-`TriangleList` draw |
| `buffer_export_failed` | bridge | `export_buffer` range or write failed |
| `partial_inventory` | bridge | `export_capture_inventory` recorded per-event errors; file is still written |
| `incomplete_debug_trace` | bridge | Debugger stopped before the trace completed |
| `build_failed` / `build_exception` | bridge | Shader compile returned no shader, or raised |
| `replacement_not_found` | bridge | `revert_shader_edit` found no MCP replacement for the target |
| `save_failed` | bridge | Texture/overlay/output save returned no file |
| `invalid_mode` | bridge | `export_capture_inventory` mode not `resources`/`pipelines` |
| `capture_context_not_found` | runtime | No sidecar next to the capture |
| `capture_context_invalid` | runtime | Sidecar is unreadable or not a JSON object |
| `method_not_found` | bridge | Installed extension is older than the client |
| `request_failed` | bridge | Service raised; `msg` is the exception text |
| `internal_error` | bridge | Unhandled error in the polling loop |
| `unknown_tool` / `bad_request` | runtime CLI | `run-local-json` invocation problems |
| `fastmcp_not_installed` | runtime | `run-mcp` used without the dependency |

## Identifiers

Short, stable, string-safe:

- `cap` — capture id (`"active"` for the open capture)
- `eid` — integer event ID
- `rid` — ResourceId string, e.g. `"ResourceId::918"`
- `sid` — shader ResourceId string
- `window_id` — `<pid>-<suffix>`, identifies one frontend process

Never return nested RenderDoc objects, SWIG arrays, or bytes. Binary data becomes a file plus
`byte_count` and `sha256`.

## Compact payload rules

Preferred keys: `api`, `name`, `type`, `count`, `items`, `path`, `size`, `fmt`, `dims`, `stage`,
`slot`, `src`, `dst`, `uses`, `meta`, `truncated`.

Never return by default, and expand only in dedicated tools:

- the full draw tree, full pipeline object graph, or full shader disassembly
- full vertex streams, raw texture bytes, large buffer blobs
- per-event duplication of one resource's usage

Instead return counts, ranges, sampled previews, ids, and paths. Repeated static metadata is
referenced by id, not re-sent.

## Limits and paging

- List default: 50 items (`limit`), with `count`, `items`, `truncated`.
- Shader text does not page: `get_shader_disasm`, `get_shader_source` and `get_shader_code` take a
  required `dest` and return `dest`, `line_count`, `byte_count`, `sha256`. Read or grep the file;
  a window of a shader is exactly the "maybe the decisive line is elsewhere" problem.
- `read_buffer` caps interactive reads; `export_buffer` has no such cap and streams to a file.
- `export_capture_inventory(mode="pipelines")` is paged by `after_eid` + `limit` (default 64
  events).
- `export_postvs` bounds exported storage with `max_bytes` (default 512 MiB).

## File output policy

- Callers always pass `dest`; the path is resolved on the machine running RenderDoc.
- Existing files/directories are refused unless `overwrite=true`; `export_postvs` requires a
  directory that does not yet exist.
- Writes are atomic or manifest-backed: an incomplete export is reported as `complete=false`
  with an error, never as a silently short file.
- `dest="PNG" | "DDS" | "HDR"` is the legacy form that picks a generated filename; a real path is
  preferred.

## Semantics callers must respect

- `inspect_shader.bind` is the stage-local binding table; pass-level `res` counts aggregate all
  stages. Never compare the two as if they shared a basis.
- `inspect_pass.pipeline_state` lists only the stages the event runs, in flow order, and carries no
  `active` flag: absent = not entered. `bind` omits empty categories, so a missing `uav` means unbound.
- `inspect_pass.pass` is the nearest enclosing marker's label only; ancestry and ranges live in
  `list_marker_tree`, and siblings come from `find_events.parent_eid`.
- `inspect_mesh.attrs` is the input layout; `vbs`/`ib` are bindings. Geometry itself comes from
  `export_mesh` / `export_postvs`.
- `inspect_pass.rast`/`blend` read the generic `GetRasterState()`/`GetColorBlends()` and add the
  API-specific extras when the API exposes them; fields an API cannot express are absent, never `null`.
- Fixed-function `blend`/`depth` blocks in older packets came from D3D11 state. On other APIs
  `state.limited_to_source_api=true`; treat those fields as absent rather than defaulted.
- Pixel history and shader debug traces cover mip0 with a top-left origin, and the debug trace is
  a simulation of the pixel — compare against the rendered output before asserting GPU behavior.
- `ok=true` on a camera command means "accepted", not "rendered". Poll state until `busy` and
  `pending_update` are false and `last_error` is empty.

## Terminology

Use standard graphics vocabulary (Draw, Dispatch, Pass, Marker, SRV/UAV/CBV, RT/DS, MRT, G-Buffer,
depth prepass). No TA-only aliases and no engine-specific naming inside packets — engine meaning
arrives through the sidecar `ue` hints.
