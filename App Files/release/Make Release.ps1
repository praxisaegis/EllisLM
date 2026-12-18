# Builds "Release\EllisLM-Windows-x64-Setup.zip" from the current app files. Re-run any time the app changes.
# Uses an explicit list of what goes in, so personal data (chats, memory, vault, models, VM, settings) can't end up in it.
param([switch]$SelfTest)      # also builds Setup-selftest.exe next to the zip, for automated testing
$ErrorActionPreference = "Stop"
$Rel   = Split-Path -Parent $MyInvocation.MyCommand.Path     # ...\App Files\release
$Files = Split-Path -Parent $Rel                             # ...\App Files
$Root  = Split-Path -Parent $Files
$stage = Join-Path $env:TEMP "EllisLMRelease\EllisLM"
$out   = Join-Path $Root "Release"
$csc   = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$ico   = "$Files\app\logo.ico"

if (Test-Path (Split-Path $stage)) { Remove-Item (Split-Path $stage) -Recurse -Force }
New-Item -ItemType Directory -Force "$stage\App Files\app", "$stage\App Files\plugins\browser", "$stage\Models", $out | Out-Null

# app code
Get-ChildItem "$Files\app" -File | Where-Object { $_.Extension -in ".py", ".html", ".js", ".css", ".svg", ".ico" } | Copy-Item -Destination "$stage\App Files\app"
Copy-Item "$Files\plugins\browser\ai_app_plugin.py", "$Files\plugins\browser\plugin.json" -Destination "$stage\App Files\plugins\browser"
Copy-Item "$Rel\plugins.default.json" "$stage\App Files\plugins\plugins.json"
foreach ($s in "agents", "browser", "connections", "security-audit") { New-Item -ItemType Directory -Force "$stage\App Files\skills\$s" | Out-Null; Copy-Item "$Files\skills\$s\SKILL.md" "$stage\App Files\skills\$s" }
Copy-Item "$Files\Setup.ps1", "$Files\requirements.lock", "$Rel\Install.ps1" -Destination "$stage\App Files"
Copy-Item "$Root\README.md", "$Root\TERMS.md", "$Root\LICENSE", "$Root\THIRD-PARTY-NOTICES.md" -Destination $stage
"AI models are stored here. Setup downloads the first ones." | Set-Content "$stage\Models\README.txt"

# exes: winexe = no console window, win32icon embeds the icon
function Build($target, $src, $extra) { & $csc /nologo /optimize+ /target:winexe "/win32icon:$ico" "/win32manifest:$Rel\Setup.manifest" "/out:$target" $extra $src; if ($LASTEXITCODE) { throw "Compiling $src failed" } }
$ref = @("/r:System.Windows.Forms.dll", "/r:System.Drawing.dll", "/r:System.Web.Extensions.dll", "/resource:$ico,logo.ico")
Build "$stage\EllisLM.exe" "$Files\launcher.cs" @()
Build "$stage\Setup.exe" "$Rel\Setup.cs" $ref
if ($SelfTest) { Build "$out\Setup-selftest.exe" "$Rel\Setup.cs" ($ref + "/define:SELFTEST") }

$zip = Join-Path $out "EllisLM-Windows-x64-Setup.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path $stage -DestinationPath $zip -CompressionLevel Optimal
$digest = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
"$digest  $(Split-Path $zip -Leaf)" | Set-Content -Encoding ascii -LiteralPath (Join-Path $out "SHA256SUMS.txt")
Write-Output "Built $zip ($([math]::Round((Get-Item $zip).Length / 1KB)) KB)"
Get-ChildItem $stage -Recurse -File | ForEach-Object { $_.FullName.Replace("$stage\", "") }
