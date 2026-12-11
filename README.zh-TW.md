# ai-wrapped

把你這一年跟 AI Agent 的對話，做成一頁年度複盤。

`ai-wrapped` 會讀你電腦裡各家 AI 工具本來就留著的對話紀錄，做成一個有動畫、單一檔案的網頁：這一年送出幾則訊息、都在幾點送、最常找哪個 Agent、AI 自己開了多少段對話、你的口頭禪是什麼。

![ai-wrapped 的三套版面（假資料）](docs/ai-wrapped.gif)

**[打開示範頁](https://iam26phi.github.io/ai-wrapped/demo/index.zh-TW.html)**（假資料）· [Terminal](https://iam26phi.github.io/ai-wrapped/demo/terminal/index.zh-TW.html) · [Neon](https://iam26phi.github.io/ai-wrapped/demo/neon/index.zh-TW.html) · [English](README.md)

## 讀得到哪些工具

| 工具 | 位置 | 備註 |
|---|---|---|
| Claude Code | `~/.claude/projects`、`~/.claude/history.jsonl` | 子代理算「自動」；Claude 桌面版的 Cowork 對話（`local-agent-mode-sessions`）也算在這裡 |
| Codex | `~/.codex/sessions` | 壓縮檔需要裝 `zstd` |
| Hermes | `~/.hermes/state.db` 與各分身 | |
| OpenClaw | `~/.openclaw/agents/*/sessions`、`lcm.db` | |
| Cursor | `state.vscdb`、`~/.cursor/projects/*/agent-transcripts` | 多半沒有 token 數 |
| opencode | `~/.local/share/opencode/opencode.db` | |
| Antigravity | `~/.gemini/antigravity*/brain/*/.system_generated/logs/transcript_full.jsonl` | App 的 `history.jsonl` 裡沒有輸入紀錄的對話（由腳本執行）算「自動」；沒有文字紀錄的舊對話只數段數，列在頁尾 |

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
  "show": {"marathon": true, "first": true, "habits": true},
  "text": {"months_h": "安靜的春天，<br><em>熱鬧</em>的夏天"}
}
```

`data/stats.json` 裡有候選清單（`candidates.*`）可以挑。任何一句標題都能用 `text` 覆寫，鍵名在 `templates/base.html` 的 `L` 表。

## 版面

網頁的外觀叫版面（theme），內建三套：

| 版面 | 樣子 | 示範頁（假資料） |
|---|---|---|
| `classic`（預設） | 大塊鮮豔色、圓體數字、旋轉的圓環與色塊 | [中文](https://iam26phi.github.io/ai-wrapped/demo/index.zh-TW.html) · [English](https://iam26phi.github.io/ai-wrapped/demo/) |
| `terminal` | 老式螢幕：等寬字、黑底綠字與琥珀字、掃描線、閃爍的游標 | [中文](https://iam26phi.github.io/ai-wrapped/demo/terminal/index.zh-TW.html) · [English](https://iam26phi.github.io/ai-wrapped/demo/terminal/) |
| `neon` | 霓虹夜：深色漸層夜空配發光的桃紅、青、金，條紋夕陽與會動的格線地板 | [中文](https://iam26phi.github.io/ai-wrapped/demo/neon/index.zh-TW.html) · [English](https://iam26phi.github.io/ai-wrapped/demo/neon/) |

![三套版面](docs/themes.png)

用 `--theme <名稱>` 選，或在 `config.json` 寫 `"theme": "<名稱>"`（兩者都有時以指令為準）。名稱打錯會停下來並列出有哪些版面。換版面只要重新 build，不用重新收集資料。

```bash
python3 scripts/wrapped.py build --theme terminal
python3 scripts/wrapped.py demo --theme neon        # 假資料 -> docs/demo/neon/index.html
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

### 用量習慣

「用量習慣」卡片顯示兩項比例，以每一次 API 請求為單位計算。只有逐次記下 token 用量的工具算得出來；算不出來的工具不顯示，不硬估。

| 項目 | 怎麼算 | 工具 |
|---|---|---|
| **上下文超過 40 萬** | 一次請求的上下文＝input＋寫快取＋讀快取；超過 400,000 token 的請求占比。Antigravity 沒有記寫快取，上下文＝input＋讀快取。 | Claude Code、Antigravity |
| **上下文超過 15 萬** | Codex 沒有分開記寫快取，所以用該次請求的 `input_tokens`（已含快取部分），門檻 150,000。 | Codex |
| **離開一陣子回來、整段重算** | 同一份對話檔、距上一次請求超過 5 分鐘、上下文至少 10,000、讀快取不到一半：快取已過期，大半內容重新處理。 | Claude Code、Antigravity |

- Claude Code 的同一次請求會出現在好幾行、也會出現在分支出去的對話檔，所以以 `requestId` 去重。Codex 以 `response_id` 去重（舊版紀錄以每筆用量事件計）。Antigravity 以對話紀錄的每一步計一次。
- **分母是請求次數**：「12%」＝每 100 次請求有 12 次。這樣不需要價格表。如果改用花費加權（照 API 牌價算每次請求多少錢），兩項都會更高，因為這正是最貴的請求：上下文長，每次就貴；整段重算付的是寫快取的價錢，而不是便宜很多的讀快取價。所以請求占比會低估它們在帳單裡的份量，請讀成「多常發生」，不是「花了多少」。
- **涵蓋期間**：卡片上每個工具都寫出有逐次紀錄的第一天與最後一天。Claude Code 預設 30 天後刪除對話紀錄（`cleanupPeriodDays`），所以它的數字通常只涵蓋最近幾週或幾個月，不是全年。從 `history.jsonl` 補回的舊對話沒有 token 資料，不算在內。
- 5 分鐘內的快取失效（換模型、壓縮對話）不算整段重算。
- 不想顯示，在 `story.json` 寫 `"show": {"habits": false}`。

目前只在 macOS 驗證過；Linux 與 Windows 的路徑有處理但未實測，歡迎回報。

## 授權

MIT
