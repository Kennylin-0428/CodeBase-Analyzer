# attendance-helper.ps1
# 從 Windows 事件檢視器撈指定日期的出勤佐證事件，輸出 CSV（UTF-8 BOM）與 JSON 摘要。
# 用法：powershell -ExecutionPolicy Bypass -File attendance-helper.ps1 -Date 2026-07-09 -ShiftStart 08:30 -ShiftEnd 17:30

param(
    [Parameter(Mandatory = $true)][string]$Date,
    [string]$ShiftStart = '08:30',
    [string]$ShiftEnd = '17:30',
    [string]$OutDir = 'D:\attendance',
    [int]$MaxPerWindow = 15,
    [int]$WindowMinutes = 90
)

$ErrorActionPreference = 'Stop'

function Out-ErrorJson([string]$msg) {
    @{ error = $msg } | ConvertTo-Json
    exit 0
}

try { $day = ([datetime]$Date).Date } catch { Out-ErrorJson "無法解析日期：$Date（請用 yyyy-MM-dd）" }
try { $tsS = [timespan]$ShiftStart; $tsE = [timespan]$ShiftEnd } catch { Out-ErrorJson "無法解析班別時間：$ShiftStart / $ShiftEnd（請用 HH:mm）" }
if ($day -gt (Get-Date).Date) { Out-ErrorJson "日期 $Date 在未來，沒有事件可查" }

$d0 = $day
$d1 = $day.AddDays(1)
$shiftStartDt = $d0.Add($tsS)
$shiftEndDt = $d0.Add($tsE)
$mFrom = $shiftStartDt.AddMinutes(-$WindowMinutes); $mTo = $shiftStartDt.AddMinutes($WindowMinutes)
$eFrom = $shiftEndDt.AddMinutes(-$WindowMinutes);   $eTo = $shiftEndDt.AddMinutes($WindowMinutes)

function Try-Query([hashtable]$filter) {
    try { @(Get-WinEvent -FilterHashtable $filter -ErrorAction Stop) } catch { @() }
}

function Get-EvLabel($e) {
    $p = $e.ProviderName; $id = $e.Id
    if ($p -eq 'Microsoft-Windows-Kernel-General' -and $id -eq 12) { return '開機（OS啟動）' }
    if ($p -eq 'Microsoft-Windows-Kernel-General' -and $id -eq 13) { return '關機（OS關閉）' }
    if ($p -eq 'EventLog' -and $id -eq 6005) { return '開機（事件服務啟動）' }
    if ($p -eq 'EventLog' -and $id -eq 6006) { return '關機（事件服務停止）' }
    if ($p -eq 'EventLog' -and $id -eq 6008) { return '非預期關機' }
    if ($p -eq 'Microsoft-Windows-Kernel-Power' -and $id -eq 42) { return '進入睡眠' }
    if ($p -eq 'Microsoft-Windows-Kernel-Power' -and $id -eq 506) { return '進入待命' }
    if ($p -eq 'Microsoft-Windows-Kernel-Power' -and $id -eq 507) { return '喚醒（結束待命）' }
    if ($p -eq 'Microsoft-Windows-Power-Troubleshooter' -and $id -eq 1) { return '喚醒（低電源回復）' }
    if ($p -eq 'User32' -and $id -eq 1074) { return '使用者起始關機/重啟' }
    if ($p -eq 'Microsoft-Windows-Winlogon' -and $id -eq 7001) { return '使用者登入' }
    if ($p -eq 'Microsoft-Windows-Winlogon' -and $id -eq 7002) { return '使用者登出' }
    if ($p -eq 'Microsoft-Windows-IsolatedUserMode' -and $id -eq 1) { return 'Windows Hello 登入/解鎖' }
    if ($p -eq 'Microsoft-Windows-Security-Auditing') {
        switch ($id) {
            4624 { return '登入(Security)' }
            4634 { return '登出(Security)' }
            4647 { return '使用者起始登出(Security)' }
            4800 { return '工作站鎖定' }
            4801 { return '工作站解鎖' }
        }
    }
    return ''
}

function Get-EvBrief($e) {
    if ($null -eq $e) { return $null }
    @{
        time   = $e.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')
        id     = $e.Id
        source = $e.ProviderName
        label  = (Get-EvLabel $e)
    }
}

# --- 關鍵事件：掃整天 ---
$key = @()
$key += Try-Query @{LogName='System'; StartTime=$d0; EndTime=$d1; ProviderName='Microsoft-Windows-Kernel-General'; Id=12,13}
$key += Try-Query @{LogName='System'; StartTime=$d0; EndTime=$d1; ProviderName='EventLog'; Id=6005,6006,6008}
$key += Try-Query @{LogName='System'; StartTime=$d0; EndTime=$d1; ProviderName='Microsoft-Windows-Kernel-Power'; Id=42,506,507}
$key += Try-Query @{LogName='System'; StartTime=$d0; EndTime=$d1; ProviderName='Microsoft-Windows-Power-Troubleshooter'; Id=1}
$key += Try-Query @{LogName='System'; StartTime=$d0; EndTime=$d1; ProviderName='User32'; Id=1074}
$key += Try-Query @{LogName='System'; StartTime=$d0; EndTime=$d1; ProviderName='Microsoft-Windows-Winlogon'; Id=7001,7002}
$key += @(Try-Query @{LogName='System'; StartTime=$d0; EndTime=$d1; ProviderName='Microsoft-Windows-IsolatedUserMode'; Id=1}) |
    Where-Object { $_.Message -match 'NgcIso' }
$key = @($key | Sort-Object TimeCreated)

