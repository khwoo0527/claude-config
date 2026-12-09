<#
범용 창 조작 — 마우스·키보드를 쓰지 않고 창 핸들에 메시지를 보낸다 (WinForms 등 hwnd 가 있는 Win32 컨트롤 공통).

대상 창:  -ProcId <pid>  또는  -Title '<와일드카드>'   (기본: 그 프로세스의 메인 창)
          -Hwnd <top-level hwnd>  (대화상자 등 다른 최상위 창을 직접 지정)
컨트롤:   -Text '<와일드카드>'  -Class '<와일드카드>'  -Nth <0부터, 위→아래·왼→오 순>  -Ctrl <hwnd>

동작 (-Do):
  windows                     프로세스의 보이는 최상위 창 목록 (대화상자 찾기)
  list      [-All]            자식 컨트롤 목록 (기본: 보이는 것만)
  menu-list                   메뉴 전체 (ID 포함)
  menu      -Path '파일>열기'       메뉴 항목 실행 (& 와 단축키 표기는 무시하고 비교)
  click                       버튼·체크박스·라디오 클릭 (BM_CLICK)
  command                     부모에게 WM_COMMAND(BN_CLICKED) — click 이 안 먹을 때
  settext   -Value '...'      편집 컨트롤 텍스트 설정 (WM_SETTEXT)
  gettext                     컨트롤 텍스트 읽기 (WM_GETTEXT)
  combo     -Index n          콤보 선택 + CBN_SELCHANGE 통지
  combo-list                  콤보 항목 목록
  tree      -Path '0/3'       트리 항목 선택 (루트부터 자식 순번 경로, AfterSelect 발생)
  key       -Keys 'ENTER'     키 전송 (ENTER TAB ESC UP DOWN LEFT RIGHT HOME END F1~F12 PGUP PGDN DEL BACK SPACE, 그 외는 문자)
  capture   -Out <png>        대상 창만 캡처 (PrintWindow)
#>
param(
  [string]$Do = 'list',
  [int]$ProcId = 0, [string]$Title = '', [long]$Hwnd = 0,
  [string]$Text = '', [string]$Class = '', [int]$Nth = 0, [long]$Ctrl = 0,
  [string]$Path = '', [string]$Value = '', [int]$Index = -1, [string]$Keys = '', [string]$Out = '',
  [switch]$All
)
$ErrorActionPreference = 'Stop'
if (-not ('WinCtl' -as [type])) {
Add-Type -ReferencedAssemblies System.Drawing @"
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Drawing;
public class WinCtl {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr p, EnumProc f, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, StringBuilder l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, string l);
  [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetParent(IntPtr h);
  [DllImport("user32.dll")] public static extern int GetDlgCtrlID(IntPtr h);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern IntPtr GetMenu(IntPtr h);
  [DllImport("user32.dll")] public static extern int GetMenuItemCount(IntPtr m);
  [DllImport("user32.dll")] public static extern IntPtr GetSubMenu(IntPtr m, int p);
  [DllImport("user32.dll")] public static extern uint GetMenuItemID(IntPtr m, int p);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetMenuString(IntPtr m, uint id, StringBuilder s, int n, uint f);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
  [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr h, int attr, out RECT r, int size);
  public static List<IntPtr> Children(IntPtr p) { var r = new List<IntPtr>(); EnumChildWindows(p, (h, l) => { r.Add(h); return true; }, IntPtr.Zero); return r; }
  public static List<IntPtr> TopLevel(uint pid) { var r = new List<IntPtr>(); EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid && IsWindowVisible(h)) r.Add(h); return true; }, IntPtr.Zero); return r; }
  public static string Cls(IntPtr h) { var s = new StringBuilder(256); GetClassName(h, s, 256); return s.ToString(); }
  public static string Txt(IntPtr h) { int n = (int)SendMessage(h, 0x000E, IntPtr.Zero, IntPtr.Zero); if (n <= 0) return ""; if (n > 4000) n = 4000; var s = new StringBuilder(n + 1); SendMessage(h, 0x000D, (IntPtr)(n + 1), s); return s.ToString(); }
  public static bool Capture(IntPtr h, string path) {
    RECT r; GetWindowRect(h, out r); int w = r.R - r.L, ht = r.B - r.T; if (w <= 0 || ht <= 0) return false;
    using (var bmp = new Bitmap(w, ht)) {
      using (var g = Graphics.FromImage(bmp)) { var dc = g.GetHdc(); bool ok = PrintWindow(h, dc, 2); g.ReleaseHdc(dc); if (!ok) return false; }
      RECT f;
      var crop = new Rectangle(0, 0, w, ht);
      if (DwmGetWindowAttribute(h, 9, out f, Marshal.SizeOf(typeof(RECT))) == 0 && f.R > f.L && f.B > f.T)
        crop = Rectangle.Intersect(crop, new Rectangle(f.L - r.L, f.T - r.T, f.R - f.L, f.B - f.T));
      int my = crop.Top + crop.Height / 2;
      Func<Color, bool> dark = c => c.R < 20 && c.G < 20 && c.B < 20;
      if (crop.Width > 2 && dark(bmp.GetPixel(crop.Left, my))) { crop.X += 1; crop.Width -= 1; }
      if (crop.Width > 2 && dark(bmp.GetPixel(crop.Right - 1, my))) crop.Width -= 1;
      if (crop.Height > 2 && dark(bmp.GetPixel(crop.Left + crop.Width / 2, crop.Bottom - 1))) crop.Height -= 1;
      using (var visible = bmp.Clone(crop, bmp.PixelFormat)) visible.Save(path, System.Drawing.Imaging.ImageFormat.Png);
    }
    return true;
  }
}
"@
}
function Norm([string]$s) { ($s -replace '\(&\w\)', '' -replace '&', '' -replace '\t.*$', '').Trim() }

