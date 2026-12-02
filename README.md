# BMR 台服 API13 轉接庫

僅轉接 [ffxiv-tc-port/DalamudPluginsTC](https://github.com/ffxiv-tc-port/DalamudPluginsTC) 的 BossModReborn，保持原作者與全部插件內容不變，只將 GitHub API 資產下載網址改為 Release ZIP 直連。

每小時嘗試同步，GitHub Actions 排程可能延後或停止。若版本低於 7.30.0.105、API 非13、資產識別不符、下載或雜湊驗證失敗，停止發布，保留上一份成功 manifest（可能因此落後）。

初始清單 7.30.0.105 由原庫 manifest 與資產資料產生，已比對使用者提供的 ZIP SHA-256。請在 [Actions](https://github.com/jn590590-crypto/-BMR-TC-Repo/actions) 確認線上同步。尚未驗證本機 Dalamud 安裝及來源轉移。此轉接庫只處理下載格式，不保證不同 Dalamud 發行版的相容性。不要移除原 BMR 或覆蓋設定，直到新庫成功生成並確認安裝及更新途徑。

插件庫網址：https://raw.githubusercontent.com/jn590590-crypto/-BMR-TC-Repo/main/repo.json

不包含插件 DLL，不是原作者的官方插件庫。
