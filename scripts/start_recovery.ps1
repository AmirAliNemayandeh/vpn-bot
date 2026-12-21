$ErrorActionPreference = 'Stop'
$repositoryPath = Split-Path -Parent $PSScriptRoot
$Host.UI.RawUI.WindowTitle = 'AF_VPNN_bot recovery'
Set-Location -LiteralPath $repositoryPath
Write-Host 'AF_VPNN_bot recovery setup'
Write-Host 'Input is hidden. Enter the bot token, primary numeric admin ID,'
Write-Host 'optional extra admin IDs (Enter to skip), payment card number and cardholder.'
Write-Host 'Credentials stay in memory. Keep this window and the computer running.'
Write-Host 'The existing inventory encryption key is read from the local protected backup.'
& (Join-Path $repositoryPath '.venv/Scripts/python.exe') -m scripts.run_standby --db (Join-Path $repositoryPath '.private/standby-recovery.sqlite3') --take-over
