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
| Live | 43 | 37 direct, 6 composite |
| Offline | 4 | disk and saved state only |
| Bridge-internal | 4 | dispatchable, not exposed |

<!-- END GENERATED: map-counts -->

## Live tools

Requires a frontend with a capture open.

<!-- BEGIN GENERATED: map-live -->

### Skill

| Tool | Description |
| --- | --- |
| [get_skill](tools.md#get_skill) | Return one skill's instructions, with relative links resolved to absolute paths so referenced files can be opened. Pass a key from list_skills. |
| [list_skills](tools.md#list_skills) | List the skills that ship with this server: key, name, and one line saying when to load it. Load one with get_skill before working in its area; skills carry the working rules the tools do not. |

### Capture

| Tool | Description |
| --- | --- |
| [open_capture](tools.md#open_capture) | Load a capture by path into the live qrenderdoc session. |
| [close_capture](tools.md#close_capture) | Close the active capture in one qrenderdoc bridge window. |
| [get_capture_status](tools.md#get_capture_status) | Return current capture status from the live bridge. |
| [get_capture_context](tools.md#get_capture_context) | Return UE-side context metadata attached to the active live capture. |
| [get_capture_hints](tools.md#get_capture_hints) | Return compact UE semantic hints derived from the active live capture context metadata. |
| [compare_capture_contexts](tools.md#compare_capture_contexts) | Compare UE-side context metadata between two captures. |
| [list_live_windows](tools.md#list_live_windows) | List active qrenderdoc bridge windows and their window_id values. |
| [attach_qrenderdoc](tools.md#attach_qrenderdoc) | Diagnose and attach to an active qrenderdoc bridge window. |
| [connect_live_bridge](tools.md#connect_live_bridge) | Alias for attach_qrenderdoc with explicit bridge diagnostics. |

### Search

| Tool | Description |
| --- | --- |
| [list_marker_tree](tools.md#list_marker_tree) | Write the marker hierarchy to a markdown file as a nested bullet list, one line per marker with its event id range and subtree operation counts (- <label> (<first_eid>-<last_eid>) [draw N, dispatch N], two spaces per level), and return the absolute path plus marker_count/max_depth/bytes. The range feeds eid_min/eid_max; the counts answer which pass is doing the work without fetching rows. dest defaults to <capture>.marker-tree.md beside the capture; existing files need overwrite=true. max_depth omits deeper levels, limit caps markers. |
| [find_events](tools.md#find_events) | Find events in the live capture's action tree. Filters compose: name (the row's own label, glob when the pattern holds * or ?), exclude_names (own label, glob), eid range, limit. types is required and is a whitelist (draw\|dispatch\|copy\|clear\|resolve\|marker\|action): an empty list matches nothing. There is no path filter: locate a phase with list_marker_tree, then bound its eid_min/eid_max. Each row is eid, name, type, parent_eid - no flags, no path; the tree holds the ancestry. Nothing is folded or hidden. |

### Inspect

| Tool | Description |
| --- | --- |
| [inspect_pass](tools.md#inspect_pass) | Return one draw or dispatch event's pipeline diagram: the stages it runs, each stage's shader and bindings, the rasterizer and viewports, the targets it writes, blend state, and the arguments the call was made with. Other event types are refused rather than answered with empty rows. |
| [inspect_pass_io](tools.md#inspect_pass_io) | Return what one pass writes: its de-duplicated output targets and the next consumer of each. |
| [export_capture_inventory](tools.md#export_capture_inventory) | Export all capture actions/resources or a bounded page of full pipeline bindings to JSON. |

### Inspect / resource / mesh

| Tool | Description |
| --- | --- |
| [inspect_mesh](tools.md#inspect_mesh) | Return a compact mesh summary for one event from the live capture. |
| [export_mesh](tools.md#export_mesh) | Export one live draw action's VS-input mesh to an OBJ file. |
| [export_postvs](tools.md#export_postvs) | Export raw per-instance VS output buffers and exact mesh layouts into a fresh directory. |

### Inspect / resource / texture

| Tool | Description |
| --- | --- |
| [inspect_texture_usage](tools.md#inspect_texture_usage) | Return a compact texture usage summary from the live capture. |
| [read_texture](tools.md#read_texture) | Read a rectangle of one texture subresource and decode it into texel rows using the storage format: floats for float/depth, 0..1 for UNorm/SNorm, integers for UInt/SInt/Typeless, 0..1 floats for BC1-BC5. No file is written. Default rect is the top-left 64x32 of the mip; pass x/y/width/height, mip/slice/sample and optional eid. Formats without a decoder fail with unsupported_format. |
| [export_event_textures](tools.md#export_event_textures) | Export one live event output render target or depth target to a file for before/after validation. |
| [export_texture](tools.md#export_texture) | Export one live texture resource to an image file. Use type_cast (e.g. UNorm, Float, Depth) to preserve the observed view interpretation of typeless textures; omitted keeps the legacy Typeless behavior. |
| [export_overlay_texture](tools.md#export_overlay_texture) | Export a debug overlay visualization (e.g. Highlight Drawcall) for one live event to an image file. |

### Inspect / resource / buffer

| Tool | Description |
| --- | --- |
| [read_buffer](tools.md#read_buffer) | Read a live buffer range and decode it as raw, float4, uint4, int4, matrix, or structured rows. |
| [read_cbuffer](tools.md#read_cbuffer) | Read one constant buffer's binding range and decoded variable values at a stage/event. |
| [export_buffer](tools.md#export_buffer) | Export an exact live buffer range to a local binary file with SHA256. Length0 means the remaining resource; no bytes are truncated or embedded in the response. |

### Inspect / resource / shader

| Tool | Description |
| --- | --- |
| [inspect_shader](tools.md#inspect_shader) | Return one stage's shader at one event: id, entry source name and entry point, binding list, constant buffers and input/output signature. A vertex shader additionally gets `ia` - the input assembler topology and the vertex layout - so the declared inputs can be checked against what actually feeds them. Shader text is not included; dump it with get_shader_code. |
| [get_shader_code](tools.md#get_shader_code) | Write shader source to dest when the capture has debug info, otherwise its disassembly; `kind` is `source` or `disasm`. One file per call, and the response carries only its identity. |
| [get_shader_source](tools.md#get_shader_source) | Write the shader's debug source file to dest and return which file it was plus dest, line_count, byte_count and sha256. Pick among several files with file/file_index; errors as shader_source_unavailable when the capture has no debug info. |
| [get_shader_disasm](tools.md#get_shader_disasm) | Write one stage's disassembly at one event to dest and return dest, line_count, byte_count and sha256. Text is never returned inline: a shader is thousands of lines, so paging it costs round-trips a file does not. |
| [export_shader_raw_bytes](tools.md#export_shader_raw_bytes) | Export the raw shader bytecode bound at one event/stage to a local file. |
| [export_shader_debug_trace](tools.md#export_shader_debug_trace) | Export complete pixel shader debugger states with exact value bits and disassembly. |
| [get_target_shader_encodings](tools.md#get_target_shader_encodings) | Return shader source encodings accepted for live replacement in the active capture API. |

### Inspect / resource

| Tool | Description |
| --- | --- |
| [inspect_pipeline_state](tools.md#inspect_pipeline_state) | Return a compact pipeline snapshot for one event from the live capture. |

### Debug

| Tool | Description |
| --- | --- |
| [export_pixel_history](tools.md#export_pixel_history) | Export original per-fragment pixel history and rejection reasons at a mip0 pixel. |
| [apply_shader_edit](tools.md#apply_shader_edit) | Compile source and replace the live shader bound at one event/stage for replay validation. |
| [revert_shader_edit](tools.md#revert_shader_edit) | Remove a shader replacement previously applied through apply_shader_edit. |

### Replay camera

| Tool | Description |
| --- | --- |
| [configure_replay_camera](tools.md#configure_replay_camera) | Configure RenderDuck free camera through its public API and populate its visible panel. Matrices are 16 mathematical row-ordered values (column vectors). Fields specify semantic, shader ResourceId, stage VS/HS/DS/GS/PS/CS, slot, offset, first_event, last_event, row_major and row_vector. Poll get_replay_camera_state until busy/pending_update are false; last_error reports replay failures. Requires an updated local D3D11 RenderDuck frontend. |
| [configure_replay_camera_recipe](tools.md#configure_replay_camera_recipe) | Set a data-only JSON replay recipe and optionally run it. Version 2 declares camera matrix locators and explicit pass skip/colour_bypass rules with reasons and capture SHA256/size; the bundled frontend script expands actual shader/event bindings. Poll get_replay_camera_state while scanning/busy/pending_update. Inspect scan_report, scan_partial and scan_field_count; partial results require apply_replay_camera_recipe. No arbitrary Python execution. |
| [apply_replay_camera_recipe](tools.md#apply_replay_camera_recipe) | Explicitly accept and apply the last completed camera recipe result, including a confirmed partial result. Inspect scan_report first. Poll get_replay_camera_state for replay completion. |
| [get_replay_camera_state](tools.md#get_replay_camera_state) | Read RenderDuck free-camera capability, pose, completion/error status and optionally the visible field configuration. |
| [reset_replay_camera](tools.md#reset_replay_camera) | Disable the free camera and restore original replay while retaining visible field configuration. Poll state for completion. |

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
