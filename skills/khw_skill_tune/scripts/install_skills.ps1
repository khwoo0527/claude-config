<#
범용 개인 스킬(git 원본)을 개인 프로젝트의 skills 폴더로 복사한다. 기본은 미리보기이고 -Apply 를 줘야 복사한다.

사용:
  powershell -NoProfile -ExecutionPolicy Bypass -File install_skills.ps1 -Target <프로젝트>\.claude\skills
             [-Source <원본 skills 폴더>] [-Skills khw_a,khw_b] [-Apply] [-Force khw_a,khw_b]
기본:
  -Source  ~/.claude/skill-tune/state.json 의 source_skills(있고 폴더가 있으면) · 없으면 이 스크립트가 들어 있는 skills 폴더
  -Target  기본값 없음 · 꼭 준다. ~/.claude/skills 는 거부한다(그 폴더는 로컬 전용 벌이라 따로 관리한다)
규칙:
  - 원본에 없는 파일은 지우지 않는다(대상에만 있는 스킬과 파일을 지키려고). 목록만 보인다.
  - 설치 뒤 설치본에서 직접 고친 파일은 "충돌"로 보고 덮어쓰지 않는다. 지난 설치 때의 해시와 비교해 가른다.
    충돌이 하나라도 있는 스킬은 그 스킬 전체를 복사하지 않는다(다른 스킬은 복사한다).
    덮어써도 되면 그 스킬을 -Force 에 넣는다.
  - 처음 설치(기록 없음)인데 내용이 다른 파일도 충돌로 본다.
  - 바이트 그대로 복사한다(BOM · 줄끝 유지). __pycache__ 는 건너뛴다.
기록: ~/.claude/skill-tune/installed.json (설치 위치별 · 파일별 해시)
종료코드: 0 완료(충돌 없음) · 1 충돌이 남음 · 2 입력 오류
#>
param(
  [string]$Source = '',
  [string]$Target = '',
  [string]$Skills = '',
  [switch]$Apply,
  [string]$Force = ''
)
$ErrorActionPreference = 'Stop'
$tune = Join-Path $HOME '.claude\skill-tune'
$manifestFile = Join-Path $tune 'installed.json'

function Get-Hash([string]$p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash }
function Read-Json([string]$p) {
  if (-not (Test-Path -LiteralPath $p)) { return $null }
  $t = [IO.File]::ReadAllText($p)
  if (-not $t.Trim()) { return $null }
  return ($t | ConvertFrom-Json)
}
function Stop-Input([string]$m) { Write-Output "입력 오류: $m"; exit 2 }

