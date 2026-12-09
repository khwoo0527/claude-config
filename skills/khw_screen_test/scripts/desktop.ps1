<#
khw_screen_test 데스크톱 케이스 실행기.
레시피(JSON)의 단계를 순서대로 실행하고 캡처와 result.json 을 남긴다. 창 조작은 같은 폴더의 win.ps1 을 쓴다.

사용:
  desktop.ps1 -Recipe <recipe.json> -Case <케이스명> -Out <폴더> [-KeepOpen] [-Var 'k=v','k2=v2']
  -KeepOpen  끝나도 프로그램을 닫지 않는다(같이 보기 모드). 닫을 때는 result.json 의 pid 만 종료한다.

치환: ${case} · ${var:이름} (-Var) · ${env:이름} (프로세스 → 사용자 환경변수 순으로 찾는다)
단계 문법은 references/steps.md
#>
param(
  [Parameter(Mandatory = $true)][string]$Recipe,
  [string]$Case = 'default',
  [Parameter(Mandatory = $true)][string]$Out,
  [switch]$KeepOpen,
  [string[]]$Var = @()
)
$ErrorActionPreference = 'Stop'
$W = (Join-Path $PSScriptRoot 'win.ps1')
if (-not (Test-Path $W)) { throw "win.ps1 없음: $W" }
New-Item -ItemType Directory -Force $Out | Out-Null

if (-not ('STWin' -as [type])) {
Add-Type @"
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public static class STWin {
  public delegate bool P(IntPtr h, IntPtr l);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  [DllImport("user32.dll")] static extern bool EnumWindows(P p, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr w, P p, IntPtr l);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int a, out RECT r, int s);
  [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  public static string Cls(IntPtr h) { var s = new StringBuilder(256); GetClassName(h, s, 256); return s.ToString(); }
  public static string Title(IntPtr h) { var s = new StringBuilder(512); GetWindowText(h, s, 512); return s.ToString(); }
  public static List<IntPtr> Top(uint pid) {
    var r = new List<IntPtr>();
    EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid && IsWindowVisible(h)) r.Add(h); return true; }, IntPtr.Zero);
    return r;
  }
  public static List<IntPtr> Kids(IntPtr w) {
    var r = new List<IntPtr>();
    EnumChildWindows(w, (h, l) => { if (IsWindowVisible(h)) r.Add(h); return true; }, IntPtr.Zero);
    return r;
  }
  public static int[] Rect(IntPtr h) {
    RECT r;
    if (DwmGetWindowAttribute(h, 9, out r, Marshal.SizeOf(typeof(RECT))) != 0 || r.R <= r.L) GetWindowRect(h, out r);
    return new int[] { r.L, r.T, r.R - r.L, r.B - r.T };
  }
}
"@
}

$recipeObj = Get-Content $Recipe -Raw -Encoding UTF8 | ConvertFrom-Json
$vars = @{}
foreach ($kv in $Var) { $i = $kv.IndexOf('='); if ($i -gt 0) { $vars[$kv.Substring(0, $i)] = $kv.Substring($i + 1) } }

function Expand([object]$v) {
  if ($v -isnot [string]) { return $v }
  $s = $v -replace '\$\{case\}', $Case
  $s = [regex]::Replace($s, '\$\{var:([^}]+)\}', { param($m) $n = $m.Groups[1].Value; if ($vars.ContainsKey($n)) { $vars[$n] } else { throw "변수 없음: var:$n" } })
  $s = [regex]::Replace($s, '\$\{env:([^}]+)\}', {
      param($m) $n = $m.Groups[1].Value
      $e = [Environment]::GetEnvironmentVariable($n)
      if (-not $e) { $e = [Environment]::GetEnvironmentVariable($n, 'User') }
      if (-not $e) { throw "환경변수 없음: $n (값은 출력하지 않는다)" }
      $e })
  return $s
}
function Prop($o, [string]$n, $def = $null) { $p = $o.PSObject.Properties[$n]; if ($p) { return $p.Value } else { return $def } }