# --- 上班/下班時段窗：System 優先，不足補 Application ---
$mSys = @(@(Try-Query @{LogName='System'; StartTime=$mFrom; EndTime=$mTo}) | Sort-Object TimeCreated | Select-Object -First $MaxPerWindow)
$mApp = @()
if ($mSys.Count -lt $MaxPerWindow) {
    $mApp = @(@(Try-Query @{LogName='Application'; StartTime=$mFrom; EndTime=$mTo}) | Sort-Object TimeCreated | Select-Object -First ($MaxPerWindow - $mSys.Count))
}
$morning = @($mSys + $mApp | Sort-Object TimeCreated)

$eSys = @(@(Try-Query @{LogName='System'; StartTime=$eFrom; EndTime=$eTo}) | Sort-Object TimeCreated | Select-Object -Last $MaxPerWindow)
$eApp = @()
if ($eSys.Count -lt $MaxPerWindow) {
    $eApp = @(@(Try-Query @{LogName='Application'; StartTime=$eFrom; EndTime=$eTo}) | Sort-Object TimeCreated | Select-Object -Last ($MaxPerWindow - $eSys.Count))
}
$evening = @($eSys + $eApp | Sort-Object TimeCreated)

# --- Security 記錄檔（需系統管理員）---
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$sec = @()
if ($isAdmin) {
    foreach ($w in @(,@($mFrom, $mTo)) + @(,@($eFrom, $eTo))) {
        $sec += @(Try-Query @{LogName='Security'; StartTime=$w[0]; EndTime=$w[1]; Id=4624,4634,4647,4800,4801}) |
            Where-Object { $_.Id -ne 4624 -or $_.Message -match '(登入類型|Logon Type):\s+(2|7|10|11)\b' }
    }
    $sec = @($sec | Sort-Object TimeCreated)
}

# --- 合併去重、輸出 CSV ---
$tagged = @()
foreach ($e in $key)     { $tagged += [pscustomobject]@{ Ev = $e; Kind = '關鍵事件' } }
foreach ($e in $sec)     { $tagged += [pscustomobject]@{ Ev = $e; Kind = 'Security' } }
foreach ($e in $morning) { $tagged += [pscustomobject]@{ Ev = $e; Kind = '上班時段' } }
foreach ($e in $evening) { $tagged += [pscustomobject]@{ Ev = $e; Kind = '下班時段' } }

$seen = @{}
$rows = foreach ($t in ($tagged | Sort-Object { $_.Ev.TimeCreated })) {
    $k = "$($t.Ev.LogName)|$($t.Ev.RecordId)"
    if ($seen.ContainsKey($k)) { continue }
    $seen[$k] = $true
    $msg = ''
    if ($t.Ev.Message) { $msg = (($t.Ev.Message -split "`n")[0]).Trim() }
    [pscustomobject]@{
        '時間'   = $t.Ev.TimeCreated.ToString('yyyy/MM/dd HH:mm:ss')
        '記錄檔' = $t.Ev.LogName
        '事件ID' = $t.Ev.Id
        '來源'   = $t.Ev.ProviderName
        '事件'   = (Get-EvLabel $t.Ev)
        '類型'   = $t.Kind
        '說明'   = $msg
    }
}
$rows = @($rows)

if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Force -Path $OutDir | Out-Null }
$csvPath = Join-Path $OutDir ("出勤證明_{0}_事件檢視器紀錄.csv" -f $d0.ToString('yyyy-MM-dd'))
$rows | Export-Csv -Path $csvPath -NoTypeInformation -Encoding UTF8

# --- JSON 摘要 ---
$firstEvent = $key | Select-Object -First 1
$lastEvent = $key | Select-Object -Last 1
$firstLogin = $key | Where-Object { $_.ProviderName -eq 'Microsoft-Windows-Winlogon' -and $_.Id -eq 7001 } | Select-Object -First 1
$hello = @($key | Where-Object { $_.ProviderName -eq 'Microsoft-Windows-IsolatedUserMode' } | ForEach-Object { $_.TimeCreated.ToString('HH:mm:ss') })
$endCandidates = @($key |
    Where-Object { $_.TimeCreated -ge $eFrom -and $_.Id -in 42, 13, 1074, 6006, 7002, 506 } |
    ForEach-Object { Get-EvBrief $_ })

$warnings = @()
if (-not $isAdmin) { $warnings += 'Security 記錄檔需系統管理員權限，本次未包含 4624/4634 正式登入登出事件' }
if ($morning.Count -eq 0) { $warnings += '上班時段窗內沒有任何事件（電腦當時可能未開機/未使用）' }
if ($evening.Count -eq 0) { $warnings += '下班時段窗內沒有任何事件（電腦當時可能已關機/睡眠）' }
if ($key.Count -eq 0) { $warnings += '整天沒有關鍵事件——紀錄可能已被循環覆寫，或當天未使用這台電腦' }

[ordered]@{
    error          = $null
    date           = $d0.ToString('yyyy-MM-dd')
    shift          = "$ShiftStart~$ShiftEnd"
    windows        = @{
        morning = "{0:HH:mm}~{1:HH:mm}" -f $mFrom, $mTo
        evening = "{0:HH:mm}~{1:HH:mm}" -f $eFrom, $eTo
    }
    csv            = $csvPath
    is_admin       = $isAdmin
    counts         = @{
        key = $key.Count; morning = $morning.Count; evening = $evening.Count
        security = $sec.Count; total_csv = $rows.Count
    }
    first_event    = Get-EvBrief $firstEvent
    first_login    = Get-EvBrief $firstLogin
    hello_unlocks  = $hello
    last_event     = Get-EvBrief $lastEvent
    end_candidates = $endCandidates
    warnings       = $warnings
} | ConvertTo-Json -Depth 5