# 실제로 가리키는 폴더를 운영체제에 묻는다(정션 · 심볼릭 링크 · 8.3 짧은 이름 · 대소문자 · 상대 경로를 모두 풀어 낸다).
# 문자열 비교로는 정션·짧은 이름 우회를 막지 못했다.
function Get-FinalDir([string]$p) {
  if (-not ('KhwFinalPath' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Text;
public static class KhwFinalPath {
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  static extern IntPtr CreateFileW(string name, uint access, uint share, IntPtr sa, uint disposition, uint flags, IntPtr template);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  static extern uint GetFinalPathNameByHandleW(IntPtr handle, StringBuilder buffer, uint size, uint flags);
  [DllImport("kernel32.dll", SetLastError = true)]
  static extern bool CloseHandle(IntPtr handle);
  public static string Get(string path) {
    // 0x80 FILE_READ_ATTRIBUTES · 7 공유 전부 · 3 OPEN_EXISTING · 0x02000000 FILE_FLAG_BACKUP_SEMANTICS(폴더를 열 때 필요)
    IntPtr h = CreateFileW(path, 0x80, 7, IntPtr.Zero, 3, 0x02000000, IntPtr.Zero);
    if (h == new IntPtr(-1)) throw new Win32Exception(Marshal.GetLastWin32Error());
    try {
      StringBuilder sb = new StringBuilder(1024);
      uint n = GetFinalPathNameByHandleW(h, sb, (uint)sb.Capacity, 0);
      if (n >= sb.Capacity) { sb = new StringBuilder((int)n + 1); n = GetFinalPathNameByHandleW(h, sb, (uint)sb.Capacity, 0); }
      if (n == 0 || n >= sb.Capacity) throw new Win32Exception(Marshal.GetLastWin32Error());
      return sb.ToString();
    } finally { CloseHandle(h); }
  }
}
'@
  }
  # CreateFileW 의 상대 경로는 PowerShell 현재 위치가 아니라 프로세스 현재 폴더 기준이라 먼저 절대 경로로 바꾼다
  $abs = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($p)
  return ([KhwFinalPath]::Get($abs)).TrimEnd('\', '/')
}
function Test-SameDir([string]$a, [string]$b) {
  # 반환: $true · $false · 오류 문자열(확인 실패 — 호출한 쪽이 거부한다)
  try { return [string]::Equals((Get-FinalDir $a), (Get-FinalDir $b), [StringComparison]::OrdinalIgnoreCase) }
  catch { return "$($_.Exception.Message)" }
}

if (-not $Target) { Stop-Input '-Target <프로젝트>\.claude\skills 를 준다(기본값 없음)' }
$sourceFrom = '-Source'
if (-not $Source) {
  # skill_scan.py 와 같은 기본값: state.json 의 source_skills 를 먼저 쓴다(설치본에서 불러도 설치본을 퍼뜨리지 않게).
  $state = $null
  try { $state = Read-Json (Join-Path $tune 'state.json') } catch { }
  if ($state -and $state.source_skills -and (Test-Path -LiteralPath $state.source_skills -PathType Container)) {
    $Source = $state.source_skills; $sourceFrom = 'state.json source_skills'
  } else {
    $Source = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent; $sourceFrom = '스크립트 폴더'
  }
}
if (-not (Test-Path -LiteralPath $Source -PathType Container)) { Stop-Input "원본 폴더 없음: $Source" }
if (-not (Test-Path -LiteralPath $Target -PathType Container)) { Stop-Input "설치 폴더 없음: $Target" }
$Source = (Resolve-Path $Source).Path.TrimEnd('\', '/')
$Target = (Resolve-Path $Target).Path.TrimEnd('\', '/')
$userSkills = Join-Path $HOME '.claude\skills'
if (Test-Path -LiteralPath $userSkills) {
  $same = Test-SameDir $Target $userSkills
  if ($same -is [string]) { Stop-Input "설치 폴더의 실제 경로를 확인하지 못했다($same) — 안전을 위해 진행하지 않는다" }
  if ($same) { Stop-Input "$Target 는 로컬 전용 벌(~/.claude/skills)을 가리킨다 — 이 스크립트로 덮어쓰지 않는다" }
}
$same = Test-SameDir $Source $Target
if ($same -is [string]) { Stop-Input "원본·설치 폴더의 실제 경로를 확인하지 못했다($same) — 안전을 위해 진행하지 않는다" }
if ($same) { Stop-Input '원본과 설치 위치가 같다' }

$all = @(Get-ChildItem -LiteralPath $Source -Directory | Where-Object { $_.Name -like 'khw_*' -and (Test-Path (Join-Path $_.FullName 'SKILL.md')) } | ForEach-Object Name)
$want = @($Skills -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if ($want.Count -gt 0) {
  $bad = @($want | Where-Object { $all -notcontains $_ })
  if ($bad.Count -gt 0) { Stop-Input "원본에 없는 스킬: $($bad -join ', ')" }
  $all = $want
}
$forceList = @($Force -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })

$manifest = @{}
$m = Read-Json $manifestFile
if ($m) { foreach ($p in $m.PSObject.Properties) { $inner = @{}; foreach ($q in $p.Value.PSObject.Properties) { $inner[$q.Name] = $q.Value }; $manifest[$p.Name] = $inner } }
if (-not $manifest.ContainsKey($Target)) { $manifest[$Target] = @{} }
$known = $manifest[$Target]

$rows = New-Object System.Collections.Generic.List[object]
foreach ($name in $all) {
  $sd = Join-Path $Source $name
  $td = Join-Path $Target $name
  $srcFiles = @(Get-ChildItem -LiteralPath $sd -Recurse -File | Where-Object { $_.FullName -notmatch '\\__pycache__\\' })
  $rels = @{}
  foreach ($f in $srcFiles) {
    $rel = $f.FullName.Substring($sd.Length + 1)
    $rels[$rel.ToLower()] = $true
    $key = "$name/" + ($rel -replace '\\', '/')
    $dst = Join-Path $td $rel
    $sh = Get-Hash $f.FullName
    if (-not (Test-Path -LiteralPath $dst)) { $act = '새 파일' }
    else {
      $th = Get-Hash $dst
      if ($th -eq $sh) { $act = '같음' }
      elseif ($forceList -contains $name) { $act = '덮어씀(-Force)' }
      elseif ($known.ContainsKey($key) -and $known[$key] -eq $th) { $act = '갱신' }
      else { $act = '충돌' }
    }
    $rows.Add([pscustomobject]@{ skill = $name; file = $rel; action = $act; src = $f.FullName; dst = $dst; hash = $sh; key = $key })
  }
  if (Test-Path -LiteralPath $td) {
    Get-ChildItem -LiteralPath $td -Recurse -File | Where-Object { $_.FullName -notmatch '\\__pycache__\\' } | ForEach-Object {
      $rel = $_.FullName.Substring($td.Length + 1)
      if (-not $rels.ContainsKey($rel.ToLower())) { $rows.Add([pscustomobject]@{ skill = $name; file = $rel; action = '로컬 전용(보존)'; src = ''; dst = $_.FullName; hash = ''; key = '' }) }
    }
  }
}

$mode = if ($Apply) { '적용' } else { '미리보기' }
Write-Output "스킬 설치 [$mode] 원본 $Source ($sourceFrom) → 설치 $Target · 스킬 $($all.Count)개"
$rows | Where-Object { $_.action -ne '같음' } | Sort-Object skill, action, file | ForEach-Object { "  {0,-18} {1,-14} {2}" -f $_.skill, $_.action, $_.file }
$summary = $rows | Group-Object action | ForEach-Object { "$($_.Name) $($_.Count)" }
Write-Output ("합계: " + ($summary -join ' · '))

$conflicts = @($rows | Where-Object { $_.action -eq '충돌' })
$blocked = @($conflicts | ForEach-Object skill | Select-Object -Unique)
if ($conflicts.Count -gt 0) {
  Write-Output "충돌 $($conflicts.Count)건 — 설치본을 원본과 다르게 고친 파일이다. 원본에 반영할지 버릴지 정한 뒤 그 스킬을 -Force 로 다시 실행한다."
  Write-Output "충돌이 있는 스킬은 통째로 복사하지 않는다(한 스킬 안에서 문서와 스크립트가 어긋나지 않게): $($blocked -join ', ')"
}
if (-not $Apply) { Write-Output '미리보기다. 복사하려면 -Apply 를 붙인다.'; if ($conflicts.Count -gt 0) { exit 1 } else { exit 0 } }

foreach ($r in $rows) {
  if ($blocked -contains $r.skill) { continue }
  if ($r.action -in @('새 파일', '갱신', '덮어씀(-Force)')) {
    $dir = Split-Path $r.dst -Parent
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    Copy-Item -LiteralPath $r.src -Destination $r.dst -Force
    $known[$r.key] = $r.hash
  } elseif ($r.action -eq '같음') {
    $known[$r.key] = $r.hash
  }
}
if (-not (Test-Path -LiteralPath $tune)) { New-Item -ItemType Directory -Force -Path $tune | Out-Null }
$enc = New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllText($manifestFile, ($manifest | ConvertTo-Json -Depth 5), $enc)
Write-Output "설치 기록: $manifestFile"
if ($conflicts.Count -gt 0) { exit 1 } else { exit 0 }
