# Tool Reference

50 tools. Every tool returns the envelope from [contracts.md](contracts.md); only `data` is
described below.

Unless marked otherwise, tools are live-only. **H** = hybrid (live when a bridge answers, local
otherwise), **O** = offline only. **⛃** marks heavy tools — expect seconds, and prefer status
polling or file output.

## At a glance

| Group | Tools |
| --- | --- |
| Capture session | `get_capture_status` (H), `open_capture` (H), `close_capture`, `list_captures` (O), `find_latest_capture` (H), `load_latest_capture` (H), `wait_for_new_capture` (H) |
| Window / bridge | `list_live_windows`, `attach_qrenderdoc`, `connect_live_bridge` |
| Frame · pass · draw packets | `get_frame_packet` ⛃, `get_pass_packet`, `get_draw_packet` |
| Events and passes | `find_events`, `list_passes`, `search_draw_events_by_ue_hint` |
| Pipeline and shaders | `inspect_pipeline_state`, `inspect_shader`, `get_shader_disasm`, `get_shader_source`, `get_shader_code`, `get_target_shader_encodings`, `export_shader_raw_bytes` |
| Shader experiments | `apply_shader_edit` ⛃, `revert_shader_edit` ⛃, `save_event_output_texture` ⛃ |
| Buffers and constants | `inspect_cbuffer_values`, `read_buffer`, `export_buffer` ⛃ |
| Textures and images | `inspect_texture_usage`, `debug_save_texture` ⛃, `debug_save_overlay` ⛃, `export_pixel_history` ⛃, `export_shader_debug_trace` ⛃⛃ |
| Mesh and geometry | `inspect_mesh`, `export_mesh` ⛃, `export_postvs` ⛃ |
| Capture inventory | `export_capture_inventory` ⛃ |
| UE context sidecar | `get_capture_context` (H), `get_capture_hints` (H), `compare_capture_contexts` (H) |
| Artifact diffs | `compare_pass_lists` (O), `compare_packet_artifacts` (O), `compare_draw_packets` (O), `compare_texture_usage_artifacts` (O) |
| RenderDuck camera | `get_replay_camera_state`, `configure_replay_camera`, `reset_replay_camera`, `configure_replay_camera_recipe` ⛃, `apply_replay_camera_recipe` ⛃ |

## Conventions

