"""How the SF-133 email is made. Shown on data-stories.abigailhaddad.com/sf133/#how (from methods/sf133.md, which
`python -m sf133_digest.methods` writes); each email ends with one line linking there. Keep this in step with
facts.py, render.py and run.py; tests/test_digest.py checks the committed file matches this module.
"""
from __future__ import annotations

import sys
from pathlib import Path

SITE = "https://data-stories.abigailhaddad.com"
SLUG = "sf133"

METHOD = """\
When OMB posts a new month of the SF-133, the Report on Budget Execution and Budgetary Resources, this email says \
which federal accounts moved most. OMB posts the reports as Excel workbooks on MAX.gov; \
github.com/abigailhaddad/sf133-budget-execution checks those pages weekly, copies what changed to \
huggingface.co/datasets/abigailhaddad/sf133-budget-execution and checks the copy against the workbooks. After each \
weekly refresh, a job in the same repository looks for a month that wasn't in the dataset before. It builds the email \
only for a month that first appeared in the past 14 days and has not been sent, so a month is never sent twice and \
an old month is never sent late.

What the lines mean. Obligations (SF-133 line 2190) are amounts the government has committed to pay: contracts \
signed, grants awarded, pay and benefits owed. Gross outlays (line 3020, shown as a positive number) are money \
actually paid out. Total budgetary resources (line 2500) are everything an account can commit this year: new \
appropriations, balances carried in and collections. The unobligated balance (line 2490) is money an account has \
available and has not committed.

Like with like. SF-133 amounts add up from October 1, the start of the fiscal year. So a month's figures cover the \
fiscal year so far, and the email compares them only with the same months of the previous fiscal year: September \
with September, never September with June. Balances are compared at the end of the same month. The newest year is \
the first version OMB posted with that month, which OMB can still revise; the earlier year is OMB's latest version.

Accounts. An account is a federal account, the owning agency's code plus the main account code, the way USAspending \
groups them. Every period of availability (this year's money, earlier years', no-year money) and every allocation \
to another agency is added in; the owning account's report leaves out what it allocated, so nothing is counted \
twice. Financing accounts, the non-budgetary side of federal credit programs, are left out. Names and agency labels \
are OMB's.

What gets listed. Obligations, gross outlays and unobligated balances: the accounts with the largest relative \
change from the same point last year, up and down, plus the largest dollar change if it isn't already listed. A \
change must be at least $1 billion, from at least $100 million a year earlier, and neither year can be negative, so \
a tiny or negative base can't make a big story. Pace: the share of total budgetary resources an account has \
obligated so far, against its own share at the same month in up to three earlier years; listed when it is at least \
20 percentage points outside that range, for accounts with at least $1 billion in resources in each year. Accounts \
where some funds report resources but no unobligated balance are left out of pace and balances, since their figures \
would be partial. The opening names the largest relative change in obligations or outlays. Accounts that appear in \
only one of the two years are listed separately: they may be new money or an older account under a new number, and \
the reports don't say which.

The reports give amounts, not reasons. The email says up or down and by how much; it doesn't say why.

The email is written entirely by code; no AI is used. Code: github.com/abigailhaddad/sf133-budget-execution \
(sf133_digest/).
"""


def footer() -> str:
    return f"How this is made, and past editions: {SITE}/{SLUG}/#how"


def text() -> str:
    return METHOD


def write(root: Path) -> Path:
    p = root / "methods" / f"{SLUG}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text(), encoding="utf-8")
    return p


if __name__ == "__main__":
    print(write(Path(sys.argv[1] if len(sys.argv) > 1 else ".")))
