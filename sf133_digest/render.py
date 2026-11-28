"""The email, in Markdown, from facts.compute(). Formatting only: every amount is read from the facts dict.

House rules enforced here: at most one number in the lead, no counts in the subject, and no word that states a cause
the data doesn't (check_words() refuses "cut", "freeze" and the like outside account titles).
"""
from __future__ import annotations

import re

from . import data
from .methods import footer

OMB_URL = "https://portal.max.gov/portal/document/SF133/Budget/"

MEANING = {
    "obligations": ("Obligations", "amounts the government committed to pay: contracts signed, grants awarded, pay "
                                   "and benefits owed"),
    "outlays": ("Gross outlays", "money actually paid out"),
    "unobligated": ("Unobligated balances", "money an account has available and has not yet committed"),
}
VERB = {"obligations": "obligated", "outlays": "paid out"}

# Words that name a cause (a policy decision) the SF-133 doesn't state. Checked outside account titles.
CAUSE_WORDS = ["cut", "cuts", "slash", "slashed", "freeze", "freezes", "frozen", "impound", "impounded",
               "impoundment", "halt", "halted", "withheld", "withhold", "withholding", "gutted", "defunded",
               "rescinded", "paused", "canceled", "cancelled", "terminated"]


def money(x: float) -> str:
    x = float(x)
    a = abs(x)
    if a < 5e5:
        return "$0" if a == 0 else "under $1 million"
    if a < 1e9:
        return f"${a / 1e6:,.0f} million"
    return f"${a / 1e9:,.1f} billion"


def agency(name: str) -> str:
    """'Department of the Treasury' -> 'Treasury'; 'Department of Defense--Military Programs' -> 'Defense, Military
    Programs'. Other labels as OMB writes them."""
    s = re.sub(r"^Department of (the )?", "", name.strip())
    return s.replace("--", ", ")


def acct(f: dict, k: str) -> str:
    n = f["names"][k]
    return f"{n['title']} ({agency(n['agency'])}, {n['code']})"


def fy_short(fy: int) -> str:
    return f"FY{fy}"


def subject(f: dict) -> str:
    return f"OMB's {f['label']} budget execution reports are out"


def lead(f: dict) -> str:
    """One number at most."""
    mn = data.MONTH_NAMES[f["month"]]
    if not f["comparable"]:
        return (f"OMB's budget execution reports through {mn} are out. Last fiscal year's reports have no {mn}, so "
                f"this edition has no comparisons with a year earlier.")
    r = f["lead"]
    if not r:
        return (f"OMB's budget execution reports through {mn} are out, and no account's obligations or outlays moved "
                f"by $1 billion or more from the same point last year.")
    who = acct(f, r["k"])
    verb = VERB[r["measure"]]
    head = f"The biggest change in OMB's newest budget execution reports, through {mn}: {who}"
    now, before = r["now"], r["before"]
    if r["diff"] < 0:
        if now == 0:
            what = ("has recorded no obligations this fiscal year" if r["measure"] == "obligations"
                    else "has paid out nothing this fiscal year")
            return f"{head} {what}, after {money(before)} by the same point last year."
        pct = round(100 * (before - now) / before)
        return f"{head} has {verb} {pct}% less this fiscal year than by the same point last year."
    ratio = now / before
    if ratio >= 2:
        return f"{head} has {verb} {ratio:.1f} times as much this fiscal year as by the same point last year."
    return f"{head} has {verb} {round(100 * (ratio - 1))}% more this fiscal year than by the same point last year."


def _move(r: dict) -> str:
    d = r["diff"]
    return f"{money(r['now'])}, {'up' if d > 0 else 'down'} from {money(r['before'])} ({'+' if d > 0 else '−'}{money(d)})"


def section(f: dict, col: str) -> list[str]:
    s = f["sections"].get(col) or {}
    rows = ([("Down most", r) for r in s.get("down", [])] + [("Up most", r) for r in s.get("up", [])]
            + [("Largest dollar change", r) for r in s.get("dollars", [])])
    if not rows:
        return []
    mn, pf = data.MONTH_NAMES[f["month"]], fy_short(f["prev_fiscal_year"])
    name, meaning = MEANING[col]
    when = (f"at the end of {mn}, against the end of {mn} in {pf}" if col == "unobligated"
            else f"{fy_short(f['fiscal_year'])} through {mn}, against {pf} through {mn}")
    out = [f"**{name}** ({meaning}), {when}:", ""]
    for d, r in rows:
        out.append(f"- {d}: {acct(f, r['k'])}, {_move(r)}.")
    return out + [""]


def _pct(x: float) -> str:
    return f"{round(100 * x)}%"


