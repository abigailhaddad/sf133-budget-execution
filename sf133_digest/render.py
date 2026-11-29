"""The email, in Markdown, from facts.compute(). Formatting only: every amount is read from the facts dict.

House rules enforced here: at most one number in the lead, no counts in the subject, and no word that states a cause
the data doesn't (check_words() refuses "cut", "freeze" and the like outside account titles).
"""
from __future__ import annotations

import re

from topic_mail import footer, how_url

from . import data
from .methods import SLUG
from .text import REPO, TEXT, count, t

OMB_URL = "https://portal.max.gov/portal/document/SF133/Budget/"

MEANING = {k: (TEXT["measure_name"][k], TEXT["measure_meaning"][k]) for k in TEXT["measure_name"]}
VERB = TEXT["verb"]

# Words that name a cause (a policy decision) the SF-133 doesn't state. Checked outside account titles.
CAUSE_WORDS = ["cut", "cuts", "slash", "slashed", "freeze", "freezes", "frozen", "impound", "impounded",
               "impoundment", "halt", "halted", "withheld", "withhold", "withholding", "gutted", "defunded",
               "rescinded", "paused", "canceled", "cancelled", "terminated"]


def money(x: float) -> str:
    x = float(x)
    a = abs(x)
    if a < 5e5:
        return t("money_zero") if a == 0 else t("money_small")
    if a < 1e9:
        return t("millions", x=f"{a / 1e6:,.0f}")
    return t("billions", x=f"{a / 1e9:,.1f}")


def agency(name: str) -> str:
    """'Department of the Treasury' -> 'Treasury'; 'Department of Defense--Military Programs' -> 'Defense, Military
    Programs'. Other labels as OMB writes them."""
    s = re.sub(r"^Department of (the )?", "", name.strip())
    return s.replace("--", ", ")


def acct(f: dict, k: str) -> str:
    n = f["names"][k]
    return t("account", title=n["title"], agency=agency(n["agency"]), code=n["code"])


def fy_short(fy: int) -> str:
    return t("fy", fy=fy)


def subject(f: dict) -> str:
    return t("subject", label=f["label"])


def lead(f: dict) -> str:
    """One number at most."""
    mn = data.MONTH_NAMES[f["month"]]
    if not f["comparable"]:
        return t("lead_not_comparable", month=mn)
    r = f["lead"]
    if not r:
        return t("lead_no_change", month=mn)
    who = acct(f, r["k"])
    verb = VERB[r["measure"]]
    head = t("lead_head", month=mn, account=who)
    now, before = r["now"], r["before"]
    if r["diff"] < 0:
        if now == 0:
            what = t("lead_none_obligations") if r["measure"] == "obligations" else t("lead_none_outlays")
            return t("lead_zero", head=head, what=what, before=money(before))
        pct = round(100 * (before - now) / before)
        return t("lead_less", head=head, verb=verb, pct=pct)
    ratio = now / before
    if ratio >= 2:
        return t("lead_times", head=head, verb=verb, ratio=f"{ratio:.1f}")
    return t("lead_more", head=head, verb=verb, pct=round(100 * (ratio - 1)))


def _move(r: dict) -> str:
    d = r["diff"]
    return t("move", now=money(r["now"]), direction=TEXT["up"] if d > 0 else TEXT["down"], before=money(r["before"]),
             sign="+" if d > 0 else "−", diff=money(d))


def section(f: dict, col: str) -> list[str]:
    s = f["sections"].get(col) or {}
    rows = ([(t("row_down"), r) for r in s.get("down", [])] + [(t("row_up"), r) for r in s.get("up", [])]
            + [(t("row_dollars"), r) for r in s.get("dollars", [])])
    if not rows:
        return []
    mn, pf = data.MONTH_NAMES[f["month"]], fy_short(f["prev_fiscal_year"])
    name, meaning = MEANING[col]
    when = (t("when_balance", month=mn, prev_fy=pf) if col == "unobligated"
            else t("when_flow", fy=fy_short(f["fiscal_year"]), month=mn, prev_fy=pf))
    out = [t("section_head", name=name, meaning=meaning, when=when), ""]
    for d, r in rows:
        out.append(t("section_row", label=d, account=acct(f, r["k"]), move=_move(r)))
    return out + [""]


def _pct(x: float) -> str:
    return f"{round(100 * x)}%"


