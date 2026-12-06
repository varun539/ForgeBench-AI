param(
    [string]$TeamName = "The Boys"
)

$ErrorActionPreference = "Stop"
$InvalidFileNameChars = [System.IO.Path]::GetInvalidFileNameChars()

if ([string]::IsNullOrWhiteSpace($TeamName) -or $TeamName.IndexOfAny($InvalidFileNameChars) -ge 0) {
    throw "TeamName must be a non-empty, valid folder/file name."
}

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$DistRoot = Join-Path $RepoRoot "dist"
$FolderName = "${TeamName}_Track1"
$StageRoot = Join-Path $DistRoot $FolderName
$ZipPath = Join-Path $DistRoot ($FolderName + ".zip")
$Validator = Join-Path $RepoRoot "kit/harness/validate_submission.py"

$Items = @(
    ".env.example",
    ".gitignore",
    ".python-version",
    "README.md",
    "RESULTS.md",
    "pyproject.toml",
    "uv.lock",
    "pipeline_run.json",
    "pipeline",
    "fixtures",
    "generated_tasks",
    "pipeline_tests",
    "scripts",
    "kit",
    "docs",
    "evidence"
)

Push-Location $RepoRoot
try {
    $env:PYTHONUTF8 = "1"

    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv was not found on PATH. Install uv before packaging."
    }

    Write-Host "`n[1/4] Check required submission files" -ForegroundColor Cyan
    foreach ($Item in $Items) {
        if (-not (Test-Path -LiteralPath (Join-Path $RepoRoot $Item))) {
            throw "Required submission path is missing: $Item"
        }
    }

    $TaskCount = @(
        Get-ChildItem -LiteralPath (Join-Path $RepoRoot "generated_tasks") -Directory |
        Where-Object { Test-Path (Join-Path $_.FullName "task.toml") }
    ).Count
    if ($TaskCount -ne 5) {
        throw "Expected exactly five Harbor task packages; found $TaskCount."
    }

    Write-Host "`n[2/4] Create clean submission staging folder" -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path $DistRoot | Out-Null
    if (Test-Path -LiteralPath $StageRoot) {
        Remove-Item -LiteralPath $StageRoot -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $StageRoot | Out-Null

    foreach ($Item in $Items) {
        $Source = Join-Path $RepoRoot $Item
        $Destination = Join-Path $StageRoot $Item
        $Parent = Split-Path -Parent $Destination
        New-Item -ItemType Directory -Force -Path $Parent | Out-Null
        Copy-Item -LiteralPath $Source -Destination $Destination -Recurse -Force
    }

    Write-Host "`n[3/4] Validate staged submission before creating ZIP" -ForegroundColor Cyan
    & uv run --no-active python $Validator $StageRoot
    if ($LASTEXITCODE -ne 0) {
        throw "Staged submission validation failed (exit $LASTEXITCODE). ZIP was not created."
    }

    if (Test-Path -LiteralPath $ZipPath) {
        Remove-Item -LiteralPath $ZipPath -Force
    }

    Write-Host "`n[4/4] Create and validate $FolderName.zip" -ForegroundColor Cyan
    Compress-Archive -Path (Join-Path $StageRoot "*") -DestinationPath $ZipPath -CompressionLevel Optimal
    & uv run --no-active python $Validator $ZipPath
    if ($LASTEXITCODE -ne 0) {
        Remove-Item -LiteralPath $ZipPath -Force -ErrorAction SilentlyContinue
        throw "ZIP validation failed (exit $LASTEXITCODE). The invalid ZIP was removed."
    }

    $Hash = (Get-FileHash -LiteralPath $ZipPath -Algorithm SHA256).Hash
    $SizeMB = [math]::Round((Get-Item -LiteralPath $ZipPath).Length / 1MB, 2)
    Write-Host "`nSUCCESS: $ZipPath" -ForegroundColor Green
    Write-Host "Size: $SizeMB MB"
    Write-Host "SHA-256: $Hash"
    Write-Host "The ZIP passed the repository's whole-submission validator."
}
finally {
    Pop-Location
}
