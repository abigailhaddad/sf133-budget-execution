"""Tests for the SF-133 email (sf133_digest/). Made-up lines; no network, no Buttondown."""
import re
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from topic_mail import checks, how_url, posts  # noqa: E402

from sf133_digest import data, facts, methods, render, run  # noqa: E402
from sf133_digest.text import REPO, TOPIC  # noqa: E402

B = 1e9


def row(fy, ag, acct, line, sep, alloc=None, period="/X", title="Some Fund", agency="Department of the Treasury",
        fin="NON-FINANCING ACCOUNTS", month="sep"):
    code = f"{ag}-{alloc}-{acct}" if alloc else f"{ag}-{acct}"
    r = {"fiscal_year": fy, "agency": agency, "tafs": f"{code} {period} - {title}", "agency_code": ag,
         "account_code": acct, "allocation_code": alloc, "financing": fin, "line_no": line,
         "source_file": f"FY{fy}_SF133_MONTHLY_X.xlsx", "source_updated": f"{fy}-10-21"}
    for m in data.MONTHS:
        r[m] = None
    r[month] = sep
    return r


def account(fy, ag, acct, obl, tbr, unob, outl, **kw):
    out = [row(fy, ag, acct, data.LINE_OBLIGATIONS, obl, **kw), row(fy, ag, acct, data.LINE_RESOURCES, tbr, **kw),
           row(fy, ag, acct, data.LINE_OUTLAYS_GROSS, -outl, **kw)]
    if unob is not None:
        out.append(row(fy, ag, acct, data.LINE_UNOBLIGATED, unob, **kw))
    return out


def frame(rows):
    return pd.DataFrame(rows)


def base_lines():
    rows = []
    for fy in (2023, 2024, 2025):
        rows += account(fy, "20", "4444", 6 * B, 40 * B, 34 * B, 6 * B, title="Big Fund")
        rows += account(fy, "12", "1111", 2 * B, 4 * B, 2 * B, 2 * B, title="Steady Fund", agency="Department of Agriculture")
        rows += account(fy, "13", "2222", 0.05 * B, 0.1 * B, 0.05 * B, 0.05 * B, title="Tiny Fund")
    rows += account(2026, "20", "4444", 0, 40 * B, 40 * B, 0, title="Big Fund")
    rows += account(2026, "12", "1111", 2.1 * B, 4 * B, 1.9 * B, 2.1 * B, title="Steady Fund", agency="Department of Agriculture")
    rows += account(2026, "13", "2222", 3 * B, 3.2 * B, 0.2 * B, 3 * B, title="Tiny Fund")   # tiny base: never listed
    return rows


def test_calendar_and_editions():
    assert data.calendar(2026, "sep") == (2026, 9)
    assert data.calendar(2027, "nov") == (2026, 11)
    assert data.edition(2027, "jan") == "2027-01"
    assert data.label(2027, "nov") == "November 2026"
    assert run.parse_month("2026-09") == (2026, "sep")
    assert run.parse_month("2026-11") == (2027, "nov")
    assert run.parse_month("2027-01") == (2027, "jan")


def test_newest_month_allows_two_stragglers_only():
    wb = pd.DataFrame({"fiscal_year": [2026] * 4 + [2027] * 4,
                       "source_file": list("abcd") * 2,
                       "months_with_data": ["Nov,Dec"] * 4 + ["Nov", "Nov", "", ""]})
    pub = data.months_published(wb)
    assert pub[2026]["months"] == ["nov", "dec"]
    assert pub[2027]["months"] == ["nov"] and pub[2027]["missing"]["nov"] == ["c", "d"]
    assert data.newest_month(wb) == (2027, "nov")
    wb.loc[wb.index[-3], "months_with_data"] = ""          # three of four missing: not published
    assert data.newest_month(wb) == (2026, "dec")


