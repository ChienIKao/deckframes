---
# 範例：內容與數字皆為虛構，用來展示每一種資訊圖表元件
eyebrow: Lab Meeting 2026
subtitle: A Showcase of deckframes Components
authors: 王小明; 李小華; 陳大同
affiliations: 某某大學 資訊工程學系; 智慧城市研究中心
author: 報告者：講者姓名
date: 2026 / 01 / 01
closing: Q&A
closing_image: assets/photo.png
---

# 以語意條件強化的城市人流預測

## 介紹 | Introduction

### 研究背景

#### 兩條研究路線 | 生成模型與時空圖模型各自演進

```lanes 2017-2026 focus=本研究
- 2017 | DCRNN | lane: 時空圖模型 | note: ICLR
- 2019 | GWN | lane: 時空圖模型 | note: IJCAI
- 2021 | STGIN | lane: 時空圖模型 | note: NeurIPS
- 2020 | DDPM | lane: 擴散生成 | note: NeurIPS
- 2021 | CSDI | lane: 擴散生成 | note: NeurIPS
- 2023 | TimeGrad | lane: 擴散生成
- 2026 | 本研究 | lane: 擴散生成
```

#### 任務定義 | 輸入過去一小時，預測下一小時

```diagram
- 人流矩陣 -> 預測模型
- 區域語意 -> 預測模型
- 預測模型 -> 未來 4 格
```

### 過往問題

#### 問題一：看不出區域差異 | 沒有語意輸入

```diagram focus=區域語意
- 人流矩陣 -> 預測模型
- 區域語意 -> 預測模型
- 預測模型 -> 未來 4 格
```

> [!PROBLEM] 沒有語意輸入，功能相反的區域被當成同一種

#### 問題與解法對照

```mapping
- 看不出區域差異 -> 加入空間語意先驗
- 條件融合是靜態的 -> 交叉注意力逐步注入
- 空間依賴被打平 -> 改用一維卷積保留序列
```

## 研究方法 | Methodology

### 資料準備

#### 前處理四步驟 | 從原始紀錄到訓練樣本

```steps
- 蒐集 | 匯出一個月的逐筆紀錄 | icon: database
- 清理 | 去除重複與缺漏 | icon: broom
- 對齊 | 轉成 500 公尺格網 | icon: table-cells
- 切分 | 切成 15 分鐘一格 | icon: scissors
```

> [!TIP] 每一步的輸出都存檔，方便回頭重跑。

#### 前處理檢查點 | 每一步都能單獨重跑

- 輸出檔名帶日期
- 失敗時從上一步接續

```steps vertical
- 蒐集 | 匯出一個月的逐筆紀錄 | icon: database
- 清理 | 去除重複與缺漏 | icon: broom
- 對齊 | 轉成 500 公尺格網 | icon: table-cells
```

### 模型架構

#### 整體架構 | 條件式擴散 + 一層交叉注意力

```diagram focus=交叉注意力
- 帶噪人流 -> 編碼器
- 擴散步 -> 時間嵌入
- 區域語意 -> 嵌入層
- 編碼器 -> 交叉注意力
- 時間嵌入 -> 交叉注意力
- 嵌入層 -> 交叉注意力
- 交叉注意力 -> 解碼器
- 解碼器 -> 噪聲估計
group U-Net 去噪網路: 編碼器, 時間嵌入, 交叉注意力, 解碼器
```

#### 網路層級

```stack
- 多層感知器 | 把語意向量投影到隱空間
- 編碼器 Conv1D × 3 | 抽取時間序列特徵
- 殘差區塊 × 2 | 注入語意條件
- 解碼器 Conv1D × 1 | 還原輸出
```

### 設計取捨

#### 方法比較矩陣 | 依效果與成本分類

```matrix x=實作成本 低 → 高 y=預測效果 低 → 高
- 優先採用 | 效果好、成本低
- 值得投資 | 效果好、成本高
- 快速試驗 | 效果普通、成本低
- 暫不考慮 | 效果普通、成本高
```

