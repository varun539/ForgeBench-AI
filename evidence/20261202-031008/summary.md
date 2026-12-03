# Harbor certification

- started: 2026-12-02T03:10:35Z  finished: 2026-12-02T03:34:55Z
- docker: 29.9.3  harbor: 0.25.0
- baseline suite: 2351 passed, 0 failed (`2351 passed, 107 skipped, 31000 deselected, 1 xfailed in 12.55s`)

| task | oracle | nop | mutation | result |
| --- | --- | --- | --- | --- |
| pallets__click-0001-option-constraints | 1.0 | 0.0 | True | PASS |
| pallets__click-0001-prog-placeholder | 1.0 | 0.0 | None | FAIL |
| pallets__click-0002-command-aliases | 1.0 | 0.0 | True | PASS |
| pallets__click-0004-echo-styles | 1.0 | 0.0 | True | PASS |
| pallets__click-0005-shell-completion-descriptions | 1.0 | 0.0 | None | FAIL |
