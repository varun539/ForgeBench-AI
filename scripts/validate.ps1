param(
    [switch]$SkipUnitTests
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location $RepoRoot

try {
    $env:PYTHONUTF8 = "1"

    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv was not found on PATH. Install uv, then rerun scripts/validate.ps1."
    }

    Write-Host "`n[1/5] Sync locked dependencies" -ForegroundColor Cyan
    & uv sync --locked
    if ($LASTEXITCODE -ne 0) { throw "uv sync --locked failed (exit $LASTEXITCODE)." }

    $TaskDirs = @(
        Get-ChildItem -LiteralPath (Join-Path $RepoRoot "generated_tasks") -Directory |
        Where-Object { Test-Path (Join-Path $_.FullName "task.toml") } |
        Sort-Object Name |
        ForEach-Object { $_.FullName }
    )

    if ($TaskDirs.Count -ne 5) {
        throw "Expected exactly five generated task packages; found $($TaskDirs.Count)."
    }

    Write-Host "`n[2/5] Check Harbor package structure for all five tasks" -ForegroundColor Cyan
    & uv run --no-active python kit/harness/check_structure.py @TaskDirs
    if ($LASTEXITCODE -ne 0) { throw "Task structure validation failed (exit $LASTEXITCODE)." }

    if (-not $SkipUnitTests) {
        Write-Host "`n[3/5] Run pipeline unit tests" -ForegroundColor Cyan
        & uv run --no-active python -m unittest discover -s pipeline_tests -p "test_*.py" -v
        if ($LASTEXITCODE -ne 0) { throw "Pipeline unit tests failed (exit $LASTEXITCODE)." }
    }
    else {
        Write-Host "`n[3/5] Unit tests skipped by request" -ForegroundColor Yellow
    }

    Write-Host "`n[4/5] Run whole-submission completeness and secret checks" -ForegroundColor Cyan
    & uv run --no-active python kit/harness/validate_submission.py .
    if ($LASTEXITCODE -ne 0) { throw "Whole-submission validation failed (exit $LASTEXITCODE)." }

    Write-Host "`n[5/5] Validation complete" -ForegroundColor Green
    Write-Host "The offline checks passed. This script does not rerun Docker-based Harbor certification, mutation tests, or the model benchmark."
    Write-Host "See evidence/certification_final/ and RESULTS.md for the committed certification record."
}
catch {
    Write-Error $_
    exit 1
}
finally {
    Pop-Location
}