def test_floors_lead_and_tiny_base():
    f = facts.compute(frame(base_lines()), 2026, "sep")
    down = f["sections"]["obligations"]["down"]
    assert [r["k"] for r in down] == ["20|4444"]
    # The tiny fund rose $2.95B from $50M: under the $100M base floor, so never listed, even as the dollar leader.
    listed = {r["k"] for c in ("obligations", "outlays", "unobligated") for d in ("down", "up", "dollars")
              for r in f["sections"][c][d]}
    assert "13|2222" not in listed
    # The steady fund moved $0.1B: under the $1B floor.
    assert "12|1111" not in listed
    assert f["lead"]["k"] == "20|4444" and f["lead"]["measure"] in ("obligations", "outlays")
    body = render.body(f)
    assert body.splitlines()[0].startswith("The biggest change")
    assert "Big Fund (Treasury, 20-4444)" in body
    assert not checks.footer_problems(body, how_url(methods.SLUG), REPO, claude=False)   # one footer line, last
    assert "has recorded no obligations" in body or "has paid out nothing" in body


def test_allocation_accounts_roll_up_to_owner():
    rows = []
    for fy in (2024, 2025, 2026):
        rows += account(fy, "75", "8004", 1 * B if fy < 2026 else 40 * B, 1 * B if fy < 2026 else 47 * B,
                        0 if fy < 2026 else 7 * B, 1 * B, title="Trust Fund", agency="Department of Health and Human Services")
        rows += account(fy, "75", "8004", 500 * B if fy < 2026 else 460 * B, 500 * B if fy < 2026 else 460 * B, 0,
                        500 * B, alloc="75", title="Trust Fund", agency="Department of Health and Human Services")
    acc = facts.accounts(frame(rows), "sep")
    a26 = acc[acc["fiscal_year"] == 2026].iloc[0]
    assert len(acc[acc["fiscal_year"] == 2026]) == 1
    assert a26["obligations"] == 500 * B and a26["resources"] == 507 * B
    # Allocation code is the owner: 97-11-1082 belongs to agency 11, not 97.
    acc2 = facts.accounts(frame(account(2026, "97", "1082", 1, 1, 0, 1, alloc="11")), "sep")
    assert acc2.iloc[0]["owner"] == "11"


def test_incomplete_accounts_have_no_balance_or_pace():
    rows = []
    for fy in (2023, 2024, 2025, 2026):
        rows += account(fy, "20", "5555", 1 * B, 10 * B, 9 * B, 1 * B, period="/25", title="Gap Fund")
        rows += account(fy, "20", "5555", 0, 5 * B, None, 0, period="/26", title="Gap Fund")   # no line 2490
    acc = facts.accounts(frame(rows), "sep")
    assert acc["unobligated"].isna().all() and not acc["complete"].any()


def test_pace_against_own_history():
    rows = []
    for fy in (2023, 2024, 2025):
        rows += account(fy, "04", "4505", 0.75 * B, 1 * B, 0.25 * B, 0.7 * B, title="Revolving Fund", agency="Legislative Branch")
    rows += account(2026, "04", "4505", 1.4 * B, 4 * B, 2.0 * B, 1.3 * B, title="Revolving Fund", agency="Legislative Branch")
    f = facts.compute(frame(rows), 2026, "sep")
    slow = f["sections"]["pace"]["slow"]
    assert slow and slow[0]["k"] == "04|4505" and slow[0]["years"] == [2023, 2024, 2025]
    body = render.body(f)
    assert "has obligated 35% of $4.0 billion through September; in FY2023–FY2025 it had obligated 75% by September" in body
    assert not f["held_back"]


def test_negative_base_is_never_listed():
    rows = []
    for fy, v in ((2025, -3 * B), (2026, 2 * B)):
        rows += account(fy, "20", "6666", v, 5 * B, 1 * B, v, title="Odd Fund")
    f = facts.compute(frame(rows), 2026, "sep")
    assert not f["sections"]["obligations"]["up"] and f["lead"] is None


