param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[0-9a-f]{40}$')]
    [string]$Revision,
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
# Explicit namespace prevents accidental execution in another project.
$run = @{
    apiVersion = 'tekton.dev/v1'
    kind = 'PipelineRun'
    metadata = @{ generateName = 'labgpu-ci-'; namespace = 'team2' }
    spec = @{
        pipelineRef = @{ name = 'labgpu-ci' }
        taskRunTemplate = @{ serviceAccountName = 'labgpu-ci-runner' }
        timeouts = @{ pipeline = '45m0s'; tasks = '40m0s' }
        params = @(@{ name = 'revision'; value = $Revision })
    }
}
$createArgs = @('create', '-f', '-')
if ($DryRun) { $createArgs += '--dry-run=server' }
$run | ConvertTo-Json -Depth 10 | oc @createArgs
if ($LASTEXITCODE -ne 0) { throw 'PipelineRun creation failed' }
