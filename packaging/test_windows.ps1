# Installs BEAT by clicking through the setup window like a person would, tries it, and
# removes it again. Saves a picture of every step. Only for a throwaway computer.
#     test_windows.ps1 -Setup BEAT-2.1.0-setup.exe -Pictures folder
param([Parameter(Mandatory)] [string] $Setup, [Parameter(Mandatory)] [string] $Pictures)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms, System.Drawing
New-Item -ItemType Directory -Force $Pictures | Out-Null
$Pictures = (Resolve-Path $Pictures).Path
$script:number = 0

function Save-Screen([string] $name) {
    $script:number++
    $area = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bitmap = New-Object System.Drawing.Bitmap $area.Width, $area.Height
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    $graphics.CopyFromScreen($area.Location, [System.Drawing.Point]::Empty, $area.Size)
    $bitmap.Save("$Pictures\$($script:number)-$name.png")
    $graphics.Dispose(); $bitmap.Dispose()
}

function Find-Window([string] $title) {
    $all = [System.Windows.Automation.AutomationElement]::RootElement.FindAll(
        [System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)
    $all | Where-Object { $_.Current.Name -like $title } | Select-Object -First 1
}

function Find-Button($window, [string] $pattern) {
    $isButton = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::Button)
    $window.FindAll([System.Windows.Automation.TreeScope]::Descendants, $isButton) |
        Where-Object { $_.Current.IsEnabled -and ($_.Current.Name -replace "&", "") -match $pattern } |
        Select-Object -First 1
}

function Assert($condition, [string] $what) {
    if (-not $condition) { Save-Screen "failed"; throw "FAILED: $what" }
    Write-Host "ok: $what"
}

Write-Host "=== Install, clicking through the window"
Start-Process $Setup
$clicked = @()
$deadline = (Get-Date).AddMinutes(3)
while ("Finish" -notin $clicked -and (Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 700
    $window = Find-Window "Setup - BEAT*"
    if (-not $window) { continue }
    $button = Find-Button $window "^(Next|Install|Finish)"
    if (-not $button) { continue }
    $label = ($button.Current.Name -replace "[^A-Za-z]", "")
    Save-Screen "setup-$label"
    $button.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    Write-Host "clicked $label"
    $clicked += $label
}
Assert ("Install" -in $clicked -and "Finish" -in $clicked) "went through the setup window"

$app = "$env:LOCALAPPDATA\Programs\BEAT"
$shortcuts = "$([Environment]::GetFolderPath('Programs'))\BEAT.lnk", "$([Environment]::GetFolderPath('Desktop'))\BEAT.lnk"
Assert (Test-Path "$app\BEAT.exe") "the program is installed"
foreach ($shortcut in $shortcuts) { Assert (Test-Path $shortcut) "shortcut $shortcut" }

Write-Host "=== BEAT opens after Finish"
$deadline = (Get-Date).AddSeconds(60)
do { Start-Sleep 1; $window = Find-Window "BEAT 2*" } until ($window -or (Get-Date) -gt $deadline)
Assert $window "the BEAT window is open"
Start-Sleep 3
Save-Screen "beat"
Get-Process BEAT | ForEach-Object { $_.CloseMainWindow() | Out-Null }
Start-Sleep 3
Assert (-not (Get-Process BEAT -ErrorAction SilentlyContinue)) "BEAT closes"

Write-Host "=== Find the simulated pulsar, started from the desktop shortcut"
$target = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcuts[1]).TargetPath
$test = Start-Process $target -ArgumentList "--self-test", "`"$Pictures\self-test.png`"" -PassThru
$null = $test.Handle   # otherwise PowerShell forgets the exit code
Assert ($test.WaitForExit(90000) -and $test.ExitCode -eq 0) "the simulated pulsar was found"
Assert (Test-Path "$Pictures\self-test.png") "a picture of the window was saved"

Write-Host "=== Remove"
Start-Process "$app\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait
$deadline = (Get-Date).AddSeconds(60)   # the uninstaller goes on in a copy of itself
while ((Test-Path "$app\BEAT.exe") -and (Get-Date) -lt $deadline) { Start-Sleep 1 }
Start-Sleep 2
foreach ($path in @("$app\BEAT.exe", "$app\_internal") + $shortcuts) {
    Assert (-not (Test-Path $path)) "removed $path"
}
Write-Host "=== Everything worked"
