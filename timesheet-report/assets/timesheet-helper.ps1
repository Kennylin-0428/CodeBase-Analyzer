# timesheet-helper.ps1
# 透過 COM 連到本機「已登入的傳統版 Outlook」，抓取指定日期區間的：
#   1. 行事曆會議（排除已取消：MeetingStatus=5/7 或主旨 Canceled:/已取消:）
#   2. 寄件備份中的 Weekly report（主旨符合 -WeeklySubjectPattern，預設 '^Weekly report'）
# 輸出 JSON。需求：Windows + 傳統版 Outlook (classic)；新版 Outlook 不支援 COM。
#
# 參數：
#   -StartDate yyyy-MM-dd   區間起日（含），必填
#   -EndDate   yyyy-MM-dd   區間迄日（含），必填；單日就給同一天
#   -NoWeeklyReport         不抓寄件備份的 weekly report（處理「今天」用，當天不會有涵蓋今天的 weekly report）
#   -WeeklyBeforeDays N     weekly report 抓取窗往 StartDate 前延伸幾天（預設 4，涵蓋區間前最後一封）
#   -WeeklyAfterDays  N     weekly report 抓取窗往 EndDate 後延伸幾天（預設 7，涵蓋區間後第一封）
#   -WeeklySubjectPattern   主旨 regex。預設涵蓋課內常見樣式（開頭比對、大小寫不拘、空白/底線互通）：
#                           Weekly report / ToDoList_weekly / Week_Todolist / todo list / Portal Todolist
#   -ScanMail               加抓「收件匣＋寄件備份」郵件主旨（不含內文），供 weekly report 未涵蓋的
#                           日子（通常是今天）推斷工作內容的參考線索
#   -MailBeforeDays N       -ScanMail 抓取窗往 StartDate 前延伸幾天（預設 3）
#
# 執行範例：
#   powershell -ExecutionPolicy Bypass -File .\timesheet-helper.ps1 -StartDate 2026-07-06 -EndDate 2026-07-10
#   powershell -ExecutionPolicy Bypass -File .\timesheet-helper.ps1 -StartDate 2026-07-14 -EndDate 2026-07-14 -NoWeeklyReport -ScanMail

