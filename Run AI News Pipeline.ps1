Add-Type -AssemblyName System.Windows.Forms

$answer = [System.Windows.Forms.MessageBox]::Show(
    "Run the complete AI news pipeline now? The pipeline may send a video to Telegram and, if approved there, publish it to configured accounts.",
    "Run AI News Pipeline",
    [System.Windows.Forms.MessageBoxButtons]::YesNo,
    [System.Windows.Forms.MessageBoxIcon]::Question
)

if ($answer -ne [System.Windows.Forms.DialogResult]::Yes) {
    exit 0
}

$projectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $projectDir

if (Get-Command python -ErrorAction SilentlyContinue) {
    & python "src/pipeline.py"
    $runExitCode = $LASTEXITCODE
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 "src/pipeline.py"
    $runExitCode = $LASTEXITCODE
} else {
    Write-Host "Python was not found. Install Python or add it to PATH, then try again." -ForegroundColor Red
    $runExitCode = 1
}

Write-Host ""
if ($runExitCode -eq 0) {
    Write-Host "Pipeline finished." -ForegroundColor Green
} else {
    Write-Host "Pipeline exited with code $runExitCode." -ForegroundColor Yellow
}
Read-Host "Press Enter to close this window"
exit $runExitCode
