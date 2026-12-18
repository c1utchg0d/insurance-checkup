# 保單健診平台（初版）

上傳保險存摺或保單條款＋試算表，自動整理成「生命保障表」，輸入客戶需求金額算出缺口，
推薦補強商品（元大人壽優先），並產生拜訪話術與可下載的健診報告。

## 功能

| 分頁 | 內容 |
|---|---|
| ① 上傳檔案 | 保險存摺、保單條款、試算表：PDF、Excel、CSV，或**手機照片／截圖**（JPG、PNG、HEIC，自動辨識文字） |
| ② 保單總覽 | 自動整理的保單清單，可直接修改；年繳保費合計、各險種保費 |
| ③ 生命保障表 | 九宮格（灰色＝缺口）＋ 各區塊保障明細，金額可修改 |
| ④ 需求與缺口 | 輸入客戶期望金額 → 自動算缺口與達成率；內建壽險需求試算 |
| ⑤ 試算趨勢圖 | 折線圖，x 軸年齡、y 軸金額；標出每十歲、投保、繳費期滿、回本點、65 歲 |
| ⑥ 推薦商品 | 依缺口推薦，元大人壽排最前面；商品資料在 `data/products.json` |
| ⑦ 拜訪話術 | 開場、各缺口說明、收尾話術（只給業務員看，不放進客戶報告） |
| ⑧ 下載報告 | 一鍵下載 HTML 報告，用瀏覽器開啟後可列印或另存 PDF |

側邊欄有「載入範例資料」可以先看效果。`samples/` 資料夾有測試用的存摺 PDF 和試算表 Excel。

## 在自己電腦執行

```bash
pip install -r requirements.txt
streamlit run app.py
```

瀏覽器會自動打開 http://localhost:8501

## 放上網（GitHub + Streamlit Community Cloud，免費）

1. 在 GitHub 建一個新的 repository，把整個資料夾的檔案上傳（保持資料夾結構）。
2. 到 https://share.streamlit.io 用 GitHub 帳號登入 → **Create app**。
3. 選你的 repository、Branch 選 `main`、Main file path 填 `app.py` → **Deploy**。
4. 幾分鐘後會給你一個網址，手機電腦都能開。

> 客戶資料只存在當次瀏覽的記憶體，不會寫進資料庫。若 repository 設為公開，
> 程式碼別人看得到，但客戶資料不會。

## 檔案結構

```
app.py                 網頁主程式（Streamlit）
core/categories.py     保障項目、九宮格、預設需求金額、險種分類關鍵字  ← 最常改
core/parsers.py        PDF / Excel / 圖片解析
core/ocr.py            照片文字辨識（RapidOCR，純 pip 安裝）
core/analysis.py       缺口計算
core/charts.py         試算表折線圖
core/recommend.py      商品推薦、話術範本                               ← 話術在這裡改
core/report.py         九宮格、保障表、下載報告的 HTML
core/sample_data.py    範例資料（虛構）
data/products.json     推薦商品庫                                       ← 新增商品在這裡
```

## 常見調整

- **改預設需求金額**：`core/categories.py` 裡每個項目的 `need`。
- **新增推薦商品**：在 `data/products.json` 加一筆，`sections` 填它能補的區塊
  （壽險保障、保單資產、長期照顧、疾病醫療、手術醫療、實支實付、意外傷害、重大疾病、癌症醫療、失能給付）。
- **改話術**：`core/recommend.py` 的 `SECTION_SCRIPTS`、`OPENING`、`CLOSING`。
- **抓不到某家公司的金額**：在 `core/categories.py` 對應項目的 `keywords` 加上那家公司用的字眼。

## 已知限制（初版）

- PDF 解析用「表格偵測 + 關鍵字」抓取，各家格式不同，**一定要在 ②③ 分頁檢查修正**。
- 照片用 RapidOCR 辨識，印刷字準確度不錯，**手寫字容易認錯**；表格欄位認不出時，⑤ 分頁會讓你手動指定每一欄。
- 照片辨識在 Streamlit Community Cloud 上每張約 3～10 秒，第一次要載入模型會久一點。
- 掃描版 PDF（裡面其實是圖片）目前不會自動辨識，請改成上傳照片或截圖。
- 試算表需要有「保單年度」或「年齡」欄；只有保單年度時，用側邊欄的客戶年齡推算。
- 商品庫是依 2026 年 12 月公開新聞稿整理，長照、重大疾病、意外、失能類目前還沒有元大人壽商品資料，
  推薦前請到元大人壽官網確認在售狀態與條款。

本平台產出內容僅供保障彙整參考，非理賠或契約履行依據，實際保障以保單條款為準。
