<#
.SYNOPSIS
  새 검사가 과거 실수를 실제로 잡는지 임시 worktree 에서 증명한다. 원본 작업 트리는 건드리지 않는다.

.DESCRIPTION
  1) 원본 저장소의 HEAD 로 임시 worktree 를 만든다.
  2) 기준선 = HEAD + 원본의 커밋 안 된 변경(추적 파일 diff + 미추적 파일) + -Overlay 폴더(검사 초안).
  3) 기준선에서 검사를 돌린다. 통과(종료코드 0)해야 한다.
  4) -Mistake 마다 기준선으로 되돌린 뒤 실수를 되살리고 검사를 돌린다. 실패(0 이 아님)해야 한다.
  5) worktree 를 지운다(-Keep 이면 남긴다).

  -Mistake 형식(여러 개는 쉼표로):
    commit:<커밋>   그 커밋이 넣은 변경을 다시 적용한다(실수를 넣은 커밋)
    revert:<커밋>   그 커밋의 변경을 거꾸로 적용한다(실수를 고친 커밋을 무른다)
    patch:<파일>    패치 파일을 적용한다(손으로 만든 재현 패치)

  종료코드: 0 전부 증명 · 1 하나 이상 미증명(검사가 실수를 못 잡음) · 2 판정 불가(인자 오류 · 기준선 실패 · 되살리기 실패 · 다른 이유로 실패)

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File prove_check.ps1 -Repo C:\work\app -Check "powershell -NoProfile -File tools\check_encoding.ps1" -Mistake "commit:1a2b3c4,revert:5d6e7f8" -Overlay C:\scratch\draft -Expect "check_encoding"
#>
param(
    [string]$Check,
    [string[]]$Mistake,
    [string]$Repo = (Get-Location).Path,
    [string]$Overlay,
    [string]$Expect,
    [switch]$HeadOnly,
    [string]$WorkDir,
    [switch]$Keep,
    [int]$Tail = 15,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Unknown
)

$ErrorActionPreference = 'Continue'
# 처리 안 된 종료 오류(.NET 메서드 예외 등)가 -File 기본 처리로 종료 1(= 미증명)로 섞이지 않게 판정 불가(2)로 보낸다.
trap {
    Write-Output "판정 불가: 처리 안 된 오류: $($_.Exception.Message)"
    if (Get-Command Remove-WorkTree -ErrorAction SilentlyContinue) { Remove-WorkTree }
    exit 2
}
[Console]::OutputEncoding = [Text.Encoding]::UTF8

# -File 로 부르면 배열 인자가 문자열 하나로 들어온다. 쉼표로 다시 나눈다.
$Mistake = @($Mistake | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })

function Invoke-Git {
    param([string]$Dir, [string[]]$GitArgs)
    $out = & git -C $Dir @GitArgs 2>&1 | ForEach-Object { "$_" } | Out-String
    [pscustomobject]@{ Code = $LASTEXITCODE; Out = $out.TrimEnd() }
}

function Get-Tail {
    param([string]$Text, [int]$N)
    $lines = $Text -split "`r?`n"
    if ($lines.Count -le $N) { return ($lines -join "`n") }
    return ($lines[($lines.Count - $N)..($lines.Count - 1)] -join "`n")
}

function Stop-Prove {
    param([string]$Message)
    Write-Output "판정 불가: $Message"
    Remove-WorkTree
    exit 2
}

$script:wt = $null
$script:root = $null
$script:tmpFiles = New-Object System.Collections.Generic.List[string]

function Remove-WorkTree {
    foreach ($f in $script:tmpFiles) { if (Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f -Force } }
    if ($script:wt -and -not $Keep) {
        $null = Invoke-Git $script:root @('worktree', 'remove', '--force', $script:wt)
        $null = Invoke-Git $script:root @('worktree', 'prune')
        if (Test-Path -LiteralPath $script:wt) { Remove-Item -LiteralPath $script:wt -Recurse -Force }
    }
    elseif ($script:wt) { Write-Output "worktree 남김: $script:wt (다 보면 git -C `"$script:root`" worktree remove --force `"$script:wt`")" }
}