#### 資料處理漏斗

```funnel
- 原始紀錄 | 一個月的逐筆資料
- 清理後紀錄 | 去除重複與缺漏
- 對齊網格 | 轉成 500 公尺格網
- 訓練樣本 | 切成 15 分鐘一格
```

#### 研究層次

```pyramid
- 決策支援 | 給城市規劃者的建議
- 預測模型 | 未來一小時人流
- 語意特徵 | 區域功能向量
- 原始資料 | 人流與興趣點
```

#### 研究循環 | 每一輪都回到資料

```cycle 迭代
- 蒐集 | 資料與標註
- 建模 | 訓練與調參
- 評估 | 指標與消融
- 修正 | 找出失敗案例
```

## 實驗結果 | Results

### 主要結果

#### 各時間尺度誤差 | 數值皆為示意

```chart column 平均絕對誤差（示意）
| 時間尺度 | 基準模型 | 本研究 |
|---|---|---|
| 15 分 | 3.6 | 3.1 |
| 30 分 | 5.9 | 5.2 |
| 60 分 | 10.4 | 9.6 |
```

> [!RESULT] 四個時間尺度中，本研究在每一格都是最低（示意）

#### 實作進度

```progress
- 資料前處理 | 100%
- 模型訓練 | 80%
- 消融實驗 | 55%
- 論文撰寫 | 30%
```

## 結論 | Conclusion

### 討論

#### 對我們研究的意義

```compare tone
- 可以借用的 | Takeaways
  - 語意條件走交叉注意力
  - 四段式的消融階梯
  - 外部先驗解決冷啟動
- 限制與疑問 | Open questions
  - 指標定義未公開
  - 資料集不公開
  - 結果只重複三次
```

## Presentation patterns

### Planning and sharing

#### Product roadmap

```gantt Jul'25-Sep'26 now=Sep'25
group Discovery: Jul-Jan
group Delivery: Feb-Sep
- Research | Explore the problem | Jul-Jan
- Prototype | Test a first draft | Nov-May
- Pilot | Customer window | Apr-May | window: Feb-May | note: Pilot
- Review | Gather feedback | Feb-Jun
- Release | Milestone | at: Sep'26 | note: Launch
```

#### Reading a chart

```annotate img=assets/chart.png
- Overview | Compare the series | area: 0,0,100,25
- Evidence | Inspect the plotted values | area: 10,30,80,60
  - Keep the scale in view
```

#### Hiring process

```steps horizontal
- Invitation | Confirm the date | Day + 0
  - Meet the team
- Interviews
  - Prepare a short demo
  > Technical discussion
    1. Walk through a project
    2. Discuss tradeoffs
  > Team discussion
    1. Introduce yourself
    2. Ask about collaboration
- Decision | Next steps
```

#### A day at the studio

```timeline axis
- 08:30 | Arrive | Morning commute | img: assets/photo.png
- 09:00 | Team check-in
  - Review the daily plan
- 12:00 | Lunch | Shared break | img: assets/photo.png
```

#### A useful aside

Keep a small working example ready for each review.

> [!HINT] Capture feedback while it is fresh.

#### Partner invitations

```stats
- Design partners | img: assets/brand-a.svg, assets/brand-a.svg
- Pilot partner | img: assets/brand-a.svg
```

#### Pipeline overview

```flowmap
panel: Stage 1 Training | tag: Offline | row: 1
- Raw data | hourly counts | db
- Features | 12 candidates
- Model | per cell | db
panel: Stage 2 Answering | tag: Online | row: 2 | tone: 2
- Question | from the user
- Predict | each hour
- Report | map and numbers
Raw data -> Features
Features -> Model
Question -> Predict
Predict -> Report
Model ~> Predict
```

#### Training – features

Map: Features

- The locator shows which step this slide explains
- Later steps stay grey
