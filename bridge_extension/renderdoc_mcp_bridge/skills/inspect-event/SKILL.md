---
name: renderdoc-inspect-event
description: Inspect one event in a live RenderDoc capture - pipeline state, bound shaders and their code, cbuffer and buffer contents, mesh data, and image, pixel-history or shader-trace exports. Use once an eid is known and the question is how or why that draw or dispatch behaves.
---

# Inspect event

Locating is a different job with a different question: `find_events` answers *where*, this answers *what is in there*. Everything below takes an `eid`, never a name.

## Terms

- **eid** — the one event under inspection: the same number the event browser shows and `find_events` returns.
- **rid** — a resource id number (`72290`), taken from a stage's `bind` (`srv[].rid`, `uav[].rid`, `cbv[].rid`), from `om.rt[].rid`, or from `inspect_shader.bindings`. Buffer and texture calls take it, so no resource name is ever needed; the old `"ResourceId::72290"` spelling still works.
- **stage** — `vs`, `hs`, `ds`, `gs`, `ps`, `cs`. One event binds several, so every shader call names one. `inspect_pass` only reports the ones a UE5 frame actually runs (`ia`/`vs`/`rs`/`ps`/`om`/`cs`), so a stage missing from it can still be probed here by name.
- **dest** — a local path for an export. Files are written atomically and the JSON carries the path, `byte_count` and `sha256`; bytes are never embedded. Texture saves overload it: `dest="PNG"`/`"HDR"`/`"DDS"` is a format, anything else is a path, and `path` sets location plus format (by suffix) explicitly.
- **Dumped text** — shader source and disassembly are written to `dest`, never returned inline: the response gives `dest`, `line_count`, `byte_count`, `sha256`. Read or grep the file; there is no paging and no second call for the rest of it.

## Practical use

Start broad, then open only the group the question points at. Step 1 gives the event's whole pipeline diagram and every id you will need; the groups below take those ids (or the stage name from a diagram row), never a resource name.

**1. First look at the pipeline diagram: `inspect_pass(eid)`.** It returns the editor's pipeline flowchart for one draw or dispatch: `pipeline` (`graphics` / `compute`), `pass` (the parent marker's label), `args` (the call plus its real arguments, including the zero-valued offsets), and `pipeline_state[]` in flow order — `ia`, `vs`, `rs`, `ps`, `om` for a draw, `cs` alone for a dispatch. Rows are only the stages the event runs; `hs`/`ds`/`gs` are not in the key set at all, so their absence never means "not checked". A shader stage carries `sid` and `bind` (`srv`/`uav`/`cbv`, one entry per loaded slot with `rid`, `name`, `type`, `format`, `dims`); `rs` carries `rast`, `viewport` and `scissor` — the only place a pass's real render area shows up; `om` carries `rt[]`, `ds` and `blend`. Samplers are deliberately absent: a sampler's slot is a different numbering from a texture's, so the pairing only exists in the shader code — read it from `inspect_shader`. Anything that is not a draw or a dispatch is refused with `not_draw_or_dispatch`, never answered with empty rows.

Read the diagram first and decide which field raised the question: a suspicious binding (`rid` in `bind`/`om.rt`), a shader stage, a mesh attribute, a pass's target, or a pixel. That choice picks the group below.

### Mesh

- `inspect_mesh(eid)` — the IA layout and the vertex/index bindings with rids.
- `export_mesh(eid, dest)` — writes the VS-input mesh as OBJ.
- `export_postvs(eid, dest, first_instance, instance_count, view)` — writes per-instance VS output plus exact layouts into a fresh directory; that is transformed data, so it is large by nature and never the first thing to try.

### Shader

