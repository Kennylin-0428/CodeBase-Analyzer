# outlook-helper.ps1
# 透過 COM 連到本機「已登入的傳統版 Outlook」，抓取行事曆、近期信件與未完成待辦，輸出 JSON。
# 需求：Windows + 傳統版 Outlook (classic)。新版 (web 版) Outlook 不支援 COM，會在下方連線時報錯。
#
# 兩個獨立的天數刻度：
#   -MeetingDays N   會議往「未來」看幾天（含今天）。預設 1 = 只有今天。
#   -RecentDays  N   近期信件往「過去」看幾天（含今天）。預設 1 = 今天收到的。0 = 不限日期（全部）。
#   -IncludeRead     近期信件是否含已讀；不帶 = 只列未讀。
#
# 信件掃描範圍：預設帳號收件匣 + 各封存資料檔(PST)的收件匣 + 任何名為「封存」/「Archive」的資料夾。
#   （封存匣可能很大，建議搭配 -RecentDays 限定日期；-RecentDays 0 + -IncludeRead 會掃整個封存，較慢。）
#
# 執行範例：
#   powershell -ExecutionPolicy Bypass -File .\outlook-helper.ps1
#   powershell -ExecutionPolicy Bypass -File .\outlook-helper.ps1 -MeetingDays 3 -RecentDays 7
#   powershell -ExecutionPolicy Bypass -File .\outlook-helper.ps1 -RecentDays 5 -IncludeRead

param(
    [int]$MeetingDays = 1,   # 會議往未來看幾天（含今天）
    [int]$RecentDays  = 1,   # 近期信件往過去看幾天（含今天）；0 = 不限日期
    [switch]$IncludeRead     # 近期信件含已讀；不帶 = 只未讀
)

$ErrorActionPreference = "Stop"

try {
    $outlook   = New-Object -ComObject Outlook.Application
    $namespace = $outlook.GetNamespace("MAPI")
}
catch {
    @{ error = "無法連到 Outlook。請確認你用的是傳統版 Outlook (classic) 且已登入；新版 Outlook 不支援這種方式。" } |
        ConvertTo-Json
    exit 1
}

$today = (Get-Date).Date

# Restrict 的日期格式對「地區設定」敏感。若相關行報錯，
# 把 $fmt 改成你系統能接受的短日期格式 (例如 "yyyy/MM/dd HH:mm")。
$fmt = "MM/dd/yyyy hh:mm tt"

