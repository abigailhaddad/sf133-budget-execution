"""How this topic's email is made. Shown on data-stories.abigailhaddad.com/sf133/#how (from methods/sf133.md, which
`python -m sf133_digest.methods` writes from text.yaml's `methods`); each email ends with one line linking there. Keep
it in step with facts.py, render.py and run.py; tests/test_digest.py checks the committed file matches.
"""
from __future__ import annotations

import sys
from pathlib import Path

from .text import REPO, t

SITE = "https://data-stories.abigailhaddad.com"
SLUG = "sf133"

G = f"{REPO}/blob/main"
OMB = "https://portal.max.gov/portal/document/SF133/Budget/FACTS%20II%20-%20SF%20133%20Report%20on%20Budget%20Execution%20and%20Budgetary%20Resources.html"


def footer() -> str:
    return t("footer", site=SITE, slug=SLUG, repo=REPO)


def text() -> str:
    return t("methods", code=G, omb=OMB)


def write(root: Path) -> Path:
    p = root / "methods" / f"{SLUG}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text(), encoding="utf-8")
    return p


if __name__ == "__main__":
    print(write(Path(sys.argv[1] if len(sys.argv) > 1 else ".")))
