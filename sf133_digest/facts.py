"""Everything the email says, computed from the lines table. render.py only formats what is here.

An account is a federal account: the owning agency's code + the main account code, as USAspending groups them, with
every period of availability (this year's money, earlier years', no-year money) and every allocation account added
together. Allocations are not double counted: the owning account's report leaves out what it allocated to another
agency, which that agency reports under its own allocation account. Financing accounts (the non-budgetary side of
federal credit programs) are left out.

All comparisons are like with like: fiscal-year-to-date through month M this fiscal year against fiscal-year-to-date
through the same month M last fiscal year (and, for pace, the three fiscal years before).
"""
from __future__ import annotations

import pandas as pd

from . import data

BIG = 1e9            # a listed change must move at least $1 billion, and the larger side must be at least $1 billion
BASE_MIN = 1e8       # and the earlier year must be at least $100 million, so a tiny base can't make a big story
PACE_RESOURCES_MIN = 1e9   # pace: total budgetary resources of at least $1 billion in this year and each year compared
PACE_GAP = 0.20      # pace: at least 20 percentage points outside the range of the earlier years
PACE_YEARS = 3       # pace: compare with up to this many earlier fiscal years (at least 2 must have the month)
JUMP_RESOURCES_X = 5   # guard: total budgetary resources at least 5x the same month last year (and >= BIG) ...
JUMP_UNOBLIGATED_X = 10  # ... or an unobligated balance at least 10x last year's (and >= BIG): held for a person to check
SHOW = 1             # accounts per direction in each section (plus the largest dollar change)
NONFIN = "NON-FINANCING ACCOUNTS"

MEASURES = {   # name -> (line, sign)
    "obligations": (data.LINE_OBLIGATIONS, 1),
    "outlays": (data.LINE_OUTLAYS_GROSS, -1),
    "resources": (data.LINE_RESOURCES, 1),
    "unobligated": (data.LINE_UNOBLIGATED, 1),
}


def _keyed(lines: pd.DataFrame) -> pd.DataFrame:
    """Non-financing rows with the federal-account key. In this dataset a TAFS written 97-11-1082 has agency_code
    97 (the agency the money is allocated to) and allocation_code 11 (the agency that owns the account), so the
    owner is allocation_code when there is one, else agency_code."""
    df = lines[lines["financing"] == NONFIN].copy()
    df["owner"] = df["allocation_code"].where(df["allocation_code"].notna() & (df["allocation_code"] != ""),
                                              df["agency_code"]).astype(str)
    df["account_code"] = df["account_code"].astype(str)
    return df


def accounts(lines: pd.DataFrame, month: str) -> pd.DataFrame:
    """One row per (fiscal_year, owner, account_code) with each measure at `month` (NaN when OMB reported nothing).

    `complete` is True when every TAFS of the account that reports total budgetary resources (line 2500) at `month`
    also reports an unobligated balance (line 2490). Some TAFS report resources but no 2490, and then the account's
    unobligated balance and its obligated share of resources would be partial, so both are left blank."""
    df = _keyed(lines)
    keys = ["fiscal_year", "owner", "account_code"]
    out = df[keys].drop_duplicates().set_index(keys)
    for name, (line, sign) in MEASURES.items():
        out[name] = df[df["line_no"] == line].groupby(keys)[month].sum(min_count=1) * sign
    per = df[df["line_no"].isin([data.LINE_RESOURCES, data.LINE_UNOBLIGATED])]
    per = per[per[month].notna()].groupby(keys + ["tafs"])["line_no"].agg(lambda s: set(s))
    has_tbr = per.map(lambda s: data.LINE_RESOURCES in s)
    has_both = per.map(lambda s: data.LINE_RESOURCES in s and data.LINE_UNOBLIGATED in s)
    gaps = (has_tbr & ~has_both).groupby(level=keys).sum()
    out["complete"] = gaps.reindex(out.index).fillna(0).eq(0)
    out.loc[~out["complete"], "unobligated"] = float("nan")
    return out.reset_index()


def names(lines: pd.DataFrame) -> dict[tuple, dict]:
    """(owner, account_code) -> {"title", "code", "agency"}, from the newest fiscal year that has the account,
    preferring the owner's own TAFS (no allocation) for the title and agency label."""
    df = _keyed(lines)
    split = df["tafs"].astype(str).str.split(" - ", n=1, expand=True)
    df["title"] = split[1].fillna(split[0]).str.strip()
    df["own"] = df["allocation_code"].isna() | (df["allocation_code"] == "")
    out = {}
    for k, g in df.groupby(["owner", "account_code"]):
        g = g[g["fiscal_year"] == g["fiscal_year"].max()]
        if g["own"].any():
            g = g[g["own"]]
        out[k] = {"title": g["title"].mode().iloc[0], "code": f"{k[0]}-{k[1]}", "agency": g["agency"].mode().iloc[0]}
    return out


