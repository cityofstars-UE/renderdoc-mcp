# Offline Bootstrap

Offline mode covers capture bookkeeping and saved-artifact work. It does **not** replay `.rdc`
files: RenderDoc's Python bindings live inside the RenderDoc process, so frame evidence requires
the live bridge (see [bridge.md](bridge.md)).

## What works offline

| Capability | Tools | Notes |
| --- | --- | --- |
| RenderDoc discovery | internal | `RENDERDOC_PATH`, then `C:\Program Files\RenderDoc`, then `C:\Program Files (x86)\RenderDoc` |
| Capture inventory | `list_captures`, `find_latest_capture` | Recursive `.rdc` scan with size/mtime |
| Register a capture | `open_capture`, `load_latest_capture` | Writes `.state/active_capture.json`; extracts a thumbnail with `renderdoccmd thumb` when an install is present |
| Status | `get_capture_status` | Persisted state plus freshness against the directory |
| UE sidecar | `get_capture_context`, `get_capture_hints`, `compare_capture_contexts` | Pure JSON reads, no RenderDoc needed |
| Artifact diffs | `compare_pass_lists`, `compare_packet_artifacts`, `compare_draw_packets`, `compare_texture_usage_artifacts` | Consume JSON saved from earlier live calls |

`open_capture` offline returns `verified=true` only when a thumbnail was produced; a missing
RenderDoc install degrades to `verified=false` instead of failing, so bookkeeping still works on a
machine without RenderDoc.

## Local state

```
.state/
  active_capture.json    cap, path, name, size, mtime, thumb_path, api
  thumbs/<cap>.jpg
```

`.state/` is gitignored. `get_capture_status` reports only what is registered there; it never
scans a directory. Use `find_latest_capture(directory=...)` when you actually want the newest
`.rdc` on disk, and `load_latest_capture` to register it.

## What does not work offline

- `find_events`, `list_marker_tree`, `get_frame_packet`, `get_pass_packet`, `get_draw_packet`
- `inspect_pipeline_state`, `inspect_shader`, shader code/disassembly, cbuffer and buffer reads
- mesh, texture, overlay, pixel-history, shader-debug exports
- everything else in [tools.md](tools.md) that is not marked **H** or **O**

Calling those without a live window returns `live_bridge_unavailable` with `window_count` and a
`next_actions` list; it does not fall back to file parsing.

## Getting evidence without a live window

1. With the capture open in qrenderdoc, run `export_capture_inventory(dest, mode="resources")`
   for the action/resource tree, and `mode="pipelines"` pages for full bindings.
2. Save packet outputs you care about as JSON from the same session.
3. Later, review the files directly or run the `compare_*` tools against another capture's
   artifacts.

## CLI

```powershell
uv run renderdoc-mcp run-local-json list_captures --params '{"root":"C:/Caps","limit":20}'
uv run renderdoc-mcp run-local-json open_capture --params-file fixtures\requests\open_capture.json
uv run renderdoc-mcp run-local-json get_capture_status --params '{"directory":"C:/Caps"}'
uv run renderdoc-mcp run-local-json compare_pass_lists --params-file fixtures\requests\compare_pass_lists.json
```

`run-local-json` prints the envelope, exits 0 on `ok=true` and 1 otherwise. Live-capable tools
take the bridge path when a window answers, so the same command can behave as either mode.

The older `python -m renderdoc_mcp.cli` entry point still exposes the same offline subset; new
work should use `run-local-json`.
