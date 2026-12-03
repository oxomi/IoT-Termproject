# OpenShift Secret 생성 (labgpu-db, labgpu-app). 값은 Git에 넣지 않는다.
#   - DB 비밀번호·세션 키: 새로 무작위 생성
#   - AGENT_TOKEN: labgpu-app\.env에 있으면 그 값, 없으면 새로 생성
#     → 랩서버 agent 운영자에게 따로 전달: oc extract secret/labgpu-app --keys=AGENT_TOKEN --to=-
#   - SMTP_USERNAME/PASSWORD, MAIL_FROM: .env에 있으면 사용, 없으면 메일 알림 꺼진 채 배포
# 이미 있으면 건드리지 않는다(DB 비밀번호가 바뀌면 기존 DB에 접속 불가). 다시 만들려면 -Force.
#
# 사용: oc login ... ; oc project <프로젝트> ; .\k8s\create-secrets.ps1
param([switch]$Force)
$ErrorActionPreference = "Stop"

$envFile = Join-Path $PSScriptRoot "..\.env"
$local = @{}
if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile -Encoding UTF8) {
        if ($line -match '^\s*([A-Z_]+)=(.*)$' -and $Matches[2].Trim() -notmatch 'CHANGE_ME') {
            $local[$Matches[1]] = $Matches[2].Trim()
        }
    }
}

function New-RandomString([int]$bytes = 32) {
    $b = New-Object byte[] $bytes
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
    return ([Convert]::ToBase64String($b) -replace '[+/=]', '')
}

function Test-Secret([string]$name) {
    oc get secret $name -o name 2>$null | Out-Null
    return $LASTEXITCODE -eq 0
}

function New-SecretFromLines([string]$name, [string[]]$lines) {
    # 값이 명령줄·화면에 남지 않도록 임시 env 파일로 넘기고 바로 삭제
    $tmp = [System.IO.Path]::GetTempFileName()
    try {
        [System.IO.File]::WriteAllLines($tmp, $lines, (New-Object System.Text.UTF8Encoding($false)))
        if (Test-Secret $name) { oc delete secret $name | Out-Null }
        oc create secret generic $name --from-env-file=$tmp | Out-Null
        oc label secret $name app=labgpu --overwrite | Out-Null
        Write-Host "secret/$name 생성"
    } finally {
        Remove-Item $tmp -Force -ErrorAction SilentlyContinue
    }
}

$project = oc project -q
Write-Host "대상 프로젝트: $project"

if ((Test-Secret "labgpu-db") -and (Test-Secret "labgpu-app") -and -not $Force) {
    Write-Host "Secret이 이미 있습니다. 변경하지 않습니다. (다시 만들려면 -Force, 단 DB 데이터도 새로 만들어야 함)"
    exit 0
}

$dbUser = "labgpu"
$dbName = "labgpu"
$dbPass = New-RandomString 24

New-SecretFromLines "labgpu-db" @(
    "POSTGRESQL_USER=$dbUser",
    "POSTGRESQL_PASSWORD=$dbPass",
    "POSTGRESQL_DATABASE=$dbName"
)

$appLines = @(
    "DATABASE_URL=postgresql+psycopg://${dbUser}:${dbPass}@labgpu-db:5432/$dbName",
    "SESSION_SECRET=$(New-RandomString 48)",
    "AGENT_TOKEN=$(if ($local['AGENT_TOKEN']) { $local['AGENT_TOKEN'] } else { New-RandomString 32 })"
)
foreach ($k in "SMTP_USERNAME", "SMTP_PASSWORD", "MAIL_FROM") {
    if ($local[$k]) { $appLines += "$k=$($local[$k])" }
}
New-SecretFromLines "labgpu-app" $appLines

if (-not $local["SMTP_USERNAME"]) { Write-Host "참고: .env에 SMTP 설정이 없어 메일 알림은 꺼진 상태로 배포됩니다." }
if (-not $local["AGENT_TOKEN"]) {
    Write-Host "AGENT_TOKEN을 새로 만들었습니다. 랩서버 agent 운영자에게 따로(DM) 전달하세요:"
    Write-Host "  oc extract secret/labgpu-app --keys=AGENT_TOKEN --to=-"
}
Write-Host "완료. 값은 출력하지 않았습니다."
