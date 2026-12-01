<#
독립 검증 에이전트 투입 전 접속 사전 점검. 읽기 전용(SELECT 만) — 비밀번호 값은 어디에도 출력하지 않는다.

사용:
  powershell -NoProfile -ExecutionPolicy Bypass -File "<스킬 폴더>\scripts\preflight.ps1" `
    -Engine pg -Server 127.0.0.1 -Port 5432 -Database mydb -User reader -PwdEnv PGPASSWORD
  ... -Engine mssql -Server 10.0.0.1 -Port 1433 -Database SRC -User reader -PwdEnv MSSQL_PWD
  ... -Envs "PGPASSWORD,MSSQL_PWD"          (환경변수 존재만 확인)
  ... -ClientPath "C:\Program Files\PostgreSQL\14\bin\psql.exe"   (클라이언트를 직접 지정)

종료 코드: 0 전부 통과 · 1 하나라도 실패
#>
param(
    [ValidateSet('pg', 'mssql', '')][string]$Engine = '',
    [string]$Server = '127.0.0.1',
    [int]$Port = 0,
    [string]$Database = '',
    [string]$User = '',
    [string]$PwdEnv = '',
    [string]$Envs = '',
    [string]$ClientPath = ''
)
$ErrorActionPreference = 'Continue'
$fail = $false

function Get-EnvScope([string]$name) {
    if ([Environment]::GetEnvironmentVariable($name, 'Process')) { return 'Process' }
    if ([Environment]::GetEnvironmentVariable($name, 'User')) { return 'User' }
    if ([Environment]::GetEnvironmentVariable($name, 'Machine')) { return 'Machine' }
    return ''
}

function Get-DirVersion([string]$name) {
    $v = $name -replace '[^\d.]', ''
    if (-not $v) { return [version]'0.0' }
    if ($v -notmatch '\.') { $v = "$v.0" }
    try { return [version]$v } catch { return [version]'0.0' }
}

$nameRule = '^[A-Za-z_][A-Za-z0-9_]*$'
$names = @()
if ($PwdEnv) { $names += $PwdEnv }
if ($Envs) { $names += ($Envs -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
if (-not $names -and -not $Engine) { "점검할 것이 없다 — -Engine 또는 -Envs 를 준다"; exit 1 }
$k = 0
foreach ($n in ($names | Select-Object -Unique)) {
    $k++
    if ($n -notmatch $nameRule) {
        # 비밀번호 값을 이름 자리에 넣은 실수일 수 있어 입력을 되풀이하지 않는다
        "[환경변수] ${k}번째 항목 : 이름 형식이 아니다(영문·숫자·_ 만) — 값이 아니라 변수 이름을 준다"
        $fail = $true
        continue
    }
    $scope = Get-EnvScope $n
    if ($scope) { "[환경변수] $n : 있음 ($scope)" }
    else { "[환경변수] $n : 없음 — 사용자에게 변수 이름을 확인한다(값은 묻지 않는다)"; $fail = $true }
}

if ($Engine) {
    if (-not $Database) { "[접속] -Database 가 필요하다"; exit 1 }
    $scope = if ($PwdEnv -match $nameRule) { Get-EnvScope $PwdEnv } else { '' }
    $secret = if ($scope) { [Environment]::GetEnvironmentVariable($PwdEnv, $scope) } else { $null }
    if ($Engine -eq 'pg') {
        if (-not $Port) { $Port = 5432 }
        $exe = if ($ClientPath) { $ClientPath } else { (Get-Command psql -ErrorAction SilentlyContinue).Source }
        if (-not $exe) {
            $exe = Get-ChildItem 'C:\Program Files\PostgreSQL\*\bin\psql.exe' -ErrorAction SilentlyContinue |
                Sort-Object { Get-DirVersion $_.Directory.Parent.Name } -Descending | Select-Object -First 1 -ExpandProperty FullName
        }
        $slot = 'PGPASSWORD'
        # psql 은 -c 하나에 문장이 여럿이면 마지막 결과만 출력한다 — 문장마다 -c 를 따로 준다
        $who = "select 'user=' || current_user || ' superuser=' || (select rolsuper from pg_roles where rolname = current_user) || ' default_read_only=' || current_setting('default_transaction_read_only')"
        $cmdArgs = @('-h', $Server, '-p', "$Port", '-U', $User, '-d', $Database, '-w', '-tA', '-c', 'select 1', '-c', $who)
    }
    else {
        if (-not $Port) { $Port = 1433 }
        $exe = if ($ClientPath) { $ClientPath } else { (Get-Command sqlcmd -ErrorAction SilentlyContinue).Source }
        $slot = 'SQLCMDPASSWORD'
        $sql = "SET NOCOUNT ON; SELECT 1; SELECT 'user=' + SUSER_SNAME() + ' sysadmin=' + CAST(IS_SRVROLEMEMBER('sysadmin') AS varchar) + ' db_owner=' + CAST(ISNULL(IS_MEMBER('db_owner'),0) AS varchar) + ' db_datawriter=' + CAST(ISNULL(IS_MEMBER('db_datawriter'),0) AS varchar);"
        $cmdArgs = @('-S', "$Server,$Port", '-d', $Database, '-h', '-1', '-W', '-b', '-l', '10', '-Q', $sql)
        if ($User) { $cmdArgs += @('-U', $User) } else { $cmdArgs += '-E' }
    }
    if (-not $exe -or -not (Test-Path $exe)) { "[도구] $Engine 클라이언트 : 없음 — PATH · 설치 경로 · -ClientPath 확인"; $fail = $true }
    else {
        "[도구] $exe"
        $old = [Environment]::GetEnvironmentVariable($slot, 'Process')
        try {
            if ($secret) { [Environment]::SetEnvironmentVariable($slot, $secret, 'Process') }
            $raw = & $exe @cmdArgs 2>&1
            $code = $LASTEXITCODE
        }
        finally { [Environment]::SetEnvironmentVariable($slot, $old, 'Process') }
        $lines = @($raw | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" } | Where-Object { $_.Trim() })
        $errs = @($raw | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" } | Where-Object { $_.Trim() })
        if ($code -eq 0 -and $lines.Count -ge 1 -and $lines[0].Trim() -eq '1') {
            "[접속] $Engine ${Server}:$Port/$Database : SELECT 1 성공"
            if ($lines.Count -ge 2) {
                "[권한] $($lines[1].Trim())"
                if ($lines[1] -match 'superuser=t|sysadmin=1|db_owner=1|db_datawriter=1') {
                    "[권한] 쓰기 가능한 계정이다 — 읽기 전용은 프롬프트 약속에만 의존한다. 읽기 전용 계정이 있으면 그것을 쓴다"
                }
            }
        }
        else {
            $msg = (@($errs) + @($lines) | Select-Object -First 3) -join ' / '
            if ($secret) { $msg = $msg.Replace($secret, '***') }
            "[접속] $Engine ${Server}:$Port/$Database : 실패 (exit $code) $msg"
            $fail = $true
        }
    }
}

if ($fail) { "결과: 실패 — 에이전트를 투입하지 않는다"; exit 1 }
"결과: 통과"
exit 0
