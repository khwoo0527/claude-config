param([string]$Dll, [string]$Type, [string]$Method, [string]$Cases)
$ErrorActionPreference = 'Stop'
$inv = [Globalization.CultureInfo]::InvariantCulture

function Fail-Setup([string]$msg) { Write-Output "[rule-table-test] 준비 실패: $msg"; exit 3 }
# 처리하지 못한 오류가 종료코드 1(실패 있음)과 섞이지 않게 한다.
trap { Fail-Setup ("처리 안 된 오류: " + $_.Exception.Message) }

if ($args.Count) { Fail-Setup ("알 수 없는 인자: " + ($args -join ' ')) }
foreach ($n in 'Dll', 'Type', 'Method', 'Cases') {
    if (-not (Get-Variable $n -ValueOnly)) { Fail-Setup "-$n 필요" }
}
if (-not (Test-Path -LiteralPath $Dll)) { Fail-Setup "DLL 없음: $Dll" }
if (-not (Test-Path -LiteralPath $Cases)) { Fail-Setup "케이스 파일 없음: $Cases" }

try {
    $asm = [Reflection.Assembly]::LoadFrom((Resolve-Path -LiteralPath $Dll).Path)
} catch {
    $e = $_.Exception
    while ($e.InnerException) { $e = $e.InnerException }
    if ($e -is [BadImageFormatException]) {
        Fail-Setup "DLL 을 읽을 수 없음 - .NET DLL 이 아니거나 비트 수 불일치(현재 $([IntPtr]::Size * 8)bit). x86 DLL 이면 $env:WINDIR\SysWOW64\WindowsPowerShell\v1.0\powershell.exe 로 다시 실행"
    }
    Fail-Setup $e.Message
}
$t = $asm.GetType($Type, $false)
if (-not $t) { Fail-Setup "형식 없음: $Type" }

$raw = [IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Cases).Path)
if ($raw.Length -ge 3 -and $raw[0] -eq 0xEF -and $raw[1] -eq 0xBB -and $raw[2] -eq 0xBF) { $text = [Text.Encoding]::UTF8.GetString($raw, 3, $raw.Length - 3) }
elseif ($raw.Length -ge 2 -and $raw[0] -eq 0xFF -and $raw[1] -eq 0xFE) { $text = [Text.Encoding]::Unicode.GetString($raw, 2, $raw.Length - 2) }
elseif ($raw.Length -ge 2 -and $raw[0] -eq 0xFE -and $raw[1] -eq 0xFF) { $text = [Text.Encoding]::BigEndianUnicode.GetString($raw, 2, $raw.Length - 2) }
else {
    try { $text = (New-Object Text.UTF8Encoding($false, $true)).GetString($raw) }
    catch { Fail-Setup "케이스 파일이 UTF-8 이 아님(CP949 등) - UTF-8 로 다시 저장" }
}

function Decode([string]$s) {
    if ($s -eq '<null>') { return $null }
    if ($s -eq '<empty>') { return '' }
    return $s
}

function Convert-Arg($v, [Type]$pt, [string]$where) {
    $base = [Nullable]::GetUnderlyingType($pt)
    if ($null -eq $v) {
        if ($pt.IsValueType -and -not $base) { Fail-Setup "$where : <null> 을 $($pt.Name) 에 넣을 수 없음" }
        return $null
    }
    if ($pt -eq [string]) { return $v }
    if ($base) { $pt = $base }
    if ($v -eq '') { Fail-Setup "$where : 빈 값을 $($pt.Name) 로 바꿀 수 없음" }
    try {
        if ($pt.IsEnum) { return [Enum]::Parse($pt, $v) }
        if ([IConvertible].IsAssignableFrom($pt)) { return [Convert]::ChangeType($v, $pt, $inv) }
        return [Management.Automation.LanguagePrimitives]::ConvertTo($v, $pt)
    } catch {
        Fail-Setup "$where : '$v' 를 $($pt.Name) 로 바꿀 수 없음"
    }
}

