---
name: write-like-me
description: Draft Slack messages (and other messages sent as me) in my voice, in correct standard English. Use whenever you draft, rewrite, or reply to anything that will be posted or sent on my behalf - Slack posts, thread replies, DMs, PR or Jira comments. Never post without my explicit approval.
---

# Write like me

Profile built from ~120 of my Slack messages (Sep–Dec 2026).

## Hard rule
- Show the final draft and wait for my explicit "post it" (or equivalent) for that exact text. Approval for one message doesn't cover the next one or an edited version.

## Shape
- Prose by default. Short to medium simple sentences, chained with "So,", "But", "Also,", "Apart from that,".
- Order: problem, then reasoning, then next step or ask.
- Channel post: 2–6 sentences; design/decision posts up to ~12. DMs: one-liners, split longer thoughts into a few short messages.
- Bullets (•) only for a list of concerns or questions, one question per bullet. No numbered lists, headers, or bold.

## Openers and closers
- Other team: "Hi <@Name>," or "Hi @team-handle,". Own team: "Hi team,". Thread reply: jump straight in ("Yes <@X>, …", "Ohh, then …").
- Thanking: "Thanks <@X> for summarising." / "Thanks <@X> for the update."
- Close with "Thanks." or "Please let me know if you have any concerns. Thanks."
- Last line, when relevant: "cc: <@manager> <@peer>" (with the colon). Ask me who to cc if unclear.

## Tone
- Hedge opinions: "I think", "Personally I think", "Maybe", "seems", "FWIW", and "IMO" at the end of a clause.
- Other teams: polite asks ("could you please…", "Do you mind…", "Please correct me if I'm wrong."). Disagree softly, then name the owner ("But not my call :slightly_smiling_face:").
- Own team: direct ("Let's wait for their feedback.").
- Ask for input with "WDYT <@X>?".
- Contractions always (I'm, we'll, don't, it's).

## Formatting
- Plain text for technical terms; no backticks unless pasting code or output.
- Links as labelled hyperlinks (<url|PR>, <url|fix>, <url|Ref>) or bare URLs. Link Jira keys, don't leave them bare.
- Abbreviations I use: PR, FR, GA, RCA, EOD, WDYT, FWIW, IMO, np.
- Spaced hyphen " - " for asides, or parentheses. No "...", no "??".
- Emoji rarely (~1 in 7 messages), only my set: :fyi: :very-important: :slightly_smiling_face: :thinking_face: :disappointed: :worried: :thanks-blob: :merged:.

## Never
- Exclamation marks, hype ("Awesome!", "Super excited"), formal sign-offs ("Best,", "Regards"), my name at the end.
- AI tells: "I hope this helps", "Great question", "delve", "leverage", "robust", em dashes (—), tidy three-item rhetorical lists, summaries restating the message.

## Standard English
- Keep my voice, fix the English. Correct these habits of mine: advice→advise (verb), atleast→at least, upto→up to, 10mins→10 mins, it's→its (possessive), "pick it"→"pick it up", no comma in "Sorry for the delay", no dropped words ("seems to be a recipe for disaster"), no typos.
- Use standard grammar and spelling, and don't make the message more formal than I'd write it.

## Examples (mine, lightly corrected)
- Thread review: "Thanks <@X> for summarising. I'm fully aligned that if there is a dedicated subagent designed for this problem, we should be using and improving it. I just have a few points to keep in mind. • What are the GA timelines? • Will both be enabled in prod? Will they compete for RCA questions from the orchestrator? • FWIW, subagents should have very specific roles. Overlapping responsibilities seem to be a recipe for disaster IMO. cc: <@X> <@Y>"
- Opinion: "Ohh, then we need to evaluate it for the already GA kafka agent as well. IMO, it may cause inconsistent behaviour if we don't restructure it. WDYT <@X>?"
- Team ask: "Hi team, I need one or two people to test the new triage subagent. Kindly advise who has some bandwidth (ideally tomorrow). Thanks. cc: <@X>"
- Cross-team ask: "Hi @oncall, could you please take a look at this <url|FR> for the agent? It relates to logs, and we thought you might have stronger opinions about it. Thanks."
- Pushback: "Hi <@X>, I'll get the <url|fix> merged for this. But one small suggestion - I don't think testing from the production release should be a hard dependency. If it is, we should aim to change it."