# 대상 최상위 창
if ($Hwnd -ne 0) { $win = [IntPtr]$Hwnd }
elseif ($ProcId -ne 0) { $win = (Get-Process -Id $ProcId).MainWindowHandle }
elseif ($Title) { $p = Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -like $Title } | Select-Object -First 1; if (-not $p) { throw "no window title like '$Title'" }; $win = $p.MainWindowHandle; $ProcId = $p.Id }
else { throw 'specify -ProcId, -Title or -Hwnd' }
if ($win -eq [IntPtr]::Zero) { throw 'window handle is zero (no main window yet?)' }
if ($ProcId -eq 0) { [uint32]$pp = 0; [void][WinCtl]::GetWindowThreadProcessId($win, [ref]$pp); $ProcId = [int]$pp }
$wr = New-Object WinCtl+RECT; [void][WinCtl]::GetWindowRect($win, [ref]$wr)

function Controls([switch]$IncludeHidden) {
  foreach ($h in [WinCtl]::Children($win)) {
    $vis = [WinCtl]::IsWindowVisible($h); if (-not $vis -and -not $IncludeHidden) { continue }
    $r = New-Object WinCtl+RECT; [void][WinCtl]::GetWindowRect($h, [ref]$r)
    [pscustomobject]@{ hwnd = [long]$h; cls = [WinCtl]::Cls($h); id = [WinCtl]::GetDlgCtrlID($h); text = [WinCtl]::Txt($h); x = $r.L - $wr.L; y = $r.T - $wr.T; w = $r.R - $r.L; h = $r.B - $r.T; vis = $vis }
  }
}
function Target() {
  if ($Ctrl -ne 0) { return [IntPtr]$Ctrl }
  $c = @(Controls | Where-Object { (-not $Text -or $_.text -like $Text) -and (-not $Class -or $_.cls -like $Class) } | Sort-Object y, x)
  if ($c.Count -le $Nth) { throw "control not found (text='$Text' class='$Class' nth=$Nth, matched $($c.Count))" }
  return [IntPtr]$c[$Nth].hwnd
}
function NotifyParent([IntPtr]$h, [int]$code) {
  $id = [WinCtl]::GetDlgCtrlID($h); $wp = [IntPtr](($code -shl 16) -bor ($id -band 0xFFFF))
  [void][WinCtl]::SendMessage([WinCtl]::GetParent($h), 0x0111, $wp, $h)
}

