# EllisLM one-time setup. Builds a private Python in "App Files\python" with pinned packages.
# If "App Files\wheels" already has the packages, it installs from there with no internet.
param([switch]$NoSpeech)     # -NoSpeech: skip the Whisper model (Setup.exe gets the dictation model itself)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path      # ...\AI App\App Files
$models = Join-Path (Split-Path -Parent $root) "Models"
$py = Join-Path $root "python"
$wheels = Join-Path $root "wheels"
$lock = Join-Path $root "requirements.lock"
$pkgs = "ddgs", "faster-whisper", "pillow"

if (-not (Test-Path "$py\python.exe")) {
  Write-Host "Getting Python 3.11.9 (embeddable)..."
  $zip = Join-Path $env:TEMP "python-3.11.9-embed-amd64.zip"
  Invoke-WebRequest "https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip" -OutFile $zip -UseBasicParsing
  Expand-Archive $zip $py -Force
  Set-Content "$py\python311._pth" "python311.zip`r`n.`r`nLib\site-packages`r`nimport site"
  $gp = Join-Path $env:TEMP "get-pip.py"
  Invoke-WebRequest "https://bootstrap.pypa.io/get-pip.py" -OutFile $gp -UseBasicParsing
  & "$py\python.exe" $gp --no-warn-script-location
}

New-Item -ItemType Directory -Force $wheels | Out-Null
if (Test-Path $lock) {
  & "$py\python.exe" -m pip install --no-index --find-links $wheels -r $lock --no-warn-script-location
  if ($LASTEXITCODE -ne 0) {
    # "wheel" also builds the few packages that only ship as source, so the install below needs nothing else
    & "$py\python.exe" -m pip wheel -r $lock -w $wheels
    if ($LASTEXITCODE -ne 0) { Write-Host "Downloading the packages failed."; exit 1 }
    & "$py\python.exe" -m pip install --no-index --find-links $wheels -r $lock --no-warn-script-location
    if ($LASTEXITCODE -ne 0) { Write-Host "Installing the packages failed."; exit 1 }
  }
} else {
  & "$py\python.exe" -m pip download $pkgs -d $wheels
  & "$py\python.exe" -m pip install --no-index --find-links $wheels $pkgs --no-warn-script-location
  & "$py\python.exe" -m pip freeze | Where-Object { $_ -notmatch "^(pip|setuptools|wheel)==" } | Set-Content $lock
}

if ($NoSpeech) { Write-Host "Setup done."; exit 0 }
Write-Host "Getting the voice model (one time)..."
& "$py\python.exe" -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8', download_root=r'$models\whisper')"
Write-Host "Setup done."
