"""Guardrails for scripts/generate_docs.py, the overview map and the per-tool sections."""

from __future__ import annotations

import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "generate_docs.py"
MAP_PAGE = "docs/mcp-bridge-map.md"
TOOLS_PAGE = "docs/tools.md"


def _load_generator():
    spec = importlib.util.spec_from_file_location("generate_docs_under_test", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


generator = _load_generator()


def _rendered(page: str, snapshot) -> str:
    return generator.render_page(page, generator.read_text(REPO_ROOT / page), snapshot)


class ClassificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.snapshot = generator.load_snapshot()
        cls.categories = generator.classify(cls.snapshot)

    def test_every_tool_is_classified_once(self) -> None:
        tools = {tool.name for tool in self.snapshot.tools}
        direct = set(self.categories.direct)
        composite = set(self.categories.composite)
        offline = set(self.categories.offline_only)

        self.assertEqual(len(tools), len(self.snapshot.tools))
        self.assertEqual(direct | composite | offline, tools)
        self.assertFalse(direct & composite)
        self.assertFalse(direct & offline)
        self.assertFalse(composite & offline)

    def test_direct_tools_match_bridge_methods(self) -> None:
        for name in self.categories.direct:
            method = self.snapshot.bridge.get(name)
            self.assertIsNotNone(method, f"no bridge method for {name}")
            self.assertTrue(method.dispatch)
            self.assertIsNotNone(method.impl_ref, f"no implementation for {name}")

    def test_bridge_only_methods_are_not_reachable(self) -> None:
        self.assertTrue(set(self.categories.bridge_only) <= set(self.snapshot.bridge))
        reachable = set()
        for handler in self.snapshot.handlers.values():
            reachable.update(handler.bridge_calls)
        self.assertFalse(set(self.categories.bridge_only) & reachable)

    def test_curated_prose_keys_match_the_tool_set(self) -> None:
        names = {tool.name for tool in self.snapshot.tools}
        self.assertEqual(set(generator.TOOL_RETURNS), names)
        self.assertTrue(set(generator.TOOL_NOTES) <= names)

    def test_known_shapes(self) -> None:
        direct = set(self.categories.direct)
        composite = set(self.categories.composite)
        offline = set(self.categories.offline_only)

        self.assertIn("get_draw_packet", direct)
        self.assertIn("get_capture_status", direct)
        self.assertIn("attach_qrenderdoc", composite)
        self.assertIn("search_draw_events_by_ue_hint", composite)
        self.assertIn("list_captures", offline)
        self.assertEqual(
            set(self.categories.bridge_only),
            {"ping", "debug_resource_ctx", "debug_resource_info", "export_texture_raw"},
        )


class BlockRenderingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.snapshot = generator.load_snapshot()

    def test_every_declared_block_renders(self) -> None:
        bodies = generator.render_blocks(self.snapshot)
        for page, names in generator.GENERATED_PAGES.items():
            for name in names:
                self.assertIn(name, bodies, f"{page}: {name}")

    def test_rendering_is_deterministic(self) -> None:
        self.assertEqual(
            generator.render_blocks(generator.load_snapshot()),
            generator.render_blocks(self.snapshot),
        )

    def test_rendering_each_page_is_idempotent(self) -> None:
        for page in generator.GENERATED_PAGES:
            original = generator.read_text(REPO_ROOT / page)
            once = generator.render_page(page, original, self.snapshot)
            twice = generator.render_page(page, once, self.snapshot)
            self.assertEqual(once, twice, page)

    def test_marker_errors(self) -> None:
        page = "docs/example.md"
        bodies = {"a": "x", "b": "y"}
        text = (
            "# t\n\n"
            "<!-- BEGIN GENERATED: a -->\n\nbody\n\n<!-- END GENERATED: a -->\n\n"
            "<!-- BEGIN GENERATED: b -->\n\nbody\n\n<!-- END GENERATED: b -->\n"
        )
        generator.find_blocks(page, text, bodies)

        with self.assertRaises(generator.DocsGenerationError):
            generator.find_blocks(page, text, {"a": "x", "c": "z"})
        with self.assertRaises(generator.DocsGenerationError):
            generator.find_blocks(page, text.replace("END GENERATED: b", "END GENERATED: a"), bodies)
        with self.assertRaises(generator.DocsGenerationError):
            generator.find_blocks(page, text.replace("BEGIN GENERATED: b", "BEGIN GENERATED: zz"), bodies)


class DocumentationShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.snapshot = generator.load_snapshot()
        cls.categories = generator.classify(cls.snapshot)
        cls.map_text = _rendered(MAP_PAGE, cls.snapshot)
        cls.tools_text = _rendered(TOOLS_PAGE, cls.snapshot)

    def _map_rows(self) -> list[tuple[str, str]]:
        rows = []
        for line in self.map_text.splitlines():
            match = re.match(r"^\| \[([a-z0-9_]+)\]\(tools\.md#([a-z0-9_-]+)\) \|", line)
            if match:
                rows.append((match.group(1), match.group(2)))
        return rows

    def _headings(self) -> list[str]:
        return [
            match.group(1).strip()
            for line in self.tools_text.splitlines()
            if (match := re.match(r"^#{2,4} ([^#].*)$", line))
        ]

    def test_map_rows_cover_every_entry(self) -> None:
        rows = self._map_rows()
        names = [name for name, _anchor in rows]
        expected = {tool.name for tool in self.snapshot.tools} | set(
            self.categories.bridge_only
        )
        self.assertEqual(len(names), len(set(names)), "duplicate tool rows in the map")
        self.assertEqual(set(names), expected)

    def test_map_names_link_to_tool_sections(self) -> None:
        rows = self._map_rows()
        self.assertTrue(rows)
        headings = set(self._headings())
        for name, anchor in rows:
            self.assertEqual(anchor, name)
            self.assertIn(name, headings, f"no tools.md heading for {name}")

    def test_one_heading_per_tool(self) -> None:
        headings = self._headings()
        for tool in list(self.snapshot.tools) + [
            self.snapshot.bridge[name] for name in self.categories.bridge_only
        ]:
            self.assertEqual(
                headings.count(tool.name), 1, f"{tool.name} appears {headings.count(tool.name)}x"
            )

    def test_tools_page_tables_are_confined_to_the_counts_block(self) -> None:
        counts = self.tools_text.split("<!-- BEGIN GENERATED: tools-counts -->")[1].split(
            "<!-- END GENERATED: tools-counts -->"
        )[0]
        self.assertIn("| Group | Tools | Source |", counts)
        rest = self.tools_text.replace(counts, "")
        for line in rest.splitlines():
            self.assertFalse(line.startswith("|"), f"table row leaked into tools.md: {line}")

    def test_counts_table_totals_match_the_snapshot(self) -> None:
        counts = self.tools_text.split("<!-- BEGIN GENERATED: tools-counts -->")[1].split(
            "<!-- END GENERATED: tools-counts -->"
        )[0]
        labelled: dict[str, int] = {}
        for line in counts.splitlines():
            cells = [cell.strip().strip("*") for cell in line.strip().strip("|").split("|")]
            if len(cells) == 3 and cells[1].isdigit():
                labelled[cells[0]] = int(cells[1])
        self.assertEqual(labelled["Composite (no mixin)"], len(self.categories.composite))
        self.assertEqual(labelled["Offline (no mixin)"], len(self.categories.offline_only))
        self.assertEqual(labelled["Bridge-internal (no mixin)"], len(self.categories.bridge_only))
        self.assertNotIn("Total MCP tools", labelled, "the summary line already states the total")
        mixins = [count for label, count in labelled.items() if label.startswith("`")]
        self.assertEqual(sum(mixins), len(self.categories.direct))
        self.assertEqual(
            sum(mixins)
            + labelled["Composite (no mixin)"]
            + labelled["Offline (no mixin)"],
            len(self.snapshot.tools),
        )

    def test_map_counts_block_matches_the_snapshot(self) -> None:
        counts = self.map_text.split("<!-- BEGIN GENERATED: map-counts -->")[1].split(
            "<!-- END GENERATED: map-counts -->"
        )[0]
        rows = {
            match.group(1): int(match.group(2))
            for match in re.finditer(r"^\| ([A-Za-z -]+?) \| (\d+) \|", counts, re.M)
        }
        self.assertEqual(sorted(rows), ["Bridge-internal", "Live", "Offline"])
        self.assertEqual(rows["Live"], len(self.categories.direct) + len(self.categories.composite))
        self.assertEqual(rows["Offline"], len(self.categories.offline_only))
        self.assertEqual(rows["Bridge-internal"], len(self.categories.bridge_only))
        self.assertEqual(rows["Live"] + rows["Offline"], len(self.snapshot.tools))

    def test_pages_are_plain_ascii(self) -> None:
        # Non-ASCII separators render as mojibake in ANSI/GBK viewers.
        for page, text in (("tools.md", self.tools_text), ("mcp-bridge-map.md", self.map_text)):
            bad = sorted({ch for ch in text if ord(ch) > 127})
            self.assertEqual(bad, [], f"non-ASCII characters in {page}: {bad}")

    def test_no_code_span_inside_link_text(self) -> None:
        for page, text in (("tools.md", self.tools_text), ("mcp-bridge-map.md", self.map_text)):
            self.assertNotIn("[`", text, f"nested code span in link text on {page}")

    def test_tool_sections_carry_the_fields(self) -> None:
        section = self.tools_text.split("#### get_draw_packet", 1)[1].split("\n#### ", 1)[0]
        for field in ("**Shape**", "**Server**", "**Bridge**", "**Mixin**", "**Params**", "**Returns**"):
            self.assertIn(field, section)
        self.assertIn("PacketServiceMixin", section)

    def test_summary_counts_match_the_snapshot(self) -> None:
        live = len(self.snapshot.tools) - len(self.categories.offline_only)
        self.assertIn(f"**{len(self.snapshot.tools)} tools**", self.tools_text)
        self.assertIn(f"{live} live", self.tools_text)
        self.assertIn(f"{len(self.categories.offline_only)} offline", self.tools_text)

    def test_generated_code_links_point_at_real_lines(self) -> None:
        links = []
        for text in (self.map_text, self.tools_text):
            links.extend(re.findall(r"\]\(\.\./([^)#]+)#L(\d+)\)", text))
        self.assertTrue(links)
        for relative, line in links:
            path = REPO_ROOT / relative
            self.assertTrue(path.is_file(), f"missing link target: {relative}")
            total = len(path.read_text(encoding="utf-8").splitlines())
            self.assertLessEqual(int(line), total, f"line beyond EOF: {relative}#L{line}")


class SyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.snapshot = generator.load_snapshot()

    def test_repository_documentation_is_current(self) -> None:
        self.assertEqual(generator.sync(self.snapshot, "check"), [])

    def test_check_reports_stale_and_write_fixes_it(self) -> None:
        bodies = generator.render_blocks(self.snapshot)
        page = MAP_PAGE
        stale_body = dict(bodies)
        stale_body[generator.GENERATED_PAGES[page][0]] = "outdated"

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in generator.GENERATED_PAGES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                generator.write_text(target, generator.read_text(REPO_ROOT / relative))

            target = root / page
            blocks = generator.GENERATED_PAGES[page]
            generator.write_text(
                target,
                generator.apply_blocks(
                    page,
                    generator.read_text(REPO_ROOT / page),
                    {name: stale_body[name] for name in blocks},
                ),
            )

            self.assertEqual(generator.sync(self.snapshot, "check", root=root), [page])
            self.assertEqual(generator.sync(self.snapshot, "write", root=root), [page])
            self.assertEqual(generator.sync(self.snapshot, "check", root=root), [])


if __name__ == "__main__":
    unittest.main()
