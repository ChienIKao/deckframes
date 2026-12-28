# deckframes

**Markdown 文稿 + 素材 → 可編輯的 PowerPoint（.pptx）。**
一套 CLI 加上一組 Agent Skills。Claude Code、Codex、Cursor 等 AI 程式助理都能照同一套流程幫你做簡報。

架構參考自 [HyperFrames](https://github.com/heygen-com/hyperframes)：用一個 CLI 做實際渲染，再用一組分工明確的 skills 教 AI 怎麼使用。差別在於 HyperFrames 做影片，deckframes 做簡報。HyperFrames 的設計（例如 BlockFrame 糖果色塊）可以一行指令轉成簡報主題。

![預覽](docs/highlights.jpg)

<details>
<summary>完整範例（21 頁）</summary>

![完整範例](docs/preview.jpg)

</details>

<details>
<summary>主題一覽（4 個內建）</summary>

4 個內建主題不只換顏色，連卡片質感、封面／章節頁／導覽列／提示框的版型、背景與裝飾都不同：
`blockframe`（預設，Neo-Brutalism）、`academic`（學術 lab meeting）、
`lab`（淡綠雙層導覽列的論文口試樣式）、`aws`（技術／雲端架構）。
另外還能一行匯入 HyperFrames 設計。用 `deckframes themes gallery` 產生：

![主題一覽](docs/themes-gallery.jpg)

</details>

> English summary at the [bottom](#english).

---

## 目錄

- [功能](#功能)
- [安裝](#安裝)
- [快速開始](#快速開始)
- [撰寫稿子](#撰寫稿子)
- [資訊圖表](#資訊圖表)
- [主題與模版](#主題與模版)
- [指令](#指令)
- [Skills 一覽](#skills-一覽)
- [常見問題](#常見問題)
- [開發](#開發)

---

## 功能

| 頁面 | 內容 |
|---|---|
| 封面 | 標題、英文副標、報告人、日期、裝飾色塊 |
| 大綱 | 所有章節串在一條直線上：編號色塊＋中英文章名 |
| 章節頁 | 左側章節色面板（大編號＋章名＋英文名），右側列出子章節（I、II、III…） |
| 內容頁 | 頂部導覽列：第一排是所有章節（目前章節凸顯），第二排是本章的子章節（目前位置反白） |
| 資訊圖表 | 卡片、流程、步驟、時間軸、大數字、左右對比、原生圖表、表格、提示框、宣言頁 |
| 結尾 | Q&A |

其他功能：
- 禁止 emoji，改用 Font Awesome 或 SVG 圖示（向量嵌入）
- 依實際文字框大小自動拆頁
- 中文斷行處理
- 講者備註、頁尾資料來源
- 文字顏色依底色自動調整
- `deck.json` 記錄進度，讓不同 AI 工具可以接手同一個專案

---

## 安裝

### 1. CLI

需要 Python 3.10 以上。三種方式擇一：

```bash
uv tool install git+https://github.com/ChienIKao/deckframes
pipx install git+https://github.com/ChienIKao/deckframes
pip install git+https://github.com/ChienIKao/deckframes
```

預覽功能需要 PowerPoint（Windows）或 LibreOffice；用 LibreOffice 時還要執行 `pip install pymupdf`。
安裝後執行 `deckframes doctor` 檢查環境。

### 2. Skills（讓 AI 工具會用）

**一行安裝到你電腦上的 AI 工具**（使用 [skills CLI](https://github.com/vercel-labs/skills)）：

```bash
npx skills add ChienIKao/deckframes
npx skills add ChienIKao/deckframes -a claude-code -a codex
```

第一行會逐一詢問要裝進哪些 AI 工具，第二行直接指定。

**手動安裝**：把 `skills/` 底下的資料夾複製到對應位置：

| 工具 | 個人層級 | 專案層級 |
|---|---|---|
| Claude Code | `~/.claude/skills/` | `.claude/skills/` |
| Codex | `~/.agents/skills/` | `.agents/skills/` |
| 其他支援 Agent Skills 的工具 | 見該工具的文件 | |

沒有 skill 機制的 AI 工具，會讀每個簡報專案裡由 `deckframes init` 自動產生的 `AGENTS.md`。

---

## 快速開始

### 交給 AI

在 Claude Code 或 Codex 裡說：

> 用 deckframes 把 `thesis.md` 做成口試簡報，素材在 `images/`

AI 會：
1. 問你用途、主題、要照稿直出還是幫你精煉
2. 建立專案資料夾
3. 整理 `deck.md`：修正階層、補英文章名、把適合的內容轉成資訊圖表
4. 用 sepia 去 AI 化（有安裝 sepia 才會跑），再把草稿給你確認
5. 建置、檢查、看預覽圖，修正後重建
6. 回報做了哪些調整

原稿存成 `source.md`，不會被修改。

主題和去 AI 化範圍可以一次講清楚，AI 就不用再問：

> 用 deckframes 把 `thesis.md` 做成口試簡報，主題用 `academic`，原稿是我自己寫的，只去 AI 化你補寫的部分

- 「主題用 `academic`」只決定外觀。口試的章節結構由用途決定，所以要說「口試簡報」或「研究報告」。只說「academic style」的話，AI 不一定知道你指的是主題。
- sepia 去 AI 化會自動跑，不用另外交代。預設連原稿一起去 AI 化（多數原稿是跟 AI 討論產生的）；原稿是你親手寫、一字不能動的話，說「只去 AI 化你補寫的部分」（`--polish written`）。
- 預設禁止任何防禦性註明（「結果僅供參考」「仍需進一步研究」「視情況而定」之類），連原稿裡的也會刪；`deckframes build` 會用 `hedge:` 警告標出來。真的要保留，在 front matter 加 `hedges: allow`。
- 副標題也算防禦性註明：AI 不會自己加投影片副標（`#### 標題 | 副標`）或封面 `subtitle:`，只保留原稿本來就有的，多出來的會出現 `subtitle:` 警告。章節英文名（`## 緒論 | Introduction`）不受影響。
- 封面和章節過渡頁也會有講稿：`# 標題` 底下的 `<!-- -->` 是封面講稿，`##` 章節標題底下的是過渡頁講稿，缺的話會出現 `notes:` 警告。

### 自己用 CLI

```bash
deckframes init 20260708-defense --from thesis.md --workflow deckframes-academic-defense
cd 20260708-defense
# 編輯 deck.md
deckframes build          # → output/20260708-defense.pptx
deckframes check          # 溢出與超出邊界檢查，0 issue 才算通過
deckframes preview        # → output/…_preview/grid.png
deckframes status         # 目前進度與下一步
```

單一檔案也行：`deckframes build talk.md -o talk.pptx`

---

## 撰寫稿子

```markdown
---
eyebrow: 碩士論文口試報告
subtitle: English Subtitle
author: 報告人：講者姓名
date: 2026 / 07 / 08
---

# 簡報題目                          ← 封面
<!-- 開場講稿 -->                    ← 封面講稿
## 緒論 | Introduction              ← 章：大綱 + 章節頁（| 後是英文名）
<!-- 過渡講稿 -->                    ← 章節頁講稿
### 研究背景                         ← 子章節：章節頁子目錄 + 導覽列第二排
#### 產業趨勢 | 副標                 ← 一張投影片，標題顯示為「研究背景 – 產業趨勢」（副標只放原稿有的）

全球製造業正邁向==自動化==。        ← ==螢光筆強調==

- 條列一
- 條列二

> [!NOTE] 頁底提示框

資料來源：作者整理。                ← 頁尾出處

<!-- 講者備註 -->
```

完整規格：[`skills/deckframes-core/SKILL.md`](skills/deckframes-core/SKILL.md)

---

## 資訊圖表

<details>
<summary>元件總覽（每種元件的實際樣子）</summary>

![元件總覽](docs/components.jpg)

</details>

在程式碼區塊標上元件名稱，裡面每一項用 ` | ` 分欄：

````markdown
```cards stack
- 連鎖品牌 A | 會員 App、行動支付 | tag: 回訪率提升 | img: assets/a.png
- 獨立咖啡館 B | 線上預訂、到店取餐 | tag: 零排隊
```
````

| 元件 | 適合 | 項目寫法 |
|---|---|---|
| `cards` | 並列案例、問題、亮點 | `- 標題 \| 說明 \| tag: 標籤 \| icon: users \| img: 圖片` |
| `flow` | 演進、流程 | `- 節點 \| 說明`，或單行 `A -> B -> C` |
| `steps`／`timeline` | 方法步驟（直向／橫向） | `- 步驟 \| 說明` |
| `stats` | 關鍵數字 | `- 30% \| 標籤 \| 補充` |
| `compare` | 方案對比 | `- 方案 \| 副標`，縮排子項目為條列 |
| `chart` | 實驗數據 | 在 ```` ```chart column 標題 ```` 區塊內放 Markdown 表格 |
| `diagram` | 系統／模型架構 | `- A -> B` 連線；`group 名稱: a, b` 虛線群組；`focus=節點` 逐頁聚焦講解 |
| `lanes` | 相關研究／比較方法的分類時間軸 | ```` ```lanes 2017-2026 ````，`- 2021 \| 方法名 \| lane: 路線 \| note: 會議` |
| `flowmap` | 分階段總流程圖，之後每頁右上角用 `Map: 節點` 標出講到哪一步 | `panel: 階段 \| tag: Offline \| row: 1 \| x: 40-80`（`row: 1-2 \| dir: tb`：跨兩列、節點由上往下排）、`- 節點 \| 說明 \| db`、`group: 名稱 \| A, B`、`A -> B`、`A ~> B`、`legend: 實線 \| 虛線` |
| `mapping` | 問題 ↔ 解法對照 | `- 問題 -> 解法` |
| `stack` | 網路層級、技術堆疊 | `- 層 \| 說明` |
| `matrix` | 2×2 象限 | ```` ```matrix x=成本 y=效果 ````，四項依序為左上、右上、左下、右下 |
| `pyramid`／`funnel` | 層級／逐步篩選 | `- 層 \| 說明` |
| `cycle` | 迭代循環 | ```` ```cycle 中心文字 ````，`- 階段 \| 說明` |
| `progress` | 進度 | `- 項目 \| 80%` |
| `gantt` | 月份／數字欄位時程 | `gantt Jan-Dec` 或跨年 `gantt Jul'25-Sep'26`，每列第三欄填區間，可加 `window:`、`at:` |
| `annotate` | 圖片區域解說 | `annotate img=assets/screen.png`，每項加 `area: x,y,w,h` |
| `steps horizontal` detail panels | 步驟分支面板 | 子項 `> Panel title`，其後為面板內容 |
| `timeline axis` | 附照片的日程 | 時間、活動、說明，可加 `img:` |
| `stats` with logos | 標誌統計卡 | `- Label \| img: a.svg, b.png` |
| `[!HINT]` / `closing_image` | 便利貼提示／照片結尾 | `> [!HINT] text`；front matter `closing_image: assets/night.jpg` |

另外 `compare tone` 會用綠／紅色欄呈現「優點 vs 限制」，`> [!PROBLEM]`／`> [!RESULT]` 是紅／綠結論色帶。所有元件的示範：[`examples/components.md`](examples/components.md)。

`deckframes build` 會檢查版面是否單調：同一種呈現方式連續超過 3 頁，或佔內容頁 45% 以上，就會印出 `monotony:` 警告，提醒 AI 換別的元件。

內容型態與元件的對照規則：[`skills/deckframes-infographics/SKILL.md`](skills/deckframes-infographics/SKILL.md)

### 按年份與方法類型比較模型

`lanes` 可將比較方法放進不同色帶，按年份排列成可編輯的膠囊標籤，並在下方保留會議或出處。
同年或相鄰模型會自動堆疊，較擁擠的類別會分到更多高度；`focus=方法名` 可標示本研究。

~~~~markdown
```lanes ticks=2018,2022,2023,2024,2025 focus=Proposed
- 2012 | Earlier method | lane: Sequence models | note: Venue A · 2012
- 2024 | Baseline | lane: Language models | note: Venue B
- 2025 | Proposed | lane: Language models | note: This work
```
~~~~

`ticks=` 指定等距刻度，跳過的年份以斷軸表示；早於首刻度的模型歸到「≤年份」，適合壓縮較早期的研究。
沿用 `lanes 2017-2026` 則保持年份比例。
完整範例：[`examples/model-timeline.md`](examples/model-timeline.md)（名稱、會議與年份皆為示意）。

![模型分類時間軸](docs/model-timeline.jpg)

### 圖片

圖片會依實際長寬比自動挑出能放得最大的版面：

| 情況 | 版面 |
|---|---|
| 一張直式圖（手機截圖、海報），投影片只有副標或圖說、沒有條列 | 展示版型：圖片在右側撐滿整個高度，副標放大成左側主文案 |
| 一張橫式圖，沒有條列 | 比較「左文右圖」和「置中撐滿」，取圖片較大的那個 |
| 文字＋一張圖 | 圖片欄寬依圖片在全高下的自然寬度計算，文字放不下才讓出空間；提示框放在文字欄下方 |

需要時可以在圖片標題加提示：`![圖說](assets/map.png "wide")` 讓圖片優先放大，`"left"` 把圖放左邊，`"center"` 不用展示版型，`"below"` 改成字在上、圖在下（圖片佔滿內容寬度），`"side"` 在 `visual_below` 開啟時讓這一頁維持左右排。
英文句子長、放在窄欄一直換行時，可以在 front matter 設 `visual_below: auto`：只有文字欄會一直換行的頁面才改成字上圖下；`visual_below: true` 則每一頁文字＋圖都字上圖下。`visual_below: table` 只作用在表格頁：前面是一兩句說明文字時，表格放在文字下方並佔滿寬度；前面是條列時維持左右排。`visual_bleed: 0.35` 讓圖片往左右邊界多延伸 0.35 吋。
圖片像素不夠時，建置會警告 `image is low resolution`。
圖片只加一圈細框（主題的 `stroke.image`，預設 1pt，設 0 就不加框），不墊底框、不加陰影，圖說放在圖片下方。

### 圖示（禁止 emoji）

簡報裡**一律不准用 emoji**：`deckframes build` 遇到 emoji 會直接中止，並列出行號；`deckframes check` 也會檢查輸出檔。
✓ ✗ ○ × → 這類一般符號不受影響。需要圖示時，在元件項目加上 `icon:`：

| 寫法 | 來源 |
|---|---|
| `icon: users` | [Font Awesome Free](https://fontawesome.com/search?ic=free) 圖示（先找 solid，再找 regular、brands） |
| `icon: regular:clock`、`icon: brands:github` | 指定 Font Awesome 樣式 |
| `icon: assets/mark.svg` | 自己的 SVG（保持向量）或 PNG |

```bash
deckframes icons search chart     # 用關鍵字找圖示名稱
```

- `icon:` 可以用在 `cards`、`steps`、`timeline`、`flow`。
- 圖示第一次使用時會從 jsDelivr CDN 下載，之後快取在 `~/.deckframes/icons/`。
- Font Awesome 圖示會依色塊自動改色，並以向量 SVG 嵌入，在 PowerPoint 裡可以「轉換成圖形」再編輯。
- 一般圖片也支援 SVG：`![圖說](assets/diagram.svg)`。
- Font Awesome Free 圖示採 CC BY 4.0 授權，嵌入的 SVG 內附原始授權註記。

---

## 主題與模版

```bash
deckframes themes list                    # 列出可用主題
deckframes themes gallery --presets       # 產生主題一覽圖（含所有可匯入的 HyperFrames 設計）
deckframes themes import capsule          # 匯入 HyperFrames 設計（需已安裝 hyperframes skills）
deckframes themes import path/to/FRAME.md --name my-look
```

- **主題**（canvas 引擎）：程式直接繪製，有大綱、章節子目錄、導覽列和資訊圖表。
  匯入時會自動判斷背景、文字和強調色，把網頁字型換成 Office 內建字型，並決定要不要加裝飾。
- **.pptx 模版**：套用公司或學校的母片，但沒有導覽列和子目錄。見 [`skills/deckframes-templates`](skills/deckframes-templates/SKILL.md)。

主題欄位說明：[`skills/deckframes-design/SKILL.md`](skills/deckframes-design/SKILL.md)

### 新增自己的主題或模版

```bash
deckframes themes new my-lab                 # 以 blockframe 為底，建立可修改的主題檔
deckframes themes gallery --only my-lab      # 修改配色、字型後預覽
deckframes build talk.md --theme my-lab
```

完整步驟（修改欄位、分享、貢獻成內建主題、.pptx 模版、新增元件或工作流）見 [CONTRIBUTING.md](CONTRIBUTING.md)。

---

## 指令

| 指令 | 說明 |
|---|---|
| `deckframes init DIR --from script.md [--theme T] [--workflow W] [--mode verbatim\|refine] [--polish written\|all]` | 建立專案（`--polish`：sepia 去 AI 化範圍，預設 `all` 連原稿一起改，`written` 只改 AI 寫的文字） |
| `deckframes build [deck.md] [-o out.pptx] [--theme T] [--template T]` | 建置 |
| `deckframes check [out.pptx] [--json]` | 檢查溢出與超出邊界（有問題時結束代碼為 1） |
| `deckframes preview [out.pptx]` | 每頁 PNG ＋ 總覽 grid.png |
| `deckframes status [--set STAGE] [--json]` | 進度：brief → draft → polished（sepia 去 AI 化；未安裝 sepia 時略過）→ approved（使用者確認草稿）→ built → checked → reviewed |
| `deckframes themes list\|show\|import\|gallery\|new` | 主題管理、主題一覽圖、建立新主題 |
| `deckframes icons search WORDS` / `icons get NAME` | 找 Font Awesome 圖示名稱／預先下載 |
| `deckframes template inspect FILE.pptx [--write-config]` | 分析模版版面 |
| `deckframes doctor` | 環境檢查 |

---

## Skills 一覽

| Skill | 角色 |
|---|---|
| `deckframes` | 入口：檢查環境、接續專案、詢問需求、分派工作流 |
| `deckframes-academic-defense` | 工作流：論文口試、研究報告 |
| `deckframes-general` | 工作流：提案、授課、報告、募資簡報 |
| `deckframes-core` | deck.md 規格 |
| `deckframes-infographics` | 內容 → 資訊圖表 |
| `deckframes-design` | 主題、匯入 HyperFrames 設計 |
| `deckframes-cli` | 指令與 QA 迴圈 |
| `deckframes-templates` | .pptx 模版 |

---

## 常見問題

**跟 HyperFrames 的關係？**
架構參考 HyperFrames，並能匯入它的設計規格。本專案不是 HeyGen／HyperFrames 的官方專案。

**字型跟設計稿不一樣？**
網頁字型（Inter、Bodoni…）多半沒裝在簡報電腦上，所以會換成 Office 內建字型。中文一律用微軟正黑體。可以在主題 JSON 的 `fonts` 修改。

**`==強調==` 沒有色塊？** 需要 PowerPoint 2019 或 Microsoft 365。

**可以接著在 PowerPoint 裡改嗎？** 可以，所有元素都是原生的圖形、文字框、表格和圖表。但重新建置會覆蓋手動修改。

**為什麼不能用 emoji？**
emoji 在不同電腦、不同字型下長得不一樣，投影時常變成方框或彩色貼圖，跟主題風格也不搭。改用 `icon:`，圖示會照主題配色、以向量呈現。

**AI 看不到圖片怎麼辦？** `deckframes check --json` 會輸出每頁的文字大綱和問題清單，AI 可以據此逐頁核對。

---

## 開發

```bash
git clone https://github.com/ChienIKao/deckframes && cd deckframes
pip install -e ".[preview]" pytest
pytest -q
```

貢獻方式見 [CONTRIBUTING.md](CONTRIBUTING.md)，程式架構見 [`AGENTS.md`](AGENTS.md)。

---

## English

**deckframes** turns a Markdown script into an editable PowerPoint deck: cover, outline, chapter dividers with a section list, content slides with a chapter/section nav bar, and native infographics (cards, flow, steps, timeline, stats, compare, charts, architecture diagrams, swim-lane timelines, Gantt schedules, image annotations, problem→solution mappings, stacks, 2×2 matrices, pyramids, funnels, cycles, progress bars, tables, callouts) in four structurally different built-in themes. The build warns when a deck leans on one presentation pattern. It ships as a Python CLI plus a set of [Agent Skills](https://agentskills.io) that any skills-capable coding agent (Claude Code, Codex, Cursor, …) can follow.

```bash
uv tool install git+https://github.com/ChienIKao/deckframes      # CLI
npx skills add ChienIKao/deckframes                              # skills for your agents
deckframes build talk.md -o talk.pptx && deckframes check talk.pptx
```

The architecture follows [HyperFrames](https://github.com/heygen-com/hyperframes): a CLI for rendering and focused skills for the agent. `deckframes themes import <preset>` converts any HyperFrames design preset (FRAME.md) into a slide theme. This project is not affiliated with HeyGen or HyperFrames.

## License

[MIT](LICENSE)
