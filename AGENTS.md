# Repository guidance

- Keep Spotify source, YouTube candidates, rules, and human approvals separate.
- Never commit credentials or log request URLs containing API keys.
- Preserve playlist order, explicit failure states, and human approvals.
- No YouTube playlist writes in the MVP.
- Run `python -m unittest discover -s tests -v` and `python -m app validate-all` for functional changes.
- Commit matching-rule changes separately from implementation where practical.
- GitHub destination must be the user’s personal account. Verify the authenticated account and remote owner before creating or pushing a repository; do not assume an organization account.
- Confirmed personal GitHub owner: `wei-jie-wang` (https://github.com/wei-jie-wang). Use this owner for the project remote; verify authentication before pushing.
