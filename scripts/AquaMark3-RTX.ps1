<#
.SYNOPSIS
  Start AquaMark3 under RTX Remix with the game and the Remix bridge spread over all CPU cores.
.NOTES
  Started directly, aquamark.exe and NvRemixBridge.exe both end up pinned to CPU 0, and the game's threads
  starve against the busy-waiting bridge. This script widens both from the moment they appear until the game
  exits, so keep its window open.
  -Bench runs the automated benchmark with BenchConfig.txt (needs a registered AquaMark3; unregistered, the
  game ignores it and opens the menu).
#>
param(
  [switch]$Bench,
  [string]$BenchConfig = (Join-Path $PSScriptRoot 'BenchConfig.txt')
)
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
$exe = Join-Path $dir 'aquamark.exe'

# An unclean exit leaves this marker behind; the game then asks about it at the next start.
$touch = Join-Path $env:LOCALAPPDATA 'AquaMark3\touch.txt'
if (Test-Path $touch) { Remove-Item $touch -Force }

$n = [Environment]::ProcessorCount
$mask = if ($n -ge 63) { [int64]::MaxValue } else { ([int64]1 -shl $n) - 1 }

if ($Bench) {
  $game = Start-Process -FilePath $exe -ArgumentList '-bench', $BenchConfig -WorkingDirectory $dir -PassThru
} else {
  $game = Start-Process -FilePath $exe -WorkingDirectory $dir -PassThru
}
Write-Host ("AquaMark3 started (pid {0}); keeping it and the Remix bridge on all {1} CPU cores. Keep this window open." -f $game.Id, $n)

while (-not $game.HasExited) {
  foreach ($p in @(Get-Process -Name 'aquamark', 'NvRemixBridge' -ErrorAction SilentlyContinue)) {
    try {
      if (-not $p.HasExited -and [int64]$p.ProcessorAffinity -ne $mask) { $p.ProcessorAffinity = [IntPtr]$mask }
    } catch { }
  }
  Start-Sleep -Milliseconds 20
}
Write-Host 'AquaMark3 exited.'
