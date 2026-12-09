<#
Voice Lab installer for Windows 10 and 11 (64-bit).

Run it from the Voice Lab folder, in PowerShell:
    powershell -ExecutionPolicy Bypass -File .\install.ps1

What it does, in order:
  1. Checks for Python 3.10 to 3.13 (offers to install 3.13 with winget if there is none).
  2. Checks for ffmpeg (offers to install it with winget if it's missing).
  3. Works out how much it will download and asks before downloading anything.
  4. Makes a private Python environment and installs CPU PyTorch and Chatterbox into it.
  5. Copies the program, guide and reading passage, downloads the Chatterbox weights.
  6. Adds the "voicelab" command to your PATH.
Run it again to repair. Your workspace (voice, outputs) is never touched.
The weights come straight from Hugging Face to this PC (never from the Voice Lab repo),
once; updates never download them again.

Options:
  -InstallDir <path>   program, Python environment and weights (default %LOCALAPPDATA%\VoiceLab)
  -Workspace <path>    your files: reference clip, outputs, settings (default ~\VoiceLab)
  -Yes                 don't ask, answer yes
  -NoPath              don't add voicelab to PATH (for tests)
  -Update              used by "voicelab update": new program files and changed packages only,
                       no questions, no Python/ffmpeg changes, never the weights
#>
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "VoiceLab"),
    [string]$Workspace = (Join-Path $HOME "VoiceLab"),
    [switch]$Yes,
    [switch]$NoPath,
    [switch]$Update
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest is very slow with the progress bar on
$Src = $PSScriptRoot
$TorchVersion = "2.6.0"
$TorchIndex = "https://download.pytorch.org/whl/cpu"
$Weights = @("ve.safetensors", "t3_cfg.safetensors", "s3gen.safetensors", "tokenizer.json", "conds.pt")
# Measured on a clean install (see GUIDE): torch CPU wheels, then everything else.
$TorchGB = 0.21
$PackagesGB = 0.25
$VenvDiskGB = 1.9

function Say([string]$msg) { Write-Host $msg }
function Step([string]$msg) { Write-Host ""; Write-Host "== $msg" -ForegroundColor Cyan }
function Fail([string]$msg) { Write-Host ""; Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }
function Confirm-Step([string]$question) {
    if ($Yes) { return $true }
    $a = Read-Host "$question [Y/n]"
    return ($a -eq "" -or $a -match "^(y|yes)$")
}
function Update-SessionPath {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}
function Invoke-Native([string]$exe, [string[]]$arguments, [string]$what) {
    # Native tools (pip, winget) print warnings on stderr: don't let PowerShell 5.1 treat them as fatal.
    $ErrorActionPreference = "Continue"
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { Fail "$what failed (exit code $LASTEXITCODE). Scroll up for the reason, then run install.ps1 again." }
}

if (-not $Src -or -not (Test-Path (Join-Path $Src "app\voicelab.py"))) {
    Fail "Run install.ps1 from inside the Voice Lab folder (it needs the app folder next to it)."
}
if (-not [Environment]::Is64BitOperatingSystem) { Fail "Voice Lab needs 64-bit Windows." }
$Version = (Get-Content (Join-Path $Src "VERSION") -Raw).Trim()

Write-Host ""
Write-Host "Voice Lab $Version installer" -ForegroundColor Yellow
Say "Program and weights: $InstallDir"
Say "Your files:          $Workspace"

$Venv = Join-Path $InstallDir "venv"
$VenvPy = Join-Path $Venv "Scripts\python.exe"
$ModelsDir = Join-Path $InstallDir "models"
if ($Update) {
    if (-not (Test-Path $VenvPy)) { Fail "No Voice Lab install in $InstallDir to update. Run install.ps1 without -Update." }
    $Yes = $true
    Step "Updating to ${Version}: program files and changed packages only (the voice model is kept)"
} else {

# ---------- 1. Python ----------
Step "Checking Python (3.10 to 3.13)"
function Find-Python {
    $tries = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in "3.13", "3.12", "3.11", "3.10") { $tries += , @("py", "-$v") }
    }
    if (Get-Command python -ErrorAction SilentlyContinue) { $tries += , @("python") }
    foreach ($t in $tries) {
        $exe = $t[0]
        $pre = @()
        if ($t.Count -gt 1) { $pre = $t[1..($t.Count - 1)] }
        try {
            $out = & $exe @pre -c "import sys, struct; print(sys.executable); print('%d.%d' % sys.version_info[:2]); print(struct.calcsize('P') * 8)" 2>$null
        } catch { continue }
        if ($LASTEXITCODE -ne 0 -or -not $out -or $out.Count -lt 3) { continue }
        $ver = [version]$out[1]
        if ($ver -ge [version]"3.10" -and $ver -le [version]"3.13" -and $out[2] -eq "64") {
            return @{ Exe = $out[0]; Version = $out[1] }
        }
    }
    return $null
}
$NeedPython = $false
$Python = $null
if (Test-Path $VenvPy) {
    Say "Found the Voice Lab Python environment from an earlier install: it will be updated."
} else {
    $Python = Find-Python
    if ($Python) {
        Say "Found Python $($Python.Version): $($Python.Exe)"
    } else {
        $NeedPython = $true
        Say "No 64-bit Python 3.10 to 3.13 found. (3.14 isn't supported by Chatterbox's pinned PyTorch yet.)"
    }
}

