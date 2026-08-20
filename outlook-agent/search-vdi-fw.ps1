# search-vdi-fw.ps1 (一次性搜尋)
# 搜尋 2024-01-01 之後主旨含「資訊需求單」的通知信件，
# 篩出 VDI 主機申請 / 防火牆開通 相關，抽出表單編號/申請人/表單內容，輸出 JSON。

$ErrorActionPreference = "Stop"

try {
    $outlook   = New-Object -ComObject Outlook.Application
    $namespace = $outlook.GetNamespace("MAPI")
}
catch {
    @{ error = "無法連到 Outlook。請確認你用的是傳統版 Outlook (classic) 且已登入。" } | ConvertTo-Json
    exit 1
}

$skipNames = @('刪除的郵件','Deleted Items','垃圾郵件','Junk Email','Junk E-mail','寄件備份','Sent Items','草稿','Drafts','外寄郵件','Outbox','RSS 摘要','RSS Feeds','同步處理問題','Sync Issues','交談記錄','交談紀錄','Conversation History')
$mailFolders = @()

function Walk-Folder($folder, $storeName) {
    if ($skipNames -contains $folder.Name) { return }
    $isMail = $false
    try { $isMail = ($folder.DefaultItemType -eq 0) } catch {}
    if ($isMail) {
        $script:mailFolders += [PSCustomObject]@{ Folder = $folder; Store = $storeName }
    }
    foreach ($sub in $folder.Folders) { Walk-Folder $sub $storeName }
}

foreach ($store in $namespace.Stores) {
    try { $root = $store.GetRootFolder() } catch { continue }
    foreach ($f in $root.Folders) { Walk-Folder $f $store.DisplayName }
}

# 主旨含「資訊需求單」（不限日期）
$dasl = '@SQL="urn:schemas:httpmail:subject" LIKE ''%資訊需求單%'''

# 主題關鍵字（比對主旨 + 內文前 3000 字）
$topicPatterns = [ordered]@{
    'VDI' = '(?<![A-Za-z])VDI(?![A-Za-z])|跳板機|跳板主機'
}

$results = @()
$totalScanned = 0
foreach ($entry in $mailFolders) {
    $folder = $entry.Folder
    try { $items = $folder.Items.Restrict($dasl) } catch { continue }
    foreach ($m in $items) {
        if ($m.Class -ne 43) { continue }   # 43 = olMail
        $totalScanned++
        $subject = [string]$m.Subject
        $body = ''
        try { $body = ([string]$m.Body) } catch {}
        if ($body.Length -gt 3000) { $body = $body.Substring(0, 3000) }
        $text = $subject + "`n" + $body

        $matched = @()
        foreach ($t in $topicPatterns.Keys) {
            if ([regex]::IsMatch($text, $topicPatterns[$t], 'IgnoreCase')) { $matched += $t }
        }
        if ($matched.Count -eq 0) { continue }

        # 通知類型
        $ntype = '其他/回覆'
        if     ($subject -match '^(RE|FW|回覆|轉寄|自動回覆)') { $ntype = '回覆/轉寄' }
        elseif ($subject -match '知會通知') { $ntype = '知會通知' }
        elseif ($subject -match '待處理')   { $ntype = '待處理' }
        elseif ($subject -match '待驗收')   { $ntype = '待驗收' }
        elseif ($subject -match '結案')     { $ntype = '結案' }

        # 表單欄位（tab 分隔表格格式）
        $formNo = ''; $applicant = ''; $content = ''
        $mm = [regex]::Match($body, '表單編號\s+([A-Z]{2,4}\d{8,14})')
        if ($mm.Success) { $formNo = $mm.Groups[1].Value }
        $mm = [regex]::Match($body, '申請人員\s+([^\r\n\t]+)')
        if ($mm.Success) { $applicant = $mm.Groups[1].Value.Trim() }
        $mm = [regex]::Match($body, '(?s)表單內容\s+(.+?)(?:請至系統瀏覽|$)')
        if ($mm.Success) {
            $content = ($mm.Groups[1].Value -replace '\s+', ' ').Trim()
            if ($content.Length -gt 250) { $content = $content.Substring(0, 250) }
        }

        $results += [PSCustomObject]@{
            categories = $matched
            type       = $ntype
            form_no    = $formNo
            applicant  = $applicant
            content    = $content
            subject    = $subject
            received   = $m.ReceivedTime.ToString("yyyy-MM-dd HH:mm")
            unread     = [bool]$m.UnRead
            _sort      = $m.ReceivedTime
        }
    }
}

$results = @($results | Sort-Object -Property _sort -Descending |
             Select-Object categories, type, form_no, applicant, content, subject, received, unread)

[PSCustomObject]@{
    generated_at  = (Get-Date).ToString("yyyy-MM-dd HH:mm")
    total_scanned = $totalScanned
    total_matched = $results.Count
    results       = $results
} | ConvertTo-Json -Depth 5



