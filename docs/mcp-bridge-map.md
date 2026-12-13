# MCP vs Bridge Map

Overview of every MCP tool and bridge-internal method. Each name links to its section in
[tools.md](tools.md), which carries the wiring (server and bridge code links), mixin,
parameters, returns, and caveats. Rows follow the same group order as that page.

Everything between `BEGIN GENERATED` and `END GENERATED` is produced by
`scripts/generate_docs.py` from `app.py` and the bridge dispatch table; edit the script,
not the tables.

- Regenerate: `uv run python scripts/generate_docs.py write`
- Verify (CI / pre-commit): `uv run python scripts/generate_docs.py check`

## Counts

<!-- BEGIN GENERATED: map-counts -->

| Section | Count | Scope |
| --- | --- | --- |
| Live | 45 | 38 direct, 7 composite |
| Offline | 5 | disk and saved state only |
| Bridge-internal | 4 | dispatchable, not exposed |

<!-- END GENERATED: map-counts -->

## Live tools

Requires a frontend with a capture open.

<!-- BEGIN GENERATED: map-live -->

| Tool | Description |
| --- | --- |
| [close_capture](tools.md#close_capture) | Close the active capture in one qrenderdoc bridge window. |
| [find_latest_capture](tools.md#find_latest_capture) | Find the newest .rdc capture under a directory. |
| [get_capture_status](tools.md#get_capture_status) | Return current capture status from the live bridge. |
| [load_latest_capture](tools.md#load_latest_capture) | Load the newest .rdc capture into the live qrenderdoc session. |
| [open_capture](tools.md#open_capture) | Load a capture by path into the live qrenderdoc session. |
| [wait_for_new_capture](tools.md#wait_for_new_capture) | Wait for a newer .rdc capture and load it into qrenderdoc. |
| [apply_replay_camera_recipe](tools.md#apply_replay_camera_recipe) | Explicitly accept and apply the last completed camera recipe result, including a confirmed partial result. Inspect scan_report first. Poll get_replay_camera_state for replay completion. |
| [configure_replay_camera](tools.md#configure_replay_camera) | Configure RenderDuck free camera through its public API and populate its visible panel. Matrices are 16 mathematical row-ordered values (column vectors). Fields specify semantic, shader ResourceId, stage VS/HS/DS/GS/PS/CS, slot, offset, first_event, last_event, row_major and row_vector. Poll get_replay_camera_state until busy/pending_update are false; last_error reports replay failures. Requires an updated local D3D11 RenderDuck frontend. |
| [configure_replay_camera_recipe](tools.md#configure_replay_camera_recipe) | Set a data-only JSON replay recipe and optionally run it. Version 2 declares camera matrix locators and explicit pass skip/colour_bypass rules with reasons and capture SHA256/size; the bundled frontend script expands actual shader/event bindings. Poll get_replay_camera_state while scanning/busy/pending_update. Inspect scan_report, scan_partial and scan_field_count; partial results require apply_replay_camera_recipe. No arbitrary Python execution. |
| [get_replay_camera_state](tools.md#get_replay_camera_state) | Read RenderDuck free-camera capability, pose, completion/error status and optionally the visible field configuration. |
| [reset_replay_camera](tools.md#reset_replay_camera) | Disable the free camera and restore original replay while retaining visible field configuration. Poll state for completion. |
| [read_buffer](tools.md#read_buffer) | Read a live buffer range and decode it as raw, float4, uint4, int4, matrix, or structured rows. |
| [export_capture_inventory](tools.md#export_capture_inventory) | Export all capture actions/resources or a bounded page of full pipeline bindings to JSON. |
| [export_pixel_history](tools.md#export_pixel_history) | Export original per-fragment pixel history and rejection reasons at a mip0 pixel. |
| [find_events](tools.md#find_events) | Find events in the live capture's action tree. Filters compose: q, marker path, exclude_markers, exclude_names (glob), types (draw\|dispatch\|copy\|clear\|resolve\|marker\|action), eid range, limit. Returns eid, name, type, flags, marker (full ancestor path: last segment is the parent, segment count is the depth) and parent_eid. Nothing is folded or hidden. |
| [list_passes](tools.md#list_passes) | List pass markers in the live capture. |
| [debug_save_overlay](tools.md#debug_save_overlay) | Save a debug overlay texture such as Highlight Drawcall for one live event. |
| [debug_save_texture](tools.md#debug_save_texture) | Save one live texture resource to an export file. Use type_cast (e.g. UNorm, Float, Depth) to preserve the observed view interpretation of typeless textures; omitted keeps the legacy Typeless behavior. |
| [export_buffer](tools.md#export_buffer) | Export an exact live buffer range to a local binary file with SHA256. Length0 means the remaining resource; no bytes are truncated or embedded in the response. |
| [save_event_output_texture](tools.md#save_event_output_texture) | Save one live event output render target or depth target to an export file for before/after validation. |
| [export_mesh](tools.md#export_mesh) | Export one live draw action's VS-input mesh to an OBJ file. |
| [inspect_mesh](tools.md#inspect_mesh) | Return a compact mesh summary for one event from the live capture. |
| [get_draw_packet](tools.md#get_draw_packet) | Return a compact draw-level packet for the live capture. |
| [get_frame_packet](tools.md#get_frame_packet) | Return a compact frame-level packet for the live capture. |
| [get_pass_packet](tools.md#get_pass_packet) | Return a compact pass-level packet for the live capture. |
| [inspect_pipeline_state](tools.md#inspect_pipeline_state) | Return a compact pipeline snapshot for one event from the live capture. |
| [export_postvs](tools.md#export_postvs) | Export raw per-instance VS output buffers and exact mesh layouts into a fresh directory. |
| [export_shader_debug_trace](tools.md#export_shader_debug_trace) | Export complete pixel shader debugger states with exact value bits and disassembly. |
| [apply_shader_edit](tools.md#apply_shader_edit) | Compile source and replace the live shader bound at one event/stage for replay validation. |
| [export_shader_raw_bytes](tools.md#export_shader_raw_bytes) | Export the raw shader bytecode bound at one event/stage to a local file. |
| [get_shader_code](tools.md#get_shader_code) | Return shader source text when available, otherwise return disassembly from the live capture. |
| [get_shader_disasm](tools.md#get_shader_disasm) | Return shader disassembly text from the live capture with pagination support. |
| [get_shader_source](tools.md#get_shader_source) | Return shader source text from the live capture when debug/source information is available. |
| [get_target_shader_encodings](tools.md#get_target_shader_encodings) | Return shader source encodings accepted for live replacement in the active capture API. |
| [inspect_cbuffer_values](tools.md#inspect_cbuffer_values) | Return cbuffer binding ranges and actual variable values for one stage/event. |
| [inspect_shader](tools.md#inspect_shader) | Return a compact shader summary for one stage at one event from the live capture. |
| [revert_shader_edit](tools.md#revert_shader_edit) | Remove a shader replacement previously applied through apply_shader_edit. |
| [inspect_texture_usage](tools.md#inspect_texture_usage) | Return a compact texture usage summary from the live capture. |
| [attach_qrenderdoc](tools.md#attach_qrenderdoc) | Diagnose and attach to an active qrenderdoc bridge window. |
| [compare_capture_contexts](tools.md#compare_capture_contexts) | Compare UE-side context metadata between two captures. |
| [connect_live_bridge](tools.md#connect_live_bridge) | Alias for attach_qrenderdoc with explicit bridge diagnostics. |
| [get_capture_context](tools.md#get_capture_context) | Return UE-side context metadata attached to the active live capture. |
| [get_capture_hints](tools.md#get_capture_hints) | Return compact UE semantic hints derived from the active live capture context metadata. |
| [list_live_windows](tools.md#list_live_windows) | List active qrenderdoc bridge windows and their window_id values. |
| [search_draw_events_by_ue_hint](tools.md#search_draw_events_by_ue_hint) | Search live draw events using UE actor, asset, material, or component hints. |

<!-- END GENERATED: map-live -->

## Offline tools

Answer from disk, saved state, or saved artifacts; never contact the bridge.

<!-- BEGIN GENERATED: map-offline -->

| Tool | Description |
| --- | --- |
| [compare_draw_packets](tools.md#compare_draw_packets) | Compare two saved draw-packet artifacts with draw-focused summaries. |
| [compare_packet_artifacts](tools.md#compare_packet_artifacts) | Compare two saved compact JSON packet artifacts. |
| [compare_pass_lists](tools.md#compare_pass_lists) | Compare two saved pass-list or frame-packet artifacts. |
| [compare_texture_usage_artifacts](tools.md#compare_texture_usage_artifacts) | Compare two saved texture-usage artifacts with resource-flow summaries. |
| [list_captures](tools.md#list_captures) | List capture files recursively under a root directory. |

<!-- END GENERATED: map-offline -->

## Bridge-internal methods

Dispatchable inside the extension but not exposed as MCP tools.

<!-- BEGIN GENERATED: map-internal -->

| Method | Description |
| --- | --- |
| [debug_resource_ctx](tools.md#debug_resource_ctx) | Internal resource-context probe |
| [debug_resource_info](tools.md#debug_resource_info) | Internal resource-metadata probe |
| [export_texture_raw](tools.md#export_texture_raw) | Exports native subresource bytes; MCP uses the texture/buffer tools instead |
| [ping](tools.md#ping) | Liveness probe used by scripts |

<!-- END GENERATED: map-internal -->
