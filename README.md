# scoring-disambiguity

> 以 Gemini API 自動批改學生自出題作業的「去歧異性（Disambiguity）」評分工具，並產生視覺化成績分析圖表。

---

## 目錄

- [功能概述](#功能概述)
- [目錄結構](#目錄結構)
- [快速開始](#快速開始)
- [使用說明](#使用說明)
  - [步驟一：放入作業檔案](#步驟一放入作業檔案)
  - [步驟二：執行批改](#步驟二執行批改)
  - [步驟三：產生視覺化圖表](#步驟三產生視覺化圖表)
- [輸出格式（JSONL）](#輸出格式jsonl)
- [評分標準說明](#評分標準說明)
- [更換 Prompt / 測試其他指標](#更換-prompt--測試其他指標)
- [進階設定](#進階設定)
- [常見問題](#常見問題)

---

## 功能概述

| 功能 | 說明 |
|------|------|
| **自動 OCR / 文字萃取** | 支援 PDF（PyMuPDF）、Markdown、TXT、HTML |
| **Gemini AI 批改** | 呼叫 `gemini-2.5-flash`  |
| **斷點續跑** | 若中途中斷，重新執行會跳過已批改的學生 |
| **429 速率限制處理** | 自動退避重試（最多 5 次），遇到每日 quota 耗盡會提示並安全退出 |
| **JSONL 輸出** | 每位學生一行，方便後續分析 |
| **視覺化**| 圓餅圖（分數分佈）+ 年級平均長條圖 + 堆疊比例圖 |

---

## 目錄結構

```
scoring-disambiguity/
├── .env                  ← 存放 GEMINI_API_KEY（不進 git）
├── prompt.md             ← 評分 Prompt（可自行修改）
├── grade.py              ← 主批改腳本
├── visualize.py          ← 視覺化腳本
├── HW1/                  ← 放 HW1 作業檔案
├── HW2/                  ← 放 HW2 作業檔案
├── HW3/                  ← 放 HW3 作業檔案
├── HW1.jsonl             ← 批改結果（自動產生）
├── HW2.jsonl
└── HW3.jsonl
```

---

## 快速開始

### 1. 安裝依賴

```bash
pip install google-genai pymupdf python-dotenv matplotlib numpy
```

### 2. 設定 API 金鑰

在專案根目錄建立 `.env` 檔案：

```env
GEMINI_API_KEY=你的_Gemini_API_金鑰
```

> 取得金鑰：[https://aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey)

### 3. 放入作業，執行

```bash
# 批改所有 HW
python grade.py

# 只批改特定 HW
python grade.py HW1 HW2

# 產生視覺化圖表
python visualize.py
```

---

## 使用說明

### 步驟一：放入作業檔案

將學生繳交的檔案放進對應的 `HW1/`、`HW2/`、`HW3/` 目錄。

**檔名格式**（NTU COOL 下載的預設格式）：

```
b13902071#_張存億 (CHANG TSUN-YI)_作業說明.pdf
r13922003#_Lin Yi-Chen_submission.md
```

- 開頭為學號（英文字母 + 數字）
- `#_` 後接中文或英文姓名
- `(` 前可接英文姓名或數字

> **支援的檔案格式：** `.pdf`、`.txt`、`.md`、`.html`

---

### 步驟二：執行批改

```bash
python grade.py          # 批改所有 HW1, HW2, HW3
python grade.py HW2      # 只批改 HW2
python grade.py HW1 HW3  # 批改 HW1 與 HW3
```

執行時的終端機輸出範例：

```
============================================================
Processing HW1  →  HW1.jsonl
============================================================
Found 47 students.
  Resuming — already graded: 12 students.
  [13/47] b13902071 (張存億) — grading… score=2
  [14/47] r13922003 (Lin Yi-Chen) — grading… score=1
  ...
✓ HW1 done. Results in HW1.jsonl
```

批改結果會**即時寫入** JSONL（append 模式），中斷後重新執行會**自動跳過已完成的學生**。

---

### 步驟三：產生視覺化圖表

```bash
python visualize.py              # 自動找所有有資料的 HW（預設 HW1, HW2, HW3）
python visualize.py HW1          # 只畫 HW1
python visualize.py HW1 HW2 HW3  # 指定多個
```

圖表會儲存為 PNG，命名規則：

```
score_analysis_HW1_gemini-2.5-flash.png
score_analysis_HW1_HW2_HW3_gemini-2.5-flash.png
```

每張圖包含三欄：

| 欄位 | 說明 |
|------|------|
| 圓餅圖 | 0 / 1 / 2 分的人數與百分比 |
| 年級平均長條圖 | 各年級（B11, B12, B13, R13...）的平均分 ± 標準差 |
| 堆疊比例圖 | 各年級的 0 / 1 / 2 分人數百分比 |

---

## 輸出格式（JSONL）

每位學生在 JSONL 檔案中佔一行，格式如下：

```json
{
  "hw": "HW1",
  "model": "gemini-2.5-flash",
  "student_id": "b13902071",
  "name": "張存億",
  "score": 2,
  "ai_response": "**Logic Consistency:** ...\n**Score:** 2\n**Feedback:** ..."
}
```

| 欄位 | 說明 |
|------|------|
| `hw` | 作業名稱（HW1 / HW2 / HW3） |
| `model` | 使用的 Gemini 模型 |
| `student_id` | 學號（小寫） |
| `name` | 從檔名解析的姓名 |
| `score` | AI 評分（0 / 1 / 2；`-1` 表示解析失敗） |
| `ai_response` | Gemini 的完整回應文字 |

---

## 評分標準說明

評分依據 `prompt.md` 中定義的 **Disambiguity（去歧異性）** 指標：

| 分數 | 代表意義 |
|------|----------|
| **2 分** | 題目無歧義，所有符號、機率空間、條件都明確定義，解法唯一 |
| **1 分** | 題目依賴「教科書慣例」或隱含假設，尚可作答但存在輕微歧義 |
| **0 分** | 題目高度歧義，缺少關鍵限制，或解答與題目敘述邏輯矛盾 |

---

## 更換 Prompt / 測試其他指標

### 方法一：直接編輯 `prompt.md`（推薦）

`prompt.md` 是唯一的評分指令來源，直接修改即可套用到下一次批改。

**結構建議：**

```markdown
### Role
你是 ... 的助教，專門評估學生題目的「XXX 指標」。

### Evaluation Metric: XXX Score (0-N)
* Score N: ...
* Score 1: ...
* Score 0: ...

---

### Reference Benchmarks (Few-Shot Examples)
#### Score 0: ...
#### Score 1: ...
#### Score N: ...

---

### Task Instructions
請評估學生提交的題目，依照以下步驟：
1. ...
2. ...
3. **Score:** 給出 0 到 N 的分數
4. **Feedback:** ...
```

> ⚠️ **重要：** 無論指標為何，AI 回應中必須包含 `Score: X` 或 `**Score:** X` 的格式，`grade.py` 才能正確解析分數。

注意：
關鍵提醒： 不管用哪種 Prompt，Gemini 的回應都必須包含 Score: X 或 **Score:** X 格式，grade.py 才能正確解析。這個要求最好也直接寫進你的 prompt 裡。



---

### 方法二：使用多個 Prompt 進行 A/B 測試

若要同時測試多條 Prompt，可以這樣做：

**1. 建立不同 Prompt 檔案**

```bash
prompt_disambiguity.md   # 原本的去歧異性指標
prompt_creativity.md     # 新指標：題目創意性
prompt_difficulty.md     # 新指標：難度合適性
```

**2. 修改 `grade.py` 頂部的設定**

```python
# grade.py 第 26-27 行
PROMPT_PATH = BASE_DIR / "prompt_creativity.md"   # ← 改這裡
MODEL = "gemini-2.5-flash"
```

**3. 刪除舊的 JSONL（或改輸出路徑），重新執行**

```bash
# 刪除舊結果，避免 resume 機制跳過重批
rm HW1.jsonl HW2.jsonl HW3.jsonl

python grade.py
```

---

### 方法三：更換評分尺度（例如 0-5 分）

1. 在 `prompt.md` 中改為 0-5 分的描述
2. 更新 `grade.py` 的 `parse_score_from_response()` 函式：

```python
# grade.py 第 193-195 行，改為接受 0-5
if score in (0, 1, 2, 3, 4, 5):   # ← 擴展範圍
    return score, raw.strip()
```

3. 更新 `visualize.py` 的顏色對照與圖表邏輯：

```python
# visualize.py 第 32 行
SCORE_COLORS = {
    0: "#EF5350",  # 紅
    1: "#FF7043",
    2: "#FFA726",  # 橙
    3: "#FFEE58",
    4: "#9CCC65",
    5: "#66BB6A",  # 綠
}
```

---

## 進階設定

### 更換模型

```python
# grade.py 第 27 行
MODEL = "gemini-2.5-pro"   # 換成更強的模型
```

### 調整 API 速率限制的等待間隔

Free Tier 預設為每分鐘 10 次請求（RPM），每次批改之間等待 6 秒：

```python
# grade.py 第 263 行
time.sleep(6)   # 調整這個數字（建議 free tier 不低於 6）
```

### 調整 Thinking Budget

```python
# grade.py 第 149 行
thinking_config=types.ThinkingConfig(thinking_budget=8000)
# 調小（如 2000）可加快速度、降低耗用；調大可提升推理品質
```

---

## 常見問題

**Q: 批改到一半中斷了怎麼辦？**  
A: 直接重新執行 `python grade.py`，程式會自動讀取已有的 JSONL，跳過已批改的學生繼續。

**Q: 出現 `DAILY QUOTA EXHAUSTED` 怎麼辦？**  
A: Gemini Free Tier 有每日用量上限。等明天重新執行（已批改結果不會遺失），或升級為付費方案。

**Q: 某些學生的 score 是 `-1`？**  
A: 表示 AI 回應沒有符合預期格式的分數字串，可打開 `ai_response` 欄位手動檢視。`visualize.py` 會自動略過 `-1` 的記錄。

**Q: PDF 顯示「no extractable text — possibly scanned image」？**  
A: 該 PDF 是純圖片掃描檔，PyMuPDF 無法擷取文字。可考慮使用 Google Cloud Vision 或 Tesseract 做 OCR 預處理後再上傳文字版。

**Q: 新學期要評不同 HW 怎麼辦？**  
A: 在 `grade.py` 頂部修改 `HW_DIRS = ["HW4", "HW5"]`，並建立對應資料夾放入檔案即可。

---

_Made with ❤️ for NTU PROB26 TA Team_
