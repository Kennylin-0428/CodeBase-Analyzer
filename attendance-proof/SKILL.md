---
name: attendance-proof
description: 從 Windows 事件檢視器撈開機/登入/睡眠/關機事件，產「出勤證明」CSV 到 D:\attendance。當使用者說「出勤證明」「開關機紀錄」「7/9 幾點開機」「幫我找 X/X 的上下班／出勤紀錄」等時使用。先確認當天班別（彈性工時 07:30~09:30 每半小時一級共 5 種），再找最接近上班與下班時間的事件當佐證。
---

# 出勤證明（事件檢視器紀錄）

被叫用時，請照以下流程：

## 1. 解析日期

- 支援單日或多日（「7/7~7/9」= 逐日各跑一次）；相對詞先換算絕對日期（今天、昨天、上週五…）。沒給日期就問。
- 事件記錄檔會循環覆寫，太舊的日期可能已查不到 → 據實回報，不要編造。

## 2. 確認班別

公司彈性工時：上班 07:30~09:30 每半小時一級，工時固定 9 小時（含午休），共 5 種：

| 班別 | 上班 | 下班 |
|---|---|---|
| 表定 | 08:30 | 17:30 |
| 早 1 | 07:30 | 16:30 |
| 早 2 | 08:00 | 17:00 |
| 晚 1 | 09:00 | 18:00 |
| 晚 2 | 09:30 | 18:30 |

- 使用者沒說班別時，用 AskUserQuestion 問。工具最多 4 個選項：放「08:30~17:30（表定）(Recommended)」「08:00~17:00」「09:00~18:00」「09:30~18:30」，第 5 種 07:30~16:30 請使用者用 Other 輸入（問題文字裡提一句）。
- 使用者已在指令中講了班別（「用表定」「8 點的班」）就不用問。
- 多日查詢預設全部套同一班別；要不同班別就逐日分開跑。

## 3. 執行 helper（每個日期跑一次）

```
powershell -ExecutionPolicy Bypass -File "%USERPROFILE%\.claude\skills\attendance-proof\assets\attendance-helper.ps1" -Date 2026-07-09 -ShiftStart 08:30 -ShiftEnd 17:30
```

- 參數：`-Date yyyy-MM-dd`、`-ShiftStart`/`-ShiftEnd HH:mm`、`-OutDir`（預設 D:\attendance，不存在會自動建立；**不要**存到 D:\timesheet，那是工時回報 CSV 專用）、`-MaxPerWindow`（上/下班時段各抓幾筆，預設 15）、`-WindowMinutes`（時段窗半徑，預設 90 分鐘）。
- helper 直接把 CSV 寫到 `D:\attendance\出勤證明_<日期>_事件檢視器紀錄.csv`（UTF-8 with BOM，Excel 可直接開；同名檔會覆蓋）。
- 回傳 JSON 含 `error` → 據實回報錯誤，**不要編造資料**。
- JSON 主要欄位：`first_event`（當天最早關鍵事件＝開機/喚醒）、`first_login`（Winlogon 7001 使用者登入）、`hello_unlocks`（Windows Hello 解鎖時間清單）、`last_event`（當天最後關鍵事件）、`end_candidates`（下班窗起之後的睡眠/關機/登出）、`counts`、`warnings`。

## 4. 解讀與回報

- **上班證據**：以 `first_login`（登入）為主、`first_event`（開機/喚醒）為輔。注意：緊跟開機 2 分鐘內的 Windows Hello 事件是登入畫面載入，不代表人已登入，要以 Winlogon 7001 或之後的 Hello 解鎖為準。
- **下班證據**：`end_candidates` 裡最接近（且不早於）下班時間的睡眠/關機事件；若有 User32 1074（訊息含網域帳號的使用者主動關機）是最強證據，回報時點名。
- 與班別比對後每個日期給一句結論，例：「06:58 開機、07:04 登入，22:28 由本人帳號關機 → 涵蓋 08:30~17:30 班別」。
- 登入晚於上班時間、或最後事件早於下班時間 → 照實標出差距請使用者確認（遲到？外出？沒開電腦？），**不要自行腦補理由**。
- 每個日期回報：開機/登入時間、下班證據、結論、CSV 路徑、warnings。

事件速查（回報時可附給使用者）：

| 事件 | 意義 |
|---|---|
| Kernel-General 12 / EventLog 6005 | 開機 |
| Power-Troubleshooter 1 / Kernel-Power 507 | 喚醒 |
| Winlogon 7001 / 7002 | 使用者登入 / 登出 |
| IsolatedUserMode 1（NgcIso） | Windows Hello 登入/解鎖 |
| Kernel-Power 42 / 506 | 進入睡眠 / 待命 |
| User32 1074 | 使用者起始關機（訊息含帳號，最強證據） |
| Kernel-General 13 / EventLog 6006 | 關機 |

## 注意

- 只**讀**事件檢視器，不改任何系統設定。
- 現代待命（Modern Standby）筆電的「開機」常是「喚醒」，時間一樣可作佐證。
- Security 記錄檔（4624/4634 正式登入登出）需系統管理員權限：一般權限執行時 helper 會在 warnings 註明並略過；需要時用「系統管理員 PowerShell」重跑同一指令即可自動帶入。
- 事件紀錄屬輔助佐證，非打卡系統；正式差勤仍以公司出勤系統為準。
