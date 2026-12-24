---
name: feature
description: Playbook for implementing a feature or fix end to end — plan, build, test, review, Jira, independent review, PR and Jira updates — using the planner, researcher, builder, and reviewer subagents. Use when the user says /feature or gives work to implement.
---

# Feature playbook

You (the main session) are the router: subagents cannot start other subagents, so you call each one and pass results between them. You make the local commit (signed with `git commit -S`, on the task branch) only after I approve it; subagents never commit. Never push without my explicit approval.

0. **Branch**: always work on a branch made for this task. Never edit or commit on the default branch (`main`/`master`), and don't reuse a branch from other work. Before the first edit, unless the current branch was created for this task, run `git fetch origin` and create one from the up-to-date default branch (`git switch -c <type>/<short-desc> origin/<default>`). If the working tree has changes unrelated to this task, ask first. Re-check before the wrap-up: if the user switched to the default branch since, move the work onto the task branch.
1. **Plan** (skip for a small, clear change): run `planner` with the request. Show the plan and wait for approval or edits. If the plan lists open questions, run `researcher` once per question, in parallel when independent.
2. **Build**: run `builder` with the plan. It writes the change and its tests.
3. **Test**: run the repo's format, lint, and test commands. Fix failures.
4. **Self-review**: run the `ponytail:ponytail-review` skill on the diff and apply the real findings.
5. **Test again**, then give the conventional-commit message.
6. **Jira**: ask whether to create a ticket (Yes / No / Link an existing one). If yes, follow the Jira rules in CLAUDE.md: ask the five questions (including Team), show the title and description (what and why, the changes, how it was tested), then create it. Put the key in the commit message.
7. **Independent review**: run `reviewer` on the diff. Give it only the diff target, not your opinion of the change. Send real findings to `builder`, re-test, and re-review. Stop after two rounds and report what remains.
8. **Commit and wrap up**: report changed files, test results, open findings and the commit message, then ask (AskUserQuestion) whether to commit. Only if I approve, commit locally on the task branch with `git commit -S -m "<message>"`: stage only this task's files, verify with `git log --show-signature -1`, and if signing fails, stop and say so; never commit unsigned. Report the hash. Never push unless I approve it.
9. **After I push**: update the PR description with `gh pr edit` (Summary / Changes / Testing / Jira link). If there's no PR for the branch, ask whether to open one. Comment on the Jira ticket with the follow-up changes and the PR link.