function Show($v) {
    if ($null -eq $v) { return '<null>' }
    if ($v -is [string]) { if ($v -eq '') { return '<empty>' } return $v }
    if ($v -is [DateTime]) { return $v.ToString('yyyy-MM-dd HH:mm:ss', $inv) }
    if ($v -is [Collections.IEnumerable]) { return '[' + ((@($v) | ForEach-Object { Show $_ }) -join ',') + ']' }
    if ($v -is [IFormattable]) { return $v.ToString($null, $inv) }
    return $v.ToString()
}

function Same([string]$expected, $value, [string]$shown) {
    if ($shown -ceq $expected) { return $true }
    # 시각이 0 인 DateTime 은 날짜만 적은 기대값도 받는다.
    if ($value -is [DateTime] -and $value.TimeOfDay -eq [TimeSpan]::Zero) { return ($value.ToString('yyyy-MM-dd', $inv) -ceq $expected) }
    return $false
}

$lines = $text -split "`r?`n" | Where-Object { $_.Trim() -and -not $_.StartsWith('##') }
$ran = 0; $failed = 0; $no = 0
foreach ($row in $lines) {
    $no++
    $cells = $row -split "`t"
    if ($cells.Count -lt 2) { Fail-Setup "케이스 $no : 열이 2개 미만(탭 구분 · 마지막 열이 기대값)" }
    $expected = $cells[$cells.Count - 1]
    $inputs = @($cells[0..($cells.Count - 2)])
    # public 을 먼저 찾고 없을 때만 internal·private 정적 메서드를 찾는다(같은 이름 public 이 있으면 결과가 전과 같다).
    $cands = @($t.GetMethods('Public, Static') | Where-Object { $_.Name -eq $Method -and $_.GetParameters().Count -eq $inputs.Count })
    if ($cands.Count -eq 0) { $cands = @($t.GetMethods('NonPublic, Static') | Where-Object { $_.Name -eq $Method -and $_.GetParameters().Count -eq $inputs.Count }) }
    if ($cands.Count -eq 0) { Fail-Setup "static $Method (public·internal·private · 인자 $($inputs.Count)개) 없음" }
    if ($cands.Count -gt 1) { Fail-Setup "$Method 인자 $($inputs.Count)개 오버로드가 여럿 - 구분 불가" }
    $pars = $cands[0].GetParameters()

    $argv = New-Object object[] $inputs.Count
    for ($i = 0; $i -lt $inputs.Count; $i++) {
        $argv[$i] = Convert-Arg (Decode $inputs[$i]) $pars[$i].ParameterType "케이스 $no 인자 $($i + 1)"
    }

    $value = $null; $thrown = $null
    try {
        $value = $cands[0].Invoke($null, $argv)
    } catch {
        $e = $_.Exception
        while (($e -is [Management.Automation.MethodInvocationException] -or $e -is [Reflection.TargetInvocationException]) -and $e.InnerException) { $e = $e.InnerException }
        if ($e -is [TypeInitializationException]) { Fail-Setup "$Type 정적 생성자 실패: $($e.InnerException.Message)" }
        $thrown = $e
    }

    if ($thrown) {
        $actual = "<throws:$($thrown.GetType().Name)>"
        if ($expected -eq '<throws>') { $ok = $true }
        elseif ($expected -match '^<throws:(.+)>$') { $ok = ($Matches[1] -eq $thrown.GetType().Name -or $Matches[1] -eq $thrown.GetType().FullName) }
        else { $ok = $false }
    } else {
        $actual = Show $value
        $ok = Same $expected $value $actual
    }

    $ran++
    if (-not $ok) { $failed++ }
    Write-Output ("{0} #{1} 입력[{2}] 기대[{3}] 실제[{4}]" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $no, ($inputs -join ' | '), $expected, $actual)
}

if ($ran -eq 0) { Write-Output "[rule-table-test] 실행 0건 - 통과가 아니라 미검사"; exit 2 }
Write-Output "[rule-table-test] $Type.$Method : 실행 $ran / 통과 $($ran - $failed) / 실패 $failed"
if ($failed -gt 0) { exit 1 }
exit 0
