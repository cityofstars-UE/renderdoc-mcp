---
name: renderdoc-inspect-event
description: Inspect one event in a live RenderDoc capture - pipeline state, bound shaders and their code, cbuffer and buffer contents, mesh data, and image, pixel-history or shader-trace exports. Use once an eid is known and the question is how or why that draw or dispatch behaves.
---

# Inspect event

Locating is a different job with a different question: `find_events` answers *where*, this answers *what is in there*. Everything below takes an `eid`, never a name.

## Terms

- **eid** — the one event under inspection: the same number the event browser shows and `find_events` returns.
- **rid** — a resource id string, taken from a binding list (`bindings.srv[].rid`, `bindings.uav[].rid`) or from a packet's `io`. Buffer and texture calls take it, so no resource name is ever needed.
- **stage** — `vs`, `hs`, `ds`, `gs`, `ps`, `cs`. One event binds several, so every shader call names one.
- **dest** — a local path for an export. Files are written atomically and the JSON carries the path, `byte_count` and `sha256`; bytes are never embedded. Texture saves overload it: `dest="PNG"`/`"HDR"`/`"DDS"` is a format, anything else is a path, and `path` sets location plus format (by suffix) explicitly.
- **Paged text** — shader source and disassembly return `max_lines` rows (400 by default) per call; continue with `offset` instead of raising it.

## Practical use

Cheapest first. Each step hands back the ids the next one needs.

**1. Start with the stage row, and only that.** `get_draw_packet(eid)` returns the editor's pipeline diagram in under two kilobytes: `pipeline` (`graphics` / `compute`), `pass`, `counts` (indices, instances), `stages[]` and `bind` counts. `stages` is in flow order — `ia`, `vs`, `rs`, `ps`, `om`, plus `cs` — with `active` per stage, so a bypassed stage is present and false rather than missing; `hs`/`ds`/`gs` appear only when a shader is bound there. Where a stage is live you get `shader: {sid, source, entry}`, and `om` names the render targets and the depth target. Which stages run and what they write answers most "how does this draw work" questions on its own. `detail="full"` escalates the same call to the heavy packet — `context`, per-slot `io`, `state` and one stage's whole `inspect_shader` block — at about thirty kilobytes; ask for it when you need ids, not before.

**2. Get the binding list, then stop summarising.** `inspect_shader(eid, stage)` returns `shader_id`, `bind` counts, `bindings` (srv/uav/cbv/smp, each with `slot`, `name`, `rid`), `cbufs` (`slot`, `size`, variable sample), `sig` (input and output signature) and a code snippet. This is where rid comes from. `no_shader` means that stage is unused in this pipeline — try another stage rather than another call.

**3. Code: ask for source, fall back to assembly.** `get_shader_code(eid, stage)` returns source when the capture carries debug info and disassembly otherwise, so it is the one call that tells you which you have. Force one with `get_shader_source` or `get_shader_disasm`; multi-file shaders take `file_index`. When the exact bytes matter — diffing two builds, feeding an external tool — `export_shader_raw_bytes(eid, stage, dest)` writes the bound bytecode unchanged.

**4. Values.** Every call here needs an id from step 2, which is also where a wrong rid quietly reads the wrong resource.

- `inspect_cbuffer_values(eid, stage, slot)` — typed variables for one slot; `raw=true` adds the 16-byte rows so packing is visible.
- `read_buffer(rid, offset, length, format, stride, eid)` — decodes a range as `raw`, `float4`, `uint4`, `int4`, `matrix` or `structured`. Pass `eid` so the bytes are decoded with that event's view and stride, not the capture's last state; `structured` needs a stride, either `stride` or a number in the format token; `length=0` reads to the end.
- `export_buffer(rid, dest, eid, offset, length)` — exact bytes, response carries `sha256`. Use it when the payload is too large to read as rows.
- `inspect_texture_usage(rid=... | name=..., eid_min, eid_max)` — the one call that takes no `eid`: it summarises how a texture is used across a range (bindings, formats, mips), which answers "who writes this target" or "is this actually sampled" without walking events.

**5. Geometry: layout, inputs, post-transform.** `inspect_mesh(eid)` gives the IA layout and the vertex/index bindings with rids. `export_mesh(eid, dest)` writes the VS-input mesh as OBJ. `export_postvs(eid, dest, first_instance, instance_count, view)` writes per-instance VS output plus exact layouts into a fresh directory — that is transformed data, so it is large by nature and never the first thing to try.

**6. Images, when the question is visual.** `save_event_output_texture(eid, output_index, depth, dest, format)` saves the colour or depth target that event wrote. `debug_save_texture(rid, eid, dest, type_cast)` saves any resource as the event saw it, and `type_cast` (`UNorm`, `Float`, `Depth`) is what makes a typeless format readable instead of raw bits. `debug_save_overlay(eid, overlay="drawcall")` highlights the draw in the frame. All three write files, so ask for one only when something will look at it.

**7. When the answer is per-pixel.** `export_pixel_history(rid, x, y, dest, eid_min, eid_max)` lists every event that touched that pixel, in order — the direct answer to "why is this pixel wrong", and the reason to bound it with an eid range. `export_shader_debug_trace(eid, x, y, dest, max_steps)` steps that pixel's shader and dumps variables per step; it is the last resort, not the first.

**8. When the question is a pass, not one event.** `get_pass_packet(marker=... | eid=...)` returns `pass` with the pass's own draw/dispatch counts, `io` (the resources the pass *writes*, listed once no matter how many draws in the subtree touch them, each with its next reader), `rep` (direct children) and `rep_draw` — a representative event already rendered at the same `detail`, so that eid never needs a second call. `detail="full"` adds each resource's producer/first-read chain and turns `rep_draw` into the full packet.

## When to leave this tool

- **No eid yet**: `/Skills/find-events` — the tree gives a range, `find_events` gives rows.
- **A name but no id**: same skill. A name only becomes an id through a row or a tree line, and it will usually be a marker's name.
- **The shape of the frame, or many events at once**: the tree file from `list_marker_tree`, not a packet per event.
