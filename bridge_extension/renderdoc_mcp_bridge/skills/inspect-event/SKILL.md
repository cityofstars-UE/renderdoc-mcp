---
name: renderdoc-inspect-event
description: Inspect one event in a live RenderDoc capture - pipeline diagram, bound shaders and code, cbuffer/buffer/texel reads, mesh data, and image, pixel-history or shader-trace exports. Use once an eid is known and the question is how or why that draw or dispatch behaves.
---

# Inspect event

`find_events` answers *where*; this answers *what is inside* one event. Every call takes an `eid`.

## Terms

- **eid** — the event under inspection, as shown in the event browser and returned by `find_events`.
- **rid** — a resource id number (`72290`), taken from a stage's `bind`, `om.rt[].rid` or `inspect_shader.bindings`. The old `"ResourceId::72290"` spelling still works.
- **stage** — `vs`, `hs`, `ds`, `gs`, `ps`, `cs`; every shader call names one. `inspect_pass` only lists stages a UE5 frame runs (`ia`/`vs`/`rs`/`ps`/`om`/`cs`); others can still be probed by name.
- **dest** — a local export path; files are written atomically and responses carry `dest`, `byte_count`, `sha256`, never bytes. Texture tools also accept `dest="PNG"`/`"HDR"`/`"DDS"` or `path` with a suffix.
- **Dumped text** — shader source and disassembly go to `dest` only (`dest`, `line_count`, `byte_count`, `sha256`); there is no paging and no inline text.

## Practical use

Start with the diagram; open only the group whose field raised the question.

**1. `inspect_pass(eid)`** returns the editor's pipeline flowchart for one draw or dispatch: `pipeline` (`graphics`/`compute`), `pass` (parent marker label), `args` (call and real arguments), and `pipeline_state[]` in flow order — `ia`/`vs`/`rs`/`ps`/`om` for a draw, `cs` alone for a dispatch. Rows are only the stages the event runs (`hs`/`ds`/`gs` are never in the key set); anything else is refused with `not_draw_or_dispatch`. Shader rows carry `sid` and `bind` (`srv`/`uav`/`cbv`: `slot`, `rid`, `name`, `type`, `format`, `dims`); `rs` has `rast`/`viewport`/`scissor`; `om` has `rt[]`/`ds`/`blend`. Samplers live in `inspect_shader`.

**2. Follow the field into its group.**

### Mesh

- `inspect_mesh(eid)` — IA layout and vertex/index bindings with rids.
- `export_mesh(eid, dest)` — VS-input mesh as OBJ.
- `export_postvs(eid, dest, first_instance, instance_count, view)` — per-instance VS output plus layouts; large, last resort.

### Shader

- `inspect_shader(eid, stage)` — `shader` (`sid`, `source`, `entry`), `bindings` (`srv`/`uav`/`cbv`/`smp`; `smp` adds `addr`/`filter` and deviating `bias`/`lod`/`compare`/`aniso`), `cbufs` (`slot`, `size`, variable sample) and `sig`. For `vs` only, `ia` adds `topo` and `attrs` (`name`, `fmt`, `vb_slot`, `offset`, `per_instance`, `instance_rate`). No text; `no_shader` means the stage is unused.
- `get_shader_code(eid, stage, dest)` — source when debug info exists, else disassembly; `kind` says which. `file`/`file_index` pick among multiple source files; then read the file.

### Texture

- `read_texture(rid, mip, slice, sample, x, y, width, height)` — decoded texel rows in the texture's own format (default: top-left 64x32 of the mip); unsupported formats fail with `unsupported_format`.
- `inspect_texture_usage(rid=... | name=..., eid_min, eid_max)` — usage summary across a range; the one call that needs no diagram eid.
- `export_event_textures(eid, output_index, depth, dest, format)` — event colour/depth target.
- `export_texture(rid, eid, dest, type_cast)` — any resource as the event saw it; `type_cast` (`UNorm`/`Float`/`Depth`) for typeless formats.
- `export_overlay_texture(eid, overlay="drawcall", dest)` — debug overlay (e.g. draw highlight).

### Buffer

- `read_cbuffer(eid, stage, slot, raw)` — typed variables for one slot; `raw=true` adds 16-byte rows.
- `read_buffer(rid, offset, length, format, stride, eid)` — decode as `raw`/`float4`/`uint4`/`int4`/`matrix`/`structured`; pass `eid` for that event's view and stride; `length=0` reads to the end.
- `export_buffer(rid, dest, eid, offset, length)` — exact bytes with `sha256`.

### Pipeline state object

- `inspect_pipeline_state(eid)` — flat snapshot: `api`, `ia.topo`, per-stage `sh`, `res` binding counts (`srv`/`uav`/`cbv`/`smp`/`rt`/`ds`). The diagram already carries per-slot detail.

### Pass

- `inspect_pass_io(marker=... | eid=...)` — `pass` stats and `io` (`out_rt`/`out_ds`: resources the pass writes, de-duplicated by rid, each with its next consumer). Children come from `find_events`; one event from `inspect_pass`.

### Pixel and debug

- `export_pixel_history(rid, x, y, dest, eid_min, eid_max)` — every event that touched one pixel, in order.
- `export_shader_debug_trace(eid, x, y, dest, max_steps)` — step one pixel's shader, dumping variables; last resort.

## When to leave this tool

- **No eid yet**: `/Skills/find-events` — the tree gives a range, `find_events` gives rows.
- **A name but no id**: same skill; a name becomes an id through a row or tree line.
- **The shape of the frame, or many events at once**: the tree file from `list_marker_tree`.