def test_no_comparison_when_last_year_lacks_the_month():
    rows = account(2025, "20", "4444", 6 * B, 40 * B, 34 * B, 6 * B, month="dec")
    rows += account(2026, "20", "4444", 1 * B, 40 * B, 39 * B, 1 * B, month="jan")
    rows += account(2025, "20", "4444", None, None, None, 0, month="jan")
    f = facts.compute(frame(rows), 2026, "jan")
    assert not f["comparable"]
    assert "no comparisons" in render.body(f)


def test_new_and_gone_accounts():
    rows = account(2025, "20", "1000", 2 * B, 3 * B, 1 * B, 2 * B, title="Old Number")
    rows += account(2026, "20", "2000", 4 * B, 5 * B, 1 * B, 4 * B, title="New Number")
    f = facts.compute(frame(rows), 2026, "sep")
    assert [r["k"] for r in f["new_accounts"]] == ["20|2000"]
    assert [r["k"] for r in f["gone_accounts"]] == ["20|1000"]
    body = render.body(f)
    assert "Accounts not in FY2025's reports" in body and "Accounts in FY2025's reports and not this year's" in body


def test_financing_accounts_left_out():
    rows = account(2025, "20", "4444", 6 * B, 40 * B, 34 * B, 6 * B, fin="FINANCING ACCOUNTS")
    rows += account(2026, "20", "4444", 0, 40 * B, 40 * B, 0, fin="FINANCING ACCOUNTS")
    acc = facts.accounts(frame(rows), "sep")
    assert acc.empty


def test_cause_words_refused_outside_titles():
    f = {"names": {"a": {"title": "Tax Cut Refund Account"}}}
    render.check_words("Tax Cut Refund Account went down.", f)
    with pytest.raises(ValueError):
        render.check_words("Obligations were cut.", f)
    with pytest.raises(ValueError):
        render.check_words("The fund was frozen.", f)


def test_lead_has_one_number():
    render.check_lead("The biggest change: X Fund (Treasury, 20-4444) has obligated 97% less this fiscal year.")
    with pytest.raises(ValueError):
        render.check_lead("X has obligated $1.0 billion, down from $6.5 billion.")


def test_subject_has_no_counts():
    f = facts.compute(frame(base_lines()), 2026, "sep")
    assert render.subject(f) == "OMB's September 2026 budget execution reports are out"


def test_money():
    assert render.money(0) == "$0"
    assert render.money(2814278) == "$3 million"
    assert render.money(6451305134.57) == "$6.5 billion"
    assert render.money(-50.3e9) == "$50.3 billion"


def test_posts(tmp_path):
    """A sent edition's post, written the way run.py writes it, meets the hub's contract, and so do the committed ones."""
    posts.write_post(tmp_path, TOPIC, methods.SLUG, "2026-11-01", "Subject", "Body\n", sent_at="2027-01-20T12:00:00Z")
    assert not checks.post_problems(tmp_path, {methods.SLUG: TOPIC}, monthly=[methods.SLUG])
    assert not checks.post_problems(ROOT, {methods.SLUG: TOPIC}, monthly=[methods.SLUG])
    assert [w[:7] for w in posts.posted_weeks(tmp_path, methods.SLUG, monthly=True)] == ["2026-11"]


def test_committed_methods_match_module():
    assert (ROOT / "methods" / "sf133.md").read_text() == methods.text()


# ── the methods page hard-codes nothing that can drift ──────────────────
# methods/sf133.md links to the code that holds the rules instead of repeating them: no model ids, no dollar amounts, no
# numbers, and no term, label or pattern copied from the rules code.
METHODS_RULES = [ROOT / f for f in ("sf133_digest/facts.py", "sf133_digest/render.py", "sf133_digest/data.py", "sf133_digest/run.py")]
METHODS_ALLOWED_NUMBERS = {"133"}   # the form's name, SF-133, not a setting


def test_methods_page_hard_codes_nothing_that_drifts():
    assert not checks.methods_problems(ROOT / "methods" / "sf133.md", allowed_numbers=METHODS_ALLOWED_NUMBERS,
                                       forbidden=checks.rule_strings(METHODS_RULES))


