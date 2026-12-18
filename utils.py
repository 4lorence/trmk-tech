"""Мелкие хелперы, доступные всем."""


def _esc(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") \
        .replace('"', "&quot;").replace("'", "&#39;")


def _fmt_num(n: int) -> str:
    """2619 -> '2 619'."""
    return f"{n:,}".replace(",", " ")
