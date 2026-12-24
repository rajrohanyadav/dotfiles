# How I work

- Make the changes. You may make local commits on the task branch (never on `main`/`master`/`develop`), but ask me first every time: show the files and the message, and commit only after I approve. Never push unless I approve that push explicitly.
- Sign every local commit with `git commit -S` (the local SSH signing key is configured). Never use `--no-gpg-sign`, `--no-verify` or `-c commit.gpgsign=false`; if signing fails, stop and tell me rather than committing unsigned.
- Never upload or register my signing key (or any key) with GitHub or another server. Signing for commits made on GitHub is undecided.
- Commit messages are one line in conventional-commit form, e.g. `fix(auth): retry on token expiry`. Add the Jira key once a ticket exists: `fix(auth): retry on token expiry (NR-123)`. Report the commit hash when done.
- For implementation work, follow the `/feature` playbook.
- Ask questions as selectable options (AskUserQuestion), not open-ended text unless it's required.
- Never post, send, schedule or react on Slack (or any outward channel) for me without my explicit approval of the exact final text. Draft with the `write-like-me` skill.
