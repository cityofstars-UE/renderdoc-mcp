"""Shared base helpers for live bridge services."""

import sys


class BridgeService:
    def __init__(self, ctx):
        self.ctx = ctx

    @staticmethod
    def _no_capture():
        return {
            "ok": False,
            "mode": "summary",
            "data": None,
            "err": {"code": "capture_not_loaded", "msg": "No capture loaded"},
            "meta": {"cap": None, "truncated": False},
        }

    @staticmethod
    def _warn_swallow(context, exc):
        print("[renderdoc-mcp-bridge] warn {}: {}".format(context, exc), file=sys.stderr)

    @staticmethod
    def _rid_number(value):
        """The integer the capture assigned to a resource, or None.

        ``ResourceId`` is a uint64 counter and ``str()`` spells it
        ``"ResourceId::72290"``; the ``ResourceId::`` prefix is 12 characters of
        no information, so packets report the number instead. Parsing back here
        keeps every accepted spelling (``72290``, ``"72290"``,
        ``"ResourceId::72290"``) in one function instead of one per comparator.
        """

        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        text = str(value).strip()
        if not text:
            return None
        if "::" in text:
            text = text.split("::")[-1]
        return int(text) if text.isdigit() else None

    @staticmethod
    def _live_rid(value):
        """True when a resource id names something, not ``ResourceId::0``."""

        return bool(BridgeService._rid_number(value))

    @staticmethod
    def _normalize_rid(value, ctx=None):
        """Accept a number or either string spelling, return a ``ResourceId``.

        Packet tools report ids as numbers, so a caller hands one straight back
        to ``read_buffer`` / ``debug_save_texture`` / ``inspect_texture_usage``.
        Those all compare ``str(rid)``, which never matches a bare number - the
        conversion happens once at the request boundary rather than in each of
        the readers. Unparseable values pass through untouched so names keep
        failing the way they always did.
        """

        if value is None or not isinstance(value, (int, str)):
            return value
        number = BridgeService._rid_number(value)
        if not number:
            return value
        try:
            import renderdoc as rd

            return rd.ResourceId(number)
        except Exception:
            pass
        # `ResourceId` is not always constructible from a bare integer, so fall
        # back to the id object the capture already holds: same number, and it
        # is the object every `str()` comparison and `GetTexture` call wants.
        try:
            for resource in ctx.GetResources():
                if BridgeService._rid_number(getattr(resource, "resourceId", None)) == number:
                    return resource.resourceId
        except Exception:
            pass
        return value