# ---------- 2. ffmpeg ----------
Step "Checking ffmpeg"
$NeedFfmpeg = -not (Get-Command ffmpeg -ErrorAction SilentlyContinue)
if ($NeedFfmpeg) { Say "ffmpeg not found. It's used to import MP3, M4A and video files as your reference." }
else { Say "Found ffmpeg: $((Get-Command ffmpeg).Source)" }
$HasWinget = [bool](Get-Command winget -ErrorAction SilentlyContinue)
if (($NeedPython -or $NeedFfmpeg) -and -not $HasWinget) {
    if ($NeedPython) { Fail "Install 64-bit Python 3.13 from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run install.ps1 again." }
    Say "winget isn't available, so ffmpeg will be skipped. WAV and FLAC references still work."
    $NeedFfmpeg = $false
}

# ---------- 3. Download size ----------
Step "Working out the download size"
$CachedWeights = Get-ChildItem -Path (Join-Path $ModelsDir "hub\models--ResembleAI--chatterbox\snapshots") -Recurse -File -ErrorAction SilentlyContinue |
    Where-Object { $Weights -contains $_.Name }
$WeightsGB = 0.0
if (@($CachedWeights).Count -ge $Weights.Count) {
    Say "Chatterbox weights: already downloaded"
} else {
    try {
        $tree = Invoke-RestMethod -Uri "https://huggingface.co/api/models/ResembleAI/chatterbox/tree/main" -TimeoutSec 30
        $bytes = ($tree | Where-Object { $Weights -contains $_.path } | Measure-Object -Property size -Sum).Sum
        $WeightsGB = [math]::Round($bytes / 1e9, 2)
    } catch {
        $WeightsGB = 3.19
        Say "(Couldn't reach Hugging Face to check, using the last known size.)"
    }
    Say ("Chatterbox weights (Hugging Face):  {0,5:N2} GB" -f $WeightsGB)
}
$PkgGB = 0.0
if (-not (Test-Path $VenvPy)) { $PkgGB = $TorchGB + $PackagesGB }
Say ("PyTorch CPU + Chatterbox packages:  {0,5:N2} GB" -f $PkgGB)
$ExtraGB = 0.0
if ($NeedPython) { $ExtraGB += 0.03; Say ("Python 3.13 (winget):               {0,5:N2} GB" -f 0.03) }
if ($NeedFfmpeg) { $ExtraGB += 0.10; Say ("ffmpeg (winget):                    {0,5:N2} GB" -f 0.10) }
$TotalGB = $WeightsGB + $PkgGB + $ExtraGB
Write-Host ("Total download: about {0:N1} GB" -f $TotalGB) -ForegroundColor Yellow
$DiskGB = $WeightsGB + $(if ($PkgGB -gt 0) { $VenvDiskGB } else { 0 })
$Drive = (Split-Path -Qualifier ([IO.Path]::GetFullPath($InstallDir))).TrimEnd(":")
$FreeGB = [math]::Round((Get-PSDrive $Drive).Free / 1e9, 1)
Say ("Disk space needed: about {0:N1} GB. Free on {1}: {2:N1} GB." -f $DiskGB, $Drive, $FreeGB)
if ($FreeGB -lt $DiskGB + 1) { Fail "Not enough free disk space. Free up some space or use -InstallDir on another drive." }
if (-not (Confirm-Step "Download and install now?")) { Say "Nothing was installed."; exit 0 }

# ---------- install Python / ffmpeg if needed ----------
if ($NeedPython) {
    Step "Installing Python 3.13 with winget"
    Invoke-Native "winget" @("install", "--id", "Python.Python.3.13", "-e", "--scope", "user",
        "--accept-source-agreements", "--accept-package-agreements") "Installing Python"
    Update-SessionPath
    $Python = Find-Python
    if (-not $Python) { Fail "Python was installed but can't be found yet. Open a new PowerShell window and run install.ps1 again." }
    Say "Python $($Python.Version): $($Python.Exe)"
}
if ($NeedFfmpeg) {
    Step "Installing ffmpeg with winget"
    & winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
    Update-SessionPath
    if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { Say "ffmpeg ready." }
    else { Say "ffmpeg didn't install. Voice Lab still works; import WAV or FLAC files." }
}
}  # end of the first-install checks

