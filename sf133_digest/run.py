"""Build (and optionally send) the SF-133 email for the newest month in the dataset.

    python -m sf133_digest.run --mode dry-run --out out/                 # newest month, files only
    python -m sf133_digest.run --month 2026-09 --mode draft --example --preview-to you@example.org

With no --month this is the scheduled job: it does nothing unless the newest month in the Hugging Face dataset (a
fiscal-year month that every workbook of that year has, but at most two) has no post in posts/sf133/ and first
appeared in the dataset in the past MAX_AGE_DAYS days. "First appeared" is found by walking back through the
dataset's commits to the oldest one that already had the month, so a later revision of the same month doesn't make it
look new. mode=send is refused for anything else: an --example, a --month that isn't the newest, a posted month, or
an old one. dry-run writes out/ only; draft saves a checked Buttondown draft; send sends to the topic's subscribers.
No model is called.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from topic_mail import posts

from . import data, facts, render
from .methods import SLUG
from .text import TOPIC, t

MAX_AGE_DAYS = 14


def log(x) -> None:
    print(json.dumps(x, default=str), file=sys.stderr)


def parse_month(s: str) -> tuple[int, str]:
    """'2026-09' (calendar month) -> (2026, 'sep'); '2025-11' -> (2026, 'nov')."""
    y, m = (int(x) for x in s.split("-"))
    mon = data.MONTHS[(m - 10) % 12]
    return (y + 1 if m >= 10 else y), mon


def build(fy: int, month: str, revision: str, workbooks, cache: Path, allow: tuple | list = ()) -> dict:
    years = list(range(fy - facts.PACE_YEARS, fy + 1))
    lines = data.read_lines(revision, years, cache)
    pub = data.months_published(workbooks)
    missing = {"cur": pub.get(fy, {}).get("missing", {}).get(month, []),
               "prev": pub.get(fy - 1, {}).get("missing", {}).get(month, [])}
    f = facts.compute(lines, fy, month, missing, allow=allow)
    f["revision"] = revision
    return {"facts": f, "subject": render.subject(f), "body": render.body(f), "edition": f["edition"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="sf133-digest")
    ap.add_argument("--month", help="calendar YYYY-MM to build, e.g. 2026-09 (default: the newest, scheduled rules)")
    ap.add_argument("--mode", choices=["dry-run", "draft", "send"], default="dry-run")
    ap.add_argument("--out", type=Path, default=Path("out"))
    ap.add_argument("--cache", type=Path, default=Path("data/hf"))
    ap.add_argument("--root", type=Path, default=Path("."), help="repo root holding posts/")
    ap.add_argument("--allow-jump", action="append", default=[], metavar="OWNER|ACCOUNT",
                    help="release an account (e.g. 04|4505) from the implausible-jump guard after checking it against "
                         "the source; without this the account is left out of the email and send is refused")
    ap.add_argument("--preview-to", action="append", default=[])
    ap.add_argument("--example", action="store_true",
                    help="label the draft as an example (subject and edition), so it never counts as the real one")
    a = ap.parse_args(argv)
    if a.preview_to and a.mode != "draft":
        ap.error("--preview-to needs --mode draft (a test copy of a draft, never a send)")
    if a.example and a.mode == "send":
        ap.error("--example never sends; use --mode draft")

    head = data.head_revision()
    workbooks = data.read_workbooks(head)
    newest = data.newest_month(workbooks)
    target = parse_month(a.month) if a.month else newest
    if not target or target[1] not in data.months_published(workbooks).get(target[0], {}).get("months", []):
        log({"no_month": a.month or newest})
        return 0 if not a.month else 1
    ed = data.edition(*target)
    posted = [w[:7] for w in posts.posted_weeks(a.root, SLUG, monthly=True)]   # YYYY-MM of each month sent
    is_posted = ed in posted or bool(posted and ed <= posted[-1])
    seen = data.first_seen(newest, head) if newest else {}
    age = data.age_days(seen["date"]) if seen.get("date") else None
    log({"revision": head, "newest": newest, "target": target, "edition": ed, "posted": posted[-3:],
         "first_seen": seen, "age_days": None if age is None else round(age, 1)})
    if not a.month and is_posted:
        log({"nothing_to_do": f"{ed} already posted"})
        return 0
    if not a.month and (age is None or age > MAX_AGE_DAYS):
        log({"nothing_to_do": f"{ed} first appeared {age} days ago (over {MAX_AGE_DAYS}); not a new month"})
        return 0
    if a.mode == "send" and (target != newest or is_posted or age is None or age > MAX_AGE_DAYS):
        ap.error(f"refusing to send {ed}: only the newest month, unsent and first seen under {MAX_AGE_DAYS} days ago, "
                 "is ever sent")

    e = build(*target, head, workbooks, a.cache, a.allow_jump)
    e["facts"]["first_seen"] = seen if target == newest else None
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"{ed}_facts.json").write_text(json.dumps(e["facts"], indent=1, default=str))
    (a.out / f"{ed}_sf133.md").write_text(e["subject"] + "\n\n" + e["body"])
    log({"file": str(a.out / f"{ed}_sf133.md"), "subject": e["subject"]})
    held = e["facts"].get("held_back") or {}
    if held:
        log({"held_back_implausible_jump": held})
        if a.mode == "send":
            log({"refused": f"not sending {ed}: {', '.join(held)} would have been in the email but jumped past last "
                            "year's figures. Check the source, then rerun with --allow-jump for each one you released."})
            return 2
    if a.mode != "dry-run":
        from topic_mail import send
        subject = (t("example_prefix") if a.example else "") + e["subject"]
        edition = ed + ("-example" if a.example else "")
        r = send(TOPIC, subject[:250], e["body"], edition=edition, mode=a.mode, preview_to=a.preview_to or None)
        log({"topic": TOPIC, "edition": edition, **{x: r.get(x) for x in ("action", "id", "status")}})
        if a.mode == "send" and not a.example and posts.was_sent(r):
            p = posts.write_post(a.root, TOPIC, SLUG, f"{ed}-01", e["subject"], e["body"])
            log({"post": str(p)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
