"""How the SF-133 email is made. Shown on data-stories.abigailhaddad.com/sf133/#how (from methods/sf133.md, which
`python -m sf133_digest.methods` writes); each email ends with one line linking there. Keep this in step with
facts.py, render.py and run.py; tests/test_digest.py checks the committed file matches this module.
"""
from __future__ import annotations

import sys
from pathlib import Path

SITE = "https://data-stories.abigailhaddad.com"
SLUG = "sf133"
REPO = "https://github.com/abigailhaddad/sf133-budget-execution"   # the one place the repo URL is written

G = f"{REPO}/blob/main"
OMB = "https://portal.max.gov/portal/document/SF133/Budget/FACTS%20II%20-%20SF%20133%20Report%20on%20Budget%20Execution%20and%20Budgetary%20Resources.html"

# One sentence and a bullet per step, each linking to the file that does it. Thresholds and line numbers stay in the
# code, not here, so this page can't drift from it (tests/test_digest.py checks).
METHOD = f"""\
When OMB posts a new month of the SF-133 budget execution reports, this email lists the federal accounts whose \
obligations, outlays, balances and pace of spending moved most against the same point a year earlier.

- Data: [OMB's SF-133 workbooks on MAX.gov]({OMB}), copied to a \
[Hugging Face dataset](https://huggingface.co/datasets/abigailhaddad/sf133-budget-execution) and checked against the \
workbooks by [the weekly refresh]({G}/.github/workflows/refresh.yml)
- Accounts and report lines: [sf133_digest/data.py]({G}/sf133_digest/data.py)
- Selection: the largest changes from a year earlier, with floors so a small base can't make a big story \
([sf133_digest/facts.py]({G}/sf133_digest/facts.py))
- Writing: code only ([sf133_digest/render.py]({G}/sf133_digest/render.py))
- Checks: the email is stopped if it names a cause the reports don't give, or puts more than one number in the opening \
([sf133_digest/render.py]({G}/sf133_digest/render.py)); a month is sent once, and never late \
([sf133_digest/run.py]({G}/sf133_digest/run.py))
- Caveat: the reports give amounts, not reasons, so the email says up or down and by how much but not why
- Caveat: the newest month is the first version OMB posted, which OMB can still revise
"""


def footer() -> str:
    return f"[How this is made]({SITE}/{SLUG}/#how) · [Code]({REPO})"


def text() -> str:
    return METHOD


def write(root: Path) -> Path:
    p = root / "methods" / f"{SLUG}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text(), encoding="utf-8")
    return p


if __name__ == "__main__":
    print(write(Path(sys.argv[1] if len(sys.argv) > 1 else ".")))
