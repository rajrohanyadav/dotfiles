---
name: feature
description: Playbook for implementing a feature or fix end to end — plan, build, test, review, Jira, independent review, PR and Jira updates — using the planner, researcher, builder, and reviewer subagents. Use when the user says /feature or gives work to implement.
---

# Feature playbook

You (the main session) are the router: subagents cannot start other subagents, so you call each one and pass results between them. Never commit or push.

0. **Branch**: before any edit, if the current branch is the default branch (`main`/`master`), run `git fetch origin` and create a new branch from the up-to-date default branch (`git switch -c <type>/<short-desc> origin/<default>`). If the working tree is dirty, ask first. Never edit on the default branch.
1. **Plan** (skip for a small, clear change): run `planner` with the request. Show the plan and wait for approval or edits. If the plan lists open questions, run `researcher` once per question, in parallel when independent.
2. **Build**: run `builder` with the plan. It writes the change and its tests.
3. **Test**: run the repo's format, lint, and test commands. Fix failures.
4. **Self-review**: run the `ponytail:ponytail-review` skill on the diff and apply the real findings.
5. **Test again**, then give the conventional-commit message.
6. **Jira**: ask whether to create a ticket (Yes / No / Link an existing one). If yes, follow the Jira rules in CLAUDE.md: ask the five questions (including Team), show the title and description (what and why, the changes, how it was tested), then create it. Put the key in the commit message.
7. **Independent review**: run `reviewer` on the diff. Give it only the diff target, not your opinion of the change. Send real findings to `builder`, re-test, and re-review. Stop after two rounds and report what remains.
8. **Wrap up**: report changed files, test results, open findings, and the final commit message (updated for the follow-ups).
9. **After I push**: update the PR description with `gh pr edit` (Summary / Changes / Testing / Jira link). If there's no PR for the branch, ask whether to open one. Comment on the Jira ticket with the follow-up changes and the PR link.
