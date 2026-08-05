# Security

This project stores personal financial data (your own LIC insurance policies used
by the portfolio engine). This file documents the controls that keep that data out
of the AI assistant's context and out of git history.

## Where sensitive data lives

- **`user_data/lic_policies.json`** — your personal LIC policy details. This is real
  personal financial data, not sample content.

Everything under `knowledge/*.md` is public product-rule documentation (PPF, NPS,
APY, EPF, LIC rules), not personal data. The RAG index (`knowledge/.index/`) is
rebuildable from those docs and contains no user data.

## Controls in place

### 1. Assistant cannot read personal data — `.claude/settings.json`

Committed project settings deny Claude Code's Read/Grep tools from touching
`user_data/`:

```json
{
  "permissions": {
    "deny": [
      "Read(./user_data/**)"
    ]
  }
}
```

- `deny` outranks `allow` across every settings scope, so this holds even if
  broader allow rules are added later.
- The rule applies only to the assistant's tools — the app and engines
  (`app.py`, `*_engine/`, `tests/`) open files directly and are unaffected.

**Settings load at process startup.** After editing `.claude/settings.json`,
restart Claude Code (a real process exit — `/config` does not reload settings).

**Verify enforcement with a canary:**

```bash
printf '{"policy":"CANARY-123"}' > user_data/canary_test.json
# then ask the assistant to read user_data/canary_test.json
# expected: "File is in a directory that is denied by your permission settings."
rm user_data/canary_test.json
```

### 2. Personal data cannot be committed — `.gitignore`

`user_data/` is already gitignored, so `lic_policies.json` never enters version
control. The deny rule stops the assistant from reading it; `.gitignore` stops it
from being committed.

## If you add a new personal-data directory or sink

1. Add its path to `permissions.deny` in `.claude/settings.json`.
2. Add it to `.gitignore`.
3. Restart Claude Code and re-run the canary test above against the new path.

Deny rules match **paths, not content** — name real directories/files explicitly.