# ---------- 4. Python environment ----------
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
if (-not (Test-Path $VenvPy)) {
    Step "Making Voice Lab's own Python environment"
    Invoke-Native $Python.Exe @("-m", "venv", $Venv) "Making the Python environment"
}
Step "Installing PyTorch $TorchVersion (CPU)"
if (-not $Update) {
    Invoke-Native $VenvPy @("-m", "pip", "install", "--disable-pip-version-check", "--upgrade", "pip") "Updating pip"
}
Invoke-Native $VenvPy @("-m", "pip", "install", "--disable-pip-version-check",
    "torch==$TorchVersion", "torchaudio==$TorchVersion", "--index-url", $TorchIndex) "Installing PyTorch"
Step "Installing Chatterbox and the audio packages"
Invoke-Native $VenvPy @("-m", "pip", "install", "--disable-pip-version-check",
    "-r", (Join-Path $Src "requirements.txt")) "Installing Chatterbox"

# ---------- 5. Program files and weights ----------
Step "Copying the program and guide"
$App = Join-Path $InstallDir "app"
if (Test-Path $App) { Remove-Item -Recurse -Force $App }
New-Item -ItemType Directory -Force -Path $App | Out-Null
Copy-Item (Join-Path $Src "app\*.py") $App
foreach ($f in "VERSION", "GUIDE.pdf", "REFERENCE-PASSAGE.txt", "LICENSE", "THIRD-PARTY-NOTICES.md") {
    $p = Join-Path $Src $f
    if (Test-Path $p) { Copy-Item $p $InstallDir -Force } else { Say "Missing from the download: $f" }
}

if (-not $Update) {
    Step "Downloading the Chatterbox weights from Hugging Face (about $WeightsGB GB, resumes if stopped)"
    $env:HF_HOME = $ModelsDir
    $env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
    Invoke-Native $VenvPy @((Join-Path $App "fetch_weights.py")) "Downloading the weights"
}

# Where this install came from, so "voicelab update" can fetch new releases from that git clone.
$Info = [ordered]@{
    version = $Version; source = $Src; workspace = $Workspace; no_path = [bool]$NoPath
    installed = (Get-Date -Format "yyyy-MM-ddTHH:mm:ss"); from_git = (Test-Path (Join-Path $Src ".git"))
}
$Info | ConvertTo-Json | Set-Content -Path (Join-Path $InstallDir "install.json") -Encoding UTF8
Remove-Item (Join-Path $InstallDir "update-check.json") -ErrorAction SilentlyContinue
if (-not $Info.from_git) {
    Say "Note: this folder isn't a git clone, so 'voicelab update' won't work. See GUIDE section 3."
}

# ---------- 6. The voicelab command ----------
Step "Adding the voicelab command"
$Bin = Join-Path $InstallDir "bin"
New-Item -ItemType Directory -Force -Path $Bin | Out-Null
$Cmd = @"
@echo off
rem voicelab: made by install.ps1. Run "voicelab help".
set "VOICELAB_WORKSPACE=$Workspace"
set "HF_HOME=$ModelsDir"
set "HF_HUB_DISABLE_SYMLINKS_WARNING=1"
"$VenvPy" "$App\voicelab.py" %*
"@
Set-Content -Path (Join-Path $Bin "voicelab.cmd") -Value $Cmd -Encoding ASCII
if (-not $NoPath) {
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not $userPath) { $userPath = "" }
    if (($userPath -split ";") -notcontains $Bin) {
        [Environment]::SetEnvironmentVariable("Path", ($userPath.TrimEnd(";") + ";" + $Bin).TrimStart(";"), "User")
        Say "Added $Bin to your PATH."
    }
    $env:Path = "$env:Path;$Bin"
}

Step "Checking the install"
Invoke-Native $VenvPy @("-c", "import chatterbox.tts, sounddevice, soundfile, pyloudnorm, perth; print('  packages ok')") "The package check"
& (Join-Path $Bin "voicelab.cmd") status
if ($LASTEXITCODE -ne 0) { Fail "voicelab didn't start." }

Write-Host ""
Write-Host ""
if ($Update) { Write-Host "Voice Lab is updated to $Version." -ForegroundColor Green; exit 0 }
Write-Host "Voice Lab $Version is installed." -ForegroundColor Green
if ($NoPath) {
    Say "Run it with: & `"$Bin\voicelab.cmd`" setup"
} else {
    Say "Open a NEW terminal window, then run:  voicelab setup"
}
Say "The guide: voicelab guide  (or $InstallDir\GUIDE.pdf)"
