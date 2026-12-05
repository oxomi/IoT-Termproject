# Run after oc apply -n team2 -k labgpu-app/ci. Token values never go to files/stdout.
$ErrorActionPreference = 'Stop'
$repo = 'oxomi/IoT-Termproject'
$server = oc whoami --show-server
if ($LASTEXITCODE -ne 0) { throw 'OpenShift login required' }
$server.Trim() | gh secret set LABGPU_OPENSHIFT_SERVER --repo $repo
if ($LASTEXITCODE -ne 0) { throw 'Could not save API server secret' }

# Bounded token for the class project; the API server may shorten the requested duration.
$ciToken = oc create token labgpu-ci-dispatcher -n team2 --duration=720h
if ($LASTEXITCODE -ne 0 -or -not $ciToken) { throw 'Could not issue dispatcher token' }
try {
    $ciToken.Trim() | gh secret set LABGPU_OPENSHIFT_TOKEN --repo $repo
    if ($LASTEXITCODE -ne 0) { throw 'Could not save dispatcher token' }
    $payload = $ciToken.Trim().Split('.')[1].Replace('-', '+').Replace('_', '/')
    $payload = $payload.PadRight($payload.Length + ((4 - $payload.Length % 4) % 4), '=')
    $claims = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($payload)) | ConvertFrom-Json
    $expiry = [DateTimeOffset]::FromUnixTimeSeconds($claims.exp).ToUniversalTime()
    Write-Host "GitHub CI secrets configured. Token expires (UTC): $($expiry.ToString('u'))"
} finally {
    $ciToken = $null
    $payload = $null
    $claims = $null
}
