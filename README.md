# Mark 的產業觀察

台股產業學習筆記的網站：**https://chs1027.github.io/mark-industry-notes/**

## 網站有什麼

| 頁面 | 內容 | 更新 |
|---|---|---|
| [首頁](https://chs1027.github.io/mark-industry-notes/) | 早上是盤前重點，收盤後換成當天漲跌；最熱和最冷的產業、這幾天的漲跌、本週回顧 | 平日早上和收盤後 |
| [產業熱度](https://chs1027.github.io/mark-industry-notes/groups/) | 熱度牆：73 個產業和 17 個題材，從最熱排到最冷，點一塊看說明；下面是每週觀察 | 熱度每天收盤後自動算，每週觀察每週五 |
| [產業](https://chs1027.github.io/mark-industry-notes/industry/) | 73 個產業和 17 個題材，可以搜尋公司。18 頁有每週整理的動態和風險，其他頁由程式產生：股價熱度、代表股、月營收、全部公司 | 股價每天、每週整理每週六、營收每月 |
| [產業地圖](https://chs1027.github.io/mark-industry-notes/map/) | 一台 AI 伺服器從晶片到雲端的供應鏈 | 顏色跟著產業熱度變 |
| [晶片課](https://chs1027.github.io/mark-industry-notes/chips/) | 晶片製造 16 堂課（PDF） | 不定期 |
| [交易課](https://chs1027.github.io/mark-industry-notes/trade/) | 台股波段交易入門 12 堂課（PDF） | 不定期 |
| [重要日子](https://chs1027.github.io/mark-industry-notes/calendar/) | 法說會、利率會議、休市日 | 每週六 |
| [名詞](https://chs1027.github.io/mark-industry-notes/glossary/) | 財經和半導體名詞的白話解釋 | 不定期 |

## 怎麼更新

文字寫在 Google 文件，股價和法人買賣超從證交所和櫃買中心抓，月營收從公開資訊觀測站抓，GitHub 定時整理成網頁（台灣時間）：

| 時間 | 更新什麼 |
|---|---|
| 平日 08:10～09:00 | 盤前重點 |
| 平日 15:30～17:00 | 收盤價、產業熱度、這幾天的漲跌 |
| 平日 18:20～20:00 | 法人買賣超，週五加上族群文字 |
| 平日 22:05～23:50 | 晚上更正後的法人買賣超、融資 |
| 週末 11:00～12:30、17:30～19:00 | 產業頁、本週回顧、週日抽查後的修改 |

- 時間在 `.github/workflows/timer.yml`，時段寫在裡面的 `WINDOWS`。每個時段更新成功一次就好，最多試 3 次。
- 做法：GitHub 的排程常常晚 4 到 8 個小時才跑，所以整天每 10 到 15 分鐘排一次，每次先檢查，落在時段裡而且還沒更新過才會真的更新，其他幾秒就結束。檔案最上面 7 個舊的排程不檢查，留著當保險。GitHub 如果整段時間都沒跑，還是會晚。
- 某一份文件格式寫錯，只有那一頁會先用上一版，其他頁照常更新，GitHub 會顯示失敗並列出是哪一頁。
- 想馬上更新：上方 **Actions** → **更新網站** → **Run workflow**。

## 檔案放在哪

| 位置 | 做什麼 |
|---|---|
| `pages.json` | 要抓哪些 Google 文件 |
| `fetch.py` | 抓文件，存到 `data/docs/` |
| `prices.py` | 抓證交所和櫃買中心的收盤價、法人買賣超、本益比，熱度的公式、分級和位階都在這裡（門檻在檔案最上面） |
| `heat.py` | 用 `prices.py` 的公式算熱度牆：挑每個產業的代表股、排順序，存到 `data/heat/`。首頁、產業頁、產業地圖的熱度都讀這一份 |
| `industry_classes.txt` | 熱度牆的分類表：哪家公司在哪個產業或題材（※ 是待確認，不當代表股） |
| `產業內容.json` | 說明卡的文字：在做什麼、什麼會影響它、看什麼數據、公司和風險。還沒寫的產業不用放 |
| `industry_urls.json` | 其他產業頁的網址。分類表加新的產業時，要在這裡取一個英文名字 |
| `revenue.py` | 抓公開資訊觀測站的月營收，存到 `data/revenue.json`。其他產業頁的代表股放在 `data/revenue_more.json` |
| `margin.py` | 每天抓一次融資餘額（FinMind），標出「資增價跌」和「融資過熱」（連續 2 個交易日符合才標），判斷規則在 `margin_flag.py`，不影響產業熱度 |
| `check.py` | 用官方資料核對產業頁寫的公司名稱、代號和營收，結果在 `data/check.json`（`unsure` 是沒辦法核對的句子） |
| `build.py` | 用抓到的內容產生所有頁面 |
| `layout.html` | 每一頁共用的外框、選單 |
| `map.json` | 產業地圖的內容（直接改這裡）。新公司加在 `more`，只顯示在地圖；放在 `items` 的，每天還會抓月營收和融資 |
| `site/chips/pdf/`、`site/trade/pdf/` | 兩門課的 PDF（單課和完整版） |
| `site/assets/` | 顏色、版面（style.css）和互動（app.js） |
| `data/history/` | 每週的關注度紀錄 |
| `data/heat/` | 每天的熱度牆，網站顯示最新的一份 |
| `data/strength/` | 每週觀察那些族群的每天紀錄（位階、法人、代表股漲跌），題材階段紀錄也用它 |
| `backtest/` | 第一次回測：測試結果和計畫 |
| `backtest/v2/` | 6 套熱度規則的比較，網站現在用的規則、公式和程式都在 [報告](backtest/v2/REPORT.md) |
| `archive/` | 舊版的 PDF 和橫幅圖 |
| `tests/` | 檢查電腦版、手機版和連結 |

`site/` 裡的網頁是自動產生的，不要直接改，改了會被蓋掉。

內容僅供學習參考，不構成投資建議。
