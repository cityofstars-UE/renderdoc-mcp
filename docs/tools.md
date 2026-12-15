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

**47 tools** - 43 live (37 direct across 14 classes, 6 composite), 4 offline, 4 bridge-internal.

| Group | Tools | Source |
| --- | --- | --- |
| `Skill` | 2 | [domains/skills.py:26](../bridge_extension/renderdoc_mcp_bridge/domains/skills.py#L26) |
| `Capture` | 9 | [domains/capture.py:15](../bridge_extension/renderdoc_mcp_bridge/domains/capture.py#L15) |
| `Search` | 2 | [domains/search.py:7](../bridge_extension/renderdoc_mcp_bridge/domains/search.py#L7) |
| `Inspect` | 3 | [domains/inventory.py:74](../bridge_extension/renderdoc_mcp_bridge/domains/inventory.py#L74), [domains/packets.py:6](../bridge_extension/renderdoc_mcp_bridge/domains/packets.py#L6) |
| `Inspect / resource / mesh` | 3 | [domains/mesh.py:409](../bridge_extension/renderdoc_mcp_bridge/domains/mesh.py#L409), [domains/postvs.py:20](../bridge_extension/renderdoc_mcp_bridge/domains/postvs.py#L20) |
| `Inspect / resource / texture` | 5 | [domains/export.py:10](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L10), [domains/texture.py:9](../bridge_extension/renderdoc_mcp_bridge/domains/texture.py#L9) |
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
- **Server**: [runtime.py:789](../src/renderdoc_mcp/server/runtime.py#L789) -> [_get_skill](../src/renderdoc_mcp/server/runtime.py#L330)
- **Bridge**: [request_handler.py:80](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L80) -> [domains/skills.py:47](../bridge_extension/renderdoc_mcp_bridge/domains/skills.py#L47)
- **Mixin**: `SkillServiceMixin`
- **Params**: `key: str`, `window_id: str | None = None`
- **Returns**: `key`, `name`, `description`, `instructions` (the SKILL.md body with relative links resolved).

#### list_skills

- **Shape**: `direct`
- **Server**: [runtime.py:785](../src/renderdoc_mcp/server/runtime.py#L785) -> [_list_skills](../src/renderdoc_mcp/server/runtime.py#L326)
- **Bridge**: [request_handler.py:79](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L79) -> [domains/skills.py:32](../bridge_extension/renderdoc_mcp_bridge/domains/skills.py#L32)
- **Mixin**: `SkillServiceMixin`
- **Params**: `window_id: str | None = None`
- **Returns**: `count`, `skills[]` of `key`, `name`, `description`.

### Capture

#### open_capture

- **Shape**: `direct`
- **Server**: [runtime.py:750](../src/renderdoc_mcp/server/runtime.py#L750) -> [_open_capture](../src/renderdoc_mcp/server/runtime.py#L184)
- **Bridge**: [request_handler.py:47](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L47) -> [domains/capture.py:76](../bridge_extension/renderdoc_mcp_bridge/domains/capture.py#L76)
- **Mixin**: `CaptureStatusService`
- **Params**: `path: str`, `window_id: str | None = None`
- **Returns**: Capture facts; `verified` offline, `requested_path` on a load timeout.
- **Notes**: Live loads into qrenderdoc and waits for that path to become active; offline registers state and extracts a thumbnail with `renderdoccmd`.

#### close_capture

- **Shape**: `direct`
- **Server**: [runtime.py:758](../src/renderdoc_mcp/server/runtime.py#L758) -> [_close_capture](../src/renderdoc_mcp/server/runtime.py#L188)
- **Bridge**: [request_handler.py:48](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L48) -> [domains/capture.py:120](../bridge_extension/renderdoc_mcp_bridge/domains/capture.py#L120)
- **Mixin**: `CaptureStatusService`
- **Params**: `window_id: str | None = None`
- **Returns**: Capture state of that window after the close.

#### get_capture_status

- **Shape**: `direct`
- **Server**: [runtime.py:645](../src/renderdoc_mcp/server/runtime.py#L645) -> [_get_capture_status](../src/renderdoc_mcp/server/runtime.py#L180)
- **Bridge**: [request_handler.py:41](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L41) -> [domains/capture.py:41](../bridge_extension/renderdoc_mcp_bridge/domains/capture.py#L41)
- **Mixin**: `CaptureStatusService`
- **Params**: `directory: str | None = None`, `window_id: str | None = None`
- **Returns**: `loaded`, `cap`, `path`, `name`, `size`, `mtime`, `api`, `directory`, `source_type`; offline returns the persisted state.
- **Notes**: Pure in-memory read: no directory scan, so it stays fast even when the capture sits in a huge tree.

#### get_capture_context

- **Shape**: `composite`
- **Server**: [runtime.py:653](../src/renderdoc_mcp/server/runtime.py#L653) -> [_get_capture_context](../src/renderdoc_mcp/server/runtime.py#L270)
- **Bridge**: `get_capture_status` [request_handler.py:41](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L41)
- **Params**: `path: str | None = None`, `sidecar: str | None = None`
- **Returns**: `capture`, `sidecar` (path plus top-level keys), `ctx`.

#### get_capture_hints

- **Shape**: `composite`
- **Server**: [runtime.py:662](../src/renderdoc_mcp/server/runtime.py#L662) -> [_get_capture_hints](../src/renderdoc_mcp/server/runtime.py#L289)
- **Bridge**: `get_capture_status` [request_handler.py:41](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L41)
- **Params**: `path: str | None = None`, `sidecar: str | None = None`
- **Returns**: `engine`, `scene`, `capture`, `selection`, `rdg`, `matches`.

#### compare_capture_contexts

- **Shape**: `composite`
- **Server**: [runtime.py:671](../src/renderdoc_mcp/server/runtime.py#L671) -> [_compare_capture_contexts](../src/renderdoc_mcp/server/runtime.py#L308)
- **Bridge**: none
- **Params**: `path_a: str`, `path_b: str`, `sidecar_a: str | None = None`, `sidecar_b: str | None = None`
- **Returns**: `a`, `b`, `summary.changed`, `changes[]` with `path`/`type`/`a`/`b`.
- **Notes**: Walks both sidecars by JSON path; compare contexts before packet diffs.

#### list_live_windows

- **Shape**: `composite`
- **Server**: [runtime.py:619](../src/renderdoc_mcp/server/runtime.py#L619) -> [_list_live_windows](../src/renderdoc_mcp/server/runtime.py#L476)
- **Bridge**: `list_windows()` [bridge_client.py:101](../src/renderdoc_mcp/integration/bridge_client.py#L101)
- **Params**: none
- **Returns**: `count`, `windows[]` with `window_id`, `pid`, `loaded`, `capture_path`, `api`, `heartbeat_age_seconds`.
- **Notes**: Use whenever more than one frontend window may be open.

#### attach_qrenderdoc

- **Shape**: `composite`
- **Server**: [runtime.py:623](../src/renderdoc_mcp/server/runtime.py#L623) -> [_attach_qrenderdoc](../src/renderdoc_mcp/server/runtime.py#L212)
- **Bridge**: `open_capture` [request_handler.py:47](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L47); `get_capture_status` [request_handler.py:41](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L41); `list_windows()` [bridge_client.py:101](../src/renderdoc_mcp/integration/bridge_client.py#L101)
- **Params**: `window_id: str | None = None`, `path: str | None = None`, `wait: float = 10.0`
- **Returns**: `attached`, `window_id`, `window_count`, `windows`, `status`.
- **Notes**: With several live windows, omitting `window_id` fails with `window_id_required`. `connect_live_bridge` is an alias.

#### connect_live_bridge

- **Shape**: `composite`
- **Server**: [runtime.py:634](../src/renderdoc_mcp/server/runtime.py#L634) -> [_attach_qrenderdoc](../src/renderdoc_mcp/server/runtime.py#L212)
- **Bridge**: `open_capture` [request_handler.py:47](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L47); `get_capture_status` [request_handler.py:41](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L41); `list_windows()` [bridge_client.py:101](../src/renderdoc_mcp/integration/bridge_client.py#L101)
- **Params**: `window_id: str | None = None`, `path: str | None = None`, `wait: float = 10.0`
- **Returns**: Same payload as `attach_qrenderdoc`.
- **Notes**: Alias of `attach_qrenderdoc`; identical payload and failure modes.

### Search

#### list_marker_tree

- **Shape**: `direct`
- **Server**: [runtime.py:802](../src/renderdoc_mcp/server/runtime.py#L802) -> [_list_marker_tree](../src/renderdoc_mcp/server/runtime.py#L334)
- **Bridge**: [request_handler.py:50](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L50) -> [domains/search.py:193](../bridge_extension/renderdoc_mcp_bridge/domains/search.py#L193)
- **Mixin**: `EventSearchMixin`
- **Params**: `dest: str | None = None`, `max_depth: int | None = None`, `limit: int = 5000`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path` of the written markdown, plus `marker_count`, `max_depth`, `bytes`, `truncated`.
- **Notes**: The file is the tree: two spaces per level, `- <label> (<first_eid>-<last_eid>) [draw N, dispatch N]`, one line per node that owns children. The range turns a line into an `eid_min`/`eid_max` query; the counts are subtree totals, so a parent includes its children. `copy`/`clear`/`resolve` are shown only when non-zero; markers and bookkeeping rows are not counted. `dest` defaults to `<capture>.marker-tree.md` beside the capture and refuses to replace an existing file without `overwrite=true`. `max_depth` drops deeper levels, `limit` caps the marker count and appends a truncation note to the file.

#### find_events

- **Shape**: `direct`
- **Server**: [runtime.py:762](../src/renderdoc_mcp/server/runtime.py#L762) -> [_find_events](../src/renderdoc_mcp/server/runtime.py#L322)
- **Bridge**: [request_handler.py:49](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L49) -> [domains/search.py:32](../bridge_extension/renderdoc_mcp_bridge/domains/search.py#L32)
- **Mixin**: `EventSearchMixin`
- **Params**: `types: list[str]`, `name: str | None = None`, `exclude_names: list[str] | None = None`, `eid_min: int | None = None`, `eid_max: int | None = None`, `limit: int = 50`, `window_id: str | None = None`
- **Returns**: `count`, `items[]` of `eid`, `name`, `type`, `parent_eid`; an empty `types` answers with `count: 0` and `meta.hint`.
- **Notes**: Filters compose: name, name exclusion, type, and EID range - four fields, no overlap. `name` reads the row's own label; position is expressed by ids, so the way to scope a phase is `list_marker_tree` -> `eid_min`/`eid_max`, not a path substring. A row is `eid`/`name`/`type`/`parent_eid`: no path and no flags, because a path is the tree rendered once per row - `list_marker_tree` holds the ancestry. `types` is a required whitelist: pass it empty and nothing matches, which is reported as `meta.hint`. Every node that passes is returned: `len(items)` is the real count.

### Inspect

#### inspect_pass

- **Shape**: `direct`
- **Server**: [runtime.py:1237](../src/renderdoc_mcp/server/runtime.py#L1237) -> [_inspect_pass](../src/renderdoc_mcp/server/runtime.py#L437)
- **Bridge**: [request_handler.py:52](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L52) -> [domains/packets.py:91](../bridge_extension/renderdoc_mcp_bridge/domains/packets.py#L91)
- **Mixin**: `PacketServiceMixin`
- **Params**: `eid: int`, `include_hints: bool = False`, `sidecar: str | None = None`, `window_id: str | None = None`
- **Returns**: `eid`, `type`, `pipeline`, `pass`, `args`, `pipeline_state[]` - one row per running stage (`ia`/`vs`/`rs`/`ps`/`om` for a draw, `cs` for a dispatch).
- **Notes**: Rows are the stages the event actually runs, in flow order: `ia`/`vs`/`rs`/`ps`/`om` for a draw, `cs` alone for a dispatch. `hs`/`ds`/`gs` are not in the key set at all - UE's main path never enters them, so a capture that does simply shows one row fewer. A stage's `bind` omits empty categories (`uav` on a graphics event is normally absent) and an event that bound nothing has no `bind` key. `rid`/`sid` are numbers, not `"ResourceId::72290"` strings; `args` comes from the event chunk, not from action metadata, so the offsets are real. Samplers are not here - see `inspect_shader`, where a sampler sits beside the texture it modulates. `draw`/`dispatch` only: anything else is refused with `not_draw_or_dispatch` instead of returning empty rows that read like an answer.

#### inspect_pass_io

- **Shape**: `direct`
- **Server**: [runtime.py:1218](../src/renderdoc_mcp/server/runtime.py#L1218) -> [_inspect_pass_io](../src/renderdoc_mcp/server/runtime.py#L414)
- **Bridge**: [request_handler.py:51](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L51) -> [domains/packets.py:38](../bridge_extension/renderdoc_mcp_bridge/domains/packets.py#L38)
- **Mixin**: `PacketServiceMixin`
- **Params**: `marker: str | None = None`, `eid: int | None = None`, `include_hints: bool = False`, `sidecar: str | None = None`, `window_id: str | None = None`
- **Returns**: `pass` (eid, name, subtree stats) and `io.out_rt`/`io.out_ds` (written targets, each with its type/format/size and next reader).
- **Notes**: `io` lists a resource once no matter how many draws in the subtree write it, so a five-target GBuffer pass stays five entries. Direct children are `find_events` on the pass range and one event's diagram is `inspect_pass`; neither is repeated here. A `marker` is matched by substring like `find_events.name`; `eid` reads that node directly.

#### export_capture_inventory

- **Shape**: `direct`
- **Server**: [runtime.py:1191](../src/renderdoc_mcp/server/runtime.py#L1191) -> [_export_capture_inventory](../src/renderdoc_mcp/server/runtime.py#L402)
- **Bridge**: [request_handler.py:76](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L76) -> [domains/inventory.py:114](../bridge_extension/renderdoc_mcp_bridge/domains/inventory.py#L114)
- **Mixin**: `CaptureInventoryServiceMixin`
- **Params**: `dest: str`, `mode: str = 'resources'`, `after_eid: int = 0`, `limit: int = 64`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path`, `mode`, per-kind counts, `next_after_eid`, `has_more`, `complete`.
- **Notes**: `resources` writes the whole tree; `pipelines` is paged by `after_eid` + `limit`. Per-event errors return `partial_inventory` and still write the file.

### Inspect / resource / mesh

#### inspect_mesh

- **Shape**: `direct`
- **Server**: [runtime.py:1155](../src/renderdoc_mcp/server/runtime.py#L1155) -> [_inspect_mesh](../src/renderdoc_mcp/server/runtime.py#L390)
- **Bridge**: [request_handler.py:73](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L73) -> [domains/mesh.py:425](../bridge_extension/renderdoc_mcp_bridge/domains/mesh.py#L425)
- **Mixin**: `MeshServiceMixin`
- **Params**: `eid: int`, `window_id: str | None = None`
- **Returns**: `topo`, `idx`, `inst`, `attrs[]`, `vbs[]`, `ib`, `postvs`.
- **Notes**: `attrs` is the input layout and `vbs`/`ib` are bindings - not a substitute for exported geometry.

#### export_mesh

- **Shape**: `direct`
- **Server**: [runtime.py:1168](../src/renderdoc_mcp/server/runtime.py#L1168) -> [_export_mesh](../src/renderdoc_mcp/server/runtime.py#L394)
- **Bridge**: [request_handler.py:74](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L74) -> [domains/mesh.py:833](../bridge_extension/renderdoc_mcp_bridge/domains/mesh.py#L833)
- **Mixin**: `MeshServiceMixin`
- **Params**: `eid: int`, `dest: str`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: OBJ `path`, `topology`, `indexed`, `vertices`/`indices`/`triangles`, `instances`, `attributes`, `warnings`.
- **Notes**: `TriangleList` only (`unsupported_topology` otherwise). Instanced draws export base geometry once; position/normal/texcoord appear when the layout provides them.

#### export_postvs

- **Shape**: `direct`
- **Server**: [runtime.py:1185](../src/renderdoc_mcp/server/runtime.py#L1185) -> [_export_postvs](../src/renderdoc_mcp/server/runtime.py#L398)
- **Bridge**: [request_handler.py:75](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L75) -> [domains/postvs.py:21](../bridge_extension/renderdoc_mcp_bridge/domains/postvs.py#L21)
- **Mixin**: `PostVSExportServiceMixin`
- **Params**: `eid: int`, `dest: str`, `first_instance: int = 0`, `instance_count: int = 1`, `view: int = 0`, `max_bytes: int = 536870912`, `window_id: str | None = None`
- **Returns**: `manifest` path, `instances_exported`, `buffers`.
- **Notes**: Requires a fresh directory. Raw words are preserved and never converted to OBJ; an incomplete run still writes a manifest.

### Inspect / resource / texture

#### inspect_texture_usage

- **Shape**: `direct`
- **Server**: [runtime.py:1134](../src/renderdoc_mcp/server/runtime.py#L1134) -> [_inspect_texture_usage](../src/renderdoc_mcp/server/runtime.py#L386)
- **Bridge**: [request_handler.py:72](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L72) -> [domains/texture.py:172](../bridge_extension/renderdoc_mcp_bridge/domains/texture.py#L172)
- **Mixin**: `TextureServiceMixin`
- **Params**: `rid: str | None = None`, `name: str | None = None`, `limit: int = 10`, `eid_min: int | None = None`, `eid_max: int | None = None`, `window_id: str | None = None`
- **Returns**: Texture metadata, `uses`, `items[]`, plus producer/first-read/last-write when resolvable.
- **Notes**: Pass `rid` or `name`; the fallback selection can pick an unhelpful resource.

#### read_texture

- **Shape**: `direct`
- **Server**: [runtime.py:1046](../src/renderdoc_mcp/server/runtime.py#L1046) -> [_read_texture](../src/renderdoc_mcp/server/runtime.py#L370)
- **Bridge**: [request_handler.py:68](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L68) -> [domains/texture.py:15](../bridge_extension/renderdoc_mcp_bridge/domains/texture.py#L15)
- **Mixin**: `TextureServiceMixin`
- **Params**: `rid: str`, `mip: int = 0`, `slice: int = 0`, `sample: int = 0`, `x: int = 0`, `y: int = 0`, `width: int | None = None`, `height: int | None = None`, `eid: int | None = None`, `window_id: str | None = None`
- **Returns**: `rid`, `name`, `format`, `sub`, `size` (mip dims), `rect`, `rows[]` of `y` plus per-texel `values[]`, `row_count`, `truncated`.
- **Notes**: Values decode in the texture's storage format: floats for Float/Depth, 0..1 for UNorm/UNormSRGB, -1..1 for SNorm, ints for UInt/SInt/Typeless, 0..1 floats for BC1-BC5. Default rect is the top-left 64x32 of the mip; `width`/`height` are clipped to the mip and to 512x256 (`truncated=true`). `slice` is the array slice, cubemap face or 3D z plane; `sample` picks the MSAA sample. BC6/BC7, ETC, ASTC, YUV, PVRTC and D16S8 fail with `unsupported_format`. No file is written; `export_texture` is the image path.

#### export_event_textures

- **Shape**: `direct`
- **Server**: [runtime.py:890](../src/renderdoc_mcp/server/runtime.py#L890) -> [_export_event_textures](../src/renderdoc_mcp/server/runtime.py#L472)
- **Bridge**: [request_handler.py:58](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L58) -> [domains/export.py:255](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L255)
- **Mixin**: `ExportServiceMixin`
- **Params**: `eid: int`, `output_index: int = 0`, `depth: bool = False`, `dest: str = 'PNG'`, `format: str | None = None`, `path: str | None = None`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path`, `format`, `rid`, `name`, `eid`, `output_index`, `depth`.

#### export_texture

- **Shape**: `direct`
- **Server**: [runtime.py:867](../src/renderdoc_mcp/server/runtime.py#L867) -> [_export_texture](../src/renderdoc_mcp/server/runtime.py#L464)
- **Bridge**: [request_handler.py:55](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L55) -> [domains/export.py:209](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L209)
- **Mixin**: `ExportServiceMixin`
- **Params**: `rid: str`, `eid: int | None = None`, `dest: str = 'PNG'`, `format: str | None = None`, `overwrite: bool = False`, `type_cast: str | None = None`, `window_id: str | None = None`
- **Returns**: `path`, `type_cast`, `schema_version`, `error`.
- **Notes**: `type_cast`: `Typeless` (default), `Float`, `UNorm`, `SNorm`, `UInt`, `SInt`, `Depth`, `Double`, `UScaled`, `SScaled`. A D16 texture viewed as R16_UNorm must be exported as `UNorm`.

#### export_overlay_texture

- **Shape**: `direct`
- **Server**: [runtime.py:834](../src/renderdoc_mcp/server/runtime.py#L834) -> [_export_overlay_texture](../src/renderdoc_mcp/server/runtime.py#L460)
- **Bridge**: [request_handler.py:59](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L59) -> [domains/export.py:314](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L314)
- **Mixin**: `ExportServiceMixin`
- **Params**: `eid: int`, `overlay: str = 'drawcall'`, `rid: str | None = None`, `dest: str = 'PNG'`, `window_id: str | None = None`
- **Returns**: `path`, `target_rid`, `overlay_rid`.
- **Notes**: Overlays: `drawcall` (alias `highlight_drawcall`), `wireframe`, `depth`, `stencil`, `backface_cull`, `viewport_scissor`, `clear_before_draw`, `clear_before_pass`, `triangle_size_draw`, `triangle_size_pass`, `quad_overdraw_draw`, `quad_overdraw_pass`.

### Inspect / resource / buffer

#### read_buffer

- **Shape**: `direct`
- **Server**: [runtime.py:1023](../src/renderdoc_mcp/server/runtime.py#L1023) -> [_read_buffer](../src/renderdoc_mcp/server/runtime.py#L366)
- **Bridge**: [request_handler.py:67](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L67) -> [domains/buffer.py:215](../bridge_extension/renderdoc_mcp_bridge/domains/buffer.py#L215)
- **Mixin**: `BufferServiceMixin`
- **Params**: `rid: str`, `offset: int`, `length: int`, `format: str = 'raw'`, `stride: int | None = None`, `eid: int | None = None`, `window_id: str | None = None`
- **Returns**: Decoded rows plus the byte range read.
- **Notes**: Formats: `raw`, `float4`, `uint4`, `int4`, `matrix`/`float4x4`/`floatMxN`, and `structured` (with `stride`, or `structured:48`). Interactive reads are capped.

#### read_cbuffer

- **Shape**: `direct`
- **Server**: [runtime.py:1004](../src/renderdoc_mcp/server/runtime.py#L1004) -> [_read_cbuffer](../src/renderdoc_mcp/server/runtime.py#L362)
- **Bridge**: [request_handler.py:66](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L66) -> [domains/shader.py:1422](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1422)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `slot: int | None = None`, `raw: bool = False`, `window_id: str | None = None`
- **Returns**: `cbufs[]` with `slot`, `block_index`, `name`, `bound`, decoded `variables[]`.
- **Notes**: `slot` matches the fixed bind number or falls back to the block index; `raw=true` adds 16-byte `float4`/`int4`/`uint4` rows.

#### export_buffer

- **Shape**: `direct`
- **Server**: [runtime.py:853](../src/renderdoc_mcp/server/runtime.py#L853) -> [_export_buffer](../src/renderdoc_mcp/server/runtime.py#L468)
- **Bridge**: [request_handler.py:56](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L56) -> [domains/export.py:58](../bridge_extension/renderdoc_mcp_bridge/domains/export.py#L58)
- **Mixin**: `ExportServiceMixin`
- **Params**: `rid: str`, `dest: str`, `eid: int | None = None`, `offset: int = 0`, `length: int = 0`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path`, `rid`, `bytes`, `resource_bytes`, `sha256`, `complete`.
- **Notes**: `length=0` exports the remainder. Reads are chunked, never shortened, and a partial result is never published.

### Inspect / resource / shader

#### inspect_shader

- **Shape**: `direct`
- **Server**: [runtime.py:915](../src/renderdoc_mcp/server/runtime.py#L915) -> [_inspect_shader](../src/renderdoc_mcp/server/runtime.py#L342)
- **Bridge**: [request_handler.py:61](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L61) -> [domains/shader.py:797](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L797)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `window_id: str | None = None`
- **Returns**: `shader: {sid, source, entry}`, `bind`, `bindings`, `sig`, `cbufs[]`; `ia: {topo, attrs[]}` for a vertex shader only.
- **Notes**: `bind` is stage-local, `cbufs.variables` is a preview, and `sig` maps the stage interface before disassembly work. `shader.source` is `debugInfo.entrySourceName` and is `null` when the capture has no debug info - it is not a copy of `entry`. For `vs`, `ia.attrs` is the same layout `inspect_mesh.attrs` reports (slots are sparse and authoritative); join it with `sig.inputs` by name to catch a declared `float4` fed by `Float3`.

#### get_shader_code

- **Shape**: `direct`
- **Server**: [runtime.py:1113](../src/renderdoc_mcp/server/runtime.py#L1113) -> [_get_shader_code](../src/renderdoc_mcp/server/runtime.py#L382)
- **Bridge**: [request_handler.py:71](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L71) -> [domains/shader.py:1598](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1598)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `dest: str`, `file: str | None = None`, `file_index: int = 0`, `window_id: str | None = None`
- **Returns**: `kind` (`source`/`disasm`), `shader`, `dest`, `line_count`, `byte_count`, `sha256`.
- **Notes**: Source first, disassembly fallback, so callers do not need to know which is available; `kind` says which was written.

#### get_shader_source

- **Shape**: `direct`
- **Server**: [runtime.py:1092](../src/renderdoc_mcp/server/runtime.py#L1092) -> [_get_shader_source](../src/renderdoc_mcp/server/runtime.py#L378)
- **Bridge**: [request_handler.py:70](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L70) -> [domains/shader.py:1304](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1304)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `dest: str`, `file: str | None = None`, `file_index: int = 0`, `window_id: str | None = None`
- **Returns**: `debug` block, `files[]`, the dumped `file`, `dest`, `line_count`, `byte_count`, `sha256`.
- **Notes**: Needs captured source/debug info; otherwise use `get_shader_code`. With several files, `file`/`file_index` picks one, and `files[]` says which exist.

#### get_shader_disasm

- **Shape**: `direct`
- **Server**: [runtime.py:1075](../src/renderdoc_mcp/server/runtime.py#L1075) -> [_get_shader_disasm](../src/renderdoc_mcp/server/runtime.py#L374)
- **Bridge**: [request_handler.py:69](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L69) -> [domains/shader.py:1734](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1734)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `dest: str`, `window_id: str | None = None`
- **Returns**: `shader`, `target`, `dest`, `line_count`, `byte_count`, `sha256`.
- **Notes**: File only - never inline text. Read or grep the returned `dest`; `sha256` makes a dump reproducible across runs.

#### export_shader_raw_bytes

- **Shape**: `direct`
- **Server**: [runtime.py:987](../src/renderdoc_mcp/server/runtime.py#L987) -> [_export_shader_raw_bytes](../src/renderdoc_mcp/server/runtime.py#L358)
- **Bridge**: [request_handler.py:65](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L65) -> [domains/shader.py:1205](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1205)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `dest: str`, `window_id: str | None = None`
- **Returns**: `dest`, `encoding`, `byte_count`, `sha256`.
- **Notes**: Write `.dxbc` for DXBC and `.dxil` for DXIL; the file lands on the machine running RenderDoc.

#### export_shader_debug_trace

- **Shape**: `direct`
- **Server**: [runtime.py:1212](../src/renderdoc_mcp/server/runtime.py#L1212) -> [_export_shader_debug_trace](../src/renderdoc_mcp/server/runtime.py#L410)
- **Bridge**: [request_handler.py:78](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L78) -> [domains/shader_debug.py:20](../bridge_extension/renderdoc_mcp_bridge/domains/shader_debug.py#L20)
- **Mixin**: `ShaderDebugServiceMixin`
- **Params**: `eid: int`, `x: int`, `y: int`, `dest: str`, `max_steps: int = 100000`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path`, `steps`, `complete`; the JSON holds per-step PS state with exact bits.
- **Notes**: PS only, mip0, top-left origin. The trace is the debugger's simulation of the pixel - compare it with the rendered output.

#### get_target_shader_encodings

- **Shape**: `direct`
- **Server**: [runtime.py:930](../src/renderdoc_mcp/server/runtime.py#L930) -> [_get_target_shader_encodings](../src/renderdoc_mcp/server/runtime.py#L346)
- **Bridge**: [request_handler.py:62](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L62) -> [domains/shader.py:902](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L902)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `window_id: str | None = None`
- **Returns**: `api`, `encodings[]`.

### Inspect / resource

#### inspect_pipeline_state

- **Shape**: `direct`
- **Server**: [runtime.py:821](../src/renderdoc_mcp/server/runtime.py#L821) -> [_inspect_pipeline_state](../src/renderdoc_mcp/server/runtime.py#L338)
- **Bridge**: [request_handler.py:60](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L60) -> [domains/pipeline.py:588](../bridge_extension/renderdoc_mcp_bridge/domains/pipeline.py#L588)
- **Mixin**: `PipelineStateServiceMixin`
- **Params**: `eid: int`, `window_id: str | None = None`
- **Returns**: `eid`, `api`, `ia.topo`, `sh`, `res` counts.

### Debug

#### export_pixel_history

- **Shape**: `direct`
- **Server**: [runtime.py:1205](../src/renderdoc_mcp/server/runtime.py#L1205) -> [_export_pixel_history](../src/renderdoc_mcp/server/runtime.py#L406)
- **Bridge**: [request_handler.py:77](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L77) -> [domains/inventory.py:75](../bridge_extension/renderdoc_mcp_bridge/domains/inventory.py#L75)
- **Mixin**: `CaptureInventoryServiceMixin`
- **Params**: `rid: str`, `x: int`, `y: int`, `dest: str`, `eid_min: int = 0`, `eid_max: int = 4294967295`, `overwrite: bool = False`, `window_id: str | None = None`
- **Returns**: `path`, `modification_count`, `complete`; the JSON holds modifications and rejection reasons.
- **Notes**: mip0 only, top-left origin; `eid_min`/`eid_max` bound the history.

#### apply_shader_edit

- **Shape**: `direct`
- **Server**: [runtime.py:941](../src/renderdoc_mcp/server/runtime.py#L941) -> [_apply_shader_edit](../src/renderdoc_mcp/server/runtime.py#L350)
- **Bridge**: [request_handler.py:63](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L63) -> [domains/shader.py:936](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L936)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int`, `stage: str`, `source: str | None = None`, `source_path: str | None = None`, `source_encoding: str = 'hlsl'`, `entry: str | None = None`, `profile: str | None = None`, `compile_cmdline: str | None = None`, `fresh_flags: bool = False`, `window_id: str | None = None`
- **Returns**: `shader` (original), `replacement_shader`, `source_encoding`, `entry`, `api`, compiler `errors`.
- **Notes**: `source_encoding`: `hlsl` (default), `dxbc`, `dxil`, `glsl`, `spirv`/`spv`, `slang`. Replacement is per event/stage, so revert before judging later events, and prove the change by re-rendering.

#### revert_shader_edit

- **Shape**: `direct`
- **Server**: [runtime.py:970](../src/renderdoc_mcp/server/runtime.py#L970) -> [_revert_shader_edit](../src/renderdoc_mcp/server/runtime.py#L354)
- **Bridge**: [request_handler.py:64](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L64) -> [domains/shader.py:1107](../bridge_extension/renderdoc_mcp_bridge/domains/shader.py#L1107)
- **Mixin**: `ShaderServiceMixin`
- **Params**: `eid: int | None = None`, `stage: str | None = None`, `shader_id: str | None = None`, `window_id: str | None = None`
- **Returns**: `shader_id` (original), `freed_replacement`, `eid`, `stage`.
- **Notes**: Targets one replacement by `shader_id`, or by `eid` plus `stage`.

### Replay camera

#### configure_replay_camera

- **Shape**: `direct`
- **Server**: [runtime.py:570](../src/renderdoc_mcp/server/runtime.py#L570) -> [_configure_replay_camera](../src/renderdoc_mcp/server/runtime.py#L196)
- **Bridge**: [request_handler.py:43](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L43) -> [domains/camera.py:65](../bridge_extension/renderdoc_mcp_bridge/domains/camera.py#L65)
- **Mixin**: `ReplayCameraService`
- **Params**: `view: list[float]`, `projection: list[float]`, `fields: list[dict[str, Any]]`, `eid: int | None = None`, `output_rid: str | None = None`, `flip_y: bool | None = None`, `speed: float = 1.0`, `forward: str = '-Z'`, `world_up: str = '+Y'`, `enabled: bool = True`, `show: bool = True`, `expected_capture: str | None = None`, `window_id: str | None = None`
- **Returns**: Queued configuration; poll `get_replay_camera_state` for completion.
- **Notes**: Matrices are 16 row-ordered values for column vectors; `world_up` defaults to `+Y`; `expected_capture` refuses a window that switched captures.

#### configure_replay_camera_recipe

- **Shape**: `direct`
- **Server**: [runtime.py:593](../src/renderdoc_mcp/server/runtime.py#L593) -> [_configure_replay_camera_recipe](../src/renderdoc_mcp/server/runtime.py#L204)
- **Bridge**: [request_handler.py:45](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L45) -> [domains/camera.py:124](../bridge_extension/renderdoc_mcp_bridge/domains/camera.py#L124)
- **Mixin**: `ReplayCameraService`
- **Params**: `recipe: dict[str, Any]`, `run: bool = True`, `show: bool = True`, `expected_capture: str | None = None`, `window_id: str | None = None`
- **Returns**: Scan start plus queue state; poll until `scanning` is false.
- **Notes**: An empty recipe runs no scanner. Partial scans need an explicit `apply_replay_camera_recipe`; no arbitrary Python runs inside RenderDoc.

#### apply_replay_camera_recipe

- **Shape**: `direct`
- **Server**: [runtime.py:603](../src/renderdoc_mcp/server/runtime.py#L603) -> [_apply_replay_camera_recipe](../src/renderdoc_mcp/server/runtime.py#L208)
- **Bridge**: [request_handler.py:46](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L46) -> [domains/camera.py:154](../bridge_extension/renderdoc_mcp_bridge/domains/camera.py#L154)
- **Mixin**: `ReplayCameraService`
- **Params**: `expected_capture: str | None = None`, `window_id: str | None = None`
- **Returns**: Apply result for the last scan plus the queued replay state; poll `get_replay_camera_state`.
- **Notes**: Inspect `scan_report` first: a queued response does not prove GPU replay succeeded.

#### get_replay_camera_state

- **Shape**: `direct`
- **Server**: [runtime.py:559](../src/renderdoc_mcp/server/runtime.py#L559) -> [_get_replay_camera_state](../src/renderdoc_mcp/server/runtime.py#L192)
- **Bridge**: [request_handler.py:42](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L42) -> [domains/camera.py:57](../bridge_extension/renderdoc_mcp_bridge/domains/camera.py#L57)
- **Mixin**: `ReplayCameraService`
- **Params**: `include_fields: bool = False`, `expected_capture: str | None = None`, `window_id: str | None = None`
- **Returns**: Capabilities, pose, `busy`, `pending_update`, `scanning`, `last_error`, `scan_report`, counts, `unresolved`.
- **Notes**: Poll until `busy` and `pending_update` are false, then read `last_error`.

#### reset_replay_camera

- **Shape**: `direct`
- **Server**: [runtime.py:611](../src/renderdoc_mcp/server/runtime.py#L611) -> [_reset_replay_camera](../src/renderdoc_mcp/server/runtime.py#L200)
- **Bridge**: [request_handler.py:44](../bridge_extension/renderdoc_mcp_bridge/request_handler.py#L44) -> [domains/camera.py:110](../bridge_extension/renderdoc_mcp_bridge/domains/camera.py#L110)
- **Mixin**: `ReplayCameraService`
- **Params**: `expected_capture: str | None = None`, `window_id: str | None = None`
- **Returns**: Queued reset; poll `get_replay_camera_state` for completion.
- **Notes**: Keeps the visible field configuration; poll until the queue clears.

## Offline tools

Handled by `OfflineBootstrapAdapter`; no bridge contact, no RenderDoc process.

### compare_draw_packets

- **Shape**: `offline`
- **Server**: [runtime.py:724](../src/renderdoc_mcp/server/runtime.py#L724) -> [_compare_draw_packets](../src/renderdoc_mcp/server/runtime.py#L84) -> [adapter.py:115](../src/renderdoc_mcp/offline/adapter.py#L115)
- **Params**: `file_a: str`, `file_b: str`
- **Returns**: `a`, `b`, `summary.shader_changed`/`bindings_changed`/`args_changed`.
- **Notes**: Reads JSON saved by earlier tool calls; no RenderDoc process needed.

### compare_packet_artifacts

- **Shape**: `offline`
- **Server**: [runtime.py:711](../src/renderdoc_mcp/server/runtime.py#L711) -> [_compare_packet_artifacts](../src/renderdoc_mcp/server/runtime.py#L77) -> [adapter.py:112](../src/renderdoc_mcp/offline/adapter.py#L112)
- **Params**: `file_a: str`, `file_b: str`
- **Returns**: `a`, `b`, `summary.changed`, field-level `changes[]`.
- **Notes**: Reads JSON saved by earlier tool calls; no RenderDoc process needed.

### compare_pass_lists

- **Shape**: `offline`
- **Server**: [runtime.py:698](../src/renderdoc_mcp/server/runtime.py#L698) -> [_compare_pass_lists](../src/renderdoc_mcp/server/runtime.py#L70) -> [adapter.py:109](../src/renderdoc_mcp/offline/adapter.py#L109)
- **Params**: `file_a: str`, `file_b: str`
- **Returns**: `a`, `b`, `summary`, plus `added`/`removed`/`changed` per pass occurrence.
- **Notes**: Passes match by name plus occurrence index, so duplicated pass names diff as separate entries.

### compare_texture_usage_artifacts

- **Shape**: `offline`
- **Server**: [runtime.py:737](../src/renderdoc_mcp/server/runtime.py#L737) -> [_compare_texture_usage_artifacts](../src/renderdoc_mcp/server/runtime.py#L91) -> [adapter.py:118](../src/renderdoc_mcp/offline/adapter.py#L118)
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
