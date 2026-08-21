# search-fixedip.ps1 (一次性搜尋)
# 找「配發固定IP」相關單據：
#   A. 主旨含「資訊需求單」且內文含固定IP關鍵字（抽表單欄位）
#   B. 主旨本身含固定IP關鍵字的一般信件

$ErrorActionPreference = "Stop"

try {
    $outlook   = New-Object -ComObject Outlook.Application
    $namespace = $outlook.GetNamespace("MAPI")
}
catch {
    @{ error = "無法連到 Outlook。" } | ConvertTo-Json
    exit 1
}

$skipNames = @('刪除的郵件','Deleted Items','垃圾郵件','Junk Email','Junk E-mail','寄件備份','Sent Items','草稿','Drafts','外寄郵件','Outbox','RSS 摘要','RSS Feeds','同步處理問題','Sync Issues','交談記錄','交談紀錄','Conversation History')
$mailFolders = @()

function Walk-Folder($folder, $storeName) {
    if ($skipNames -contains $folder.Name) { return }
    $isMail = $false
    try { $isMail = ($folder.DefaultItemType -eq 0) } catch {}
    if ($isMail) { $script:mailFolders += [PSCustomObject]@{ Folder = $folder; Store = $storeName } }
    foreach ($sub in $folder.Folders) { Walk-Folder $sub $storeName }
}

foreach ($store in $namespace.Stores) {
    try { $root = $store.GetRootFolder() } catch { continue }
    foreach ($f in $root.Folders) { Walk-Folder $f $store.DisplayName }
}

$ipPattern = '固定\s*IP|靜態\s*IP|static\s*IP|保留\s*IP|IP\s*配發|配發[^\r\n]{0,6}IP'

"########## A. 資訊需求單中內文含固定IP ##########"
$daslA = '@SQL="urn:schemas:httpmail:subject" LIKE ''%資訊需求單%'''
foreach ($entry in $mailFolders) {
    try { $items = $entry.Folder.Items.Restrict($daslA) } catch { continue }
    foreach ($m in $items) {
        if ($m.Class -ne 43) { continue }
        $body = ''
        try { $body = ([string]$m.Body) } catch {}
        if ($body.Length -gt 3000) { $body = $body.Substring(0, 3000) }
        if (-not [regex]::IsMatch(($m.Subject + "`n" + $body), $ipPattern, 'IgnoreCase')) { continue }

        $formNo = ''; $applicant = ''; $content = ''
        $mm = [regex]::Match($body, '表單編號\s+([A-Z]{2,4}\d{8,14})')
        if ($mm.Success) { $formNo = $mm.Groups[1].Value }
        $mm = [regex]::Match($body, '申請人員\s+([^\r\n\t]+)')
        if ($mm.Success) { $applicant = $mm.Groups[1].Value.Trim() }
        $mm = [regex]::Match($body, '(?s)表單內容\s+(.+?)(?:請至系統瀏覽|$)')
        if ($mm.Success) {
            $content = ($mm.Groups[1].Value -replace '\s+', ' ').Trim()
            if ($content.Length -gt 200) { $content = $content.Substring(0, 200) }
        }
        "{0}|{1}|{2}|{3}|{4}" -f $m.ReceivedTime.ToString("yyyy-MM-dd"), $formNo, $applicant, $content, $m.Subject
    }
}

"########## B. 主旨含固定IP的一般信件 ##########"
$daslB = '@SQL=("urn:schemas:httpmail:subject" LIKE ''%固定IP%'' OR "urn:schemas:httpmail:subject" LIKE ''%固定 IP%'')'
foreach ($entry in $mailFolders) {
    try { $items = $entry.Folder.Items.Restrict($daslB) } catch { continue }
    foreach ($m in $items) {
        if ($m.Class -ne 43) { continue }
        "{0}|{1}|{2}" -f $m.ReceivedTime.ToString("yyyy-MM-dd"), $m.SenderName, $m.Subject
    }
}

