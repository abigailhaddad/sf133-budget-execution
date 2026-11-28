"""Reading the published dataset: which month is newest, when it first appeared, and the lines the email needs.

A "month" is (fiscal_year, month column), for example (2026, "sep"). SF-133 amounts are fiscal-year-to-date, so
(2026, "sep") means October 2025 through September 2026. The edition key is the calendar month: "2026-09".
"""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

import pandas as pd

REPO_ID = os.environ.get("SF133_HF_REPO", "abigailhaddad/sf133-budget-execution")
LINES = "data/sf133_lines.parquet"
WORKBOOKS = "data/sf133_workbooks.parquet"
DATASET_URL = f"https://huggingface.co/datasets/{REPO_ID}"

MONTHS = ["oct", "nov", "dec", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep"]
MONTH_NAMES = {"oct": "October", "nov": "November", "dec": "December", "jan": "January", "feb": "February",
               "mar": "March", "apr": "April", "may": "May", "jun": "June", "jul": "July", "aug": "August",
               "sep": "September"}
# The workbooks table spells months "Nov,Dec,...".
WB_MONTH = {m: m.capitalize() for m in MONTHS}

# A month counts as published for a fiscal year when every workbook of that year has it, except at most this many.
# (In FY2026 the GSA workbook is missing January and February; one straggler must not hold up the email forever, and the
# email names any workbook that is missing the month.)
MAX_MISSING_WORKBOOKS = 2

# The SF-133 lines the email reads.
LINE_OBLIGATIONS = 2190      # New obligations and upward adjustments (total)
LINE_RESOURCES = 2500        # Total budgetary resources
LINE_UNOBLIGATED = 2490      # Unobligated balance, end of period (total)
LINE_OUTLAYS_GROSS = 3020    # Obligated balance: outlays (gross). Reported as a negative number; the email flips it.
LINES_USED = [LINE_OBLIGATIONS, LINE_RESOURCES, LINE_UNOBLIGATED, LINE_OUTLAYS_GROSS]
COLUMNS = ["fiscal_year", "agency", "tafs", "agency_code", "account_code", "allocation_code", "financing",
           "line_no", "source_file", "source_updated"] + MONTHS


def calendar(fy: int, month: str) -> tuple[int, int]:
    """(calendar year, month number) of a fiscal-year month: (2026, 'nov') -> (2025, 11)."""
    i = MONTHS.index(month)
    return (fy - 1, 10 + i) if i < 3 else (fy, i - 2)


def edition(fy: int, month: str) -> str:
    y, m = calendar(fy, month)
    return f"{y}-{m:02d}"


def label(fy: int, month: str) -> str:
    """'September 2026' for (2026, 'sep')."""
    return f"{MONTH_NAMES[month]} {calendar(fy, month)[0]}"


def key(fy: int, month: str) -> tuple[int, int]:
    return (fy, MONTHS.index(month))


def months_published(workbooks: pd.DataFrame) -> dict[int, dict]:
    """Per fiscal year: {"months": [months present], "workbooks": n, "missing": {month: [workbooks without it]}}."""
    out = {}
    for fy, g in workbooks.groupby("fiscal_year"):
        have = [set(str(s).split(",")) if isinstance(s, str) else set() for s in g["months_with_data"]]
        names = list(g["source_file"])
        months, missing = [], {}
        for m in MONTHS:
            lacking = [n for n, h in zip(names, have) if WB_MONTH[m] not in h]
            if len(lacking) <= MAX_MISSING_WORKBOOKS and len(lacking) < len(names):
                months.append(m)
                if lacking:
                    missing[m] = sorted(lacking)
        out[int(fy)] = {"months": months, "workbooks": len(names), "missing": missing}
    return out


def newest_month(workbooks: pd.DataFrame) -> tuple[int, str] | None:
    pub = months_published(workbooks)
    best = None
    for fy, p in pub.items():
        for m in p["months"]:
            if best is None or key(fy, m) > key(*best):
                best = (fy, m)
    return best


# ---- Hugging Face ------------------------------------------------------------------------------------------------

def _api():
    from huggingface_hub import HfApi
    return HfApi(token=os.environ.get("HF_TOKEN") or None)


def head_revision() -> str:
    return _api().dataset_info(REPO_ID).sha


def read_workbooks(revision: str) -> pd.DataFrame:
    from huggingface_hub import hf_hub_download
    return pd.read_parquet(hf_hub_download(REPO_ID, WORKBOOKS, repo_type="dataset", revision=revision,
                                           token=os.environ.get("HF_TOKEN") or None))


def first_seen(month: tuple[int, str], head: str, max_commits: int = 60) -> dict:
    """The oldest dataset commit, walking back from `head`, whose workbooks table already has `month`.

    Returns {"revision", "date"} of that commit. Walks back until a commit lacks the month (or lacks the workbooks
    table). If every commit checked has it, the oldest checked is returned with "complete": False."""
    commits = _api().list_repo_commits(REPO_ID, repo_type="dataset", revision=head)
    seen = None
    for c in commits[:max_commits]:
        try:
            wb = read_workbooks(c.commit_id)
        except Exception:      # the file did not exist yet at this commit
            break
        if month not in [(fy, m) for fy, p in months_published(wb).items() for m in p["months"]]:
            break
        seen = {"revision": c.commit_id, "date": c.created_at}
    else:
        if seen:
            seen["complete"] = False
    return seen or {}


def read_lines(revision: str, years: list[int], cache: Path) -> pd.DataFrame:
    from huggingface_hub import hf_hub_download
    p = hf_hub_download(REPO_ID, LINES, repo_type="dataset", revision=revision, cache_dir=str(cache),
                        token=os.environ.get("HF_TOKEN") or None)
    return pd.read_parquet(p, columns=COLUMNS,
                           filters=[("fiscal_year", "in", years), ("line_no", "in", LINES_USED)])


def age_days(when: dt.datetime, now: dt.datetime | None = None) -> float:
    now = now or dt.datetime.now(dt.timezone.utc)
    return (now - when).total_seconds() / 86400
