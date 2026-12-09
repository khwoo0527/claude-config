<#
.SYNOPSIS
  파일의 줄 범위를 원래 인코딩 그대로 읽어 "파일:시작-끝" 머리가 붙은 Markdown 코드 블록으로 출력한다.
  walkthrough 문서의 코드 인용은 손으로 옮기지 않고 이 출력만 붙인다.
  -Check 를 주면 문서 안의 인용을 머리 주석 그대로 다시 뽑아 본문과 같은지 일괄 대조한다.

.EXAMPLE
  powershell -NoProfile -File cite.ps1 -Path src\Order\OrderForm.cs -Lines 120-148
  powershell -NoProfile -File cite.ps1 -Path src\order\save.ts -Lines 10-40 -Encoding utf-8
  powershell -NoProfile -File cite.ps1 -Path src\Order\OrderForm.cs -Lines 120-148 -Rev HEAD
  powershell -NoProfile -File cite.ps1 -Check _walkthrough\order.md

.NOTES
  -Encoding auto(기본): UTF-8 로 엄격 해석을 시도하고 실패하면 시스템 ANSI 코드 페이지(한국어 Windows 는 CP949)로 읽는다.
  -Rev 를 주면 작업 트리가 아니라 그 커밋의 내용(git show)을 읽는다. 머리에 커밋 해시가 붙는다.
  -Path 는 지금 폴더 기준 상대 경로로 준다. -Rev 와 함께 절대 경로를 주면 git show 가 실패한다(exit 1).
  -Check 는 인용을 뽑을 때와 같은 폴더(대개 저장소 루트)에서 돌린다. 머리의 파일 경로가 그 폴더 기준이다.
  종료 코드(인용): 0 정상 · 1 인자·파일 오류 · 2 범위가 파일 길이를 넘음(있는 줄까지만 출력).
  종료 코드(-Check): 0 전부 같음 · 1 다른 인용이 있음 · 2 판정 불가(인용 0개 · 다시 뽑기 실패 · 문서 없음 · 인코딩이 바뀌어 못 읽음).
  -Check 는 다른 곳의 위치(블록 몇째 줄 · 몇째 글자)만 내고 원문 줄은 찍지 않는다. 문서에서 **** 로 가린 부분은 아무 글자와 같다고 본다.
#>
param(
  [string]$Path = '',
  [string]$Lines = '',
  [string]$Encoding = 'auto',
  [string]$Rev = '',
  [string]$Lang = '',
  [string]$Check = ''
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)