def _changes(cur: pd.DataFrame, prev: pd.DataFrame, col: str) -> list[dict]:
    """Accounts in both years whose `col` moved at least BIG, from a base of at least BASE_MIN, neither negative."""
    j = cur[["k", col]].merge(prev[["k", col]], on="k", suffixes=("", "_prev")).dropna()
    a, b = j[col], j[f"{col}_prev"]
    j = j[(a >= 0) & (b >= BASE_MIN) & ((a - b).abs() >= BIG) & (pd.concat([a, b], axis=1).max(axis=1) >= BIG)]
    rows = []
    for _, r in j.iterrows():
        now, before = float(r[col]), float(r[f"{col}_prev"])
        rows.append({"k": r["k"], "now": now, "before": before, "diff": now - before,
                     "score": abs(now - before) / max(now, before)})
    return rows


def _pick(rows: list[dict]) -> dict:
    """The largest relative change down and up (SHOW each), then the largest dollar change either way if it isn't
    already one of those."""
    out = {}
    for d, sel in (("down", [r for r in rows if r["diff"] < 0]), ("up", [r for r in rows if r["diff"] > 0])):
        out[d] = sorted(sel, key=lambda r: (-r["score"], -abs(r["diff"])))[:SHOW]
    shown = {r["k"] for r in out["down"] + out["up"]}
    big = sorted(rows, key=lambda r: -abs(r["diff"]))[:1]
    out["dollars"] = [r for r in big if r["k"] not in shown]
    return out


def _pace(acc: pd.DataFrame, fy: int) -> list[dict]:
    rate = acc.copy()
    ok = (rate["complete"] & (rate["resources"] >= PACE_RESOURCES_MIN) & (rate["obligations"].fillna(0) >= 0))
    rate = rate[ok]
    rate["rate"] = rate["obligations"].fillna(0) / rate["resources"]
    rate = rate[rate["rate"] <= 1.0]
    cur = rate[rate["fiscal_year"] == fy].set_index("k")
    out = []
    for k, r in cur.iterrows():
        prior = rate[(rate["k"] == k) & (rate["fiscal_year"] < fy) & (rate["fiscal_year"] >= fy - PACE_YEARS)]
        if len(prior) < 2:
            continue
        lo, hi = float(prior["rate"].min()), float(prior["rate"].max())
        now = float(r["rate"])
        gap = now - hi if now > hi else (now - lo if now < lo else 0.0)
        if abs(gap) >= PACE_GAP:
            out.append({"k": k, "rate": now, "resources": float(r["resources"]), "obligations": float(r["obligations"]),
                        "lo": lo, "hi": hi, "gap": gap, "years": sorted(int(y) for y in prior["fiscal_year"])})
    return out


def implausible_jumps(acc: pd.DataFrame, fy: int) -> dict[tuple, list[str]]:
    """Accounts whose FY `fy` figures jumped so far past last year's that a person should look before we print them.

    The reports are what agencies certify, and an agency can key a wrong number (FY2026 September: the Government
    Publishing Office Revolving Fund reported a +$13.5 billion change in uncollected customer payments, which made its
    resources $15.4 billion against $1.7 billion a year earlier, 9x). Real jumps (a new appropriation) trip this too,
    so it only holds an account back; allow=... in compute() releases it."""
    cur = acc[acc["fiscal_year"] == fy].set_index("k")
    prev = acc[acc["fiscal_year"] == fy - 1].set_index("k")
    out = {}
    for k in cur.index.intersection(prev.index):
        why = []
        for col, x, label in (("resources", JUMP_RESOURCES_X, "total budgetary resources"),
                              ("unobligated", JUMP_UNOBLIGATED_X, "unobligated balance")):
            a, b = cur.at[k, col], prev.at[k, col]
            if pd.notna(a) and pd.notna(b) and b > 0 and a >= BIG and a >= x * b:
                why.append(f"{label} ${a / 1e9:,.1f} billion, {a / b:.1f}x last year's ${b / 1e9:,.2f} billion")
        if why:
            out[k] = why
    return out