switch ($Do) {
  'windows' { foreach ($h in [WinCtl]::TopLevel([uint32]$ProcId)) { '{0}  class={1}  title="{2}"' -f [long]$h, [WinCtl]::Cls($h), [WinCtl]::Txt($h) } }
  'list' {
    Controls -IncludeHidden:$All | Sort-Object y, x | ForEach-Object {
      $t = ($_.text -replace '\s+', ' '); if ($t.Length -gt 40) { $t = $t.Substring(0, 40) + '…' }
      '{0,-9} {1,-38} id={2,-6} @{3},{4} {5}x{6}{7} "{8}"' -f $_.hwnd, $_.cls, $_.id, $_.x, $_.y, $_.w, $_.h, $(if ($_.vis) { '' } else { ' (hidden)' }), $t }
  }
  'menu-list' {
    function Walk($m, $prefix) { for ($i = 0; $i -lt [WinCtl]::GetMenuItemCount($m); $i++) { $sb = New-Object Text.StringBuilder 256; [void][WinCtl]::GetMenuString($m, [uint32]$i, $sb, 256, 0x400); $name = Norm $sb.ToString(); $sub = [WinCtl]::GetSubMenu($m, $i); if ($sub -ne [IntPtr]::Zero) { Walk $sub "$prefix$name>" } elseif ($name) { '{0,-6} {1}{2}' -f [WinCtl]::GetMenuItemID($m, $i), $prefix, $name } } }
    $m = [WinCtl]::GetMenu($win); if ($m -eq [IntPtr]::Zero) { 'no native menu' } else { Walk $m '' }
  }
  'menu' {
    $m = [WinCtl]::GetMenu($win); if ($m -eq [IntPtr]::Zero) { throw 'no native menu' }
    $parts = $Path -split '>' | ForEach-Object { $_.Trim() }; $id = $null
    for ($k = 0; $k -lt $parts.Count; $k++) {
      $found = $false
      for ($i = 0; $i -lt [WinCtl]::GetMenuItemCount($m); $i++) {
        $sb = New-Object Text.StringBuilder 256; [void][WinCtl]::GetMenuString($m, [uint32]$i, $sb, 256, 0x400)
        if ((Norm $sb.ToString()) -like $parts[$k]) { $found = $true; if ($k -lt $parts.Count - 1) { $m = [WinCtl]::GetSubMenu($m, $i) } else { $id = [WinCtl]::GetMenuItemID($m, $i) }; break }
      }
      if (-not $found) { throw "menu item not found: $($parts[$k])" }
    }
    [void][WinCtl]::SendMessage($win, 0x0111, [IntPtr][int]$id, [IntPtr]::Zero); "menu '$Path' (id $id) sent"
  }
  'click'   { $h = Target; [void][WinCtl]::SendMessage($h, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero); "clicked $([long]$h) '$([WinCtl]::Txt($h))'" }
  'command' { $h = Target; NotifyParent $h 0; "BN_CLICKED sent for $([long]$h) '$([WinCtl]::Txt($h))'" }
  'settext' { $h = Target; [void][WinCtl]::SendMessage($h, 0x000C, [IntPtr]::Zero, $Value); NotifyParent $h 0x0300; "text set: '$([WinCtl]::Txt($h))'" }
  'gettext' { $h = Target; [WinCtl]::Txt($h) }
  'combo-list' {
    $h = Target; $n = [BitConverter]::ToInt32([BitConverter]::GetBytes([WinCtl]::SendMessage($h, 0x0146, [IntPtr]::Zero, [IntPtr]::Zero).ToInt64()), 0); $cur = [BitConverter]::ToInt32([BitConverter]::GetBytes([WinCtl]::SendMessage($h, 0x0147, [IntPtr]::Zero, [IntPtr]::Zero).ToInt64()), 0)
    for ($i = 0; $i -lt $n; $i++) { $len = [int][WinCtl]::SendMessage($h, 0x0149, [IntPtr]$i, [IntPtr]::Zero); $sb = New-Object Text.StringBuilder ($len + 1); [void][WinCtl]::SendMessage($h, 0x0148, [IntPtr]$i, $sb); '{0}{1} {2}' -f $(if ($i -eq $cur) { '*' } else { ' ' }), $i, $sb }
  }
  'combo' { $h = Target; [void][WinCtl]::SendMessage($h, 0x014E, [IntPtr]$Index, [IntPtr]::Zero); NotifyParent $h 1; "combo index $Index selected: '$([WinCtl]::Txt($h))'" }
  'tree' {
    $h = Target; if ([WinCtl]::Cls($h) -notlike '*TreeView*') { throw "target is not a tree view: $([WinCtl]::Cls($h))" }
    $item = [WinCtl]::SendMessage($h, 0x110A, [IntPtr]0, [IntPtr]::Zero); $first = $true
    foreach ($seg in ($Path -split '/')) {
      if (-not $first) { $item = [WinCtl]::SendMessage($h, 0x110A, [IntPtr]4, $item) }; $first = $false
      for ($i = 0; $i -lt [int]$seg; $i++) { $item = [WinCtl]::SendMessage($h, 0x110A, [IntPtr]1, $item); if ($item -eq [IntPtr]::Zero) { throw "tree path out of range at $seg" } }
    }
    [void][WinCtl]::SendMessage($h, 0x110B, [IntPtr]9, $item); "tree item $Path selected"
  }
  'key' {
    $h = Target
    $vk = @{ ENTER = 0x0D; TAB = 0x09; ESC = 0x1B; UP = 0x26; DOWN = 0x28; LEFT = 0x25; RIGHT = 0x27; HOME = 0x24; END = 0x23; PGUP = 0x21; PGDN = 0x22; DEL = 0x2E; BACK = 0x08; SPACE = 0x20 }
    1..12 | ForEach-Object { $vk["F$_"] = 0x6F + $_ }
    if ($vk.ContainsKey($Keys.ToUpper())) { $v = [IntPtr]$vk[$Keys.ToUpper()]; [void][WinCtl]::PostMessage($h, 0x0100, $v, [IntPtr]1); [void][WinCtl]::PostMessage($h, 0x0101, $v, [IntPtr]0xC0000001) }
    else { foreach ($ch in $Keys.ToCharArray()) { [void][WinCtl]::PostMessage($h, 0x0102, [IntPtr][int]$ch, [IntPtr]1) } }
    "key '$Keys' posted to $([long]$h)"
  }
  'capture' {
    $target = if ($Ctrl -ne 0) { [IntPtr]$Ctrl } else { $win }
    if ([WinCtl]::IsIconic($win)) { throw 'window is minimized - restore it first (cannot capture)' }
    if (-not $Out) { throw '-Out <png> required' }
    if ([WinCtl]::Capture($target, $Out)) { "saved $Out" } else { throw 'PrintWindow failed' }
  }
  default { throw "unknown -Do $Do" }
}