function New-TempFile {
    param([string]$Suffix)
    $p = Join-Path ([IO.Path]::GetTempPath()) ("prove_check_" + [guid]::NewGuid().ToString('N').Substring(0, 8) + $Suffix)
    $script:tmpFiles.Add($p)
    return $p
}

# ---- 인자 확인 ----
# 필수 인자 누락 · 모르는 인자를 PowerShell 기본 처리에 맡기면 종료 1(= 미증명)로 끝나 판정 불가와 섞인다.
if ($Unknown) { Write-Output "판정 불가: 모르는 인자: $($Unknown -join ' ')"; exit 2 }
if (-not $Check) { Write-Output "판정 불가: -Check 가 없다"; exit 2 }
if (-not $Mistake) { Write-Output "판정 불가: -Mistake 가 없다"; exit 2 }

# 경로 인자는 시작할 때 PowerShell 현재 위치 기준 절대 경로로 확정한다.
# 상대 경로를 그대로 두면 git(-C 저장소 기준)과 PowerShell(현재 위치 기준)이 다른 폴더를 보고, 다른 저장소에 reset 이 돈 적이 있다.
function Get-AbsPath([string]$p) { $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($p) }
$Repo = Get-AbsPath $Repo
if ($Overlay) { $Overlay = Get-AbsPath $Overlay }
if ($WorkDir) { $WorkDir = Get-AbsPath $WorkDir }
$Mistake = @($Mistake | ForEach-Object { if ($_ -match '^patch:(.+)$') { 'patch:' + (Get-AbsPath $Matches[1]) } else { $_ } })

$r = Invoke-Git $Repo @('rev-parse', '--show-toplevel')
if ($r.Code -ne 0) { Write-Output "판정 불가: git 저장소가 아니다: $Repo"; exit 2 }
$script:root = ($r.Out -split "`r?`n")[-1].Trim()
if ($Overlay -and -not (Test-Path -LiteralPath $Overlay -PathType Container)) { Write-Output "판정 불가: -Overlay 폴더가 없다: $Overlay"; exit 2 }
foreach ($m in $Mistake) {
    if ($m -notmatch '^(commit|revert|patch):.+') { Write-Output "판정 불가: -Mistake 형식이 아니다: $m (commit:/revert:/patch: 로 시작)"; exit 2 }
    if ($m -match '^patch:(.+)$' -and -not (Test-Path -LiteralPath $Matches[1] -PathType Leaf)) { Write-Output "판정 불가: 패치 파일이 없다: $($Matches[1])"; exit 2 }
}
if (-not $WorkDir) { $WorkDir = Join-Path ([IO.Path]::GetTempPath()) ("prove_check_wt_" + [guid]::NewGuid().ToString('N').Substring(0, 8)) }
if ((Test-Path -LiteralPath $WorkDir) -and (Get-ChildItem -LiteralPath $WorkDir -Force | Select-Object -First 1)) { Write-Output "판정 불가: -WorkDir 가 비어 있지 않다: $WorkDir"; exit 2 }

# ---- 원본의 커밋 안 된 변경을 파일로 떠 둔다(파이프를 거치면 인코딩·줄끝이 바뀌므로 --output 으로) ----
$localPatch = $null
$untracked = @()
if (-not $HeadOnly) {
    $localPatch = New-TempFile '.patch'
    $d = Invoke-Git $script:root @('diff', 'HEAD', '--binary', "--output=$localPatch")
    if ($d.Code -ne 0) { Write-Output "판정 불가: 원본 diff 실패`n$($d.Out)"; exit 2 }
    if ((Get-Item -LiteralPath $localPatch).Length -eq 0) { $localPatch = $null }
    $u = Invoke-Git $script:root @('-c', 'core.quotepath=false', 'ls-files', '--others', '--exclude-standard')
    $untracked = @($u.Out -split "`r?`n" | Where-Object { $_ })
}

