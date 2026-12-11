---
name: ai-wrapped
description: Build a Spotify-Wrapped-style year-in-review web page from the user's own AI agent conversation logs (Claude Code, Codex, Hermes, OpenClaw, Cursor, opencode, Antigravity). Use when the user asks for an "AI wrapped", a yearly recap / review of their AI chats, "年度複盤", "AI 年度回顧", or wants stats about how they used AI agents this year. Read-only, runs locally, nothing is uploaded.
---

# ai-wrapped

Turns a year of the user's AI-agent conversations into one self-contained, animated HTML page.
The scripts do the counting; **your job is the storytelling**: pick the catchphrases, name the topics, write the headline and the title.

All paths below are relative to this skill's folder.

## 1. Ask first (one batch, with defaults)

- **Year** (default: current year) and **display name** for the cover.
- **Language**: `en` or `zh-TW`.
- **Machines**: only this one, or also others reachable by `ssh <alias>` without a password prompt?
- **Look**: theme `classic` (default; bold flat colors), `terminal` (green and amber monospace on black) or `neon` (glowing colors on night skies). Demo pages with fake data: `docs/demo/index.html`, `docs/demo/terminal/index.html`, `docs/demo/neon/index.html`.
- **Privacy**: may the page show (a) session titles of the longest chats and (b) the first message of the year, quoted? Default **no** to both.

Write the answers to `config.json` (see `config.example.json`; the look goes in `"theme"`). To switch looks later, run `python3 scripts/wrapped.py build --theme <name>`: no need to collect again. `hosts` is a list like `["local", "my-mini"]`.
`auto_prefixes` is optional: prompts starting with one of these strings are treated as machine-written (e.g. a ticket template another agent fills in).

## 2. Collect and build a first draft

```bash
python3 scripts/wrapped.py all
```

This runs `scripts/collect.py` on every host (read-only; over ssh the script is piped in, nothing is installed or copied), merges the results into `data/stats.json`, and writes `dist/index.html`.

If a host fails, say which one and carry on with the rest. Do not retry with different credentials.

## 3. Write the story

Read `data/stats.json` (numbers and candidate lists only; **never open the raw conversation logs yourself**). Then write `story.json`:

```json
{
  "name": "Alex",
  "lang": "en",
  "title": "The Orchestrator",
  "phrases": [["continue", 412], ["looks good", 268]],
  "topics": [["Refactoring", 96], ["Deploys", 81]],
  "show": {"topics": true, "marathon": false, "first": false},
  "sourceNames": {"hermes": "Hermes"},
  "text": {"months_h": "Quiet spring,<br><em>loud</em> summer"},
  "notes": ["Web and mobile chat apps are not included."]
}
```

- `phrases` (up to 8): the user's real catchphrases. Choose from `candidates.shorts` (whole short messages), `candidates.grams` (frequent CJK fragments) and `candidates.wgrams` (frequent English word pairs). Keep the counts exactly as given. Skip fragments that are file paths, code, or boilerplate pasted by tools.
- `topics` (up to 12): group `candidates.titleTerms` into human topics. Use the count of the term you kept; do not add counts you cannot back up.
- `title`: a 2–5 word title that fits the numbers (many automated sessions → a conductor; late nights → a night owl…). Use `\n` for a line break.
- `text`: optional overrides for any headline. Keys are listed in `templates/base.html` (the `L` table). `<em>` highlights, `<br>` breaks. Placeholders like `{n}` still work.
- `storyLines`: optional `[["Feb", "first message went to Codex"], …]` for the month chart, max 4.
- `show.marathon` / `show.first`: only `true` if the user said yes in step 1.
- `show.habits` (default `true`): the usage-habits card (`habits` in `stats.json`). Turn it off if the user does not want it.

Rules: every number on the page must come from `stats.json`. Be accurate before being flattering. If something looks off (a source with zero messages, a 300-day streak), say so instead of hiding it.

Then rebuild:

```bash
python3 scripts/wrapped.py build
```

## 4. Show it

Open `dist/index.html` locally, or serve it on the user's own network: `python3 -m http.server 8080 --directory dist`.
Before the user shares it, remind them what is on the page (topics, and titles/quote if they opted in). **Never publish or upload the page or `data/` yourself** unless the user explicitly asks.

## What gets counted

- "Messages you sent" = prompts typed by the user. System notices, background reports, scheduled runs, sub-agents and agent-to-agent prompts are counted as *automated sessions* instead.
- A session that exists on several machines (synced or opened over ssh) is counted once.
- Tokens include cache reads, so they are large and are not a bill.
- Usage habits (`habits` in `stats.json`, per tool: `n` requests, `big` with context over `bigAt`, `rebuild` re-read after a break, `from`/`to` covered days): shares of API requests, not of cost. Claude Code: context = input + cache writes + cache reads > 400K; re-read = same file, > 5 min since the previous request, context ≥ 10K, cache read < half. Codex: `input_tokens` > 150K only. Antigravity: context = input + cache reads (no cache writes logged), same 400K and re-read rules as Claude Code. Requests are de-duplicated by `requestId` / `response_id`. Claude Code keeps logs for about 30 days by default, so tell the user the card covers `from`–`to`, not the year. Tools without per-request token logs are left out.
- Known gaps are printed in the page footer (e.g. older Antigravity conversations without a readable transcript; web/mobile chat apps keep no local logs).

## Adding a source

Add a `scan_<name>()` function to `scripts/collect.py` and register it in the list at the bottom. For each conversation append a record to `sessions` and call `human(src, timestamp, text)` for each message the user typed. Use the existing scanners as a guide; `scan_opencode` is the shortest.