param(
    [Parameter(Mandatory = $true)][string]$StartDate,
    [Parameter(Mandatory = $true)][string]$EndDate,
    [switch]$NoWeeklyReport,
    [int]$WeeklyBeforeDays = 4,
    [int]$WeeklyAfterDays  = 7,
    [string]$WeeklySubjectPattern = '^\s*(Weekly[\s_]*report|ToDoList[\s_]*weekly|Week[\s_]*Todolist|Portal[\s_]*Todolist|todo[\s_]*list)',
    [switch]$ScanMail,
    [int]$MailBeforeDays = 3
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# ---------- 解析日期 ----------
try {
    $rangeStart = [datetime]::ParseExact($StartDate, 'yyyy-MM-dd', $null).Date
    $rangeEnd   = [datetime]::ParseExact($EndDate,   'yyyy-MM-dd', $null).Date
}
catch {
    @{ error = "日期格式錯誤，請用 yyyy-MM-dd，例如 -StartDate 2026-07-06 -EndDate 2026-07-10" } | ConvertTo-Json
    exit 1
}
if ($rangeEnd -lt $rangeStart) {
    @{ error = "EndDate 不可早於 StartDate" } | ConvertTo-Json
    exit 1
}

# ---------- 連 Outlook ----------
try {
    $outlook   = New-Object -ComObject Outlook.Application
    $namespace = $outlook.GetNamespace("MAPI")
}
catch {
    @{ error = "無法連到 Outlook。請確認你用的是傳統版 Outlook (classic) 且已登入；新版 Outlook 不支援這種方式。" } |
        ConvertTo-Json
    exit 1
}

# Restrict 的日期格式對「地區設定」敏感。若相關行報錯，
# 把 $fmt 改成你系統能接受的短日期格式 (例如 "yyyy/MM/dd HH:mm")。
$fmt = "MM/dd/yyyy hh:mm tt"

# ---------- 會議 / 行事曆（區間內，含週期性事件展開） ----------
$calFolder = $namespace.GetDefaultFolder(9)   # 9 = olFolderCalendar
$calItems  = $calFolder.Items
$calItems.IncludeRecurrences = $true          # 先開啟週期展開
$calItems.Sort("[Start]")                     # 再排序，最後才 Restrict

$calFilter = "[Start] >= '" + $rangeStart.ToString($fmt) + "' AND [Start] < '" + $rangeEnd.AddDays(1).ToString($fmt) + "'"
$rangeCal  = $calItems.Restrict($calFilter)

$appointments = @()
$cancelled    = @()
foreach ($a in $rangeCal) {
    $subject = [string]$a.Subject

    # 已取消：MeetingStatus 5 = olMeetingCanceled、7 = olMeetingReceivedAndCanceled；或主旨帶取消字樣
    $isCancelled = $false
    try { if ($a.MeetingStatus -eq 5 -or $a.MeetingStatus -eq 7) { $isCancelled = $true } } catch {}
    if ($subject -match '^\s*(Canceled:|Cancelled:|已取消[:：])') { $isCancelled = $true }
    if ($isCancelled) {
        $cancelled += [PSCustomObject]@{
            day     = $a.Start.ToString("yyyy-MM-dd")
            subject = $subject
        }
        continue
    }

    $appointments += [PSCustomObject]@{
        day          = $a.Start.ToString("yyyy-MM-dd")   # 分組用
        start        = $a.Start.ToString("HH:mm")
        end          = $a.End.ToString("HH:mm")
        subject      = $subject
        duration_min = [int]($a.End - $a.Start).TotalMinutes   # 會議長度（分鐘）；不用 $a.Duration——週期性會議被改時間時它會回母項的長度
        all_day      = [bool]$a.AllDayEvent              # 整天事件（假日/請假/OOO），通常不產工時列
        organizer    = $a.Organizer
    }
}

# ---------- 寄件備份的 Weekly report ----------
$weeklyReports = @()
$weeklyWindow  = $null
if (-not $NoWeeklyReport) {
    $wFrom = $rangeStart.AddDays(-[Math]::Max($WeeklyBeforeDays, 0))
    $wTo   = $rangeEnd.AddDays([Math]::Max($WeeklyAfterDays, 0) + 1)   # 上界（不含）
    $weeklyWindow = [PSCustomObject]@{
        from = $wFrom.ToString("yyyy-MM-dd")
        to   = $wTo.AddDays(-1).ToString("yyyy-MM-dd")
    }

    $sentFolder = $namespace.GetDefaultFolder(5)   # 5 = olFolderSentMail
    $sentItems  = $sentFolder.Items
    $sentItems.Sort("[SentOn]")
    $sentFilter = "[SentOn] >= '" + $wFrom.ToString($fmt) + "' AND [SentOn] < '" + $wTo.ToString($fmt) + "'"
    $rangeSent  = $sentItems.Restrict($sentFilter)

    foreach ($m in $rangeSent) {
        if ($m.Class -ne 43) { continue }          # 43 = olMail
        $subj = [string]$m.Subject
        if ($subj -notmatch $WeeklySubjectPattern) { continue }
        $body = ([string]$m.Body) -replace "`r`n", "`n"
        if ($body.Length -gt 20000) { $body = $body.Substring(0, 20000) + "`n...(truncated)" }
        $weeklyReports += [PSCustomObject]@{
            subject = $subj
            sent    = $m.SentOn.ToString("yyyy-MM-dd HH:mm")
            body    = $body
        }
    }
}

# ---------- 收件匣＋寄件備份主旨掃描（weekly report 未涵蓋日子的參考線索） ----------
$inboxMails = @()
$sentMails  = @()
$mailWindow = $null
if ($ScanMail) {
    $mFrom = $rangeStart.AddDays(-[Math]::Max($MailBeforeDays, 0))
    $mTo   = $rangeEnd.AddDays(1)   # 上界（不含）
    $mailWindow = [PSCustomObject]@{
        from = $mFrom.ToString("yyyy-MM-dd")
        to   = $rangeEnd.ToString("yyyy-MM-dd")
    }

    $inboxFolder = $namespace.GetDefaultFolder(6)   # 6 = olFolderInbox
    $inboxItems  = $inboxFolder.Items
    $inboxItems.Sort("[ReceivedTime]")
    $inboxFilter = "[ReceivedTime] >= '" + $mFrom.ToString($fmt) + "' AND [ReceivedTime] < '" + $mTo.ToString($fmt) + "'"
    foreach ($m in $inboxItems.Restrict($inboxFilter)) {
        if ($m.Class -ne 43) { continue }          # 43 = olMail
        $inboxMails += [PSCustomObject]@{
            received = $m.ReceivedTime.ToString("yyyy-MM-dd HH:mm")
            subject  = [string]$m.Subject
            sender   = [string]$m.SenderName
        }
    }

    $scanSentFolder = $namespace.GetDefaultFolder(5)   # 5 = olFolderSentMail
    $scanSentItems  = $scanSentFolder.Items
    $scanSentItems.Sort("[SentOn]")
    $scanSentFilter = "[SentOn] >= '" + $mFrom.ToString($fmt) + "' AND [SentOn] < '" + $mTo.ToString($fmt) + "'"
    foreach ($m in $scanSentItems.Restrict($scanSentFilter)) {
        if ($m.Class -ne 43) { continue }
        $subj = [string]$m.Subject
        if ($subj -match $WeeklySubjectPattern) { continue }   # weekly report 走 weekly_reports 欄位
        $sentMails += [PSCustomObject]@{
            sent    = $m.SentOn.ToString("yyyy-MM-dd HH:mm")
            subject = $subj
            to      = [string]$m.To
        }
    }

    # 防呆：主旨清單過長時只留最近 200 筆
    if ($inboxMails.Count -gt 200) { $inboxMails = $inboxMails | Select-Object -Last 200 }
    if ($sentMails.Count  -gt 200) { $sentMails  = $sentMails  | Select-Object -Last 200 }
}

# ---------- 輸出 ----------
[PSCustomObject]@{
    generated_at         = (Get-Date).ToString("yyyy-MM-dd HH:mm")
    range                = [PSCustomObject]@{
        from = $rangeStart.ToString("yyyy-MM-dd")
        to   = $rangeEnd.ToString("yyyy-MM-dd")
    }
    appointments         = $appointments
    cancelled_meetings   = $cancelled        # 被排除的已取消會議（供整理時提示）
    weekly_report_window = $weeklyWindow     # null = 本次未抓 weekly report
    weekly_reports       = $weeklyReports
    mail_scan_window     = $mailWindow       # null = 本次未掃郵件
    inbox_mails          = $inboxMails
    sent_mails           = $sentMails
} | ConvertTo-Json -Depth 5
