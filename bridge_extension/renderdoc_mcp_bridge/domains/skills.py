"""Agent skill discovery for the live bridge.

A skill ships with the extension as a folder holding ``SKILL.md`` (frontmatter
``name`` and ``description``, then the instructions) plus whatever files it
references. ``list_skills`` returns keys and one-line descriptions so a caller
can choose without loading anything; ``get_skill`` returns the instructions
with relative Markdown links rewritten to absolute paths, so the caller can
open the referenced files without knowing where the extension is installed.

Both calls work with no capture loaded: a skill explains how to use the tools,
so it has to be readable before the first capture is opened.

Discovery mirrors UE's AgentSkill toolset: scan every ``SKILL.md`` under the
skills root, key each one by its folder (``/Skills/<folder>``), and de-duplicate
by key and file. Frontmatter is parsed line by line, not with a YAML library,
because the shipped files use a deliberately narrow subset (``name`` and
``description`` only, one line each).
"""

import re
from pathlib import Path

_LINK_PATTERN = re.compile(r"\]\(([^)]+)\)")


class SkillServiceMixin:
    """List and load the skills that ship with the extension."""

    _SKILLS_DIR = Path(__file__).resolve().parents[1] / "skills"
    _KEY_PREFIX = "/Skills/"

    def list_skills(self, params):
        skills = []
        for key, skill_file in self._discover_skills():
            name, description, _body = self._read_skill(skill_file)
            skills.append({"key": key, "name": name, "description": description})

        skills.sort(key=lambda item: item["key"])
        return {
            "ok": True,
            "mode": "summary",
            "data": {"count": len(skills), "skills": skills},
            "err": None,
            "meta": {"cap": None, "truncated": False},
        }

    def get_skill(self, params):
        key = str(params.get("key") or "").strip()
        if not key:
            return self._skill_error("missing_args", "key is required")

        match = dict(self._discover_skills()).get(key)
        if match is None:
            return self._skill_error("unknown_skill", "No skill has the key {}".format(key))

        name, description, body = self._read_skill(match)
        base_dir = match.parent
        instructions = "Skill file: {}\nRelative links below are resolved against {}.\n\n{}".format(
            match, base_dir, self._resolve_links(body, base_dir)
        )
        return {
            "ok": True,
            "mode": "summary",
            "data": {
                "key": key,
                "name": name,
                "description": description,
                "instructions": instructions,
            },
            "err": None,
            "meta": {"cap": None, "truncated": False},
        }

    def _discover_skills(self):
        """Map every skill key to its SKILL.md, skipping missing or unsafe trees."""

        root = self._SKILLS_DIR
        if not root.is_dir():
            return []
        discovered = []
        seen_files = set()
        for skill_file in sorted(root.rglob("SKILL.md")):
            resolved = skill_file.resolve()
            if resolved in seen_files or not resolved.is_file():
                continue
            try:
                relative = resolved.parent.relative_to(root.resolve())
            except ValueError:
                continue
            key = self._KEY_PREFIX + relative.as_posix() if relative.as_posix() != "." else self._KEY_PREFIX.rstrip("/")
            seen_files.add(resolved)
            discovered.append((key, resolved))
        return discovered

    @staticmethod
    def _read_skill(skill_file):
        """Return (name, description, body) for one SKILL.md."""

        text = skill_file.read_text(encoding="utf-8")
        lines = text.splitlines()
        body_start = 0
        name = ""
        description = ""

        if lines and lines[0].strip() == "---":
            for index, line in enumerate(lines[1:], start=1):
                if line.strip() == "---":
                    body_start = index + 1
                    break
                field, _, value = line.partition(":")
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                if field.strip() == "name":
                    name = value
                elif field.strip() == "description":
                    description = value

        body = "\n".join(lines[body_start:])
        if not description:
            # Same fallback as UE: the first line of prose under the heading.
            for line in lines[body_start:]:
                stripped = line.strip()
                if stripped and not stripped.startswith("#"):
                    description = stripped
                    break
        return name, description, body

    @staticmethod
    def _resolve_links(body, base_dir):
        """Rewrite relative Markdown link targets to absolute paths.

        A skill's instructions point at supporting files with paths relative to
        the skill folder. The caller reads them with its own file access, so the
        paths have to survive leaving this machine-readable form.
        """

        def replace(match):
            target = match.group(1)
            if SkillServiceMixin._is_absolute_target(target):
                return match.group(0)
            path_part, _, anchor = target.partition("#")
            resolved = (base_dir / path_part).resolve() if path_part else base_dir
            rewritten = resolved.as_posix()
            if anchor:
                rewritten += "#" + anchor
            return "]({})".format(rewritten)

        return _LINK_PATTERN.sub(replace, body)

    @staticmethod
    def _is_absolute_target(target):
        if not target or target.startswith("#") or target.startswith("/"):
            return True
        if "://" in target or target.startswith("mailto:"):
            return True
        if len(target) > 1 and target[1] == ":":
            return True
        return " " in target

    @staticmethod
    def _skill_error(code, message):
        return {
            "ok": False,
            "mode": "summary",
            "data": None,
            "err": {"code": code, "msg": message},
            "meta": {"cap": None, "truncated": False},
        }