$result = [ordered]@{ case = $Case; recipe = (Resolve-Path $Recipe).Path; pid = $null; started = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'); windows = [ordered]@{}; shots = @(); log = @(); error = $null }
$alias = @{}; $launchPid = 0; $launchTime = $null
$procId = 0
$pidStart = @{}   # pid → 잡을 때의 시작 시각. 종료 직전 다시 대조해 PID 재사용으로 남의 프로세스를 죽이지 않는다
$secretSteps = @('settext')

function Log([string]$m) { $script:result.log += $m; Write-Host $m }
function Win([string]$name) {
  if (-not $alias.ContainsKey($name) -or -not $alias[$name]) { throw "창 별칭 없음: $name" }
  return [IntPtr]$alias[$name]
}
function Find-Window([string]$pattern) {
  foreach ($h in [STWin]::Top([uint32]$procId)) {
    $desc = '{0} {1}' -f [STWin]::Cls($h), [STWin]::Title($h)
    if ($desc -match $pattern) { return $h }
  }
  return [IntPtr]::Zero
}
function Send-Mouse([IntPtr]$h, [int]$x, [int]$y, [string]$act) {
  $l = [IntPtr](($y -shl 16) -bor ($x -band 0xFFFF))
  [void][STWin]::SendMessage($h, 0x0200, [IntPtr]::Zero, $l)
  if ($act -eq 'move') { return }
  $n = if ($act -eq 'dblclick') { 2 } else { 1 }
  for ($k = 0; $k -lt $n; $k++) {
    [void][STWin]::SendMessage($h, 0x0201, [IntPtr]1, $l)
    [void][STWin]::SendMessage($h, 0x0202, [IntPtr]::Zero, $l)
  }
  if ($act -eq 'dblclick') { [void][STWin]::SendMessage($h, 0x0203, [IntPtr]1, $l) }
}
function WinArgs($s) {
  $a = @{ Hwnd = [long](Win (Expand (Prop $s 'win'))) }
  foreach ($k in 'text', 'class') { $v = Prop $s $k; if ($null -ne $v) { $a[(Get-Culture).TextInfo.ToTitleCase($k)] = (Expand $v) } }
  $v = Prop $s 'nth'; if ($null -ne $v) { $a['Nth'] = [int]$v }
  return $a
}

try {
  $n = 0
  foreach ($s in $recipeObj.steps) {
    $n++
    $do = Prop $s 'do'
    $cond = Prop $s 'if'; if ($cond -and -not $alias[$cond]) { Log "[$n] $do 건너뜀 (if $cond 없음)"; continue }
    $ncond = Prop $s 'ifNot'; if ($ncond -and $alias[$ncond]) { Log "[$n] $do 건너뜀 (ifNot $ncond 있음)"; continue }
    switch ($do) {
      'launch' {
        $exeRaw = Prop $s 'exe'; $argRaw = Prop $s 'args'
        # exe·args 에 ${env:} 가 있으면 치환된 값(비밀일 수 있음)을 로그·result.json 에 남기지 않고 원래 틀만 남긴다
        $envUsed = ("$exeRaw $argRaw") -match '\$\{env:'
        $exe = Expand $exeRaw
        $exeShown = if ($envUsed) { "$exeRaw (env 치환 값 비공개)" } else { $exe }
        $cwd = Expand (Prop $s 'cwd' (Split-Path $exe))
        $envObj = Prop $s 'env'
        if ($envObj) { foreach ($p in $envObj.PSObject.Properties) { $val = Expand $p.Value; if ($val -eq '') { Remove-Item "Env:$($p.Name)" -ErrorAction SilentlyContinue } else { Set-Item "Env:$($p.Name)" $val } } }
        $sp = @{ FilePath = $exe; WorkingDirectory = $cwd; PassThru = $true }
        if ($argRaw) { $sp['ArgumentList'] = (Expand $argRaw) }
        $launchTime = Get-Date
        try { $p = Start-Process @sp }
        catch { if ($envUsed) { throw "launch 실패: $exeShown ($($_.Exception.GetType().Name))" } else { throw } }
        $procId = $p.Id; $result.pid = $procId; $launchPid = $p.Id
        try { $pidStart[$p.Id] = $p.StartTime } catch {}
        Log "[$n] launch $exeShown pid=$procId"
      }
      'attach' {
        if (-not $launchTime) { throw 'attach 는 launch 뒤에만 쓴다' }
        $name = Expand (Prop $s 'process'); $t = [int](Prop $s 'timeout' 30); $since = $launchTime.AddSeconds(-1)
        $found = $null
        for ($i = 0; $i -lt $t * 2 -and -not $found; $i++) {
          $found = Get-Process -Name $name -ErrorAction SilentlyContinue | Where-Object { $_.StartTime -ge $since -and $_.Id -ne $launchPid } | Sort-Object StartTime -Descending | Select-Object -First 1
          if (-not $found) { Start-Sleep -Milliseconds 500 }
        }
        if (-not $found) { throw "attach 실패: $name" }
        $procId = $found.Id; $result.pid = $procId; $pidStart[$found.Id] = $found.StartTime; Log "[$n] attach $name pid=$procId"
      }
      'wait-window' {
        $pat = Expand (Prop $s 'match'); $as = Prop $s 'as'; $t = [double](Prop $s 'timeout' 30); $opt = [bool](Prop $s 'optional' $false)
        $h = [IntPtr]::Zero
        $deadline = (Get-Date).AddSeconds($t)
        while ((Get-Date) -lt $deadline) { $h = Find-Window $pat; if ($h -ne [IntPtr]::Zero) { break }; Start-Sleep -Milliseconds 300 }
        if ($h -eq [IntPtr]::Zero) {
          $alias[$as] = $null; $result.windows[$as] = $null
          if ($opt) { Log "[$n] wait-window '$pat' 없음 (optional) → $as=null" } else { throw "창이 뜨지 않음: $pat" }
        } else {
          $alias[$as] = [long]$h
          $result.windows[$as] = [ordered]@{ hwnd = [long]$h; class = [STWin]::Cls($h); title = [STWin]::Title($h); rect = [STWin]::Rect($h) }
          Log "[$n] wait-window '$pat' → $as=$([long]$h) [$([STWin]::Cls($h))]"
        }
      }
      'child' {
        $parent = Win (Prop $s 'win'); $as = Prop $s 'as'
        $kids = [STWin]::Kids($parent) | Where-Object { $c = Prop $s 'class'; -not $c -or ([STWin]::Cls($_) -like $c) }
        $idx = [int](Prop $s 'nth' 0); $kids = @($kids)
        if ($kids.Count -le $idx) { throw "자식 창 없음 (class=$(Prop $s 'class') nth=$idx)" }
        $alias[$as] = [long]$kids[$idx]; Log "[$n] child → $as=$($alias[$as]) [$([STWin]::Cls($kids[$idx]))]"
      }
      'mouse' {
        $h = Win (Prop $s 'win'); $act = Prop $s 'action' 'click'
        Send-Mouse $h ([int](Prop $s 'x')) ([int](Prop $s 'y')) $act
        Log "[$n] mouse $act ($(Prop $s 'x'),$(Prop $s 'y')) → $(Prop $s 'win')"
      }
      'sleep' { $ms = [int](Prop $s 'ms' 0) + 1000 * [double](Prop $s 'sec' 0); Start-Sleep -Milliseconds $ms; Log "[$n] sleep ${ms}ms" }
      'capture' {
        $winName = Prop $s 'win'; $name = Expand (Prop $s 'name' $winName)
        $h = Win $winName; $file = Join-Path $Out "$name.png"
        & $W -Do capture -Hwnd ([long]$h) -Out $file | Out-Null
        $result.shots += [ordered]@{ name = $name; file = "$name.png"; win = $winName; rect = [STWin]::Rect($h) }
        Log "[$n] capture $winName → $name.png"
      }
      default {
        $map = @{ settext = 'settext'; click = 'click'; command = 'command'; key = 'key'; combo = 'combo'; menu = 'menu'; tree = 'tree'; gettext = 'gettext' }
        if (-not $map.ContainsKey($do)) { throw "알 수 없는 단계: $do" }
        $a = WinArgs $s
        $v = Prop $s 'value'; if ($null -ne $v) { $a['Value'] = (Expand $v) }
        $v = Prop $s 'keys'; if ($null -ne $v) { $a['Keys'] = (Expand $v) }
        $v = Prop $s 'index'; if ($null -ne $v) { $a['Index'] = [int]$v }
        $v = Prop $s 'path'; if ($null -ne $v) { $a['Path'] = (Expand $v) }
        $o = & $W -Do $map[$do] @a
        if ($do -eq 'gettext') { $as = Prop $s 'as'; if ($as) { $result.windows["text:$as"] = "$o" } }
        $typed = $do -eq 'key' -and (Prop $s 'keys') -and (Prop $s 'keys') -notmatch '^(ENTER|TAB|ESC|UP|DOWN|LEFT|RIGHT|HOME|END|PGUP|PGDN|DEL|BACK|SPACE|F[1-9]|F1[0-2])$'
        if ($secretSteps -contains $do -or $typed -or [bool](Prop $s 'secret' $false)) { Log "[$n] $do (값 비공개)" } else { Log "[$n] $do $o" }
      }
    }
  }
}
catch {
  $result.error = $_.Exception.Message
  Log "오류: $($_.Exception.Message)"
}
finally {
  if (-not $KeepOpen) {
    foreach ($k in @($launchPid, $procId) | Where-Object { $_ } | Select-Object -Unique) {
      $cur = Get-Process -Id $k -ErrorAction SilentlyContinue
      if (-not $cur) { Log "종료 pid=$k (이미 끝남)"; continue }
      $was = $pidStart[$k]; $now = $null; try { $now = $cur.StartTime } catch {}
      if (-not $was -or -not $now -or $now -ne $was) { Log "종료 안 함 pid=$k (시작 시각이 잡을 때와 다르거나 확인 불가 · PID 재사용 가능성)"; continue }
      Stop-Process -Id $k -Force -ErrorAction SilentlyContinue
      Log "종료 pid=$k"
    }
  }
  $result.launchPid = $launchPid
  $json = $result | ConvertTo-Json -Depth 8
  [IO.File]::WriteAllText((Join-Path $Out 'result.json'), $json, (New-Object Text.UTF8Encoding $false))
}
"CASE=$Case PID=$($result.pid) SHOTS=$(($result.shots | ForEach-Object { $_.name }) -join ',') ERROR=$($result.error)"
if ($result.error) { exit 1 }
