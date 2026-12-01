param(
    [string]$LogDir,
    [string]$DonePattern,
    [string]$FailPattern,
    [string]$ProcessName,
    [string]$Filter = '*.txt',
    [double]$TimeoutMin = 360,
    [double]$StallMin = 30,
    [double]$IntervalSec = 30,
    [double]$ProcessGraceSec = 60
)
$ErrorActionPreference = 'Stop'
$sw = [Diagnostics.Stopwatch]::StartNew()
$script:total = 0

function Finish([int]$code, [string]$msg) {
    Write-Output ("[wait-log] {0} (경과 {1:n1}분 / 새 줄 {2})" -f $msg, $sw.Elapsed.TotalMinutes, $script:total)
    exit $code
}
# 처리하지 못한 오류가 표에 없는 종료코드(1 · -1)로 끝나지 않게 한다.
trap { Finish 5 ("준비 실패: 처리 안 된 오류 - " + $_.Exception.Message) }

if ($args.Count) { Finish 5 ("준비 실패: 알 수 없는 인자 " + ($args -join ' ')) }
if (-not $LogDir) { Finish 5 "준비 실패: -LogDir 필요" }
if (-not $DonePattern) { Finish 5 "준비 실패: -DonePattern 필요" }
foreach ($p in @($DonePattern, $FailPattern)) {
    if (-not $p) { continue }
    try { [void][regex]::new($p) } catch { Finish 5 "준비 실패: 정규식 오류 '$p' - $($_.Exception.Message)" }
}
if ($TimeoutMin -le 0 -or $IntervalSec -le 0) { Finish 5 "준비 실패: -TimeoutMin · -IntervalSec 는 0 보다 커야 함" }

$utf8 = New-Object Text.UTF8Encoding($false)

function Get-LogFiles {
    if (-not (Test-Path -LiteralPath $LogDir)) { return @() }
    # -Filter 는 '*.txt' 로 '*.txtold' 까지 잡으므로 -like 로 한 번 더 거른다.
    @(Get-ChildItem -LiteralPath $LogDir -Filter $Filter -File | Where-Object { $_.Name -like $Filter } | Sort-Object Name)
}

function Open-Shared([string]$path) { [IO.File]::Open($path, 'Open', 'Read', 'ReadWrite, Delete') }

# 기준선은 마지막 줄바꿈 바로 뒤다. 날짜별 누적 로그에 남은 앞 회차 신호에는 속지 않고 시작 순간 쓰이던 줄은 놓치지 않는다.
function Get-LineStart([string]$path) {
    $fs = Open-Shared $path
    try {
        $pos = $fs.Length
        $buf = New-Object byte[] 65536
        while ($pos -gt 0) {
            $len = [int][Math]::Min($buf.Length, $pos)
            $pos -= $len
            $fs.Position = $pos
            [void]$fs.Read($buf, 0, $len)
            $i = [Array]::LastIndexOf($buf, [byte]10, $len - 1)
            if ($i -ge 0) { return $pos + $i + 1 }
        }
        return 0L
    } finally { $fs.Close() }
}

$offset = @{}
foreach ($f in Get-LogFiles) { $offset[$f.FullName] = Get-LineStart $f.FullName }

function Read-NewLines {
    $out = New-Object 'Collections.Generic.List[string]'
    foreach ($f in Get-LogFiles) {
        $from = 0L
        if ($offset.ContainsKey($f.FullName)) { $from = [long]$offset[$f.FullName] }
        $fs = Open-Shared $f.FullName
        try {
            if ($fs.Length -lt $from) { $from = 0L }
            if ($fs.Length -eq $from) { continue }
            $fs.Position = $from
            $buf = New-Object byte[] ($fs.Length - $from)
            $n = $fs.Read($buf, 0, $buf.Length)
        } finally { $fs.Close() }
        if ($n -le 0) { continue }
        # 쓰는 도중인 마지막 줄은 줄바꿈이 올 때까지 미룬다.
        $last = [Array]::LastIndexOf($buf, [byte]10, $n - 1)
        if ($last -lt 0) { continue }
        $offset[$f.FullName] = $from + $last + 1
        foreach ($line in ($utf8.GetString($buf, 0, $last + 1) -split "`r?`n")) {
            if ($line.Trim()) { $out.Add($line) }
        }
    }
    return , $out
}

function Short([string]$s) { if ($s.Length -gt 300) { $s.Substring(0, 300) + '...' } else { $s } }

function Scan($lines) {
    $script:total += $lines.Count
    foreach ($l in $lines) {
        if ($l -match $DonePattern) { Finish 0 ("완료 신호: " + (Short $l)) }
        if ($FailPattern -and $l -match $FailPattern) { Finish 2 ("실패 신호: " + (Short $l)) }
    }
}

$lastGrowth = $sw.Elapsed
$stallReported = $false
$seen = $false
while ($true) {
    $lines = Read-NewLines
    if ($lines.Count -gt 0) { $lastGrowth = $sw.Elapsed; $stallReported = $false }
    Scan $lines

    if ($ProcessName) {
        if (Get-Process -Name $ProcessName -ErrorAction SilentlyContinue) {
            $seen = $true
        } elseif ($seen -or $sw.Elapsed.TotalSeconds -ge $ProcessGraceSec) {
            Start-Sleep -Seconds 2
            Scan (Read-NewLines)
            Finish 3 "프로세스 '$ProcessName' 없음 - 완료·실패 신호 없이 종료"
        }
    }

    if ($sw.Elapsed.TotalMinutes -ge $TimeoutMin) { Finish 4 "제한 시간 $TimeoutMin 분 초과 - 조건 미충족" }

    if ($StallMin -gt 0 -and -not $stallReported -and ($sw.Elapsed - $lastGrowth).TotalMinutes -ge $StallMin) {
        Write-Output ("[wait-log] 정체 의심: {0}분 동안 새 로그 줄 없음 (대기는 계속)" -f $StallMin)
        $stallReported = $true
    }
    Start-Sleep -Milliseconds ([int]($IntervalSec * 1000))
}
