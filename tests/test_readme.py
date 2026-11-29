"""README.md stays short enough not to go out of date: no model ids, no dollar amounts, no numbers outside links
and code; it links the Hugging Face dataset and the website, and every relative link points at a file that exists."""
from pathlib import Path

from topic_mail import checks

ROOT = Path(__file__).resolve().parents[1]
MUST_LINK = ["https://huggingface.co/datasets/abigailhaddad/sf133-budget-execution",
             "https://data-stories.abigailhaddad.com/sf133/"]
ALLOWED_NUMBERS = {"133"}   # the form's name, SF-133


def test_readme():
    assert not checks.readme_problems(ROOT / "README.md", must_link=MUST_LINK, allowed_numbers=ALLOWED_NUMBERS)