# ---- worktree ----
$a = Invoke-Git $script:root @('worktree', 'add', '--detach', $WorkDir, 'HEAD')
if ($a.Code -ne 0) { Write-Output "판정 불가: worktree 생성 실패`n$($a.Out)"; exit 2 }
$script:wt = $WorkDir
# 이 뒤의 reset --hard · clean 은 $script:wt 에서 돈다 — 그 폴더가 정말 대상 저장소의 새 worktree 인지 확인한다
#   PowerShell 쪽: $WorkDir\.git 이 파일이고 그 gitdir 이 대상 저장소의 worktrees 아래를 가리킨다
#   git 쪽: git -C $WorkDir 가 보는 git-dir 이 그 gitdir 과 같고 공통 git 폴더가 대상 저장소와 같다
$norm = { param($x) (($x -split "`r?`n")[-1].Trim() -replace '/', '\').TrimEnd('\') }
$gd = Invoke-Git $script:wt @('rev-parse', '--path-format=absolute', '--git-dir')
$cd1 = Invoke-Git $script:wt @('rev-parse', '--path-format=absolute', '--git-common-dir')
$cd2 = Invoke-Git $script:root @('rev-parse', '--path-format=absolute', '--git-common-dir')
$dotGit = Join-Path $script:wt '.git'
$fileDir = if (Test-Path -LiteralPath $dotGit -PathType Leaf) { ([IO.File]::ReadAllText($dotGit) -replace '^\s*gitdir:\s*', '').Trim() } else { '' }
$same = { param($x, $y) [string]::Equals($x, $y, [StringComparison]::OrdinalIgnoreCase) }
if ($gd.Code -ne 0 -or $cd1.Code -ne 0 -or $cd2.Code -ne 0 -or -not $fileDir -or
    -not (& $same (& $norm $cd1.Out) (& $norm $cd2.Out)) -or
    -not (& $same (& $norm $gd.Out) (& $norm $fileDir)) -or
    -not (& $norm $fileDir).StartsWith((& $norm $cd2.Out) + '\worktrees\', [StringComparison]::OrdinalIgnoreCase)) {
    $script:wt = $null  # 확인 못 한 폴더에는 아무것도 하지 않는다(지우기 포함)
    $null = Invoke-Git $script:root @('worktree', 'remove', '--force', $WorkDir)
    $null = Invoke-Git $script:root @('worktree', 'prune')
    Write-Output "판정 불가: -WorkDir 가 대상 저장소의 새 worktree 로 확인되지 않는다: $WorkDir"
    exit 2
}

function Set-Baseline {
    $null = Invoke-Git $script:wt @('reset', '--hard', '-q', 'HEAD')
    $null = Invoke-Git $script:wt @('clean', '-fdxq')
    if ($localPatch) {
        $p = Invoke-Git $script:wt @('apply', '--whitespace=nowarn', $localPatch)
        if ($p.Code -ne 0) { Stop-Prove "원본의 커밋 안 된 변경을 옮기지 못했다`n$($p.Out)" }
    }
    foreach ($f in $untracked) {
        $src = Join-Path $script:root $f
        $dst = Join-Path $script:wt $f
        $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst)
        Copy-Item -LiteralPath $src -Destination $dst -Force
    }
    if ($Overlay) { Copy-Item -Path (Join-Path $Overlay '*') -Destination $script:wt -Recurse -Force }
    $null = Invoke-Git $script:wt @('add', '-A')
    return (Invoke-Git $script:wt @('write-tree')).Out.Trim()
}

function Invoke-CheckCommand {
    $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($Check))
    Push-Location -LiteralPath $script:wt
    # 검사 안의 python 이 콘솔 코드 페이지(CP949)로 찍어 한글 -Expect 가 어긋나지 않게 UTF-8 로 내게 한다
    $oldIo, $oldUtf8 = $env:PYTHONIOENCODING, $env:PYTHONUTF8
    $env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONUTF8 = '1'
    try { $o = & powershell.exe -NoProfile -ExecutionPolicy Bypass -EncodedCommand $enc 2>&1 | ForEach-Object { "$_" } | Out-String; $c = $LASTEXITCODE }
    finally { Pop-Location; $env:PYTHONIOENCODING, $env:PYTHONUTF8 = $oldIo, $oldUtf8 }
    [pscustomobject]@{ Code = $c; Out = $o.TrimEnd() }
}

# ---- 기준선 ----
$baseTree = Set-Baseline
$b = Invoke-CheckCommand
Write-Output "기준선: 종료코드 $($b.Code) (통과해야 한다)"
if ($b.Code -ne 0) {
    Write-Output (Get-Tail $b.Out $Tail)
    Stop-Prove "기준선에서 검사가 이미 실패한다. 기존 위반이 있으면 새로 늘어날 때만 실패하게(래칫) 바꾸거나 의존 파일이 worktree 에 없는지 본다"
}

# ---- 실수마다 ----
$results = @()
foreach ($m in $Mistake) {
    $null = Set-Baseline
    $kind, $target = $m -split ':', 2
    $patch = $null
    $reverse = $false
    switch ($kind) {
        'patch' { $patch = (Resolve-Path -LiteralPath $target).Path }
        default {
            $patch = New-TempFile '.patch'
            $g = Invoke-Git $script:root @('diff', '--binary', "--output=$patch", "$target^", $target)
            if ($g.Code -ne 0) { $results += [pscustomobject]@{ Mistake = $m; Verdict = '판정 불가'; Code = '-'; Note = "커밋 diff 실패: $($g.Out)" }; continue }
            $reverse = ($kind -eq 'revert')
        }
    }
    $applyArgs = @('apply', '--whitespace=nowarn')
    if ($reverse) { $applyArgs += '-R' }
    $p = Invoke-Git $script:wt ($applyArgs + @($patch))
    if ($p.Code -ne 0) {
        $null = Set-Baseline
        $p = Invoke-Git $script:wt ($applyArgs + @('--3way', $patch))
    }
    if ($p.Code -ne 0) { $results += [pscustomobject]@{ Mistake = $m; Verdict = '판정 불가'; Code = '-'; Note = "되살리기 실패(지금 코드와 맞지 않음 · 재현 패치를 손으로 만든다): $((Get-Tail $p.Out 2) -replace '\s*\r?\n\s*', ' / ')" }; continue }
    $null = Invoke-Git $script:wt @('add', '-A')
    $tree = (Invoke-Git $script:wt @('write-tree')).Out.Trim()
    if ($tree -eq $baseTree) { $results += [pscustomobject]@{ Mistake = $m; Verdict = '판정 불가'; Code = '-'; Note = '되살렸지만 기준선과 달라진 것이 없다' }; continue }

    $c = Invoke-CheckCommand
    if ($c.Code -eq 0) { $v = '미증명'; $note = '검사가 통과했다 = 실수를 못 잡는다' }
    elseif ($Expect -and ($c.Out -notmatch $Expect)) { $v = '판정 불가'; $note = "실패했지만 출력에 -Expect '$Expect' 가 없다(다른 이유로 실패했을 수 있다)" }
    else { $v = '증명됨'; $note = '실패했다' }
    $results += [pscustomobject]@{ Mistake = $m; Verdict = $v; Code = $c.Code; Note = $note }
    Write-Output "---- $m : $v (종료코드 $($c.Code)) · 검사 출력 끝 $Tail 줄"
    Write-Output (Get-Tail $c.Out $Tail)
}

Remove-WorkTree

Write-Output ''
Write-Output '| 되살린 실수 | 판정 | 종료코드 | 메모 |'
Write-Output '|---|---|---|---|'
foreach ($x in $results) { Write-Output "| $($x.Mistake) | $($x.Verdict) | $($x.Code) | $($x.Note) |" }

if ($results | Where-Object { $_.Verdict -eq '판정 불가' }) { exit 2 }
if ($results | Where-Object { $_.Verdict -eq '미증명' }) { exit 1 }
exit 0
