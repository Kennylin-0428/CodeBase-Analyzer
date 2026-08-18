# 輸出規格

使用程式庫相對連結或 `path:line` 作為證據。省略空白章節，並標記不確定的敘述。

## `.ai/PROJECT.md`

- 專案目的與產品背景
- 語言、框架、套件管理器與建置工具
- 根據程式庫證據整理 Build、Test、Run 與 Configuration 方法
- 可執行進入點
- 程式庫結構與建議閱讀順序
- 分析中繼資料：Commit、時間、範圍與排除項目

## `.ai/ARCHITECTURE.md`

- 系統背景與執行單元
- 元件職責與相依方向
- 具代表性的 Request、Event 與 Data Flow
- 跨領域的 Authentication、Validation、Transaction、Error、Retry 與 Observability
- 可觀察到的部署拓樸
- 已確認限制、推定設計與未知項目

## `.ai/API_MAP.md`

可行時，每個操作使用一列：

`方法 | 路徑／事件 | 進入符號 | 輸入 | 核心流程 | 輸出 | 權限 | 證據`

將 HTTP、GraphQL、RPC、Consumer、Scheduled Job 與 CLI 分成不同小節。註明自動產生或依慣例建立的路由。

## `.ai/DATABASE.md`

- Database、Schema、Migration、ORM／Data Access Layer
- Entity／Table 的用途與重要關係
- Transaction 邊界與一致性行為
- 可觀察到的 Cache 使用與失效機制
- 證據缺口；不可還原憑證或暴露 Secret 值

## `.ai/MODULES.md`

每個 Module／Package 使用一個小節：

- 職責與公開介面
- 進入點與重要符號
- 內部與外部相依關係
- 擁有的資料與契約
- 測試
- 證據

## `.ai/DEPENDENCIES.md`

- 內部模組相依方向
- 重要 Runtime Library 及其用途
- 外部系統與 Adapter
- Manifest 中的版本或平台限制
- 讓靜態分析變得不明確的 Generated Code、Plugin、Reflection 或 Dynamic Loading

## 聚焦型分析報告

分析 API、Class、Trace 或 Impact 時，依序輸出：

1. 簡短結論
2. 有證據支持的流程或職責
3. 契約與副作用
4. 失敗與邊界行為
5. 測試與驗證指令
6. 影響或風險
7. 未知項目與下一步檢查

進行影響分析時，將項目分類為 **確定會變更**、**可能會變更** 或 **尚未驗證的外部影響**。
