param(
  [Parameter(Mandatory = $true)]
  [string]$AppDirectory,
  [switch]$DevelopmentBuild
)

$ErrorActionPreference = 'Stop'
$AppDirectory = (Resolve-Path $AppDirectory).Path
$exe = Join-Path $AppDirectory 'TransCore.exe'
$ffmpeg = Join-Path $AppDirectory 'ffmpeg\bin\ffmpeg.exe'
$ffprobe = Join-Path $AppDirectory 'ffmpeg\bin\ffprobe.exe'
$temp = Join-Path $env:RUNNER_TEMP 'transcore-windows-smoke'
New-Item -ItemType Directory -Path $temp -Force | Out-Null
$uiProcess = $null

function Assert($condition, [string]$message) {
  if (-not $condition) { throw $message }
}

function Get-WindowTitles {
  [TransCoreWindowProbe]::VisibleTitles()
}

Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public static class TransCoreWindowProbe {
  delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumWindowsProc callback, IntPtr extra);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr hWnd, StringBuilder text, int count);
  public static string[] VisibleTitles() {
    var titles = new List<string>();
    EnumWindows((hWnd, lParam) => {
      if (IsWindowVisible(hWnd)) {
        var text = new StringBuilder(512);
        GetWindowText(hWnd, text, text.Capacity);
        if (text.Length > 0) titles.Add(text.ToString());
      }
      return true;
    }, IntPtr.Zero);
    return titles.ToArray();
  }
}
'@

try {
  Assert (Test-Path $exe) 'TransCore.exe is missing from the build output.'
  Assert (Test-Path $ffmpeg) 'Bundled ffmpeg.exe is missing.'
  Assert (Test-Path $ffprobe) 'Bundled ffprobe.exe is missing.'
  Assert (-not (Test-Path (Join-Path $AppDirectory 'TransCore.license'))) 'A generic demo license must not ship in the customer package.'
  $batchFiles = @(Get-ChildItem $AppDirectory -Recurse -Filter '*.bat')
  Assert ($batchFiles.Count -eq 0) 'Customer package must not contain batch files.'

  $check = Start-Process -FilePath $exe -ArgumentList '--check' -WorkingDirectory $AppDirectory -PassThru -Wait
  if ($DevelopmentBuild) {
    Assert ($check.ExitCode -eq 0) "The development build should pass --check without activation; got $($check.ExitCode)."
  } else {
    Assert ($check.ExitCode -eq 3) "An unactivated customer package should fail the license check with exit 3; got $($check.ExitCode)."
  }
  & $ffmpeg -hide_banner -version
  Assert ($LASTEXITCODE -eq 0) 'Bundled FFmpeg did not start.'
  & $ffprobe -hide_banner -version
  Assert ($LASTEXITCODE -eq 0) 'Bundled ffprobe did not start.'

  $webviewSetup = Join-Path $AppDirectory 'WebView2Setup.exe'
  $installer = Start-Process -FilePath $webviewSetup -ArgumentList '/silent /install' -PassThru -Wait
  Assert (($installer.ExitCode -eq 0) -or ($installer.ExitCode -eq 3010)) "WebView2 Runtime installation failed with exit code $($installer.ExitCode)."
  $uiConfig = Join-Path $temp 'ui.yaml'
  @'
server:
  host: 127.0.0.1
  port: 18081
channels: []
'@ | Set-Content -Path $uiConfig -Encoding UTF8
  $uiProcess = Start-Process -FilePath $exe -ArgumentList @('--config', $uiConfig) -WorkingDirectory $AppDirectory -PassThru
  $windowFound = $false
  for ($i = 0; $i -lt 45; $i++) {
    if ($uiProcess.HasExited) { throw "Desktop executable exited early with code $($uiProcess.ExitCode)." }
    if (@(Get-WindowTitles) -contains 'TransCore') { $windowFound = $true; break }
    Start-Sleep -Seconds 1
  }
  Assert $windowFound 'The packaged executable did not create its native desktop window.'
  $baseUrl = 'http://127.0.0.1:18081'
  $status = Invoke-RestMethod "$baseUrl/api/license" -TimeoutSec 5
  if ($DevelopmentBuild) {
    Assert ($status.valid -and $status.type -eq 'development') 'The development build should report its unlicensed development state.'
  } else {
    Assert (-not $status.valid) 'The customer package should wait for a customer-specific activation key.'
    Assert ($status.machine_id.Length -eq 32) 'TransCore did not expose the PC ID needed to issue a key.'
  }
  $dashboard = Invoke-WebRequest "$baseUrl/" -TimeoutSec 5
  if (-not $DevelopmentBuild) {
    Assert ($dashboard.Content.Contains('Activate TransCore') -and $dashboard.Content.Contains('PC ID')) 'The locked dashboard must show activation instructions and the PC ID.'
  }
  Write-Host 'PASS: packaged EXE, native window, FFmpeg, expected license mode, and no batch files.'
}
finally {
  if ($uiProcess -and -not $uiProcess.HasExited) { Stop-Process -Id $uiProcess.Id -Force -ErrorAction SilentlyContinue }
}