def _years(ys: list[int]) -> str:
    """[2023, 2024, 2025] -> 'FY2023–FY2025'; [2023, 2025] -> 'FY2023 and FY2025'."""
    if len(ys) > 2 and ys == list(range(ys[0], ys[-1] + 1)):
        return f"{fy_short(ys[0])}–{fy_short(ys[-1])}"
    names = [fy_short(y) for y in ys]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def pace(f: dict) -> list[str]:
    p = f["sections"]["pace"]
    if not p["slow"] and not p["fast"]:
        return []
    mn = data.MONTH_NAMES[f["month"]]
    out = [f"**Pace** (the share of an account's total budgetary resources it has obligated so far, against its own "
           f"share at the same point in earlier years):", ""]
    for label, rows in (("Slower than usual", p["slow"]), ("Faster than usual", p["fast"])):
        for r in rows:
            rng = _pct(r["lo"]) if _pct(r["lo"]) == _pct(r["hi"]) else f"{_pct(r['lo'])} to {_pct(r['hi'])}"
            out.append(f"- {label}: {acct(f, r['k'])} has obligated {_pct(r['rate'])} of {money(r['resources'])} "
                       f"through {mn}; in {_years(r['years'])} it had obligated {rng} by {mn}.")
    return out + [""]


def accounts_in_one_year(f: dict) -> list[str]:
    mn, pf = data.MONTH_NAMES[f["month"]], fy_short(f["prev_fiscal_year"])
    out = []
    if f["new_accounts"]:
        items = [f"{acct(f, r['k'])}, {money(r['now'])} obligated through {mn}" for r in f["new_accounts"]]
        out.append(f"- **Accounts not in {pf}'s reports:** " + "; ".join(items) + ".")
    if f["gone_accounts"]:
        items = [f"{acct(f, r['k'])}, {money(r['before'])} obligated through {mn} in {pf}" for r in f["gone_accounts"]]
        out.append(f"- **Accounts in {pf}'s reports and not this year's:** " + "; ".join(items) + ".")
    return out + [""] if out else []


def _stamp(a: str, b: str) -> str:
    return a if a == b else f"{a} to {b}"


def caveat(f: dict) -> str:
    mn, fy, pf = data.MONTH_NAMES[f["month"]], fy_short(f["fiscal_year"]), fy_short(f["prev_fiscal_year"])
    out = (f"SF-133 amounts add up from October 1, the start of the fiscal year, so every figure here is {fy} "
           f"through {mn}, compared with {pf} through {mn}; balances are as of the end of {mn} in each year. "
           f"{fy} is OMB's version stamped {_stamp(f['stamped_min'], f['stamped'])}, which OMB can still revise; "
           f"{pf} is OMB's latest version, stamped {_stamp(f['prev_stamped_min'], f['prev_stamped'])}. "
           "An account here is a federal account (owning agency and main account code) with all its years of funding "
           "and allocations to other agencies added together; financing accounts are left out. Listed changes are at "
           "least $1 billion, from at least $100 million a year earlier; pace covers accounts with at least $1 billion "
           "in resources. Accounts in only one year's reports may be new money or an older account under a new "
           "number. The reports give amounts, not reasons.")
    for wb, when in ((f.get("missing_workbooks"), fy), (f.get("prev_missing_workbooks"), pf)):
        if wb:
            names = " and ".join(w.replace("_", " ").replace(".xlsx", "").split("MONTHLY ")[-1] for w in wb)
            out += f" The {names} workbook{'s have' if len(wb) > 1 else ' has'} no {mn} figures in {when}; its accounts are left out."
    if not f["comparable"]:
        out += f" {pf} has no {mn} figures, so there are no comparisons with a year earlier."
    return out


def files_line(f: dict) -> str:
    rev = f.get("revision", "")
    at = f" (revision {rev[:7]})" if rev else ""
    return (f"**The data:** the [SF-133 dataset on Hugging Face]({data.DATASET_URL}){at}, read from "
            f"[OMB's workbooks on MAX.gov]({OMB_URL}).")


def body(f: dict) -> str:
    out = [lead(f), ""]
    for col in ("obligations", "outlays"):
        out += section(f, col)
    out += pace(f)
    out += section(f, "unobligated")
    out += accounts_in_one_year(f)
    out += [f"*{caveat(f)}*", "", files_line(f), "", f"*{footer()}*"]
    text = "\n".join(out) + "\n"
    check_words(text, f)
    check_lead(out[0])
    return text


def check_words(text: str, f: dict) -> None:
    """Refuse an email that names a cause. Account titles are OMB's and are removed before checking."""
    t = text
    for n in f.get("names", {}).values():
        t = t.replace(n["title"], " ")
    hits = sorted({w for w in CAUSE_WORDS if re.search(rf"\b{w}\b", t, re.I)})
    if hits:
        raise ValueError(f"the email uses words that state a cause the data doesn't: {hits}")


def check_lead(text: str) -> None:
    """At most one number in the lead (account codes such as 20-4444 inside the parentheses don't count)."""
    t = re.sub(r"\([^)]*\)", "", text)
    nums = re.findall(r"\d[\d,.]*", t)
    if len(nums) > 1:
        raise ValueError(f"the lead has more than one number: {nums}")
