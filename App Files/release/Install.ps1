# EllisLM install logic. Setup.exe runs this hidden and shows its progress; it never opens a window itself.
#   -Action Scan      prints what this PC has and which models fit
#   -Action Install   installs everything into the folder this was unzipped to
# Lines starting with @@ are for Setup.exe:  @@scan|json   @@step|id|run/done/skip/warn|text   @@prog|id|percent|text   @@fail|text
# Everything else is log text. Nothing is sent anywhere.
param(
  [ValidateSet("Scan", "Install")][string]$Action = "Scan",
  [string]$Models = "",          # comma-separated Ollama model names to download, first one becomes the default
  [switch]$Vm,
  [switch]$Isolated              # for testing: own Ollama port, no user settings, no shortcuts
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$env:WSL_UTF8 = "1"
$Files = Split-Path -Parent $MyInvocation.MyCommand.Path        # ...\App Files
$Root  = Split-Path -Parent $Files
$ModelDir = Join-Path $Root "Models"
$Port = if ($Isolated) { 11999 } else { 11434 }
$VmName = "AI-VM"

function Say($t) { [Console]::Out.WriteLine($t) }
function Step($id, $state, $text) { Say "@@step|$id|$state|$text" }
function Prog($id, $pct, $text) { Say ("@@prog|{0}|{1}|{2}" -f $id, [int]$pct, $text) }
function Stop-Install($text) { Say "@@fail|$text"; exit 1 }
function GB($b) { [math]::Round($b / 1GB, 1) }
function Size($b) { if ($b -ge 1GB) { "{0:0.0} GB" -f ($b / 1GB) } else { "{0:0} MB" -f ($b / 1MB) } }

# Run a program, logging its output line by line. Returns the exit code.
function Run($exe, [string[]]$argv, [scriptblock]$onLine) {
  $old = $ErrorActionPreference; $ErrorActionPreference = "Continue"
  try { & $exe @argv 2>&1 | ForEach-Object { $l = "$_".Trim(); if ($l) { Say $l; if ($onLine) { & $onLine $l | Out-Null } } } | Out-Null; $c = $LASTEXITCODE }
  finally { $ErrorActionPreference = $old }
  return $c
}

function Get-File($url, $dest, $id) {
  $part = "$dest.part"
  for ($try = 1; ; $try++) {
    try {
      $have = 0; if (Test-Path $part) { $have = (Get-Item $part).Length }
      $rq = [Net.HttpWebRequest]::Create($url); $rq.UserAgent = "EllisLM-Setup"; $rq.Timeout = 60000; $rq.ReadWriteTimeout = 60000
      if ($have) { $rq.AddRange([long]$have) }
      $rs = $rq.GetResponse()
      if ($have -and [int]$rs.StatusCode -ne 206) { $have = 0 }
      $total = $have + $rs.ContentLength
      $in = $rs.GetResponseStream()
      $out = New-Object IO.FileStream $part, $(if ($have) { [IO.FileMode]::Append } else { [IO.FileMode]::Create })
      try {
        $buf = New-Object byte[] 1048576; $done = $have; $last = [DateTime]::MinValue
        while (($n = $in.Read($buf, 0, $buf.Length)) -gt 0) {
          $out.Write($buf, 0, $n); $done += $n
          if (([DateTime]::Now - $last).TotalMilliseconds -gt 300) { $last = [DateTime]::Now; Prog $id (100 * $done / [math]::Max(1, $total)) "$(Size $done) of $(Size $total)" }
        }
      } finally { $out.Close(); $in.Close(); $rs.Close() }
      if ($rs.ContentLength -gt 0 -and $done -lt $total) { throw "the download was cut short" }
      Move-Item $part $dest -Force
      return
    } catch {
      Say "Download problem ($try): $($_.Exception.Message)"
      if ("$($_.Exception.Message)" -match "416") { Remove-Item $part -Force -ErrorAction SilentlyContinue }
      if ($try -ge 4) { throw "Couldn't download from $(([Uri]$url).Host). Check your internet connection and try again." }
      Start-Sleep (3 * $try)
    }
  }
}

function Test-Ollama { try { $r = [Net.WebRequest]::Create("http://127.0.0.1:$Port/api/version"); $r.Timeout = 2000; $r.GetResponse().Close(); $true } catch { $false } }

function Find-Ollama {
  $p = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
  if (Test-Path $p) { return $p }
  $c = Get-Command ollama.exe -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
}

function Pull-Model($name, $id) {
  for ($try = 1; ; $try++) {
    try {
      $rq = [Net.HttpWebRequest]::Create("http://127.0.0.1:$Port/api/pull"); $rq.Method = "POST"; $rq.ContentType = "application/json"; $rq.Timeout = 120000; $rq.ReadWriteTimeout = 300000
      $b = [Text.Encoding]::UTF8.GetBytes((@{ model = $name; stream = $true } | ConvertTo-Json -Compress))
      $s = $rq.GetRequestStream(); $s.Write($b, 0, $b.Length); $s.Close()
      $rd = New-Object IO.StreamReader $rq.GetResponse().GetResponseStream()
      $tot = @{}; $got = @{}; $last = [DateTime]::MinValue; $ok = $false
      try {
        while ($null -ne ($line = $rd.ReadLine())) {
          if (-not $line) { continue }
          $j = $line | ConvertFrom-Json
          if ($j.error) { throw $j.error }
          if ($j.status -eq "success") { $ok = $true }
          if ($j.digest -and $j.total) {
            $tot[$j.digest] = [double]$j.total; $got[$j.digest] = [double]$(if ($j.completed) { $j.completed } else { 0 })
            if (([DateTime]::Now - $last).TotalMilliseconds -gt 300) {
              $last = [DateTime]::Now
              $t = ($tot.Values | Measure-Object -Sum).Sum; $g = ($got.Values | Measure-Object -Sum).Sum
              Prog $id (100 * $g / [math]::Max(1, $t)) "$(Size $g) of $(Size $t)"
            }
          } elseif ($j.status -match "verifying|writing") { Prog $id -1 "Checking the download" }
        }
      } finally { $rd.Close() }
      if ($ok) { return }
      throw "the download was cut short"
    } catch {
      Say "Model download problem ($try): $($_.Exception.Message)"
      if ("$($_.Exception.Message)" -match "does not exist|not found") { throw "The model $name isn't available from Ollama any more." }
      if ($try -ge 5) { throw "Couldn't finish downloading $name. Try again and it continues where it stopped." }
      Start-Sleep (4 * $try)
    }
  }
}

# ================================================================ scan
function Get-Scan {
  $cs = Get-CimInstance Win32_ComputerSystem; $cpus = @(Get-CimInstance Win32_Processor)
  $ram = [math]::Round($cs.TotalPhysicalMemory / 1GB)
  $free = [math]::Floor((New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($Root))).AvailableFreeSpace / 1GB)
  $gpu = ""; $vram = 0; $vendor = "none"
  try {
    $smi = (& nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits 2>$null | Select-Object -First 1)
    if ($smi) { $p = $smi.Split(","); $gpu = $p[0].Trim(); $vram = [math]::Round([double]$p[1] / 1024, 1); $vendor = "nvidia" }
  } catch {}
  if ($vendor -eq "none") {     # the registry holds the real VRAM size (WMI caps it at 4 GB)
    foreach ($k in (Get-ChildItem "HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}" -ErrorAction SilentlyContinue)) {
      $pr = Get-ItemProperty $k.PSPath -ErrorAction SilentlyContinue
      $m = if ($pr) { $pr."HardwareInformation.qwMemorySize" }
      if ($m) { $v = [math]::Round([double]$m / 1GB, 1); if ($v -gt $vram) { $vram = $v; $gpu = $pr.DriverDesc } }
    }
    if ($gpu -match "AMD|Radeon") { $vendor = "amd" } elseif ($gpu -match "Intel") { $vendor = "intel" }
  }
  $use = if ($vendor -in "nvidia", "amd") { $vram } else { 0 }
  # abl/std sizes are the real download sizes in GB, checked December 2026
  $tiers = @(
    @{ name = "Smart (35B)"; abl = "huihui_ai/qwen3.5-abliterated:35b-a3b"; std = "qwen3.5:35b-a3b"; ablGb = 22.2; stdGb = 20.6; runs = (($use -ge 10 -and $ram -ge 24) -or $ram -ge 48) },
    @{ name = "Fast (9B)";   abl = "huihui_ai/qwen3.5-abliterated:9b";      std = "qwen3.5:9b";      ablGb = 6.1;  stdGb = 6.1;  runs = ($use -ge 7 -or $ram -ge 16) },
    @{ name = "Light (4B)";  abl = "huihui_ai/qwen3.5-abliterated:4B";      std = "qwen3.5:4b";      ablGb = 3.1;  stdGb = 3.1;  runs = ($use -ge 3 -or $ram -ge 8) },
    @{ name = "Tiny (2B)";   abl = "huihui_ai/qwen3.5-abliterated:2B";      std = "qwen3.5:2b";      ablGb = 1.8;  stdGb = 2.5;  runs = $true }
  )
  $pick = $tiers.Count - 1
  for ($i = 0; $i -lt $tiers.Count; $i++) { if ($tiers[$i].runs -and ($tiers[$i].ablGb + $tiers[$i].stdGb + 15) -le $free) { $pick = $i; break } }
  $wsl = $false
  try { $wp = Start-Process wsl.exe -ArgumentList "--status" -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $env:TEMP "ellis-wsl.txt") -ErrorAction Stop; if ($wp.WaitForExit(8000)) { $wsl = ($wp.ExitCode -eq 0) } else { try { $wp.Kill() } catch {} } } catch {}   # wsl --status can hang on some PCs
  $scan = @{ cpu = ($cpus[0].Name -replace "\s+", " ").Trim(); threads = ($cpus | Measure-Object NumberOfLogicalProcessors -Sum).Sum; ram = $ram; gpu = $gpu; vram = $vram
             slow = ($use -eq 0); free = $free; drive = [IO.Path]::GetPathRoot($Root); wsl = $wsl; ollama = [bool](Find-Ollama); pick = $pick; tiers = $tiers }
  Say ("@@scan|" + ($scan | ConvertTo-Json -Compress -Depth 4))
}

