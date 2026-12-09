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
    if ($scope -eq 'Process') { "[환경변수] $n : 있음 (Process)" }
    elseif ($scope) { "[환경변수] $n : 있음 ($scope 범위에만 — 지금 세션의 에이전트 셸에는 없을 수 있다. 에이전트가 [Environment]::GetEnvironmentVariable('$n','$scope') 로 읽게 하거나 Claude Code 를 다시 시작한다)" }
    else {
        # 없는 이름은 되풀이하지 않는다 — 이름 형식인 비밀번호 값을 잘못 넣었을 수 있다
        "[환경변수] ${k}번째 항목 : 없음 — 사용자에게 변수 이름을 확인한다(값은 묻지 않는다 · 입력은 다시 출력하지 않는다)"; $fail = $true
    }
}

if ($Engine) {
    if (-not $Database) { "[접속] -Database 가 필요하다"; exit 1 }
    $scope = if ($PwdEnv -match $nameRule) { Get-EnvScope $PwdEnv } else { '' }
    $secret = if ($scope) { [Environment]::GetEnvironmentVariable($PwdEnv, $scope) } else { $null }
    # 클라이언트 출력에 비밀번호가 섞여 나오면 가린다(대소문자 무시)
    function Hide-Secret([string]$text) {
        if (-not $secret) { return $text }
        return [regex]::Replace($text, [regex]::Escape($secret), '***', 'IgnoreCase')
    }
    if ($Engine -eq 'pg') {
        if (-not $Port) { $Port = 5432 }
        $exe = if ($ClientPath) { $ClientPath } else { (Get-Command psql -ErrorAction SilentlyContinue).Source }
        if (-not $exe) {
            $exe = Get-ChildItem (Join-Path $env:ProgramFiles 'PostgreSQL\*\bin\psql.exe') -ErrorAction SilentlyContinue |
                Sort-Object { Get-DirVersion $_.Directory.Parent.Name } -Descending | Select-Object -First 1 -ExpandProperty FullName
        }
        $slot = 'PGPASSWORD'
        # psql 은 -c 하나에 문장이 여럿이면 마지막 결과만 출력한다 — 문장마다 -c 를 따로 준다
        # can_write: 사용자 테이블 하나라도 INSERT·UPDATE·DELETE 가능 · can_create: 이 DB 에 스키마를 만들 수 있음
        $who = "select 'user=' || current_user || ' superuser=' || (select rolsuper from pg_roles where rolname = current_user) || ' can_write=' || coalesce((select bool_or(has_table_privilege(c.oid, 'INSERT,UPDATE,DELETE')) from pg_class c join pg_namespace n on n.oid = c.relnamespace where c.relkind in ('r', 'p') and n.nspname not in ('pg_catalog', 'information_schema')), false) || ' can_create=' || has_database_privilege(current_database(), 'CREATE') || ' default_read_only=' || current_setting('default_transaction_read_only')"
        # -U 를 빈 값으로 넘기면 PowerShell 5.1 이 빈 인자를 버려 뒤 인자가 사용자 이름으로 밀린다 — 값이 있을 때만 붙인다
        $cmdArgs = @('-h', $Server, '-p', "$Port", '-d', $Database, '-w', '-tA', '-c', 'select 1', '-c', $who)
        if ($User) { $cmdArgs = @('-U', $User) + $cmdArgs }
        # 응답 없는 호스트에서 OS 기본 TCP 제한까지 멈추지 않게 한다(mssql 의 -l 10 과 같은 값)
        $extraEnv = @{ PGCONNECT_TIMEOUT = '10' }
    }
    else {
        if (-not $Port) { $Port = 1433 }
        $exe = if ($ClientPath) { $ClientPath } else { (Get-Command sqlcmd -ErrorAction SilentlyContinue).Source }
        $slot = 'SQLCMDPASSWORD'
        # can_write: 사용자 테이블 하나라도 INSERT·UPDATE·DELETE 가능 · can_create: CREATE TABLE · ALTER 권한
        $sql = "SET NOCOUNT ON; SELECT 1; SELECT 'user=' + SUSER_SNAME() + ' sysadmin=' + CAST(IS_SRVROLEMEMBER('sysadmin') AS varchar) + ' db_owner=' + CAST(ISNULL(IS_MEMBER('db_owner'),0) AS varchar) + ' db_datawriter=' + CAST(ISNULL(IS_MEMBER('db_datawriter'),0) AS varchar) + ' db_ddladmin=' + CAST(ISNULL(IS_MEMBER('db_ddladmin'),0) AS varchar) + ' can_write=' + CASE WHEN EXISTS (SELECT 1 FROM sys.tables t WHERE HAS_PERMS_BY_NAME(QUOTENAME(SCHEMA_NAME(t.schema_id)) + '.' + QUOTENAME(t.name), 'OBJECT', 'INSERT') = 1 OR HAS_PERMS_BY_NAME(QUOTENAME(SCHEMA_NAME(t.schema_id)) + '.' + QUOTENAME(t.name), 'OBJECT', 'UPDATE') = 1 OR HAS_PERMS_BY_NAME(QUOTENAME(SCHEMA_NAME(t.schema_id)) + '.' + QUOTENAME(t.name), 'OBJECT', 'DELETE') = 1) THEN '1' ELSE '0' END + ' can_create=' + CAST(CASE WHEN HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'CREATE TABLE') = 1 OR HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'ALTER') = 1 THEN 1 ELSE 0 END AS varchar);"
        $cmdArgs = @('-S', "$Server,$Port", '-d', $Database, '-h', '-1', '-W', '-b', '-l', '10', '-Q', $sql)
        if ($User) { $cmdArgs += @('-U', $User) } else { $cmdArgs += '-E' }
        $extraEnv = @{}
    }
    if (-not $exe -or -not (Test-Path $exe)) { "[도구] $Engine 클라이언트 : 없음 — PATH · 설치 경로 · -ClientPath 확인"; $fail = $true }
    else {
        "[도구] $exe"
        $old = [Environment]::GetEnvironmentVariable($slot, 'Process')
        $oldExtra = @{}
        foreach ($key in $extraEnv.Keys) { $oldExtra[$key] = [Environment]::GetEnvironmentVariable($key, 'Process') }
        try {
            if ($secret) { [Environment]::SetEnvironmentVariable($slot, $secret, 'Process') }
            foreach ($key in $extraEnv.Keys) { [Environment]::SetEnvironmentVariable($key, $extraEnv[$key], 'Process') }
            $raw = & $exe @cmdArgs 2>&1
            $code = $LASTEXITCODE
        }
        finally {
            [Environment]::SetEnvironmentVariable($slot, $old, 'Process')
            foreach ($key in $oldExtra.Keys) { [Environment]::SetEnvironmentVariable($key, $oldExtra[$key], 'Process') }
        }
        $lines = @($raw | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" } | Where-Object { $_.Trim() })
        $errs = @($raw | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" } | Where-Object { $_.Trim() })
        if ($code -eq 0 -and $lines.Count -ge 1 -and $lines[0].Trim() -eq '1') {
            "[접속] $Engine ${Server}:$Port/$Database : SELECT 1 성공"
            if ($lines.Count -ge 2) {
                "[권한] $(Hide-Secret $lines[1].Trim())"
                if ($lines[1] -match 'superuser=t|sysadmin=1|db_owner=1|db_datawriter=1|db_ddladmin=1|can_write=(t|1)|can_create=(t|1)') {
                    "[권한] 쓰기 가능한 계정이다 — 읽기 전용은 프롬프트 약속에만 의존한다. 읽기 전용 계정이 있으면 그것을 쓴다"
                }
            }
        }
        else {
            $msg = Hide-Secret ((@($errs) + @($lines) | Select-Object -First 3) -join ' / ')
            "[접속] $Engine ${Server}:$Port/$Database : 실패 (exit $code) $msg"
            $fail = $true
        }
    }
}

if ($fail) { "결과: 실패 — 에이전트를 투입하지 않는다"; exit 1 }
"결과: 통과"
exit 0
