# sf133-budget-execution

The SF-133 (Report on Budget Execution and Budgetary Resources) for every federal account, month by month, read from OMB's workbooks on MAX.gov into one checked table, and the monthly "Federal budget execution (SF-133)" topic of the Federal Data Stories newsletter. Unofficial copy.

## Links

- Dataset: [huggingface.co/datasets/abigailhaddad/sf133-budget-execution](https://huggingface.co/datasets/abigailhaddad/sf133-budget-execution); its card has the years and row counts
- Browse it: [sf133-budget-execution.abigailhaddad.com](https://sf133-budget-execution.abigailhaddad.com)
- Source: [OMB's SF-133 pages on MAX.gov](https://portal.max.gov/portal/document/SF133/Budget/FACTS%20II%20-%20SF%20133%20Report%20on%20Budget%20Execution%20and%20Budgetary%20Resources.html)
- Newsletter topic and past editions: [data-stories.abigailhaddad.com/sf133/](https://data-stories.abigailhaddad.com/sf133/)
- How the email is made: [data-stories.abigailhaddad.com/sf133/#how](https://data-stories.abigailhaddad.com/sf133/#how)
- Sign up: [data-stories.abigailhaddad.com/#subscribe](https://data-stories.abigailhaddad.com/#subscribe)

## How it works

- Refresh: [.github/workflows/refresh.yml](.github/workflows/refresh.yml) checks OMB's pages and rebuilds only changed workbooks. MAX.gov's robots.txt disallows automated access, so it runs only when the repository variable `SF133_OVERRIDE_ROBOTS` is `yes`.
- Dataset card: [make_card.py](make_card.py) from [dataset_card/](dataset_card/)
- Checks on the published build: [evidence/](evidence/)
- Email: [.github/workflows/sf133_digest.yml](.github/workflows/sf133_digest.yml) runs [sf133_digest/](sf133_digest/)
- Email wording (topic name, subject, every sentence of the email and the methods page): [sf133_digest/text.yaml](sf133_digest/text.yaml)
- Full rebuild and operator notes: [HANDOFF.md](HANDOFF.md); earlier mistakes to watch for: [docs/HISTORY.md](docs/HISTORY.md)

## Running locally

```bash
pip install -r requirements.txt -r requirements-digest.txt
python3 -m pytest -q tests                      # no network
python -m sf133_digest.run --mode dry-run --out out/  # sends nothing; builds the email only for a new month,
                                                # or add --month YYYY-MM
```

## License

Code: MIT ([LICENSE](LICENSE)). The data are U.S. government works in the public domain.