# Gives a shortcut the same app ID as the app's window, so pinning the running app pins EllisLM and not its Python.
$LnkId = @"
using System; using System.Runtime.InteropServices; using System.Runtime.InteropServices.ComTypes;
public static class LnkId {
  [StructLayout(LayoutKind.Sequential, Pack=4)] struct Key { public Guid f; public uint p; }
  [StructLayout(LayoutKind.Sequential)] struct Var { public ushort vt; public ushort a,b,c; public IntPtr p; public IntPtr q; }
  [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IStore { void GetCount(out uint c); void GetAt(uint i, out Key k); void GetValue(ref Key k, out Var v); void SetValue(ref Key k, ref Var v); void Commit(); }
  public static void Set(string lnk, string id) {
    object o = Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("00021401-0000-0000-C000-000000000046")));
    ((IPersistFile)o).Load(lnk, 2);
    var k = new Key { f = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), p = 5 };
    var v = new Var { vt = 31, p = Marshal.StringToCoTaskMemUni(id) };
    ((IStore)o).SetValue(ref k, ref v); ((IStore)o).Commit(); ((IPersistFile)o).Save(lnk, true);
    Marshal.FreeCoTaskMem(v.p); Marshal.FinalReleaseComObject(o);
  }
}
"@

# ================================================================ install
function Install-All {
  $want = @($Models.Split(",") | Where-Object { $_.Trim() } | ForEach-Object { $_.Trim() })
  New-Item -ItemType Directory -Force $ModelDir | Out-Null
  "Terms of Use and License accepted on $(Get-Date -Format s)" | Set-Content (Join-Path $Files "terms-accepted.txt")

  # ---- Ollama
  Step "ollama" "run" "Looking for Ollama"
  $ollama = Find-Ollama
  if (-not $ollama) {
    $inst = Join-Path $env:TEMP "OllamaSetup.exe"
    Get-File "https://ollama.com/download/OllamaSetup.exe" $inst "ollama"
    $sig = Get-AuthenticodeSignature $inst
    Say "Ollama installer signature: $($sig.Status) $($sig.SignerCertificate.Subject)"
    if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Ollama") { Remove-Item $inst -Force; throw "The Ollama installer failed its signature check, so it wasn't run. Try again later." }
    Prog "ollama" -1 "Installing"
    $p = Start-Process $inst -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait -PassThru
    Say "Ollama installer exit code: $($p.ExitCode)"
    Remove-Item $inst -Force -ErrorAction SilentlyContinue
    $ollama = Find-Ollama
    if (-not $ollama) { throw "Ollama didn't install. Get it from ollama.com, then run Setup again." }
  }
  Prog "ollama" -1 "Starting"
  $env:OLLAMA_MODELS = $ModelDir
  if ($Isolated) { $env:OLLAMA_HOST = "127.0.0.1:$Port" }
  else {
    [Environment]::SetEnvironmentVariable("OLLAMA_MODELS", $ModelDir, "User")     # models live in this folder from now on
    Get-Process ollama, "ollama app" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep 2
  }
  $srv = Start-Process -WindowStyle Hidden $ollama -ArgumentList "serve" -PassThru
  Say "@@ollama|$($srv.Id)"
  for ($i = 0; $i -lt 60 -and -not (Test-Ollama); $i++) { Start-Sleep 1 }
  if (-not (Test-Ollama)) { throw "Ollama is installed but didn't start. Restart the PC and run Setup again." }
  Step "ollama" "done" "Ready"

  # ---- the app's own Python
  Step "app" "run" "Getting Python"
  $script:seen = 0; $total = @(Get-Content (Join-Path $Files "requirements.lock") | Where-Object { $_ -match "==" }).Count
  $c = Run "powershell.exe" @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $Files "Setup.ps1"), "-NoSpeech") {
    param($l)
    if ($l -match "^(Collecting|Processing) ") { $script:seen++; Prog "app" ([math]::Min(99, 50 * $script:seen / $total)) "Package $([math]::Min($script:seen, 2 * $total)) of $(2 * $total)" }
  }
  $pyw = Join-Path $Files "python\pythonw.exe"
  if ($c -ne 0 -or -not (Test-Path $pyw)) { throw "The app's Python didn't set up. Check your internet connection and try again." }
  $c = Run (Join-Path $Files "python\python.exe") @("-c", "import webview, vosk, psutil, ddgs, playwright, PIL, pypdf; print('packages ok')")
  if ($c -ne 0) { throw "Some app packages didn't install correctly. Try again." }
  Copy-Item $pyw (Join-Path $Files "python\EllisLM.exe") -Force         # gives the app its own name in Task Manager
  $key = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
  $wv = @("HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\$key", "HKCU:\Software\Microsoft\EdgeUpdate\Clients\$key") | Where-Object { (Get-ItemProperty $_ -ErrorAction SilentlyContinue).pv -match "[1-9]" }
  if (-not $wv) {
    $boot = Join-Path $env:TEMP "MicrosoftEdgeWebview2Setup.exe"
    Get-File "https://go.microsoft.com/fwlink/p/?LinkId=2124703" $boot "app"
    if ((Get-AuthenticodeSignature $boot).Status -ne "Valid") { throw "The WebView2 installer failed its signature check, so it wasn't run." }
    Prog "app" -1 "Installing WebView2"
    Start-Process $boot -ArgumentList "/silent", "/install" -Wait
  }
  Step "app" "done" "Ready"

  # ---- dictation model
  Step "voice" "run" "Downloading"
  $vosk = Join-Path $ModelDir "vosk"
  if (-not (Test-Path (Join-Path $vosk "am"))) {
    try {
      $z = Join-Path $env:TEMP "vosk-model-small-en-us-0.15.zip"; $x = Join-Path $ModelDir "vosk-unpack"
      Get-File "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip" $z "voice"
      Expand-Archive $z $x -Force
      Move-Item (Join-Path $x "vosk-model-small-en-us-0.15") $vosk -Force
      Remove-Item $x, $z -Recurse -Force -ErrorAction SilentlyContinue
      Step "voice" "done" "Ready"
    } catch { Say "$_"; Step "voice" "warn" "Skipped. Dictation won't work until you run Setup again" }
  } else { Step "voice" "done" "Ready" }

  # ---- models
  for ($i = 0; $i -lt $want.Count; $i++) {
    Step "model$i" "run" "Starting"
    Pull-Model $want[$i] "model$i"
    Step "model$i" "done" "Ready"
  }

  # ---- VM (optional: a failure here doesn't stop the install)
  if ($Vm) {
    Step "vm" "run" "Downloading Ubuntu"
    Prog "vm" -1 "Downloading Ubuntu"
    try {
      $have = @(& wsl.exe -l -q) -contains $VmName
      if (-not $have) {
        $disk = Join-Path $Files "vm\disk"; New-Item -ItemType Directory -Force $disk | Out-Null
        $c = Run "wsl.exe" @("--install", "Ubuntu-24.04", "--name", $VmName, "--location", $disk, "--no-launch") { param($l) if ($l -match "(\d+(\.\d+)?)\s?%") { Prog "vm" ([double]$matches[1]) "Downloading Ubuntu" } }
        if ($c -ne 0) { throw "wsl --install ended with code $c" }
      }
      Prog "vm" -1 "Installing Linux tools"
      $c = Run "wsl.exe" @("-d", $VmName, "-u", "root", "--", "bash", "-c", "export DEBIAN_FRONTEND=noninteractive; apt-get update -qq && apt-get install -y -qq python3 python3-pip python3-venv git curl wget build-essential nano unzip >/dev/null && echo VM ready")
      if ($c -ne 0) { throw "setting up Linux ended with code $c" }
      Step "vm" "done" "Ready"
    } catch { Say "$_"; Step "vm" "warn" "Didn't finish. PC mode still works; run Setup again to retry" }
  }

  # ---- settings and shortcuts (an existing config keeps its own values)
  Step "finish" "run" "Saving settings"
  $cfgPath = Join-Path $Files "config.json"; $cfg = @{}
  if (Test-Path $cfgPath) { try { (Get-Content $cfgPath -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $cfg[$_.Name] = $_.Value } } catch {} }
  if ($want.Count) { $cfg.model = $want[0] } elseif (-not $cfg.model) { $cfg.model = "huihui_ai/qwen3.5-abliterated:9b" }
  if (-not $cfg.vm_name) { $cfg.vm_name = $VmName }
  $cfg.ollama_url = "http://127.0.0.1:$Port"
  [IO.File]::WriteAllText($cfgPath, ($cfg | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))      # no BOM: Python reads this file
  if (-not $Isolated) {
    Add-Type $LnkId
    $ws = New-Object -ComObject WScript.Shell
    foreach ($dir in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
      $l = $ws.CreateShortcut((Join-Path $dir "EllisLM.lnk")); $l.TargetPath = Join-Path $Root "EllisLM.exe"; $l.WorkingDirectory = $Root
      $l.IconLocation = Join-Path $Files "app\logo.ico"; $l.Save()
      try { [LnkId]::Set((Join-Path $dir "EllisLM.lnk"), "Johny.AIApp") } catch { Say "Shortcut ID: $_" }
    }
  }
  Step "finish" "done" "Ready"
}

try { if ($Action -eq "Scan") { Get-Scan } else { Install-All } ; exit 0 }
catch { Say "$($_ | Out-String)"; Say $_.ScriptStackTrace; Stop-Install $_.Exception.Message }