# 從會議的 location 或內文 (Body) 抽出第一個會議連結；都沒有則回 $null
function Get-MeetingUrl($appt) {
    $loc = [string]$appt.Location
    if ($loc -match 'https?://[^\s<>]+') { return $matches[0].TrimEnd('.', ',', ')', ']', '>') }

    $body = [string]$appt.Body
    if ([string]::IsNullOrWhiteSpace($body)) { return $null }
    $patterns = @(
        'https?://teams\.microsoft\.com/[^\s<>]+',     # Microsoft Teams
        'https?://teams\.live\.com/[^\s<>]+',
        'https?://[^\s<>]*zoom\.us/[^\s<>]+',           # Zoom
        'https?://meet\.google\.com/[^\s<>]+',          # Google Meet
        'https?://[^\s<>]*webex\.com/[^\s<>]+',         # Webex
        'https?://meet\.mplusapp\.com/[^\s<>]+',        # M+ meeting
        'https?://[^\s<>]*\.gotomeeting\.com/[^\s<>]+'
    )
    foreach ($p in $patterns) {
        $m = [regex]::Match($body, $p, [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)
        if ($m.Success) { return $m.Value.TrimEnd('.', ',', ')', ']', '>') }
    }
    return $null
}

# ---------- 會議 / 行事曆（往未來 MeetingDays 天，含週期性事件展開） ----------
$calStart = $today
$calEnd   = $today.AddDays([Math]::Max($MeetingDays, 1))   # 視窗上界（不含），至少涵蓋今天

$calFolder = $namespace.GetDefaultFolder(9)   # 9 = olFolderCalendar
$calItems  = $calFolder.Items
$calItems.IncludeRecurrences = $true          # 先開啟週期展開
$calItems.Sort("[Start]")                     # 再排序，最後才 Restrict

$calFilter = "[Start] >= '" + $calStart.ToString($fmt) + "' AND [Start] < '" + $calEnd.ToString($fmt) + "'"
$rangeCal  = $calItems.Restrict($calFilter)

$appointments = @()
foreach ($a in $rangeCal) {
    $appointments += [PSCustomObject]@{
        day       = $a.Start.ToString("yyyy-MM-dd")   # 跨多天時用來分組
        start     = $a.Start.ToString("HH:mm")
        end       = $a.End.ToString("HH:mm")
        subject     = $a.Subject
        location    = $a.Location
        meeting_url = Get-MeetingUrl $a               # 線上會議 join 連結（location 或內文擇一）
        organizer   = $a.Organizer
    }
}

# ---------- 近期信件（往過去 RecentDays 天；可選含已讀；含封存匣） ----------
# 掃描範圍 = 預設帳號收件匣 + 各封存資料檔(PST)的收件匣 + 任何 store 下名為「封存」/「Archive」的資料夾
$mailFolders   = @()
$seenFolderIds = @{}

function Add-MailFolder($folder, $storeName) {
    if ($null -eq $folder) { return }
    try { $id = $folder.EntryID } catch { return }
    if ($script:seenFolderIds.ContainsKey($id)) { return }   # 去重，避免同一資料夾掃兩次
    $script:seenFolderIds[$id] = $true
    $script:mailFolders += [PSCustomObject]@{ Folder = $folder; Store = $storeName }
}

# 1) 預設帳號收件匣
$defInbox = $namespace.GetDefaultFolder(6)     # 6 = olFolderInbox
$defStore = ""
try { $defStore = $defInbox.Store.DisplayName } catch {}
Add-MailFolder $defInbox $defStore

# 2) 封存：名稱含「封存」/「Archive」的 store → 其收件匣；任何 store 下名為 封存/Archive 的資料夾
foreach ($store in $namespace.Stores) {
    try { $root = $store.GetRootFolder() } catch { continue }
    $isArchiveStore = ($store.DisplayName -match '封存|Archive')
    foreach ($f in $root.Folders) {
        if ($isArchiveStore -and ($f.Name -eq '收件匣' -or $f.Name -eq 'Inbox')) {
            Add-MailFolder $f $store.DisplayName
        }
        elseif ($f.Name -match '^(封存|Archive)$') {
            Add-MailFolder $f $store.DisplayName
        }
    }
}

# 篩選條件（套用到每個資料夾）
$mailClauses = @()
if (-not $IncludeRead) {
    $mailClauses += "[UnRead] = true"
}
if ($RecentDays -gt 0) {
    # 含今天往回算：RecentDays=1 → 今天；RecentDays=7 → 今天往前 6 天
    $recentStart = $today.AddDays(-($RecentDays - 1))
    $mailClauses += "[ReceivedTime] >= '" + $recentStart.ToString($fmt) + "'"
}
else {
    $recentStart = $null                      # 0 = 不限日期
}
$mailFilter = if ($mailClauses.Count -gt 0) { [string]::Join(" AND ", $mailClauses) } else { $null }

$emails = @()
foreach ($entry in $mailFolders) {
    $folder = $entry.Folder
    try {
        if ($mailFilter) { $items = $folder.Items.Restrict($mailFilter) }
        else             { $items = $folder.Items }   # 含已讀且不限日期 = 整個資料夾
    }
    catch { continue }
    foreach ($m in $items) {
        if ($m.Class -ne 43) { continue }      # 43 = olMail，略過會議邀請等非郵件項目
        $emails += [PSCustomObject]@{
            subject  = $m.Subject
            from     = $m.SenderName
            received = $m.ReceivedTime.ToString("MM-dd HH:mm")
            unread   = [bool]$m.UnRead
            folder   = $folder.Name
            store    = $entry.Store
            _sort    = $m.ReceivedTime
        }
    }
}
# 合併多個資料夾後，依收件時間排序（最新在前），並移除排序輔助欄位
$emails = @($emails | Sort-Object -Property _sort -Descending |
            Select-Object subject, from, received, unread, folder, store)

# ---------- 未完成待辦 (Outlook Tasks)：全部未完成，不受天數影響 ----------
$taskFolder = $namespace.GetDefaultFolder(13) # 13 = olFolderTasks
$openTasks  = $taskFolder.Items.Restrict("[Complete] = false")

$tasks = @()
foreach ($t in $openTasks) {
    # 沒設到期日時 DueDate 會是 4501 年的哨兵值
    $due = if ($t.DueDate.Year -gt 4000) { $null } else { $t.DueDate.ToString("yyyy-MM-dd") }
    $tasks += [PSCustomObject]@{
        subject = $t.Subject
        due     = $due
    }
}

# ---------- 輸出 ----------
$recentTo   = $today.ToString("yyyy-MM-dd")
$recentFrom = if ($null -eq $recentStart) { $null } else { $recentStart.ToString("yyyy-MM-dd") }

[PSCustomObject]@{
    generated_at  = (Get-Date).ToString("yyyy-MM-dd HH:mm")
    meeting_range = [PSCustomObject]@{
        days = [Math]::Max($MeetingDays, 1)
        from = $calStart.ToString("yyyy-MM-dd")
        to   = $calEnd.AddDays(-1).ToString("yyyy-MM-dd")   # 含端點的最後一天
    }
    recent_range  = [PSCustomObject]@{
        days         = $RecentDays
        from         = $recentFrom                          # null = 不限日期
        to           = $recentTo
        include_read = [bool]$IncludeRead
    }
    appointments  = $appointments
    recent_email  = $emails
    tasks         = $tasks
} | ConvertTo-Json -Depth 5
