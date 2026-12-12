# renderdoc-mcp docs

Documentation of the **current implementation**, not of a plan. When a document and the
code disagree, the code wins; fix the document in the same change that alters behavior.

## Doc map

| Doc | Read it for |
| --- | --- |
| [architecture.md](architecture.md) | Layers, process model, live/offline routing, what MCP does not do |
| [bridge.md](bridge.md) | Live qrenderdoc bridge: IPC layout, discovery, install, failure codes |
| [tools.md](tools.md) | Tool counts per mixin, then one section per tool with wiring links, params, returns, caveats |
| [mcp-bridge-map.md](mcp-bridge-map.md) | Counts table, then tool name (linking into tools.md) plus one-line description |
| [contracts.md](contracts.md) | Response envelope, error codes, identifiers, compactness rules |
| [offline.md](offline.md) | Offline bootstrap scope and its hard boundary |
| [capture_context.md](capture_context.md) | UE-side JSON sidecar contract |
| [workflows.md](workflows.md) | Observe→analysis split, skill routes, pass bundle layout |
| [ue_integration.md](ue_integration.md) | What UE-side tooling owns, and its validation status |
| [status.md](status.md) | Implemented surface, validation baseline, known gaps, commands |

## By task

- **First-time setup**: [architecture.md](architecture.md) → [bridge.md](bridge.md) → [status.md](status.md#commands)
- **Wiring an agent to the tools**: [tools.md](tools.md) → [contracts.md](contracts.md)
- **UE-side integration work**: [capture_context.md](capture_context.md) → [ue_integration.md](ue_integration.md)
- **Analysis methodology**: [workflows.md](workflows.md), then the skill at
  `.claude/skills/renderdoc-analysis/SKILL.md`

## Maintenance rules

- Tool added/renamed/removed → add its description in `server/app.py`, add returns/notes
  to `scripts/generate_docs.py` (`TOOL_RETURNS` / `TOOL_NOTES`), then run
  `uv run python scripts/generate_docs.py write` to refresh both [tools.md](tools.md) and
  [mcp-bridge-map.md](mcp-bridge-map.md).
- Envelope, identifier, or error-code change → update [contracts.md](contracts.md).
- Transport, discovery, or install change → update [bridge.md](bridge.md).
- New validated capture behavior or a closed gap → update [status.md](status.md).
- Do not add milestone logs. Validation evidence belongs in [status.md](status.md), analysis
  write-ups belong in `reports/`.
- Generated blocks are owned by `scripts/generate_docs.py`; `check` must pass before commit.
