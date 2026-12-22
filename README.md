# Mark 的產業觀察

台股產業學習筆記的網站：**https://chs1027.github.io/mark-industry-notes/**

## 網站有什麼

| 頁面 | 內容 | 更新 |
|---|---|---|
| [首頁](https://chs1027.github.io/mark-industry-notes/) | 盤前重點、這幾天的漲跌、本週回顧 | 平日早上 |
| [族群強弱](https://chs1027.github.io/mark-industry-notes/groups/) | 最近 5 個交易日誰強誰弱，分成最強、偏強、普通、最弱 | 強弱每天收盤後自動算，文字每週五 |
| [產業](https://chs1027.github.io/mark-industry-notes/industry/) | 18 個產業的數字、公司、動態和風險 | 每週六，月營收每月 11 日 |
| [產業地圖](https://chs1027.github.io/mark-industry-notes/map/) | 一台 AI 伺服器從晶片到雲端的供應鏈 | 顏色跟著族群強弱變 |
| [晶片課](https://chs1027.github.io/mark-industry-notes/chips/) | 晶片製造 16 堂課（PDF） | 不定期 |
| [交易課](https://chs1027.github.io/mark-industry-notes/trade/) | 台股波段交易入門 12 堂課（PDF） | 不定期 |
| [重要日子](https://chs1027.github.io/mark-industry-notes/calendar/) | 法說會、利率會議、休市日 | 每週六 |
| [名詞](https://chs1027.github.io/mark-industry-notes/glossary/) | 財經和半導體名詞的白話解釋 | 不定期 |

## 怎麼更新

內容寫在 Google 文件。GitHub 設定每 2 小時抓一次，有變動就重建網站。
想馬上更新：上方 **Actions** → **更新網站** → **Run workflow**。

## 檔案放在哪

| 位置 | 做什麼 |
|---|---|
| `pages.json` | 要抓哪些 Google 文件 |
| `fetch.py` | 抓文件，存到 `data/docs/` |
| `prices.py` | 抓證交所和櫃買中心的收盤價，算族群強弱和位階（門檻在檔案最上面） |
| `build.py` | 用抓到的內容產生所有頁面 |
| `layout.html` | 每一頁共用的外框、選單 |
| `map.json` | 產業地圖的內容（直接改這裡） |
| `site/chips/pdf/`、`site/trade/pdf/` | 兩門課的 PDF（單課和完整版） |
| `site/assets/` | 顏色、版面（style.css）和互動（app.js） |
| `data/history/` | 每週的族群熱度紀錄 |
| `data/strength/` | 每天的族群強弱紀錄 |
| `backtest/` | 族群強弱的回測：測試結果和計畫 |
| `archive/` | 舊版的 PDF 和橫幅圖 |
| `tests/` | 檢查電腦版、手機版和連結 |

`site/` 裡的網頁是自動產生的，不要直接改，改了會被蓋掉。

內容僅供學習參考，不構成投資建議。
