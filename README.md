# 台服 API13 完整轉接插件庫

同步 [ffxiv-tc-port/DalamudPluginsTC 正式插件清單](https://github.com/ffxiv-tc-port/DalamudPluginsTC/blob/main/repo.json) 的全部 API13 插件，保持原作者資料與安裝包不變，接受原庫的 GitHub API 資產 ID 網址及正式 Release ZIP 直連，統一發布驗證過的 Release ZIP 直連。GitHub 組織中的原始碼專案不等於正式發布的插件；未列入原庫的專案不會自行打包。

插件庫網址：https://raw.githubusercontent.com/jn590590-crypto/-BMR-TC-Repo/main/repo.json

每小時嘗試同步；新增 API13 插件自動納入。對每個資產核對原庫版本、資產 ID、SHA-256、ZIP 內容及插件 manifest。已核對且資產資料未變的 ZIP 不重複下載。單個插件驗證失敗不阻擋其他插件，保留該插件先前發布的版本（若有），並於 [sync_report.json](sync_report.json) 記錄錯誤；原庫移除或改為非 API13 的插件則從清單移除。防止版本倒退。遇到暫時性網路／HTTP 錯誤最多嘗試三次；未識別的下載格式或測試版需人工檢查，不放寬來源驗證。同步失敗會標記 GitHub Actions 失敗並顯示錯誤摘要；通知依 GitHub 帳號的 Actions 通知設定。GitHub Actions 排程可能延遲或停止。

[同步紀錄](https://github.com/jn590590-crypto/-BMR-TC-Repo/actions)。這只修正下載連結，不代表已實測各插件與其他 Dalamud 發行版相容。不要同時啟用同名來源或用此庫覆蓋自己的客製插件。未包含插件 DLL，非原作者官方插件庫。

已知原庫包裝差異：GatherbuddyReborn 的 ZIP 內名稱為 GatherBuddyReborn（Windows 大小寫差異）；Crossingway 7.30.0.2 是原庫標記的維護更新，ZIP 內版本 7.30.0，僅允許已核對的原始資產 SHA-256。Dalamud 安裝時使用庫清單覆寫包內 manifest。兩者仍核對資產身份、SHA-256、API 和 ZIP 完整性，不修改原包。