def _years(ys: list[int]) -> str:
    """[2023, 2024, 2025] -> 'FY2023–FY2025'; [2023, 2025] -> 'FY2023 and FY2025'."""
    if len(ys) > 2 and ys == list(range(ys[0], ys[-1] + 1)):
        return t("years_range", first=fy_short(ys[0]), last=fy_short(ys[-1]))
    names = [fy_short(y) for y in ys]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + TEXT["and"] + names[-1]


def pace(f: dict) -> list[str]:
    p = f["sections"]["pace"]
    if not p["slow"] and not p["fast"]:
        return []
    mn = data.MONTH_NAMES[f["month"]]
    out = [t("pace_head"), ""]
    for label, rows in ((t("pace_slow"), p["slow"]), (t("pace_fast"), p["fast"])):
        for r in rows:
            rng = _pct(r["lo"]) if _pct(r["lo"]) == _pct(r["hi"]) else t("pace_range", lo=_pct(r["lo"]), hi=_pct(r["hi"]))
            out.append(t("pace_row", label=label, account=acct(f, r["k"]), rate=_pct(r["rate"]),
                         resources=money(r["resources"]), month=mn, years=_years(r["years"]), range=rng))
    return out + [""]


def accounts_in_one_year(f: dict) -> list[str]:
    mn, pf = data.MONTH_NAMES[f["month"]], fy_short(f["prev_fiscal_year"])
    out = []
    if f["new_accounts"]:
        items = [t("new_account", account=acct(f, r["k"]), amount=money(r["now"]), month=mn) for r in f["new_accounts"]]
        out.append(t("new_accounts", prev_fy=pf, items="; ".join(items)))
    if f["gone_accounts"]:
        items = [t("gone_account", account=acct(f, r["k"]), amount=money(r["before"]), month=mn, prev_fy=pf)
                 for r in f["gone_accounts"]]
        out.append(t("gone_accounts", prev_fy=pf, items="; ".join(items)))
    return out + [""] if out else []


def _stamp(a: str, b: str) -> str:
    return a if a == b else t("stamp_range", first=a, last=b)


def caveat(f: dict) -> str:
    mn, fy, pf = data.MONTH_NAMES[f["month"]], fy_short(f["fiscal_year"]), fy_short(f["prev_fiscal_year"])
    out = t("caveat", fy=fy, month=mn, prev_fy=pf, stamped=_stamp(f["stamped_min"], f["stamped"]),
            prev_stamped=_stamp(f["prev_stamped_min"], f["prev_stamped"]))
    for wb, when in ((f.get("missing_workbooks"), fy), (f.get("prev_missing_workbooks"), pf)):
        if wb:
            names = TEXT["and"].join(w.replace("_", " ").replace(".xlsx", "").split("MONTHLY ")[-1] for w in wb)
            out += t("caveat_missing", names=names, workbook=count("workbook_has", len(wb)), month=mn, when=when)
    if not f["comparable"]:
        out += t("caveat_not_comparable", prev_fy=pf, month=mn)
    return out


def files_line(f: dict) -> str:
    rev = f.get("revision", "")
    at = t("files_revision", revision=rev[:7]) if rev else ""
    return t("files_line", dataset=data.DATASET_URL, revision=at, omb=OMB_URL)


def body(f: dict) -> str:
    out = [lead(f), ""]
    for col in ("obligations", "outlays"):
        out += section(f, col)
    out += pace(f)
    out += section(f, "unobligated")
    out += accounts_in_one_year(f)
    out += [f"*{caveat(f)}*", "", files_line(f), "", footer(how_url(SLUG), REPO, claude=False)]
    text = "\n".join(out) + "\n"
    check_words(text, f)
    check_lead(out[0])
    return text


def check_words(text: str, f: dict) -> None:
    """Refuse an email that names a cause. Account titles are OMB's and are removed before checking."""
    s = text
    for n in f.get("names", {}).values():
        s = s.replace(n["title"], " ")
    hits = sorted({w for w in CAUSE_WORDS if re.search(rf"\b{w}\b", s, re.I)})
    if hits:
        raise ValueError(f"the email uses words that state a cause the data doesn't: {hits}")


def check_lead(text: str) -> None:
    """At most one number in the lead (account codes such as 20-4444 inside the parentheses don't count)."""
    s = re.sub(r"\([^)]*\)", "", text)
    nums = re.findall(r"\d[\d,.]*", s)
    if len(nums) > 1:
        raise ValueError(f"the lead has more than one number: {nums}")