- `window_id` is accepted by every live tool; pass it whenever more than one frontend window is
  open. See [bridge.md](bridge.md#discovery-and-window-selection).
- `eid` is the RenderDoc event ID, `rid` a ResourceId string such as `ResourceId::918`, `sid` a
  shader ResourceId.
- Export tools take an explicit `dest` path on the machine running RenderDoc. Existing
  destinations are refused unless `overwrite=true`; `dest="PNG"`/`"DDS"`/`"HDR"` is the legacy
  format-only form that chooses a generated filename.
- Text paging uses `offset` + `max_lines`; returned windows carry `line_start`, `line_end`,
  `returned`, `truncated`. One call is not guaranteed to contain the decisive range.
- Responses are compact on purpose. Counts and IDs come back; bulk data does not.

## Capture session

| Tool | Params | Returns |
| --- | --- | --- |
| `get_capture_status` | `directory?`, `window_id?` | `loaded`, `api`, `path`, `name`, `size`, `mtime`, `latest`, `latest_capture_path`, `is_latest`, `stale`, `source_type` (live); offline returns the persisted state instead |
| `open_capture` | `path`, `window_id?` | Loads into qrenderdoc when live; offline registers state and extracts a thumbnail via `renderdoccmd thumb`. Returns capture facts, `verified` (offline) or `requested_path` on a load timeout |
| `close_capture` | `window_id?` | Closes the capture inside that window |
| `list_captures` | `root`, `limit=50` | Recursive `.rdc` inventory: `path`, `name`, `size`, `mtime` |
| `find_latest_capture` | `directory`, `recursive=true` | The newest `.rdc` under the directory, or `null` |
| `load_latest_capture` | `directory`, `recursive=true` | `find_latest_capture` + open/load |
| `wait_for_new_capture` | `directory`, `previous_path?`, `timeout=30`, `interval=0.5`, `recursive=true` | Waits for a newer `.rdc`, then loads it |

`stale` means the open capture is older than the newest file in its directory — the usual signal
that a new capture has already been written and the window is showing an old frame.

## Window and bridge control

| Tool | Params | Returns |
| --- | --- | --- |
| `list_live_windows` | none | `count`, `windows[]` with `window_id`, `pid`, `loaded`, `capture_path`, `api`, `heartbeat_age_seconds` |
| `attach_qrenderdoc` | `window_id?`, `path?`, `wait=10.0` | Selects a window (optionally loads `path`), returns `attached`, `window_id`, `window_count`, `windows`, `status` |
| `connect_live_bridge` | same | Alias with identical behavior |

Both fail with `window_id_required` when several windows are live and none was named; they fail
with `live_bridge_unavailable` plus `next_actions` when nothing answers.

## Frame · pass · draw packets

Packets are the primary reverse-engineering input. They are summaries, not full dumps.

| Tool | Params | Returns |
| --- | --- | --- |
| `get_frame_packet` | `limit=20`, `pass_contains?`, `draw_contains?`, `only_writes_to_resource?`, `only_reads_resource?`, `exclude_editor_only=false`, `include_hints=false`, `sidecar?` | `api`, `path`, `passes[]` with per-pass `stats` (`draw`/`dispatch`/`clear`) |
| `get_pass_packet` | `marker?` or `eid?`, `limit=8`, `include_hints=false`, `sidecar?` | `pass`, `io.out_rt`/`io.out_ds`, `rep` (representative events), `rep_draw` (full draw packet of the representative event) |
| `get_draw_packet` | `eid`, `include_hints=false`, `sidecar?` | `name`, `type`, `context`, `counts`, `shader`, `io`, `state` |

Drawing-packet fields worth knowing:

- `context.marker_path`, `context.parent_pass` (nearest enclosing marker), `context.root_pass`
  (outermost marker), `context.position` and `context.neighbors` computed inside the nearest
  marker scope.
- `io.in_tex` is a deduplicated resource list across stages, not a copy of one stage's reflection
  bindings. Compare completeness with `in_tex_meta`, `out_rt_meta`, `out_uav_meta`, `out_next_meta`
  rather than against `inspect_shader.bind.srv`.
- `io.out_next` is a capped early-consumer sample: evidence of a downstream reader, not an
  exhaustive usage list. Use `inspect_texture_usage` for the full picture.
- `state.source_api` is `D3D11`; on other APIs `state.limited_to_source_api=true` means the
  blend/depth/rasterizer block may be incomplete.
- `include_hints=true` attaches a compact `ue` block derived from the sidecar (see
  [capture_context.md](capture_context.md)).

## Events and passes

| Tool | Params | Returns |
| --- | --- | --- |
| `find_events` | `q?`, `marker?`, `exclude_markers?`, `eid_min?`, `eid_max?`, `limit=50` | `count`, `items[]` of `eid`, `name`, `type`, `marker` |
| `list_passes` | `marker?`, `limit=50` | `count`, `items[]` of `eid`, `pass`, `stats` |
| `search_draw_events_by_ue_hint` | `actor_label?`, `material_name?`, `asset_path?`, `component_name?`, `limit=50`, `per_term_limit=25`, `exclude_markers?` | Merged draw/dispatch matches with the term that hit; requires at least one hint |

`search_draw_events_by_ue_hint` runs one `find_events` query per hint term (asset paths also
produce their leaf and package names), de-duplicates by `eid`, and keeps only draw/dispatch/action
events. Hints are strings, not semantic matches: a miss means the name never appears in the
capture's action names, not that the object is absent.

## Pipeline and shaders

| Tool | Params | Returns |
| --- | --- | --- |
| `inspect_pipeline_state` | `eid` | `eid`, `api`, `ia.topo`, `sh.{vs,hs,ds,gs,ps,cs}`, `res` counts (`srv`/`uav`/`cbv`/`smp`/`rt`/`ds`) |
| `inspect_shader` | `eid`, `stage` | `shader`, `bind`, `sig.inputs/outputs`, `cbufs[]` (names, variable counts, sizes, variable preview), debug/source availability |
| `get_shader_disasm` | `eid`, `stage`, `offset=0`, `max_lines=400` | `target` (DXBC/DXIL/SPIR-V), `line_count`, paged `lines[]` with line numbers, `text` |
| `get_shader_source` | `eid`, `stage`, `file?`, `file_index=0`, `offset=0`, `max_lines=400` | `debug` block (available/debuggable/encoding/base file/file count), `files[]`, one paged `file` |
| `get_shader_code` | same as `get_shader_source` | `kind="source"` or `"disasm"` plus the corresponding payload |
| `get_target_shader_encodings` | none | `api`, `encodings[]` accepted by `apply_shader_edit` for this capture |
| `export_shader_raw_bytes` | `eid`, `stage`, `dest` | `dest`, `encoding`, `byte_count`, `sha256` |

Stages are `vs`, `hs`, `ds`, `gs`, `ps`, `cs`.

- `inspect_shader.bind` is the stage-local binding table and the right source for `t#`, `u#`,
  `cb#`, `s#`; pass-level summaries aggregate across stages.
- `cbufs.variables` is a preview and may be truncated; use `inspect_cbuffer_values` for values.
- `sig.inputs`/`sig.outputs` map the stage interface before reading disassembly.
- `get_shader_source` needs captured source/debug info. Without it, use `get_shader_code`
  (`kind="disasm"`) instead of retrying source.
- `export_shader_raw_bytes` writes the exact bound container: `.dxbc` for DXBC, `.dxil` for DXIL.

## Shader experiments

Controlled replay experiments, not a substitute for evidence. Confirm the target EID and stage
from packet/shader evidence first.

| Tool | Params | Returns |
| --- | --- | --- |
| `apply_shader_edit` | `eid`, `stage`, `source?`, `source_path?`, `source_encoding="hlsl"`, `entry?`, `profile?`, `compile_cmdline?`, `fresh_flags=false` | `shader` (original), `replacement_shader`, `source_encoding`, `entry`, `api`, compiler `errors` text |
| `revert_shader_edit` | `eid?`+`stage?`, or `shader_id?` | `shader_id` (original), `freed_replacement`, `eid`, `stage`; `replacement_not_found` when no MCP edit applies |
| `save_event_output_texture` | `eid`, `output_index=0`, `depth=false`, `dest="PNG"`, `format?`, `path?`, `overwrite=false` | `path`, `format`, `rid`, `name`, `eid`, `output_index`, `depth` |

- `source_encoding` accepts `hlsl`, `dxbc`, `dxil`, `glsl`, `spirv`/`spv`, `slang`. Binary
  encodings read `source_path` as bytes and are validated by the driver, not by MCP.
- Replacement is per event/stage; there is no global shader replacement. Always `revert_shader_edit`
  before drawing conclusions from a later event.
- A successful `apply_shader_edit` means compilation and binding succeeded. The visual result is
  proven only by re-rendering and comparing `save_event_output_texture` output.

## Buffers and constants

| Tool | Params | Returns |
| --- | --- | --- |
| `inspect_cbuffer_values` | `eid`, `stage`, `slot?`, `raw=false` | Per-cbuffer `slot`, `block_index`, `name`, `bound` (`rid`, `byteOffset`, `byteSize`, `bufferSize`), decoded `variables[]`; `raw=true` adds 16-byte `float4`/`int4`/`uint4` rows |
| `read_buffer` | `rid`, `offset`, `length`, `format="raw"`, `stride?`, `eid?` | Decoded rows plus the byte range read |
| `export_buffer` | `rid`, `dest`, `eid?`, `offset=0`, `length=0`, `overwrite=false` | `path`, `rid`, `bytes`, `resource_bytes`, `sha256`, `complete`; `length=0` means the rest of the resource |

`read_buffer` formats: `raw`, `float4`, `uint4`, `int4`, `matrix`/`float4x4`/`floatMxN`,
`structured` (with `stride`, or `structured:48`). Interactive reads are capped; use
`export_buffer` for exact ranges. `export_buffer` reads in chunks internally, never shortens the
range, and does not publish a partial file.

Constant-buffer `bound.byteOffset` matters: UE-style ring buffers keep many draws in one large
resource, and `slot` may be matched by fixed bind number or reflection block index.

## Textures and images

| Tool | Params | Returns |
| --- | --- | --- |
| `inspect_texture_usage` | `rid?` or `name?`, `limit=10`, `eid_min?`, `eid_max?` | Texture metadata, `uses.{read,write}` counts, `items[]` of `eid`, `type` (read/write), usage, name; plus producer/first-read/last-write when resolvable |
| `debug_save_texture` | `rid`, `eid?`, `dest="PNG"`, `format?`, `overwrite=false`, `type_cast?` | `path`, `type_cast`, `schema_version`, `error` |
| `debug_save_overlay` | `eid`, `overlay="drawcall"`, `rid?`, `dest="PNG"` | Overlay image path plus target/overlay RIDs |
| `export_pixel_history` | `rid`, `x`, `y`, `dest`, `eid_min=0`, `eid_max=0xffffffff`, `overwrite=false` | JSON with every modification and rejection reason, `modification_count` |
| `export_shader_debug_trace` | `eid`, `x`, `y`, `dest`, `max_steps=100000`, `overwrite=false` | `path`, `eid`, `x`, `y`, `steps`, `complete`; the JSON holds per-step PS state, exact value bits, disassembly |

- `debug_save_texture.type_cast` accepts `Typeless` (default), `Float`, `UNorm`, `SNorm`, `UInt`,
  `SInt`, `Depth`, `Double`, `UScaled`, `SScaled`, and preserves the bound view interpretation of
  typeless resources. A D16 resource displayed as R16_UNorm should be exported as `UNorm`;
  otherwise the DDS labels raw integer bits as half floats.
- Overlay names: `drawcall` (alias `highlight_drawcall`), `wireframe`, `depth`, `stencil`,
  `backface_cull`, `viewport_scissor`, `clear_before_draw`, `clear_before_pass`,
  `triangle_size_draw`, `triangle_size_pass`, `quad_overdraw_draw`, `quad_overdraw_pass`.
- `export_pixel_history` and `export_shader_debug_trace` use mip0, top-left origin. The debug
  trace is the debugger's simulation of one pixel; compare it against the actual hardware output
  before claiming a value is what the GPU produced.

## Mesh and geometry

| Tool | Params | Returns |
| --- | --- | --- |
| `inspect_mesh` | `eid` | `topo`, `idx`, `inst`, `attrs[]` (input layout), `vbs[]`, `ib`, `postvs` vertex count |
| `export_mesh` | `eid`, `dest`, `overwrite=false` | OBJ `path`, `topology`, `indexed`, `vertices`, `indices`, `triangles`, `instances`, exported `attributes`, `warnings` |
| `export_postvs` | `eid`, `dest`, `first_instance=0`, `instance_count=1`, `view=0`, `max_bytes=536870912` | `manifest` path, `instances_exported`, `buffers` |

- `export_mesh` writes the VS-input mesh as OBJ. It handles `TriangleList` only
  (`unsupported_topology` otherwise), exports the base geometry once for instanced draws (a
  warning records how many instances were not expanded), and writes position/normal/texcoord when
  the input layout provides them. `attrs`/`vbs`/`ib` in `inspect_mesh` are binding facts, not a
  substitute for exported geometry.
- `export_postvs` writes into a **fresh** directory: per-instance VSOut backing buffers (one copy
  per resource), each instance's MeshFormat offsets/stride, and the original output signature.
  Raw words are preserved; it does not convert to OBJ. Geometry/task-only MeshFormat fields must
  not be read as VS output dimensions. Failures still produce a manifest marked incomplete.

## Capture inventory

| Tool | Params | Returns |
| --- | --- | --- |
| `export_capture_inventory` | `dest`, `mode="resources"` or `"pipelines"`, `after_eid=0`, `limit=64`, `overwrite=false` | `path`, `mode`, `actions_count`/`resources_count`/`pipelines_count`, `next_after_eid`, `has_more`, `complete` |

`mode="resources"` writes the whole action tree and resource list (schema v2). `mode="pipelines"`
writes full pipeline bindings for a bounded page of events — page with `after_eid`/`limit` and
keep each page separate; `has_more`/`next_after_eid` drive the loop. Per-event failures are
collected into `errors`, and the call then returns `ok=false` with `partial_inventory`. This is
the tool for reviewing a capture without RenderDoc open; it is also the largest output the server
produces.

## UE context sidecar

| Tool | Params | Returns |
| --- | --- | --- |
| `get_capture_context` | `path?`, `sidecar?` | `capture`, `sidecar` (path + top-level keys), `ctx` |
| `get_capture_hints` | `path?`, `sidecar?` | Compact `engine`, `scene`, `capture`, `selection`, `rdg`, `matches` derived from the sidecar |
| `compare_capture_contexts` | `path_a`, `path_b`, `sidecar_a?`, `sidecar_b?` | `a`, `b`, `summary.changed`, `changes[]` of `path`/`type`/`a`/`b` |

Without `path`, the active live capture's sidecar is used. Sidecar discovery and shape are in
[capture_context.md](capture_context.md).

## Artifact diffs

All four read saved JSON produced by earlier tool calls; no RenderDoc process needed.

| Tool | Compares | Summary |
| --- | --- | --- |
| `compare_pass_lists` | `list_passes` or `get_frame_packet` output | `added`/`removed`/`changed` per pass occurrence, with `stats` deltas |
| `compare_packet_artifacts` | Any compact packet JSON | Field-level `changes[]` with JSON paths |
| `compare_draw_packets` | Draw packet JSON | `shader_changed`, `io_changed`, `counts_changed` |
| `compare_texture_usage_artifacts` | `inspect_texture_usage` output | `uses_changed`, `producer_changed`, `first_read_changed`, `last_write_changed` |

Pass matching is by pass name plus occurrence index, so duplicated pass names (for example
`Colour Pass #1` twice in a frame) diff as separate entries.

## RenderDuck replay camera

Live-only, D3D11 RenderDuck builds only, and asynchronous by design.

| Tool | Params | Returns |
| --- | --- | --- |
| `get_replay_camera_state` | `include_fields=false`, `window_id?` | Capability flags (`recipe_supported`, `recipe_versions`, `recipe_passes_supported`, `world_up_axes`), pose, `busy`, `pending_update`, `scanning`, `last_error`, `scan_report`, `scan_partial`, `scan_field_count`, counts, `unresolved` |
| `configure_replay_camera` | `view`, `projection`, `fields[]`, `eid?`, `output_rid?`, `flip_y?`, `speed?`, `forward?`, `world_up?`, `enabled?`, `show?`, `expected_capture?` | Queued configuration; poll state for completion |
| `reset_replay_camera` | `expected_capture?`, `window_id?` | Disables the camera and restores original replay, keeping the visible field configuration |
| `configure_replay_camera_recipe` | `recipe`, `run=true`, `show=true`, `expected_capture?` | Starts the native recipe scan; poll until `scanning` is false |
| `apply_replay_camera_recipe` | `expected_capture?` | Explicitly accepts the last completed scan, including partial results |

Matrices are 16 mathematical row-ordered values for column-vector multiplication. Each `fields`
entry declares `semantic`, `shader` (ResourceId string), `stage`, `slot`, `offset`,
`first_event`, `last_event`, `row_major`, `row_vector`; offsets are relative to the bound CB
range. `world_up` (`+X`…`-Z`, default `+Y`) controls Q/E, yaw and the no-roll constraint;
`forward` selects camera-local `-Z`/`+Z`. `expected_capture` refuses to modify a window that has
switched captures.

A queued response proves the request was accepted, not that GPU replay succeeded. After any
configure/reset, poll `get_replay_camera_state` until `busy` and `pending_update` are false, then
check `last_error`. Recipe behavior, versions and profile links are in the root
[README](../README.md#renderduck-free-camera).
