"""Skill discovery must find the shipped skills and hand back usable paths.

The two calls mirror the editor's AgentSkill toolset: list gives keys and
one-line descriptions, get returns the instructions. The one thing that has to
survive the trip is the file layout: instructions reference supporting files
with relative paths, and the caller opens them with its own file access, so the
links have to be rewritten to absolute paths on the way out.
"""

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS_MODULE = ROOT / "bridge_extension" / "renderdoc_mcp_bridge" / "domains" / "skills.py"
SHIPPED = ROOT / "bridge_extension" / "renderdoc_mcp_bridge" / "skills"


def _load_mixin():
    spec = importlib.util.spec_from_file_location("bridge_skills_under_test", SKILLS_MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SkillServiceMixin


SkillServiceMixin = _load_mixin()


class _Service(SkillServiceMixin):
    """The mixin never touches the capture context; a bare instance is enough."""

    def __init__(self, skills_dir):
        self._SKILLS_DIR = Path(skills_dir)


def _write(root, relative, text):
    path = Path(root) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


SKILL_MD = """---
name: probe
description: Probe the things.
---

# Probe

Read [the notes](references/notes.md) and [the anchor](references/notes.md#top).
"""


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        _write(self.tmp.name, "probe/SKILL.md", SKILL_MD)
        _write(self.tmp.name, "probe/references/notes.md", "# Notes\n")
        _write(
            self.tmp.name,
            "nested/inner/SKILL.md",
            "---\nname: inner\ndescription: Nested skill.\n---\n\n# Inner\n",
        )
        _write(self.tmp.name, "no-front/SKILL.md", "# Heading\n\nFirst prose line.\n")
        self.service = _Service(self.tmp.name)

    def test_keys_come_from_the_folder_and_are_sorted(self):
        data = self.service.list_skills({})["data"]
        self.assertEqual(data["count"], 3)
        self.assertEqual(
            [item["key"] for item in data["skills"]],
            ["/Skills/nested/inner", "/Skills/no-front", "/Skills/probe"],
        )

    def test_frontmatter_fields_are_reported(self):
        skills = {item["key"]: item for item in self.service.list_skills({})["data"]["skills"]}
        self.assertEqual(skills["/Skills/probe"]["name"], "probe")
        self.assertEqual(skills["/Skills/probe"]["description"], "Probe the things.")
        self.assertEqual(skills["/Skills/nested/inner"]["name"], "inner")

    def test_missing_description_falls_back_to_the_first_prose_line(self):
        skills = {item["key"]: item for item in self.service.list_skills({})["data"]["skills"]}
        self.assertEqual(skills["/Skills/no-front"]["description"], "First prose line.")

    def test_quoted_frontmatter_values_are_unquoted(self):
        _write(
            self.tmp.name,
            "quoted/SKILL.md",
            '---\nname: "quoted"\ndescription: \'Single quoted.\'\n---\n\n# Q\n',
        )
        skills = {item["key"]: item for item in self.service.list_skills({})["data"]["skills"]}
        self.assertEqual(skills["/Skills/quoted"]["name"], "quoted")
        self.assertEqual(skills["/Skills/quoted"]["description"], "Single quoted.")

    def test_listing_needs_no_capture_and_no_context(self):
        result = self.service.list_skills({})
        self.assertTrue(result["ok"])
        self.assertIsNone(result["meta"]["cap"])

    def test_empty_root_lists_nothing(self):
        empty = tempfile.TemporaryDirectory()
        self.addCleanup(empty.cleanup)
        result = _Service(empty.name).list_skills({})
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["count"], 0)


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        _write(self.tmp.name, "probe/SKILL.md", SKILL_MD)
        _write(self.tmp.name, "probe/references/notes.md", "# Notes\n")
        self.service = _Service(self.tmp.name)

    def test_body_keeps_its_heading_and_drops_the_frontmatter(self):
        data = self.service.get_skill({"key": "/Skills/probe"})["data"]
        self.assertTrue(data["instructions"].startswith("Skill file: "))
        self.assertIn("# Probe", data["instructions"])
        self.assertNotIn("name: probe", data["instructions"])

    def test_relative_links_are_rewritten_to_absolute_paths(self):
        data = self.service.get_skill({"key": "/Skills/probe"})["data"]
        resolved = (Path(self.tmp.name) / "probe" / "references" / "notes.md").resolve().as_posix()
        self.assertIn("]({})".format(resolved), data["instructions"])
        self.assertIn("]({}#top)".format(resolved), data["instructions"])
        self.assertNotIn("](references/notes.md)", data["instructions"])

    def test_unknown_key_is_an_error_not_an_empty_body(self):
        result = self.service.get_skill({"key": "/Skills/missing"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["err"]["code"], "unknown_skill")

    def test_missing_key_is_reported(self):
        result = self.service.get_skill({})
        self.assertFalse(result["ok"])
        self.assertEqual(result["err"]["code"], "missing_args")

    def test_key_lookup_cannot_escape_the_skills_root(self):
        result = self.service.get_skill({"key": "/Skills/../secrets"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["err"]["code"], "unknown_skill")


class ShippedSkillTests(unittest.TestCase):
    """The skills that ship with the extension must stay loadable and distinct."""

    def setUp(self):
        self.service = _Service(SHIPPED)

    def test_shipped_skills_cover_both_halves_of_an_investigation(self):
        keys = {item["key"] for item in self.service.list_skills({})["data"]["skills"]}
        self.assertEqual(keys, {"/Skills/find-events", "/Skills/inspect-event"})

    def test_inspect_event_skill_points_at_its_entry_tool(self):
        data = self.service.get_skill({"key": "/Skills/inspect-event"})["data"]
        self.assertEqual(data["name"], "renderdoc-inspect-event")
        self.assertIn("get_draw_packet", data["instructions"])
        self.assertIn("/Skills/find-events", data["instructions"], "it must send the caller back for an eid")

    def test_find_events_skill_is_discoverable(self):
        skills = {item["key"]: item for item in self.service.list_skills({})["data"]["skills"]}
        self.assertIn("/Skills/find-events", skills)
        entry = skills["/Skills/find-events"]
        self.assertEqual(entry["name"], "renderdoc-find-events")
        self.assertTrue(entry["description"].strip())

    def test_find_events_skill_body_is_substantial(self):
        data = self.service.get_skill({"key": "/Skills/find-events"})["data"]
        self.assertGreater(len(data["instructions"]), 2000)
        self.assertIn("find_events", data["instructions"])
        self.assertIn("Skill file: ", data["instructions"])


if __name__ == "__main__":
    unittest.main()