- `inspect_shader(eid, stage)` — returns `shader` (`sid`, `source` — the entry source file name, `null` when the capture has no debug info, and `entry`), `bind` counts, `bindings` (srv/uav/cbv/smp, each with `slot`, `name`, `rid`; `smp` adds `addr`/`filter` and, when they deviate, `bias`/`lod`/`compare`/`aniso`), `cbufs` (`slot`, `size`, variable sample) and `sig` (input and output signature). `no_shader` means that stage is unused in this pipeline — try another stage rather than another call. For `vs` only, `ia` adds `topo` and `attrs` (`name`, `fmt`, `vb_slot`, `offset`, `per_instance`, `instance_rate`): join it with `sig.inputs` by name, which is how you catch a declared `float4` fed by `Float3` or a per-instance attribute read as per-vertex. Buffers stay in `inspect_mesh`. No shader text here: that is the next call.
- `get_shader_code(eid, stage, dest)` — writes source when the capture carries debug info and disassembly otherwise, so it is the one call that tells you which you have (`kind`). Multi-file shaders take `file`, `file_index`. Then read the file — whole or by pattern.

### Texture

- `read_texture(rid, mip, slice, sample, x, y, width, height)` — decodes a rectangle of one subresource into numeric texel rows in the texture's own format (default: top-left 64x32 of the mip). No file is written, and unsupported formats fail as `unsupported_format`.
- `inspect_texture_usage(rid=... | name=..., eid_min, eid_max)` — the one call that takes no `eid` from the diagram: it summarises how a texture is used across a range (bindings, formats, mips), which answers "who writes this target" or "is this actually sampled" without walking events.
- `export_event_textures(eid, output_index, depth, dest, format)` — saves the colour or depth target that event wrote.
- `export_texture(rid, eid, dest, type_cast)` — saves any resource as the event saw it; `type_cast` (`UNorm`, `Float`, `Depth`) is what makes a typeless format readable instead of raw bits.
- `export_overlay_texture(eid, overlay="drawcall")` — highlights the draw in the frame. All three write files, so ask for one only when something will look at it.

### Buffer

Every call here needs an id from the diagram or `inspect_shader`, which is also where a wrong rid quietly reads the wrong resource.

- `read_cbuffer(eid, stage, slot)` — typed variables for one slot; `raw=true` adds the 16-byte rows so packing is visible.
- `read_buffer(rid, offset, length, format, stride, eid)` — decodes a range as `raw`, `float4`, `uint4`, `int4`, `matrix` or `structured`. Pass `eid` so the bytes are decoded with that event's view and stride, not the capture's last state; `structured` needs a stride, either `stride` or a number in the format token; `length=0` reads to the end.
- `export_buffer(rid, dest, eid, offset, length)` — exact bytes, response carries `sha256`. Use it when the payload is too large to read as rows.

### Pipeline state object

- `inspect_pipeline_state(eid)` — a flat all-stage snapshot for one event: `api`, `ia.topo`, a per-stage `sh` summary, and `res` binding counts (`srv`, `uav`, `cbv`, `smp`, `rt`, `ds`). Use it for a quick shape check across stages; per-slot state, render area and outputs already live in the diagram.

### Pass

- `inspect_pass_io(marker=... | eid=...)` — returns `pass` with the pass's own draw/dispatch counts and `io` — the resources the pass *writes*, listed once no matter how many draws in the subtree touch them, each with its next reader. Direct children come from `find_events` on the pass range and one event's diagram from `inspect_pass`; neither is repeated here. For a resource's producer, first reader and last write, go to `inspect_texture_usage`.

### Pixel and debug

- `export_pixel_history(rid, x, y, dest, eid_min, eid_max)` — lists every event that touched that pixel, in order: the direct answer to "why is this pixel wrong", and the reason to bound it with an eid range.
- `export_shader_debug_trace(eid, x, y, dest, max_steps)` — steps that pixel's shader and dumps variables per step; it is the last resort, not the first.

## When to leave this tool

- **No eid yet**: `/Skills/find-events` — the tree gives a range, `find_events` gives rows.
- **A name but no id**: same skill. A name only becomes an id through a row or a tree line, and it will usually be a marker's name.
- **The shape of the frame, or many events at once**: the tree file from `list_marker_tree`, not a packet per event.