def compute(lines: pd.DataFrame, fy: int, month: str, missing_workbooks: dict | None = None,
            allow: tuple | list = ()) -> dict:
    """lines: the lines table for fiscal years fy-PACE_YEARS..fy (data.LINES_USED only).

    allow: account keys like "04|4505" that a person checked and released from the implausible-jump guard."""
    acc = accounts(lines, month)
    acc["k"] = list(zip(acc["owner"], acc["account_code"]))
    nm = names(lines)
    f = _assemble(acc, lines, nm, fy, month, missing_workbooks)
    flagged = {k: why for k, why in implausible_jumps(acc, fy).items() if "|".join(k) not in set(allow)}
    held = {}
    if flagged:
        used = set(f["names"])
        held = {"|".join(k): {"why": why, **nm[k]} for k, why in flagged.items() if "|".join(k) in used}
        f = _assemble(acc[~acc["k"].isin(list(flagged))], lines, nm, fy, month, missing_workbooks)
    f["held_back"] = held          # flagged accounts the email would have printed, now left out
    f["jump_flagged"] = sorted("|".join(k) for k in flagged)
    return f


def _assemble(acc: pd.DataFrame, lines: pd.DataFrame, nm: dict, fy: int, month: str, missing_workbooks) -> dict:
    cur, prev = acc[acc["fiscal_year"] == fy], acc[acc["fiscal_year"] == fy - 1]
    stamp = lines.groupby("fiscal_year")["source_updated"].max()
    stamp_min = lines.groupby("fiscal_year")["source_updated"].min()
    f = {"fiscal_year": fy, "month": month, "edition": data.edition(fy, month), "label": data.label(fy, month),
         "prev_fiscal_year": fy - 1,
         "stamped": str(stamp.get(fy, "")), "prev_stamped": str(stamp.get(fy - 1, "")),
         "stamped_min": str(stamp_min.get(fy, "")), "prev_stamped_min": str(stamp_min.get(fy - 1, "")),
         "missing_workbooks": (missing_workbooks or {}).get("cur", []),
         "prev_missing_workbooks": (missing_workbooks or {}).get("prev", []),
         "accounts_now": int(cur["obligations"].notna().sum()),
         "accounts_prev": int(prev["obligations"].notna().sum()),
         "floors": {"big": BIG, "base_min": BASE_MIN, "pace_resources_min": PACE_RESOURCES_MIN, "pace_gap": PACE_GAP}}
    # Comparable only if last year has this month at all (FY2019 has no January or February, for example).
    f["comparable"] = bool(prev["obligations"].notna().any())
    sections = {}
    if f["comparable"]:
        for col in ("obligations", "outlays", "unobligated"):
            sections[col] = _pick(_changes(cur, prev, col))
        # Accounts in only one of the two years (often a renumbered or new account; the data doesn't say which).
        ck, pk = set(cur["k"]), set(prev["k"])
        f["new_accounts"] = [{"k": r["k"], "now": float(r["obligations"])} for _, r in
                             cur[~cur["k"].isin(pk) & (cur["obligations"] >= BIG)]
                             .sort_values("obligations", ascending=False).head(2).iterrows()]
        f["gone_accounts"] = [{"k": r["k"], "before": float(r["obligations"])} for _, r in
                              prev[~prev["k"].isin(ck) & (prev["obligations"] >= BIG)]
                              .sort_values("obligations", ascending=False).head(2).iterrows()]
    else:
        f["new_accounts"] = f["gone_accounts"] = []
    pace = _pace(acc, fy)
    sections["pace"] = {"slow": sorted([p for p in pace if p["gap"] < 0], key=lambda p: p["gap"])[:SHOW],
                        "fast": sorted([p for p in pace if p["gap"] > 0], key=lambda p: -p["gap"])[:SHOW]}
    f["sections"] = sections
    # Lead: the largest relative change in obligations or outlays (ties: the larger dollar change).
    cands = []
    for col in ("obligations", "outlays"):
        for d in ("down", "up"):
            for r in sections.get(col, {}).get(d, []):
                cands.append({**r, "measure": col})
    f["lead"] = max(cands, key=lambda r: (r["score"], abs(r["diff"]))) if cands else None
    # Attach names; keys become strings for JSON.
    used = set()
    for col in ("obligations", "outlays", "unobligated"):
        for d in ("down", "up", "dollars"):
            for r in sections.get(col, {}).get(d, []):
                used.add(r["k"])
    for d in ("slow", "fast"):
        for r in sections["pace"][d]:
            used.add(r["k"])
    for r in f["new_accounts"] + f["gone_accounts"] + ([f["lead"]] if f["lead"] else []):
        used.add(r["k"])
    f["names"] = {"|".join(k): nm[k] for k in used}
    _stringify(f)
    return f


def _stringify(x):
    if isinstance(x, dict):
        for k, v in x.items():
            if k == "k" and isinstance(v, tuple):
                x[k] = "|".join(v)
            else:
                _stringify(v)
    elif isinstance(x, list):
        for v in x:
            _stringify(v)
