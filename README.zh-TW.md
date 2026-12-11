# ai-wrapped

把你這一年跟 AI Agent 的對話，做成一頁年度複盤。

`ai-wrapped` 會讀你電腦裡各家 AI 工具本來就留著的對話紀錄，做成一個有動畫、單一檔案的網頁：這一年送出幾則訊息、都在幾點送、最常找哪個 Agent、AI 自己開了多少段對話、你的口頭禪是什麼。

![screenshot](docs/screenshot.png)

[English](README.md) · 假資料示範頁：[`docs/demo/index.zh-TW.html`](docs/demo/index.zh-TW.html)

## 讀得到哪些工具

| 工具 | 位置 | 備註 |
|---|---|---|
| Claude Code | `~/.claude/projects`、`~/.claude/history.jsonl` | 子代理算「自動」 |
| Codex | `~/.codex/sessions` | 壓縮檔需要裝 `zstd` |
| Hermes | `~/.hermes/state.db` 與各分身 | |
| OpenClaw | `~/.openclaw/agents/*/sessions`、`lcm.db` | |
| Cursor | `state.vscdb`、`~/.cursor/projects/*/agent-transcripts` | 多半沒有 token 數 |
| opencode | `~/.local/share/opencode/opencode.db` | |
| Antigravity | 只數段數 | 內容是二進位格式，列在頁尾 |

ChatGPT、Claude.ai 這類網頁與手機 App 在本機沒有可讀的紀錄，不在範圍內。

## 快速開始

只需要 Python 3.8 以上，不用安裝任何套件。

```bash
git clone https://github.com/iam26phi/ai-wrapped && cd ai-wrapped
python3 scripts/wrapped.py all --name 小明 --lang zh-TW
open dist/index.html
```

有好幾台電腦？只要 `ssh <別名>` 連得上（用金鑰、不用打密碼）就能一起算：

```bash
python3 scripts/wrapped.py all --hosts local,my-mini,work-laptop
```

統計腳本是經 ssh 送過去、唯讀執行的，不會在對方機器上安裝或留下任何東西；同一段對話出現在多台機器只算一次。

設定可以寫在 `config.json`（複製 `config.example.json`）。指令參數優先：`--year`、`--tz`（時區，UTC 加幾小時）、`--hosts`、`--name`、`--lang`（`en` 或 `zh-TW`）、`--theme`（版面）。

## 客製文案：`story.json`

第一次產生時，口頭禪與題目是程式自動挑的。想調整就建立 `story.json`，再跑 `python3 scripts/wrapped.py build`：

```json
{
  "title": "艦隊總指揮",
  "phrases": [["繼續", 412], ["可以", 268]],
  "topics": [["重構", 96], ["部署", 81]],
  "show": {"marathon": true, "first": true},
  "text": {"months_h": "安靜的春天，<br><em>熱鬧</em>的夏天"}
}
```

`data/stats.json` 裡有候選清單（`candidates.*`）可以挑。任何一句標題都能用 `text` 覆寫，鍵名在 `templates/base.html` 的 `L` 表。

## 版面

網頁的外觀叫版面（theme）。用 `--theme <名稱>` 或 `config.json` 的 `"theme"` 選，預設是 `classic`。

```bash
python3 scripts/wrapped.py build --theme classic
```

所有版面共用同一份骨架（`templates/base.html`：卡片順序、文字與翻頁邏輯），每套版面只換配色、字型、圖形與動畫。想新增一套，看 [`templates/THEMES.md`](templates/THEMES.md)（英文）。

## 當成 Agent 的 skill 用

這個專案本身就是一個 skill：`SKILL.md` 告訴 Agent 怎麼跑腳本、讀統計、替你寫 `story.json`。

```bash
git clone https://github.com/iam26phi/ai-wrapped ~/.claude/skills/ai-wrapped
```

然後跟你的 Agent 說「幫我做今年的 AI 年度複盤」。其他家的 Agent 直接請它讀 `SKILL.md` 即可。

## 隱私

- 全部在你自己的機器上跑：不連網、不回傳、沒有外部套件。
- 紀錄一律唯讀；除了寫進 `data/` 的統計檔，不複製任何東西。
- `data/`、`dist/`、`config.json`、`story.json` 都不會進 git。
- `data/raw/*.json` 裡有數字、對話標題、很短的整句訊息（14 個字以內）與最早幾則訊息的前 80 個字，沒有對話內容。
- 網頁預設不顯示對話標題與「今年第一句」原文，要自己打開（`show.marathon`、`show.first`）。分享前請先看一遍。

## 數字怎麼算

- **親手送出的訊息**：你自己打的。系統通知、背景回報、排程、子代理、Agent 互相派工都不算，歸在**自動對話**。
- **Token** 含重複讀取的快取，所以很大，不等於帳單。
- **模型排行**：各工具的算法不同，名次只供參考。
- 判斷「是不是人打的」靠規則，會有少量誤差。

目前只在 macOS 驗證過；Linux 與 Windows 的路徑有處理但未實測，歡迎回報。

## 授權

MIT
