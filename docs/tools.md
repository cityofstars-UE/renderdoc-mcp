# Tools

One section per tool, grouped by the sections of `mcp-design.md` (skill, capture, search,
inspect with its resource sub-groups, debug, replay camera), then the offline and
bridge-internal categories. Every heading is a stable link target; the overview table
lives in [mcp-bridge-map.md](mcp-bridge-map.md).

Wiring and parameters are generated from source; returns and caveats are hand-written below
each tool. One-line descriptions live in the [overview](mcp-bridge-map.md). Do not hand-edit
the generated block; run `uv run python scripts/generate_docs.py write`.

## Conventions

- Live tools accept `window_id`; pass it whenever more than one frontend window is open.
  Without it a multi-window setup fails with `window_id_required` (see
  [bridge.md](bridge.md#discovery-and-window-selection)).
- Export tools take an explicit `dest` on the machine running RenderDoc. Existing targets are
  refused unless `overwrite=true`; `dest="PNG" | "DDS" | "HDR"` is the legacy form that picks
  a generated filename.
- Shader text never returns inline: `get_shader_disasm` / `get_shader_source` / `get_shader_code`
  require `dest` and report `line_count`, `byte_count`, `sha256`.
- `inspect_shader` carries no shader text at all; it is metadata, and a `vs` additionally gets
  `ia` (topology plus the input layout, joined against `sig.inputs` by name).
- Responses are compact. Every tool returns the envelope in [contracts.md](contracts.md);
  payloads stay summaries, with files used for bulk data.

## Tool counts

<!-- BEGIN GENERATED: tools-counts -->

**46 tools** - 42 live (36 direct across 14 classes, 6 composite), 4 offline, 4 bridge-internal.

| Group | Tools | Source |
| --- | --- | --- |
| `Skill` | 2 | [domains/skills.py:26](../bridge_extension/renderdoc_mcp_bridge/domains/skills.py#L26) |
| `Capture` | 9 | [domains/capture.py:15](../bridge_extension/renderdoc_mcp_bridge/domains/capture.py#L15) |
| `Search` | 2 | [domains/search.py:7](../bridge_extension/renderdoc_mcp_bridge/domains/search.py#L7) |
| `Inspect` | 3 | [domains/inventory.py:74](../bridge_extension/renderdoc_mcp_bridge/domains/inventory.py#L74), [domains/packets.py:6](../bridge_extension/renderdoc_mcp_bridge/domains/packets.py#L6) |
| `Inspect / resource / mesh` | 3 | [domains/mesh.py:409](../bridge_extension/renderdoc_mcp_bridge/domains/mesh.py#L409), [domains/postvs.py:20](../bridge_extension/renderdoc_mcp_bridge/domains/postvs.py#L20) |
| `Inspect / resource / texture` | 4 | [domains/export.py:10](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L10), [domains/texture.py:6](../bridge_extension/renderdoc_mcp_bridge/domains/texture.py#L6) |
| `Inspect / resource / buffer` | 3 | [domains/buffer.py:7](../bridge_extension/renderdoc_mcp_bridge/domains/buffer.py#L7), [domains/export.py:10](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L10), [domains/shader.py:14](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L14) |
| `Inspect / resource / shader` | 7 | [domains/shader_debug.py:19](../bridge_extension/renderdoc_mcp_bridge/domains/shader_debug.py#L19), [domains/shader.py:14](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L14) |
| `Inspect / resource` | 1 | [domains/pipeline.py:170](../bridge_extension/renderdoc_mcp_bridge/domains/pipeline.py#L170) |
| `Debug` | 3 | [domains/inventory.py:74](../bridge_extension/renderdoc_mcp_bridge/domains/inventory.py#L74), [domains/shader.py:14](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L14) |
| `Replay camera` | 5 | [domains/camera.py:16](../bridge_extension/renderdoc_mcp_bridge/domains/camera.py#L16) |
| Offline | 4 | `OfflineBootstrapAdapter` |
| Bridge-internal | 4 | dispatch only, not MCP |

<!-- END GENERATED: tools-counts -->

<!-- BEGIN GENERATED: tools-body -->

## Live tools

### Skill

#### get_skill

- **Shape**: `direct`
- **Server**: [runtime.py:784](../src/renderdoc_mcp/server/runtime.py#L784) -> [_get_skill](../src/renderdoc_mcp/server/runtime.py#L329)
- **Bridge**: [request_handler.py:79](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L79) -> [domains/skills.py:47](../bridge_extension/renderdoc_mcp_bridge/domains/skills.py#L47)
- **Mixin**: `SkillServiceMixin`
- **Params**: `key: str`, `window_id: str | None = None`
- **Returns**: `key`, `name`, `description`, `instructions` (the SKILL.md body with relative links resolved).

#### list_skills

- **Shape**: `direct`
- **Server**: [runtime.py:780](../src/renderdoc_mcp/server/runtime.py#L780) -> [_list_skills](../src/renderdoc_mcp/server/runtime.py#L325)
- **Bridge**: [request_handler.py:78](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L78) -> [domains/skills.py:32](../bridge_extension/renderdoc_mcp_bridge/domains/skills.py#L32)
- **Mixin**: `SkillServiceMixin`
- **Params**: `window_id: str | None = None`
- **Returns**: `count`, `skills[]` of `key`, `name`, `description`.

### Capture

#### open_capture

- **Shape**: `direct`
- **Server**: [runtime.py:745](../src/renderdoc_mcp/server/runtime.py#L745) -> [_open_capture](../src/renderdoc_mcp/server/runtime.py#L183)
- **Bridge**: [request_handler.py:47](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L47) -> [domains/capture.py:76](../bridge_extension/renderdoc_mcp_bridge/domains/capture.py#L76)
- **Mixin**: `CaptureStatusService`
- **Params**: `path: str`, `window_id: str | None = None`
- **Returns**: Capture facts; `verified` offline, `requested_path` on a load timeout.
- **Notes**: Live loads into qrenderdoc and waits for that path to become active; offline registers state and extracts a thumbnail with `renderdoccmd`.

#### close_capture

- **Shape**: `direct`
- **Server**: [runtime.py:753](../src/renderdoc_mcp/server/runtime.py#L753) -> [_close_capture](../src/renderdoc_mcp/server/runtime.py#L187)
- **Bridge**: [request_handler.py:48](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L48) -> [domains/capture.py:120](../bridge_extension/renderdoc_mcp_bridge/domains/capture.py#L120)
- **Mixin**: `CaptureStatusService`
- **Params**: `window_id: str | None = None`
- **Returns**: Capture state of that window after the close.

#### get_capture_status

- **Shape**: `direct`
- **Server**: [runtime.py:640](../src/renderdoc_mcp/server/runtime.py#L640) -> [_get_capture_status](../src/renderdoc_mcp/server/runtime.py#L179)
- **Bridge**: [request_handler.py:41](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L41) -> [domains/capture.py:41](../bridge_extension/renderdoc_mcp_bridge/domains/capture.py#L41)
- **Mixin**: `CaptureStatusService`
- **Params**: `directory: str | None = None`, `window_id: str | None = None`
- **Returns**: `loaded`, `cap`, `path`, `name`, `size`, `mtime`, `api`, `directory`, `source_type`; offline returns the persisted state.
- **Notes**: Pure in-memory read: no directory scan, so it stays fast even when the capture sits in a huge tree.

#### get_capture_context

- **Shape**: `composite`
- **Server**: [runtime.py:648](../src/renderdoc_mcp/server/runtime.py#L648) -> [_get_capture_context](../src/renderdoc_mcp/server/runtime.py#L269)
- **Bridge**: `get_capture_status` [request_handler.py:41](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L41)
- **Params**: `path: str | None = None`, `sidecar: str | None = None`
- **Returns**: `capture`, `sidecar` (path plus top-level keys), `ctx`.

#### get_capture_hints

- **Shape**: `composite`
- **Server**: [runtime.py:657](../src/renderdoc_mcp/server/runtime.py#L657) -> [_get_capture_hints](../src/renderdoc_mcp/server/runtime.py#L288)
- **Bridge**: `get_capture_status` [request_handler.py:41](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L41)
- **Params**: `path: str | None = None`, `sidecar: str | None = None`
- **Returns**: `engine`, `scene`, `capture`, `selection`, `rdg`, `matches`.

#### compare_capture_contexts

- **Shape**: `composite`
- **Server**: [runtime.py:666](../src/renderdoc_mcp/server/runtime.py#L666) -> [_compare_capture_contexts](../src/renderdoc_mcp/server/runtime.py#L307)
- **Bridge**: none
- **Params**: `path_a: str`, `path_b: str`, `sidecar_a: str | None = None`, `sidecar_b: str | None = None`
- **Returns**: `a`, `b`, `summary.changed`, `changes[]` with `path`/`type`/`a`/`b`.
- **Notes**: Walks both sidecars by JSON path; compare contexts before packet diffs.

#### list_live_windows

- **Shape**: `composite`
- **Server**: [runtime.py:614](../src/renderdoc_mcp/server/runtime.py#L614) -> [_list_live_windows](../src/renderdoc_mcp/server/runtime.py#L471)
- **Bridge**: `list_windows()` [bridge_client.py:101](../src/renderdoc_mcp/integration/bridge_client.py#L101)
- **Params**: none
- **Returns**: `count`, `windows[]` with `window_id`, `pid`, `loaded`, `capture_path`, `api`, `heartbeat_age_seconds`.
- **Notes**: Use whenever more than one frontend window may be open.

#### attach_qrenderdoc

- **Shape**: `composite`
- **Server**: [runtime.py:618](../src/renderdoc_mcp/server/runtime.py#L618) -> [_attach_qrenderdoc](../src/renderdoc_mcp/server/runtime.py#L211)
- **Bridge**: `open_capture` [request_handler.py:47](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L47); `get_capture_status` [request_handler.py:41](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L41); `list_windows()` [bridge_client.py:101](../src/renderdoc_mcp/integration/bridge_client.py#L101)
- **Params**: `window_id: str | None = None`, `path: str | None = None`, `wait: float = 10.0`
- **Returns**: `attached`, `window_id`, `window_count`, `windows`, `status`.
- **Notes**: With several live windows, omitting `window_id` fails with `window_id_required`. `connect_live_bridge` is an alias.

#### connect_live_bridge

- **Shape**: `composite`
- **Server**: [runtime.py:629](../src/renderdoc_mcp/server/runtime.py#L629) -> [_attach_qrenderdoc](../src/renderdoc_mcp/server/runtime.py#L211)
- **Bridge**: `open_capture` [request_handler.py:47](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L47); `get_capture_status` [request_handler.py:41](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L41); `list_windows()` [bridge_client.py:101](../src/renderdoc_mcp/integration/bridge_client.py#L101)
- **Params**: `window_id: str | None = None`, `path: str | None = None`, `wait: float = 10.0`
- **Returns**: Same payload as `attach_qrenderdoc`.
- **Notes**: Alias of `attach_qrenderdoc`; identical payload and failure modes.

### Search

#### list_marker_tree

- **Shape**: `direct`
- **Server**: [runtime.py:797](../src/renderdoc_mcp/server/runtime.py#L797) -> [_list_marker_tree](../src/renderdoc_mcp/server/runtime.py#L333)
- **Bridge**: [request_handler.py:50](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L50) -> [domains/search.py:193](../bridge_extension/renderdoc_mcp_bridge/domains/search.py#L193)
- **Mixin**: `EventSearchMixin`
- **Params**: `dest: str | None = None`, `max_depth: int | None = None`, `limit: int = 5000`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path` of the written markdown, plus `marker_count`, `max_depth`, `bytes`, `truncated`.
- **Notes**: The file is the tree: two spaces per level, `- <label> (<first_eid>-<last_eid>) [draw N, dispatch N]`, one line per node that owns children. The range turns a line into an `eid_min`/`eid_max` query; the counts are subtree totals, so a parent includes its children. `copy`/`clear`/`resolve` are shown only when non-zero; markers and bookkeeping rows are not counted. `dest` defaults to `<capture>.marker-tree.md` beside the capture and refuses to replace an existing file without `overwrite=true`. `max_depth` drops deeper levels, `limit` caps the marker count and appends a truncation note to the file.

#### find_events

- **Shape**: `direct`
- **Server**: [runtime.py:757](../src/renderdoc_mcp/server/runtime.py#L757) -> [_find_events](../src/renderdoc_mcp/server/runtime.py#L321)
- **Bridge**: [request_handler.py:49](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L49) -> [domains/search.py:32](../bridge_extension/renderdoc_mcp_bridge/domains/search.py#L32)
- **Mixin**: `EventSearchMixin`
- **Params**: `types: list[str]`, `name: str | None = None`, `exclude_names: list[str] | None = None`, `eid_min: int | None = None`, `eid_max: int | None = None`, `limit: int = 50`, `window_id: str | None = None`
- **Returns**: `count`, `items[]` of `eid`, `name`, `type`, `parent_eid`; an empty `types` answers with `count: 0` and `meta.hint`.
- **Notes**: Filters compose: name, name exclusion, type, and EID range - four fields, no overlap. `name` reads the row's own label; position is expressed by ids, so the way to scope a phase is `list_marker_tree` -> `eid_min`/`eid_max`, not a path substring. A row is `eid`/`name`/`type`/`parent_eid`: no path and no flags, because a path is the tree rendered once per row - `list_marker_tree` holds the ancestry. `types` is a required whitelist: pass it empty and nothing matches, which is reported as `meta.hint`. Every node that passes is returned: `len(items)` is the real count.

### Inspect

#### inspect_pass

- **Shape**: `direct`
- **Server**: [runtime.py:1203](../src/renderdoc_mcp/server/runtime.py#L1203) -> [_inspect_pass](../src/renderdoc_mcp/server/runtime.py#L432)
- **Bridge**: [request_handler.py:52](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L52) -> [domains/packets.py:91](../bridge_extension/renderdoc_mcp_bridge/domains/packets.py#L91)
- **Mixin**: `PacketServiceMixin`
- **Params**: `eid: int`, `include_hints: bool = False`, `sidecar: str | None = None`, `window_id: str | None = None`
- **Returns**: `eid`, `type`, `pipeline`, `pass`, `args`, `pipeline_state[]` - one row per running stage (`ia`/`vs`/`rs`/`ps`/`om` for a draw, `cs` for a dispatch).
- **Notes**: Rows are the stages the event actually runs, in flow order: `ia`/`vs`/`rs`/`ps`/`om` for a draw, `cs` alone for a dispatch. `hs`/`ds`/`gs` are not in the key set at all - UE's main path never enters them, so a capture that does simply shows one row fewer. A stage's `bind` omits empty categories (`uav` on a graphics event is normally absent) and an event that bound nothing has no `bind` key. `rid`/`sid` are numbers, not `"ResourceId::72290"` strings; `args` comes from the event chunk, not from action metadata, so the offsets are real. Samplers are not here - see `inspect_shader`, where a sampler sits beside the texture it modulates. `draw`/`dispatch` only: anything else is refused with `not_draw_or_dispatch` instead of returning empty rows that read like an answer.

#### inspect_pass_io

- **Shape**: `direct`
- **Server**: [runtime.py:1184](../src/renderdoc_mcp/server/runtime.py#L1184) -> [_inspect_pass_io](../src/renderdoc_mcp/server/runtime.py#L409)
- **Bridge**: [request_handler.py:51](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L51) -> [domains/packets.py:38](../bridge_extension/renderdoc_mcp_bridge/domains/packets.py#L38)
- **Mixin**: `PacketServiceMixin`
- **Params**: `marker: str | None = None`, `eid: int | None = None`, `include_hints: bool = False`, `sidecar: str | None = None`, `window_id: str | None = None`
- **Returns**: `pass` (eid, name, subtree stats) and `io.out_rt`/`io.out_ds` (written targets, each with its type/format/size and next reader).
- **Notes**: `io` lists a resource once no matter how many draws in the subtree write it, so a five-target GBuffer pass stays five entries. Direct children are `find_events` on the pass range and one event's diagram is `inspect_pass`; neither is repeated here. A `marker` is matched by substring like `find_events.name`; `eid` reads that node directly.

#### export_capture_inventory

- **Shape**: `direct`
- **Server**: [runtime.py:1157](../src/renderdoc_mcp/server/runtime.py#L1157) -> [_export_capture_inventory](../src/renderdoc_mcp/server/runtime.py#L397)
- **Bridge**: [request_handler.py:75](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L75) -> [domains/inventory.py:114](../bridge_extension/renderdoc_mcp_bridge/domains/inventory.py#L114)
- **Mixin**: `CaptureInventoryServiceMixin`
- **Params**: `dest: str`, `mode: str = 'resources'`, `after_eid: int = 0`, `limit: int = 64`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path`, `mode`, per-kind counts, `next_after_eid`, `has_more`, `complete`.
- **Notes**: `resources` writes the whole tree; `pipelines` is paged by `after_eid` + `limit`. Per-event errors return `partial_inventory` and still write the file.

### Inspect / resource / mesh

#### inspect_mesh

- **Shape**: `direct`
- **Server**: [runtime.py:1121](../src/renderdoc_mcp/server/runtime.py#L1121) -> [_inspect_mesh](../src/renderdoc_mcp/server/runtime.py#L385)
- **Bridge**: [request_handler.py:72](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L72) -> [domains/mesh.py:425](../bridge_extension/renderdoc_mcp_bridge/domains/mesh.py#L425)
- **Mixin**: `MeshServiceMixin`
- **Params**: `eid: int`, `window_id: str | None = None`
- **Returns**: `topo`, `idx`, `inst`, `attrs[]`, `vbs[]`, `ib`, `postvs`.
- **Notes**: `attrs` is the input layout and `vbs`/`ib` are bindings - not a substitute for exported geometry.

#### export_mesh

- **Shape**: `direct`
- **Server**: [runtime.py:1134](../src/renderdoc_mcp/server/runtime.py#L1134) -> [_export_mesh](../src/renderdoc_mcp/server/runtime.py#L389)
- **Bridge**: [request_handler.py:73](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L73) -> [domains/mesh.py:833](../bridge_extension/renderdoc_mcp_bridge/domains/mesh.py#L833)
- **Mixin**: `MeshServiceMixin`
- **Params**: `eid: int`, `dest: str`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: OBJ `path`, `topology`, `indexed`, `vertices`/`indices`/`triangles`, `instances`, `attributes`, `warnings`.
- **Notes**: `TriangleList` only (`unsupported_topology` otherwise). Instanced draws export base geometry once; position/normal/texcoord appear when the layout provides them.

#### export_postvs

- **Shape**: `direct`
- **Server**: [runtime.py:1151](../src/renderdoc_mcp/server/runtime.py#L1151) -> [_export_postvs](../src/renderdoc_mcp/server/runtime.py#L393)
- **Bridge**: [request_handler.py:74](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L74) -> [domains/postvs.py:21](../bridge_extension/renderdoc_mcp_bridge/domains/postvs.py#L21)
- **Mixin**: `PostVSExportServiceMixin`
- **Params**: `eid: int`, `dest: str`, `first_instance: int = 0`, `instance_count: int = 1`, `view: int = 0`, `max_bytes: int = 536870912`, `window_id: str | None = None`
- **Returns**: `manifest` path, `instances_exported`, `buffers`.
- **Notes**: Requires a fresh directory. Raw words are preserved and never converted to OBJ; an incomplete run still writes a manifest.

### Inspect / resource / texture

#### inspect_texture_usage

- **Shape**: `direct`
- **Server**: [runtime.py:1100](../src/renderdoc_mcp/server/runtime.py#L1100) -> [_inspect_texture_usage](../src/renderdoc_mcp/server/runtime.py#L381)
- **Bridge**: [request_handler.py:71](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L71) -> [domains/texture.py:7](../bridge_extension/renderdoc_mcp_bridge/domains/texture.py#L7)
- **Mixin**: `TextureServiceMixin`
- **Params**: `rid: str | None = None`, `name: str | None = None`, `limit: int = 10`, `eid_min: int | None = None`, `eid_max: int | None = None`, `window_id: str | None = None`
- **Returns**: Texture metadata, `uses`, `items[]`, plus producer/first-read/last-write when resolvable.
- **Notes**: Pass `rid` or `name`; the fallback selection can pick an unhelpful resource.

#### export_event_textures

- **Shape**: `direct`
- **Server**: [runtime.py:885](../src/renderdoc_mcp/server/runtime.py#L885) -> [_export_event_textures](../src/renderdoc_mcp/server/runtime.py#L467)
- **Bridge**: [request_handler.py:58](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L58) -> [domains/export.py:255](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L255)
- **Mixin**: `ExportServiceMixin`
- **Params**: `eid: int`, `output_index: int = 0`, `depth: bool = False`, `dest: str = 'PNG'`, `format: str | None = None`, `path: str | None = None`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path`, `format`, `rid`, `name`, `eid`, `output_index`, `depth`.

#### export_texture

- **Shape**: `direct`
- **Server**: [runtime.py:862](../src/renderdoc_mcp/server/runtime.py#L862) -> [_export_texture](../src/renderdoc_mcp/server/runtime.py#L459)
- **Bridge**: [request_handler.py:55](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L55) -> [domains/export.py:209](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L209)
- **Mixin**: `ExportServiceMixin`
- **Params**: `rid: str`, `eid: int | None = None`, `dest: str = 'PNG'`, `format: str | None = None`, `overwrite: bool = False`, `type_cast: str | None = None`, `window_id: str | None = None`
- **Returns**: `path`, `type_cast`, `schema_version`, `error`.
- **Notes**: `type_cast`: `Typeless` (default), `Float`, `UNorm`, `SNorm`, `UInt`, `SInt`, `Depth`, `Double`, `UScaled`, `SScaled`. A D16 texture viewed as R16_UNorm must be exported as `UNorm`.

#### export_overlay_texture

- **Shape**: `direct`
- **Server**: [runtime.py:829](../src/renderdoc_mcp/server/runtime.py#L829) -> [_export_overlay_texture](../src/renderdoc_mcp/server/runtime.py#L455)
- **Bridge**: [request_handler.py:59](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L59) -> [domains/export.py:314](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L314)
- **Mixin**: `ExportServiceMixin`
- **Params**: `eid: int`, `overlay: str = 'drawcall'`, `rid: str | None = None`, `dest: str = 'PNG'`, `window_id: str | None = None`
- **Returns**: `path`, `target_rid`, `overlay_rid`.
- **Notes**: Overlays: `drawcall` (alias `highlight_drawcall`), `wireframe`, `depth`, `stencil`, `backface_cull`, `viewport_scissor`, `clear_before_draw`, `clear_before_pass`, `triangle_size_draw`, `triangle_size_pass`, `quad_overdraw_draw`, `quad_overdraw_pass`.

### Inspect / resource / buffer

#### read_buffer

- **Shape**: `direct`
- **Server**: [runtime.py:1018](../src/renderdoc_mcp/server/runtime.py#L1018) -> [_read_buffer](../src/renderdoc_mcp/server/runtime.py#L365)
- **Bridge**: [request_handler.py:67](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L67) -> [domains/buffer.py:215](../bridge_extension/renderdoc_mcp_bridge/domains/buffer.py#L215)
- **Mixin**: `BufferServiceMixin`
- **Params**: `rid: str`, `offset: int`, `length: int`, `format: str = 'raw'`, `stride: int | None = None`, `eid: int | None = None`, `window_id: str | None = None`
- **Returns**: Decoded rows plus the byte range read.
- **Notes**: Formats: `raw`, `float4`, `uint4`, `int4`, `matrix`/`float4x4`/`floatMxN`, and `structured` (with `stride`, or `structured:48`). Interactive reads are capped.

#### read_cbuffer

- **Shape**: `direct`
- **Server**: [runtime.py:999](../src/renderdoc_mcp/server/runtime.py#L999) -> [_read_cbuffer](../src/renderdoc_mcp/server/runtime.py#L361)
- **Bridge**: [request_handler.py:66](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L66) -> [domains/shader.py:1422](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1422)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `slot: int | None = None`, `raw: bool = False`, `window_id: str | None = None`
- **Returns**: `cbufs[]` with `slot`, `block_index`, `name`, `bound`, decoded `variables[]`.
- **Notes**: `slot` matches the fixed bind number or falls back to the block index; `raw=true` adds 16-byte `float4`/`int4`/`uint4` rows.

#### export_buffer

- **Shape**: `direct`
- **Server**: [runtime.py:848](../src/renderdoc_mcp/server/runtime.py#L848) -> [_export_buffer](../src/renderdoc_mcp/server/runtime.py#L463)
- **Bridge**: [request_handler.py:56](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L56) -> [domains/export.py:58](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L58)
- **Mixin**: `ExportServiceMixin`
- **Params**: `rid: str`, `dest: str`, `eid: int | None = None`, `offset: int = 0`, `length: int = 0`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path`, `rid`, `bytes`, `resource_bytes`, `sha256`, `complete`.
- **Notes**: `length=0` exports the remainder. Reads are chunked, never shortened, and a partial result is never published.

### Inspect / resource / shader

#### inspect_shader

- **Shape**: `direct`
- **Server**: [runtime.py:910](../src/renderdoc_mcp/server/runtime.py#L910) -> [_inspect_shader](../src/renderdoc_mcp/server/runtime.py#L341)
- **Bridge**: [request_handler.py:61](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L61) -> [domains/shader.py:797](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L797)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `window_id: str | None = None`
- **Returns**: `shader: {sid, source, entry}`, `bind`, `bindings`, `sig`, `cbufs[]`; `ia: {topo, attrs[]}` for a vertex shader only.
- **Notes**: `bind` is stage-local, `cbufs.variables` is a preview, and `sig` maps the stage interface before disassembly work. `shader.source` is `debugInfo.entrySourceName` and is `null` when the capture has no debug info - it is not a copy of `entry`. For `vs`, `ia.attrs` is the same layout `inspect_mesh.attrs` reports (slots are sparse and authoritative); join it with `sig.inputs` by name to catch a declared `float4` fed by `Float3`.

#### get_shader_code

- **Shape**: `direct`
- **Server**: [runtime.py:1079](../src/renderdoc_mcp/server/runtime.py#L1079) -> [_get_shader_code](../src/renderdoc_mcp/server/runtime.py#L377)
- **Bridge**: [request_handler.py:70](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L70) -> [domains/shader.py:1598](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1598)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `dest: str`, `file: str | None = None`, `file_index: int = 0`, `window_id: str | None = None`
- **Returns**: `kind` (`source`/`disasm`), `shader`, `dest`, `line_count`, `byte_count`, `sha256`.
- **Notes**: Source first, disassembly fallback, so callers do not need to know which is available; `kind` says which was written.

#### get_shader_source

- **Shape**: `direct`
- **Server**: [runtime.py:1058](../src/renderdoc_mcp/server/runtime.py#L1058) -> [_get_shader_source](../src/renderdoc_mcp/server/runtime.py#L373)
- **Bridge**: [request_handler.py:69](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L69) -> [domains/shader.py:1304](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1304)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `dest: str`, `file: str | None = None`, `file_index: int = 0`, `window_id: str | None = None`
- **Returns**: `debug` block, `files[]`, the dumped `file`, `dest`, `line_count`, `byte_count`, `sha256`.
- **Notes**: Needs captured source/debug info; otherwise use `get_shader_code`. With several files, `file`/`file_index` picks one, and `files[]` says which exist.

#### get_shader_disasm

- **Shape**: `direct`
- **Server**: [runtime.py:1041](../src/renderdoc_mcp/server/runtime.py#L1041) -> [_get_shader_disasm](../src/renderdoc_mcp/server/runtime.py#L369)
- **Bridge**: [request_handler.py:68](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L68) -> [domains/shader.py:1734](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1734)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `dest: str`, `window_id: str | None = None`
- **Returns**: `shader`, `target`, `dest`, `line_count`, `byte_count`, `sha256`.
- **Notes**: File only - never inline text. Read or grep the returned `dest`; `sha256` makes a dump reproducible across runs.

#### export_shader_raw_bytes

- **Shape**: `direct`
- **Server**: [runtime.py:982](../src/renderdoc_mcp/server/runtime.py#L982) -> [_export_shader_raw_bytes](../src/renderdoc_mcp/server/runtime.py#L357)
- **Bridge**: [request_handler.py:65](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L65) -> [domains/shader.py:1205](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1205)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `dest: str`, `window_id: str | None = None`
- **Returns**: `dest`, `encoding`, `byte_count`, `sha256`.
- **Notes**: Write `.dxbc` for DXBC and `.dxil` for DXIL; the file lands on the machine running RenderDoc.

#### export_shader_debug_trace

- **Shape**: `direct`
- **Server**: [runtime.py:1178](../src/renderdoc_mcp/server/runtime.py#L1178) -> [_export_shader_debug_trace](../src/renderdoc_mcp/server/runtime.py#L405)
- **Bridge**: [request_handler.py:77](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L77) -> [domains/shader_debug.py:20](../bridge_extension/renderdoc_mcp_bridge/domains/shader_debug.py#L20)
- **Mixin**: `ShaderDebugServiceMixin`
- **Params**: `eid: int`, `x: int`, `y: int`, `dest: str`, `max_steps: int = 100000`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path`, `steps`, `complete`; the JSON holds per-step PS state with exact bits.
- **Notes**: PS only, mip0, top-left origin. The trace is the debugger's simulation of the pixel - compare it with the rendered output.

#### get_target_shader_encodings

- **Shape**: `direct`
- **Server**: [runtime.py:925](../src/renderdoc_mcp/server/runtime.py#L925) -> [_get_target_shader_encodings](../src/renderdoc_mcp/server/runtime.py#L345)
- **Bridge**: [request_handler.py:62](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L62) -> [domains/shader.py:902](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L902)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `window_id: str | None = None`
- **Returns**: `api`, `encodings[]`.

### Inspect / resource

#### inspect_pipeline_state

- **Shape**: `direct`
- **Server**: [runtime.py:816](../src/renderdoc_mcp/server/runtime.py#L816) -> [_inspect_pipeline_state](../src/renderdoc_mcp/server/runtime.py#L337)
- **Bridge**: [request_handler.py:60](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L60) -> [domains/pipeline.py:588](../bridge_extension/renderdoc_mcp_bridge/domains/pipeline.py#L588)
- **Mixin**: `PipelineStateServiceMixin`
- **Params**: `eid: int`, `window_id: str | None = None`
- **Returns**: `eid`, `api`, `ia.topo`, `sh`, `res` counts.

### Debug

#### export_pixel_history

- **Shape**: `direct`
- **Server**: [runtime.py:1171](../src/renderdoc_mcp/server/runtime.py#L1171) -> [_export_pixel_history](../src/renderdoc_mcp/server/runtime.py#L401)
- **Bridge**: [request_handler.py:76](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L76) -> [domains/inventory.py:75](../bridge_extension/renderdoc_mcp_bridge/domains/inventory.py#L75)
- **Mixin**: `CaptureInventoryServiceMixin`
- **Params**: `rid: str`, `x: int`, `y: int`, `dest: str`, `eid_min: int = 0`, `eid_max: int = 4294967295`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path`, `modification_count`, `complete`; the JSON holds modifications and rejection reasons.
- **Notes**: mip0 only, top-left origin; `eid_min`/`eid_max` bound the history.

#### apply_shader_edit

- **Shape**: `direct`
- **Server**: [runtime.py:936](../src/renderdoc_mcp/server/runtime.py#L936) -> [_apply_shader_edit](../src/renderdoc_mcp/server/runtime.py#L349)
- **Bridge**: [request_handler.py:63](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L63) -> [domains/shader.py:936](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L936)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `source: str | None = None`, `source_path: str | None = None`, `source_encoding: str = 'hlsl'`, `entry: str | None = None`, `profile: str | None = None`, `compile_cmdline: str | None = None`, `fresh_flags: bool = False`, `window_id: str | None = None`
- **Returns**: `shader` (original), `replacement_shader`, `source_encoding`, `entry`, `api`, compiler `errors`.
- **Notes**: `source_encoding`: `hlsl` (default), `dxbc`, `dxil`, `glsl`, `spirv`/`spv`, `slang`. Replacement is per event/stage, so revert before judging later events, and prove the change by re-rendering.

#### revert_shader_edit

- **Shape**: `direct`
- **Server**: [runtime.py:965](../src/renderdoc_mcp/server/runtime.py#L965) -> [_revert_shader_edit](../src/renderdoc_mcp/server/runtime.py#L353)
- **Bridge**: [request_handler.py:64](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L64) -> [domains/shader.py:1107](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1107)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int | None = None`, `stage: str | None = None`, `shader_id: str | None = None`, `window_id: str | None = None`
- **Returns**: `shader_id` (original), `freed_replacement`, `eid`, `stage`.
- **Notes**: Targets one replacement by `shader_id`, or by `eid` plus `stage`.

### Replay camera

#### configure_replay_camera

- **Shape**: `direct`
- **Server**: [runtime.py:565](../src/renderdoc_mcp/server/runtime.py#L565) -> [_configure_replay_camera](../src/renderdoc_mcp/server/runtime.py#L195)
- **Bridge**: [request_handler.py:43](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L43) -> [domains/camera.py:65](../bridge_extension/renderdoc_mcp_bridge/domains/camera.py#L65)
- **Mixin**: `ReplayCameraService`
- **Params**: `view: list[float]`, `projection: list[float]`, `fields: list[dict[str, Any]]`, `eid: int | None = None`, `output_rid: str | None = None`, `flip_y: bool | None = None`, `speed: float = 1.0`, `forward: str = '-Z'`, `world_up: str = '+Y'`, `enabled: bool = True`, `show: bool = True`, `expected_capture: str | None = None`, `window_id: str | None = None`
- **Returns**: Queued configuration; poll `get_replay_camera_state` for completion.
- **Notes**: Matrices are 16 row-ordered values for column vectors; `world_up` defaults to `+Y`; `expected_capture` refuses a window that switched captures.

#### configure_replay_camera_recipe

- **Shape**: `direct`
- **Server**: [runtime.py:588](../src/renderdoc_mcp/server/runtime.py#L588) -> [_configure_replay_camera_recipe](../src/renderdoc_mcp/server/runtime.py#L203)
- **Bridge**: [request_handler.py:45](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L45) -> [domains/camera.py:124](../bridge_extension/renderdoc_mcp_bridge/domains/camera.py#L124)
- **Mixin**: `ReplayCameraService`
- **Params**: `recipe: dict[str, Any]`, `run: bool = True`, `show: bool = True`, `expected_capture: str | None = None`, `window_id: str | None = None`
- **Returns**: Scan start plus queue state; poll until `scanning` is false.
- **Notes**: An empty recipe runs no scanner. Partial scans need an explicit `apply_replay_camera_recipe`; no arbitrary Python runs inside RenderDoc.

#### apply_replay_camera_recipe

- **Shape**: `direct`
- **Server**: [runtime.py:598](../src/renderdoc_mcp/server/runtime.py#L598) -> [_apply_replay_camera_recipe](../src/renderdoc_mcp/server/runtime.py#L207)
- **Bridge**: [request_handler.py:46](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L46) -> [domains/camera.py:154](../bridge_extension/renderdoc_mcp_bridge/domains/camera.py#L154)
- **Mixin**: `ReplayCameraService`
- **Params**: `expected_capture: str | None = None`, `window_id: str | None = None`
- **Returns**: Apply result for the last scan plus the queued replay state; poll `get_replay_camera_state`.
- **Notes**: Inspect `scan_report` first: a queued response does not prove GPU replay succeeded.

#### get_replay_camera_state

- **Shape**: `direct`
- **Server**: [runtime.py:554](../src/renderdoc_mcp/server/runtime.py#L554) -> [_get_replay_camera_state](../src/renderdoc_mcp/server/runtime.py#L191)
- **Bridge**: [request_handler.py:42](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L42) -> [domains/camera.py:57](../bridge_extension/renderdoc_mcp_bridge/domains/camera.py#L57)
- **Mixin**: `ReplayCameraService`
- **Params**: `include_fields: bool = False`, `expected_capture: str | None = None`, `window_id: str | None = None`
- **Returns**: Capabilities, pose, `busy`, `pending_update`, `scanning`, `last_error`, `scan_report`, counts, `unresolved`.
- **Notes**: Poll until `busy` and `pending_update` are false, then read `last_error`.

#### reset_replay_camera

- **Shape**: `direct`
- **Server**: [runtime.py:606](../src/renderdoc_mcp/server/runtime.py#L606) -> [_reset_replay_camera](../src/renderdoc_mcp/server/runtime.py#L199)
- **Bridge**: [request_handler.py:44](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L44) -> [domains/camera.py:110](../bridge_extension/renderdoc_mcp_bridge/domains/camera.py#L110)
- **Mixin**: `ReplayCameraService`
- **Params**: `expected_capture: str | None = None`, `window_id: str | None = None`
- **Returns**: Queued reset; poll `get_replay_camera_state` for completion.
- **Notes**: Keeps the visible field configuration; poll until the queue clears.

## Offline tools

Handled by `OfflineBootstrapAdapter`; no bridge contact, no RenderDoc process.

### compare_draw_packets

- **Shape**: `offline`
- **Server**: [runtime.py:719](../src/renderdoc_mcp/server/runtime.py#L719) -> [_compare_draw_packets](../src/renderdoc_mcp/server/runtime.py#L84) -> [adapter.py:116](../src/renderdoc_mcp/offline/adapter.py#L116)
- **Params**: `file_a: str`, `file_b: str`
- **Returns**: `a`, `b`, `summary.shader_changed`/`bindings_changed`/`args_changed`.
- **Notes**: Reads JSON saved by earlier tool calls; no RenderDoc process needed.

### compare_packet_artifacts

- **Shape**: `offline`
- **Server**: [runtime.py:706](../src/renderdoc_mcp/server/runtime.py#L706) -> [_compare_packet_artifacts](../src/renderdoc_mcp/server/runtime.py#L77) -> [adapter.py:113](../src/renderdoc_mcp/offline/adapter.py#L113)
- **Params**: `file_a: str`, `file_b: str`
- **Returns**: `a`, `b`, `summary.changed`, field-level `changes[]`.
- **Notes**: Reads JSON saved by earlier tool calls; no RenderDoc process needed.

### compare_pass_lists

- **Shape**: `offline`
- **Server**: [runtime.py:693](../src/renderdoc_mcp/server/runtime.py#L693) -> [_compare_pass_lists](../src/renderdoc_mcp/server/runtime.py#L70) -> [adapter.py:110](../src/renderdoc_mcp/offline/adapter.py#L110)
- **Params**: `file_a: str`, `file_b: str`
- **Returns**: `a`, `b`, `summary`, plus `added`/`removed`/`changed` per pass occurrence.
- **Notes**: Passes match by name plus occurrence index, so duplicated pass names diff as separate entries.

### compare_texture_usage_artifacts

- **Shape**: `offline`
- **Server**: [runtime.py:732](../src/renderdoc_mcp/server/runtime.py#L732) -> [_compare_texture_usage_artifacts](../src/renderdoc_mcp/server/runtime.py#L91) -> [adapter.py:119](../src/renderdoc_mcp/offline/adapter.py#L119)
- **Params**: `file_a: str`, `file_b: str`
- **Returns**: `summary.uses_changed`/`producer_changed`/`first_read_changed`/`last_write_changed`.
- **Notes**: Reads JSON saved by earlier tool calls; no RenderDoc process needed.

## Bridge-internal methods

Dispatchable in `request_handler.py` but not exposed through MCP.

### debug_resource_ctx

- **Shape**: `bridge-internal`
- **Bridge**: [request_handler.py:53](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L53) -> [domains/export.py:142](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L142)
- **Mixin**: `ExportServiceMixin`
- **Note**: Internal resource-context probe

### debug_resource_info

- **Shape**: `bridge-internal`
- **Bridge**: [request_handler.py:54](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L54) -> [domains/export.py:167](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L167)
- **Mixin**: `ExportServiceMixin`
- **Note**: Internal resource-metadata probe

### export_texture_raw

- **Shape**: `bridge-internal`
- **Bridge**: [request_handler.py:57](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L57) -> [domains/export.py:11](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L11)
- **Mixin**: `ExportServiceMixin`
- **Note**: Exports native subresource bytes; MCP uses the texture/buffer tools instead

### ping

- **Shape**: `bridge-internal`
- **Bridge**: [request_handler.py:40](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L40)
- **Note**: Liveness probe used by scripts

<!-- END GENERATED: tools-body -->
