# 台服 API13 完整轉接插件庫

同步 [ffxiv-tc-port/DalamudPluginsTC 正式插件清單](https://github.com/ffxiv-tc-port/DalamudPluginsTC/blob/main/repo.json) 的全部 API13 插件，保持原作者資料與安裝包不變，只將 GitHub API 資產下載網址改為 Release ZIP 直連。GitHub 組織中的原始碼專案不等於正式發布的插件；未列入原庫的專案不會自行打包。

插件庫網址：https://raw.githubusercontent.com/jn590590-crypto/-BMR-TC-Repo/main/repo.json

每小時嘗試同步；新增 API13 插件自動納入。對每個資產核對原庫版本、資產 ID、SHA-256、ZIP 內容及插件 manifest。已核對且資產資料未變的 ZIP 不重複下載。單個插件驗證失敗不阻擋其他插件，保留該插件先前發布的版本（若有），並於 [sync_report.json](sync_report.json) 記錄錯誤；原庫移除或改為非 API13 的插件則從清單移除。防止版本倒退。新的下載格式或測試版需人工檢查。GitHub Actions 排程可能延遲或停止。

[同步紀錄](https://github.com/jn590590-crypto/-BMR-TC-Repo/actions)。這只修正下載連結，不代表已實測各插件與其他 Dalamud 發行版相容。不要同時啟用同名來源或用此庫覆蓋自己的客製插件。未包含插件 DLL，非原作者官方插件庫。