def test_methods_parentheses_balance():
    """A bullet once lost the ")" after its link; the page showed "(sf133_digest/facts.py" with no closing bracket."""
    prose = re.sub(r"\]\([^)]*\)", "]", (ROOT / "methods/sf133.md").read_text(encoding="utf-8"))
    assert prose.count("(") == prose.count(")")


def gpo_lines():
    """The Government Publishing Office Revolving Fund (04-4505) at September, from OMB's own FY2023-FY2026 workbooks
    (rows 8691/8692/8688 of FY2026_SF133_MONTHLY_Legislative_Branch.xlsx, Raw Data sheet, AMT4). In FY2026 the
    workbook carries a +$13,513,288,385.04 change in uncollected customer payments (line 1801), so resources read $15.4
    billion against $1.7 billion a year earlier; it would have printed as 'obligated 9%' and 'unobligated up $13.6B'."""
    real = {2023: (1205736635.25, 1636046986.46, 430310351.21, 1254876461.65),
            2024: (1395432739.16, 1767191763.28, 371759024.12, 1310832183.77),
            2025: (1302161961.72, 1705509327.19, 403347365.47, 1413911852.63),
            2026: (1390219678.56, 15377088080.75, 13986868402.19, 1365494795.05)}
    rows = []
    for fy, (obl, tbr, unob, outl) in real.items():
        rows += account(fy, "04", "4505", obl, tbr, unob, outl, title="Government Printing Office Revolving Fund",
                        agency="Legislative Branch")
    return rows


def test_gpo_september_2026_jump_is_held_back_not_printed():
    f = facts.compute(frame(gpo_lines()), 2026, "sep")
    assert f["jump_flagged"] == ["04|4505"]
    assert "04|4505" in f["held_back"] and len(f["held_back"]["04|4505"]["why"]) == 2
    assert not f["sections"]["pace"]["slow"] and not f["sections"].get("unobligated", {}).get("up")
    body = render.body(f)
    assert "04-4505" not in body and "Government Printing Office" not in body


def test_gpo_released_by_allow_prints_as_before():
    f = facts.compute(frame(gpo_lines()), 2026, "sep", allow=["04|4505"])
    assert f["held_back"] == {} and f["jump_flagged"] == []
    assert f["sections"]["pace"]["slow"][0]["k"] == "04|4505"


def test_guard_ignores_ordinary_growth_and_small_accounts():
    rows = []
    for fy, tbr in ((2025, 1 * B), (2026, 4 * B)):                 # 4x: under the 5x line
        rows += account(fy, "12", "1111", 0.5 * B, tbr, 0.5 * B, 0.5 * B)
    for fy, tbr in ((2025, 0.01 * B), (2026, 0.5 * B)):            # 50x but under $1B
        rows += account(fy, "13", "2222", 0.1 * B, tbr, 0.1 * B, 0.1 * B)
    assert facts.compute(frame(rows), 2026, "sep")["jump_flagged"] == []


def test_send_is_refused_while_a_listed_account_is_held(monkeypatch, tmp_path):
    f = facts.compute(frame(gpo_lines()), 2026, "sep")
    e = {"facts": f, "subject": "s", "body": "b", "edition": "2026-09"}
    monkeypatch.setattr(run, "build", lambda *a, **k: e)
    monkeypatch.setattr(run.data, "head_revision", lambda: "abc")
    monkeypatch.setattr(run.data, "read_workbooks", lambda rev: None)
    monkeypatch.setattr(run.data, "newest_month", lambda wb: (2026, "sep"))
    monkeypatch.setattr(run.data, "months_published", lambda wb: {2026: {"months": ["sep"]}})
    monkeypatch.setattr(run.data, "first_seen", lambda m, h: {"date": run.dt.datetime.now(run.dt.timezone.utc)})
    assert run.main(["--mode", "send", "--out", str(tmp_path), "--root", str(tmp_path)]) == 2