function Get-CiteBlock([string]$P, [int]$S, [int]$E, [string]$Enc, [string]$R, [string]$L) {
  # 반환: @{ Text; Code(0·2); Error }  — Error 가 있으면 Text 는 없다
  if ($R) {
    $rel = $P -replace '\\', '/'
    $tmp = [IO.Path]::GetTempFileName()
    $err = [IO.Path]::GetTempFileName()
    try {
      # Start-Process 는 인자 배열을 따옴표 없이 이어 붙인다 — 공백이 든 경로는 한 인자로 묶어 넘긴다
      $proc = Start-Process -FilePath git -ArgumentList ('show "' + "${R}:./$rel" + '"') -NoNewWindow -Wait -PassThru -RedirectStandardOutput $tmp -RedirectStandardError $err
      if ($proc.ExitCode -ne 0) { return @{ Error = "git show 실패: ${R}:$rel" } }
      $bytes = [IO.File]::ReadAllBytes($tmp)
    } finally { Remove-Item $tmp, $err -ErrorAction SilentlyContinue }
  } else {
    if (-not (Test-Path -LiteralPath $P -PathType Leaf)) { return @{ Error = "파일 없음: $P" } }
    $bytes = [IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $P).ProviderPath)
  }

  $encName = $Enc
  try {
    switch -regex ($Enc.ToLower()) {
      '^auto$' {
        try { $text = (New-Object Text.UTF8Encoding($false, $true)).GetString($bytes); $encName = 'utf-8' }
        catch { $sysEnc = [Text.Encoding]::Default; $text = $sysEnc.GetString($bytes); $encName = "ansi-$($sysEnc.CodePage)" }
      }
      '^utf-8$' { $text = (New-Object Text.UTF8Encoding($false, $true)).GetString($bytes) }
      '^cp949$' { $text = [Text.Encoding]::GetEncoding(949).GetString($bytes) }
      '^ansi-(\d+)$' { $text = [Text.Encoding]::GetEncoding([int]$Matches[1]).GetString($bytes) }
      default { $text = [Text.Encoding]::GetEncoding($Enc).GetString($bytes) }
    }
  } catch {
    # 인용 머리의 인코딩과 지금 파일의 인코딩이 다르면(예: utf-8 → CP949) 여기서 예외가 난다
    return @{ Error = "$encName 로 읽지 못함(파일 인코딩이 바뀌었거나 인코딩 이름이 틀림)" }
  }
  if ($text.Length -gt 0 -and $text[0] -eq [char]0xFEFF) { $text = $text.Substring(1) }

  $all = $text -split "`r`n|`n|`r"
  if ($all.Count -gt 0 -and $all[-1] -eq '' -and $text -match "(`r`n|`n|`r)$") { $all = $all[0..($all.Count - 2)] }

  $code = 0
  if ($S -gt $all.Count) { return @{ Error = "시작 줄 $S 이 파일 길이 $($all.Count) 를 넘음"; Code = 2 } }
  if ($E -gt $all.Count) { [Console]::Error.WriteLine("끝 줄을 $($all.Count) 로 줄임"); $E = $all.Count; $code = 2 }

  if (-not $L) {
    $ext = [IO.Path]::GetExtension($P).TrimStart('.').ToLower()
    $map = @{ cs = 'csharp'; pas = 'pascal'; dpr = 'pascal'; dfm = 'pascal'; inc = 'pascal'; cpp = 'cpp'; h = 'cpp'; hpp = 'cpp'; js = 'javascript'; ts = 'typescript'; py = 'python'; ps1 = 'powershell'; sql = 'sql'; xml = 'xml'; csproj = 'xml' }
    $L = if ($map.ContainsKey($ext)) { $map[$ext] } else { $ext }
  }

  $shown = $P -replace '\\', '/'
  $head = if ($R) {
    $sha = (& git rev-parse --short $R 2>$null)
    "${shown}:${S}-${E} @ $sha ($encName)"
  } else { "${shown}:${S}-${E} ($encName)" }

  $width = "$E".Length
  $out = New-Object Text.StringBuilder
  [void]$out.AppendLine("<!-- $head -->")
  [void]$out.AppendLine('```' + $L)
  for ($i = $S; $i -le $E; $i++) {
    $row = ('{0,' + $width + '}  {1}') -f $i, $all[$i - 1]
    [void]$out.AppendLine($row)
  }
  [void]$out.Append('```')
  return @{ Text = $out.ToString(); Code = $code }
}

function Get-CodeRows([string[]]$Block) {
  # 코드 블록 줄(머리 주석 · 울타리 제외)만 돌려준다
  $rows = @()
  $inside = $false
  foreach ($ln in $Block) {
    if ($ln -match '^```') { if ($inside) { break } else { $inside = $true; continue } }
    if ($inside) { $rows += $ln }
  }
  return ,$rows
}

