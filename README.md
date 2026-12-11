# ai-wrapped

Your year with AI agents, as a Wrapped-style page.

`ai-wrapped` reads the conversation logs your coding agents already keep on your machines and turns them into one animated, self-contained HTML page: how many messages you sent, when you sent them, which agent you talked to most, how many sessions the AI started on its own, your catchphrases, and more.

![ai-wrapped in its three themes, with fake data](docs/ai-wrapped.gif)

**[Try the demo](https://iam26phi.github.io/ai-wrapped/demo/)** (fake data) · [Terminal](https://iam26phi.github.io/ai-wrapped/demo/terminal/) · [Neon](https://iam26phi.github.io/ai-wrapped/demo/neon/) · [繁體中文說明](README.zh-TW.md)

## What it reads

| Tool | Where | Notes |
|---|---|---|
| Claude Code | `~/.claude/projects`, `~/.claude/history.jsonl` | sub-agents counted as automated; Cowork sessions in the Claude desktop app (`local-agent-mode-sessions`) are counted here too |
| Codex | `~/.codex/sessions` | `.jsonl` and `.jsonl.zst` (needs `zstd` for the latter) |
| Hermes | `~/.hermes/state.db` and profiles | |
| OpenClaw | `~/.openclaw/agents/*/sessions`, `lcm.db` | |
| Cursor | `state.vscdb`, `~/.cursor/projects/*/agent-transcripts` | usually no token counts |
| opencode | `~/.local/share/opencode/opencode.db` | |
| Antigravity | `~/.gemini/antigravity*/brain/*/.system_generated/logs/transcript_full.jsonl` | conversations with no prompt in the app's `history.jsonl` (run from scripts) count as automated; older conversations without a transcript are only counted, in the footer |

Web and mobile chat apps (ChatGPT, Claude.ai…) keep no readable local logs and are not included.

## Quick start

Python 3.8+ and nothing else.

```bash
git clone https://github.com/iam26phi/ai-wrapped && cd ai-wrapped
python3 scripts/wrapped.py all --name Alex --lang en
open dist/index.html
```

More than one computer? Anything you can reach with `ssh <alias>` (key-based) works:

```bash
python3 scripts/wrapped.py all --hosts local,my-mini,work-laptop
```

The collector script is piped over ssh and run read-only. Nothing is installed or left behind, and a session that shows up on several machines is counted once.

Settings can live in `config.json` (copy `config.example.json`). Flags override it: `--year`, `--tz` (UTC offset in hours), `--hosts`, `--name`, `--lang` (`en` or `zh-TW`), `--theme`.

## Make it yours: `story.json`

The first build picks catchphrases and topics automatically. To tune the story, create `story.json` and run `python3 scripts/wrapped.py build`:

```json
{
  "title": "The Orchestrator",
  "phrases": [["continue", 412], ["looks good", 268]],
  "topics": [["Refactoring", 96], ["Deploys", 81]],
  "show": {"marathon": true, "first": true, "habits": true},
  "text": {"months_h": "Quiet spring,<br><em>loud</em> summer"}
}
```

`data/stats.json` contains candidate lists (`candidates.*`) to choose from. Any headline can be overridden through `text`; the keys are in the `L` table inside `templates/base.html`.

## Themes

The look of the page is a theme. Three come with it:

| Theme | Look | Demo (fake data) |
|---|---|---|
| `classic` (default) | Bold flat colors, rounded numbers, spinning rings and blobs | [en](https://iam26phi.github.io/ai-wrapped/demo/) · [zh-TW](https://iam26phi.github.io/ai-wrapped/demo/index.zh-TW.html) |
| `terminal` | A phosphor screen: monospace type, green and amber text on black, scanlines, a blinking cursor | [en](https://iam26phi.github.io/ai-wrapped/demo/terminal/) · [zh-TW](https://iam26phi.github.io/ai-wrapped/demo/terminal/index.zh-TW.html) |
| `neon` | A night drive: glowing pink, cyan and gold on deep gradient skies, a striped sun, a moving grid floor | [en](https://iam26phi.github.io/ai-wrapped/demo/neon/) · [zh-TW](https://iam26phi.github.io/ai-wrapped/demo/neon/index.zh-TW.html) |

![The three themes](docs/themes.png)

Pick one with `--theme <name>`, or put `"theme": "<name>"` in `config.json` (the flag wins). A misspelled name stops with a list of the installed themes. Switching themes only needs a rebuild; your data is not collected again.

```bash
python3 scripts/wrapped.py build --theme terminal
python3 scripts/wrapped.py demo --theme neon        # fake data -> docs/demo/neon/index.html
```

Every theme shares one skeleton (`templates/base.html`: the sections, the text and the page logic) and only changes colors, fonts, shapes and animation. To add one, see [`templates/THEMES.md`](templates/THEMES.md).

## Use it as an agent skill

This repository is also a skill: `SKILL.md` tells an agent how to run the scripts, read the statistics and write `story.json` for you.

```bash
git clone https://github.com/iam26phi/ai-wrapped ~/.claude/skills/ai-wrapped
```

Then ask your agent: “make my AI wrapped for this year”. Other agents can simply be pointed at `SKILL.md`.

## Privacy

- Everything runs on your machines. There are no network calls, no telemetry, no dependencies.
- Logs are opened read-only. Nothing is copied except the statistics JSON written to `data/`.
- `data/`, `dist/`, `config.json` and `story.json` are git-ignored.
- `data/raw/*.json` holds numbers, session titles, short whole messages (14 characters or fewer) and the first 80 characters of your earliest prompts. It does not hold conversations.
- The page shows session titles and a quoted first message only if you opt in (`show.marathon`, `show.first`). Read the page before you share it.

## How things are counted

- **Messages you sent**: prompts you typed. System notices, background reports, scheduled runs, sub-agents and agent-to-agent prompts are not yours; they show up as **automated sessions**.
- **Tokens** include cache reads, which is why the number is huge. It is not a bill.
- **Model ranking** mixes tools that count turns differently. Treat it as a rough order.
- Filtering machine-written prompts is heuristic. Expect small errors.

### Usage habits

The **usage habits** card shows two shares, counted per API request. Only tools that log token usage for every request can be counted; the others are left off the card rather than estimated.

| Habit | How it is counted | Tools |
|---|---|---|
| **Context over 400K** | Context of one request = input + cache writes + cache reads. Share of requests where that is above 400,000 tokens. Antigravity logs no cache writes, so its context is input + cache reads. | Claude Code, Antigravity |
| **Context over 150K** | Codex logs no separate cache-write count, so this uses the request's `input_tokens` (cached part included) and a 150,000 threshold. | Codex |
| **Back after a break, all re-read** | Same conversation file, more than 5 minutes since the previous request, at least 10,000 tokens of context, and less than half of it read from cache: the cache had expired and most of the context was processed again. | Claude Code, Antigravity |

- Claude Code writes the same request on several lines and into branched conversation files, so requests are counted once per `requestId`. Codex requests are counted once per `response_id` (older logs: once per usage event). Antigravity requests are counted once per step of the transcript.
- **Denominator: number of requests.** “12%” means 12 of every 100 requests. This needs no price table. A cost-weighted share (what each request would cost at API prices) comes out higher for both habits, because these are the most expensive requests: a long context costs more per request, and a re-read pays the cache-write price instead of the much cheaper cache-read price. So the request share understates how much of the bill they are; read it as “how often”, not “how much”.
- **Covered period.** The card prints, per tool, the first and last day with per-request records. Claude Code deletes conversation logs after 30 days by default (`cleanupPeriodDays`), so its numbers usually cover the last few weeks or months, not the year. Older sessions recovered from `history.jsonl` have no token data and are not counted.
- Cache misses within 5 minutes (switching models, compacting a conversation) are not counted as re-reads.
- Hide the card with `"show": {"habits": false}` in `story.json`.

Tested on macOS. Linux and Windows paths are handled on a best-effort basis; reports and pull requests are welcome.

## Layout

```
scripts/collect.py   read-only scanner, prints one JSON (runs locally or over ssh)
scripts/merge.py     merges machines into data/stats.json
scripts/build.py     stats.json + story.json -> dist/index.html
scripts/wrapped.py   the command that ties them together
templates/base.html  the page skeleton shared by all themes (sections, text, logic)
templates/themes/    one folder per theme (colors, fonts, shapes); see templates/THEMES.md
SKILL.md             instructions for an AI agent
```

## License

MIT