if ($Check) {
  if (-not (Test-Path -LiteralPath $Check -PathType Leaf)) { [Console]::Error.WriteLine("문서 없음: $Check"); exit 2 }
  $doc = [IO.File]::ReadAllText((Resolve-Path -LiteralPath $Check).ProviderPath, (New-Object Text.UTF8Encoding($false)))
  $docLines = $doc -split "`r`n|`n|`r"
  $headRe = '^<!-- (.+?):(\d+)-(\d+)(?: @ ([0-9a-fA-F]+))? \(([^)]+)\) -->$'
  $total = 0; $same = 0; $diff = 0; $fail = 0
  for ($n = 0; $n -lt $docLines.Count; $n++) {
    if ($docLines[$n] -notmatch $headRe) { continue }
    $total++
    $p = $Matches[1]; $s = [int]$Matches[2]; $e = [int]$Matches[3]; $r = $Matches[4]; $enc = $Matches[5]
    $label = "문서 $($n + 1)줄 $($p):$s-$e"
    # 문서 쪽 블록: 머리 다음 울타리부터 닫는 울타리까지
    $k = $n + 2
    while ($k -lt $docLines.Count -and $docLines[$k] -notmatch '^```') { $k++ }
    $docRows = Get-CodeRows $docLines[($n + 1)..([Math]::Min($k, $docLines.Count - 1))]
    try { $res = Get-CiteBlock $p $s $e $enc $r '' }
    catch { $res = @{ Error = "다시 뽑기 실패($($_.Exception.GetType().Name))" } }
    if ($res.Error) { $fail++; Write-Output "판정 불가  $label — $($res.Error)"; continue }
    $newRows = Get-CodeRows ($res.Text -split "`r`n|`n|`r")
    # 문서에서 **** 로 가린 부분은 아무 글자와 같다고 본다. 다르면 위치만 내고 원문 줄은 찍지 않는다(가린 비밀 값이 콘솔로 되살아나지 않게)
    $bad = @()
    $max = [Math]::Max($docRows.Count, $newRows.Count)
    for ($i = 0; $i -lt $max; $i++) {
      if ($i -ge $docRows.Count -or $i -ge $newRows.Count) { $bad += $i; continue }
      $x = $docRows[$i]; $y = $newRows[$i]
      if ($x -ceq $y) { continue }
      if ($x -match '\*{4,}') {
        $rx = '^' + (($x -split '\*{4,}' | ForEach-Object { [regex]::Escape($_) }) -join '.+?') + '$'
        if ([regex]::IsMatch($y, $rx)) { continue }
      }
      $bad += $i
    }
    if ($bad.Count -eq 0) { $same++ }
    else {
      $diff++
      $first = $bad[0]
      $where = if ($first -ge $docRows.Count) { '지금 쪽에 줄이 더 있다' } elseif ($first -ge $newRows.Count) { '지금 쪽에 줄이 없다' } else {
        $x = $docRows[$first]; $y = $newRows[$first]; $col = 0
        while ($col -lt $x.Length -and $col -lt $y.Length -and $x[$col] -ceq $y[$col]) { $col++ }
        "$($col + 1)번째 글자부터"
      }
      Write-Output "다름      $label — 인용 블록 $($first + 1)번째 줄($where) · 다른 줄 $($bad.Count)개 (원문은 찍지 않는다 — 파일에서 직접 본다)"
    }
  }
  Write-Output "인용 $total · 같음 $same · 다름 $diff · 판정 불가 $fail"
  if ($total -eq 0 -or $fail -gt 0) { exit 2 }
  if ($diff -gt 0) { exit 1 }
  exit 0
}

if (-not $Path -or -not $Lines) { [Console]::Error.WriteLine("-Path 와 -Lines 가 필요하다(또는 -Check <문서>)"); exit 1 }
if ($Lines -notmatch '^(\d+)(?:-(\d+))?$') { [Console]::Error.WriteLine("Lines 형식: 120 또는 120-148"); exit 1 }
$start = [int]$Matches[1]
$stop = if ($Matches[2]) { [int]$Matches[2] } else { $start }
if ($start -lt 1 -or $stop -lt $start) { [Console]::Error.WriteLine("범위가 잘못됨: $Lines"); exit 1 }

$res = Get-CiteBlock $Path $start $stop $Encoding $Rev $Lang
if ($res.Error) {
  [Console]::Error.WriteLine($res.Error)
  if ($res.Code -eq 2) { exit 2 } else { exit 1 }
}
$res.Text
exit $res.Code
