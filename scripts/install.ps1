<#
.SYNOPSIS
  Install AquaMark3 RTX: copy your AquaMark3 into a new folder and add the RTX Remix runtime, mod and configs.
.DESCRIPTION
  Your AquaMark3 folder is not changed. In the new folder this script
    1. copies the game and checks that the AquaMark3 Vista/x64 patch is applied,
    2. changes one setting in pak\data1.pak (terrain MinimumResolution 30 -> 60),
    3. writes am3_terrain_height.bin from the height tiles in pak\data1.pak,
    4. adds the RTX Remix runtime (from -RuntimeZip or -RuntimeDir), the mod and the configs.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -GameDir "C:\Program Files (x86)\AquaMark3" -RuntimeZip runtime.zip
#>
param(
  [Parameter(Mandatory = $true)][string]$GameDir,
  [string]$InstallDir = (Join-Path $env:USERPROFILE 'AquaMark3-RTX'),
  [string]$RuntimeZip,
  [string]$RuntimeDir,
  [switch]$Force
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot

# AquaMark3 Vista/x64 patch (2008): SHA256 of the patched files.
$PatchedExe = '84b1fa57341dd676bbca0c731aba2b2b4bb2a5792d6e03d8db5b9bd8105164c5'
$PatchedPll = '8bc95e00d2a3a62d1ac064c20166bed74f24df694b3d4af3f5f66ae26a3cd3ed'
# MD5 of the stock pak\data1.pak (before our one-setting change).
$StockData1 = 'cb903310eb680df60a25181d6cb26630'

Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Text;
using System.Collections.Generic;

// AquaMark3 MASSIVEFILE .pak: 0x54-byte header, then per file a 0x84-byte record (obfuscated name[128] + size),
// then the file data back to back. The 64-byte key is a string inside aquamark.exe (read from your copy).
public static class Am3Pak {
  static int IndexOf(byte[] h, byte[] n) {
    for (int i = 0; i <= h.Length - n.Length; i++) {
      int j = 0;
      while (j < n.Length && h[i + j] == n[j]) j++;
      if (j == n.Length) return i;
    }
    return -1;
  }

  public static Dictionary<string, long[]> Table(string exe, byte[] pak) {
    byte[] e = File.ReadAllBytes(exe);
    int at = IndexOf(e, Encoding.ASCII.GetBytes("pJKj3w4DoM"));
    if (at < 0) throw new Exception("pak key not found in " + exe);
    byte[] key = new byte[64];
    Array.Copy(e, at, key, 0, 64);
    if (Encoding.ASCII.GetString(pak, 0, 11) != "MASSIVEFILE") throw new Exception("not a MASSIVEFILE pak");
    int n = BitConverter.ToInt32(pak, 0x10);
    long pos = 0x54 + (long)n * 0x84;
    var t = new Dictionary<string, long[]>();
    for (int i = 0; i < n; i++) {
      int rec = 0x54 + i * 0x84;
      int s = (int)((-29 - 31 * i) ^ unchecked((int)0xFFFFFFE5)) & 63;
      var name = new StringBuilder();
      for (int j = 0; j < 128; j++) {
        if (pak[rec + j] == 0) break;
        int c = (pak[rec + j] - key[(s + j) % 64]) & 255;
        if (c == 0) break;
        name.Append((char)c);
      }
      int k = ((0x41 + 13 * i) ^ 0x1B74) % 60;
      uint size = unchecked(BitConverter.ToUInt32(pak, rec + 128) - BitConverter.ToUInt32(key, k));
      t[name.ToString()] = new long[] { pos, size };
      pos += size;
    }
    if (pos != pak.Length) throw new Exception("pak size check failed");
    return t;
  }

  // 4x4 tiles of 257x257 24-bit TGA, z = (R + G / 256) * 4, 4 units per sample -> uint32 n, float spacing, n*n float32.
  public static void WriteHeightFile(string exe, string pakPath, string outPath) {
    byte[] pak = File.ReadAllBytes(pakPath);
    var t = Table(exe, pak);
    const int N = 1025;
    float[] z = new float[N * N];
    for (int r = 0; r < 4; r++) {
      for (int c = 0; c < 4; c++) {
        long[] f = t["map/aquamark/terrain/hmap_" + r + "_" + c + ".tga"];
        int p = (int)f[0];
        int idLen = pak[p], type = pak[p + 2], w = BitConverter.ToUInt16(pak, p + 12), h = BitConverter.ToUInt16(pak, p + 14), bpp = pak[p + 16], desc = pak[p + 17];
        if (type != 2 || w != 257 || h != 257 || bpp != 24) throw new Exception("unexpected height tile format");
        bool top = (desc & 0x20) != 0;
        int data = p + 18 + idLen;
        for (int y = 0; y < 257; y++) {
          int fileRow = top ? 256 - y : y;   // row 0 = bottom
          for (int x = 0; x < 257; x++) {
            int q = data + (fileRow * 257 + x) * 3;
            z[(r * 256 + y) * N + c * 256 + x] = (pak[q + 2] + pak[q + 1] / 256.0f) * 4.0f;
          }
        }
      }
    }
    using (var o = new BinaryWriter(File.Create(outPath))) {
      o.Write((uint)N);
      o.Write(4.0f);
      foreach (float v in z) o.Write(v);
    }
  }

  // terrain.des MinimumResolution 30 -> 60 (one character). Returns "patched", "already" or throws.
  public static string PatchTerrainResolution(string pakPath) {
    byte[] pak = File.ReadAllBytes(pakPath);
    byte[] from = Encoding.ASCII.GetBytes("MinimumResolution\t= 30.0"), to = Encoding.ASCII.GetBytes("MinimumResolution\t= 60.0");
    if (IndexOf(pak, to) >= 0) return "already";
    int i = IndexOf(pak, from);
    if (i < 0) throw new Exception("terrain MinimumResolution setting not found in " + pakPath);
    using (var fs = new FileStream(pakPath, FileMode.Open, FileAccess.Write)) {
      fs.Position = i + from.Length - 4;
      fs.WriteByte((byte)'6');
    }
    return "patched";
  }
}
'@

function Step($t) { Write-Host "== $t" -ForegroundColor Cyan }
function Sha256($p) { (Get-FileHash $p -Algorithm SHA256).Hash.ToLower() }

if (-not $RuntimeZip -and -not $RuntimeDir) { throw 'Give -RuntimeZip (the release package) or -RuntimeDir (an unpacked runtime).' }
foreach ($f in 'aquamark.exe', 'fmod.dll', 'direcpll.dll', 'pak\data0.pak', 'pak\data1.pak') {
  if (-not (Test-Path (Join-Path $GameDir $f))) { throw "$f not found in $GameDir - is this an AquaMark3 install?" }
}
if ((Test-Path $InstallDir) -and -not $Force) { throw "$InstallDir exists. Use -Force to install over it." }

Step "1/4 copying AquaMark3 from $GameDir to $InstallDir"
New-Item -ItemType Directory -Force $InstallDir | Out-Null
Copy-Item -Path (Join-Path $GameDir '*') -Destination $InstallDir -Recurse -Force
$exe = Join-Path $InstallDir 'aquamark.exe'
if ((Sha256 $exe) -ne $PatchedExe -or (Sha256 (Join-Path $InstallDir 'direcpll.dll')) -ne $PatchedPll) {
  Write-Warning ('aquamark.exe / direcpll.dll are not the AquaMark3 Vista/x64 patch versions. Copy the two patched files ' +
    "into $InstallDir (or apply the patch to your install and run this again); without them the game doesn't start on 64-bit Windows.")
}

Step '2/4 terrain setting in pak\data1.pak'
$pak = Join-Path $InstallDir 'pak\data1.pak'
$md5 = (Get-FileHash $pak -Algorithm MD5).Hash.ToLower()
if ($md5 -ne $StockData1) { Write-Warning "data1.pak is not the known stock file (MD5 $md5); trying anyway." }
Write-Host ('   ' + [Am3Pak]::PatchTerrainResolution($pak))

Step '3/4 terrain height file'
$height = Join-Path $InstallDir 'am3_terrain_height.bin'
[Am3Pak]::WriteHeightFile($exe, $pak, $height)
Write-Host "   $height"

Step '4/4 RTX Remix runtime, mod and configs'
if ($RuntimeZip) {
  Expand-Archive -Path $RuntimeZip -DestinationPath $InstallDir -Force
} else {
  Copy-Item -Path (Join-Path $RuntimeDir '*') -Destination $InstallDir -Recurse -Force
}
if (-not (Test-Path (Join-Path $InstallDir '.trex\d3d9.dll'))) { throw 'runtime incomplete: .trex\d3d9.dll missing' }
$modDst = Join-Path $InstallDir 'rtx-remix\mods\am3_upscaled'
New-Item -ItemType Directory -Force $modDst | Out-Null
Copy-Item -Path (Join-Path $repo 'mod\am3_upscaled\*') -Destination $modDst -Recurse -Force
foreach ($f in 'user.conf', 'BenchConfig.txt') { Copy-Item (Join-Path $repo "config\$f") $InstallDir -Force }
$conf = Get-Content (Join-Path $repo 'config\rtx.conf') -Raw
$conf = $conf.Replace('@HEIGHT_FILE@', ($height -replace '\\', '/'))
[System.IO.File]::WriteAllText((Join-Path $InstallDir 'rtx.conf'), $conf)
Copy-Item (Join-Path $repo 'scripts\AquaMark3-RTX.ps1') $InstallDir -Force
Copy-Item (Join-Path $repo 'scripts\Start-AquaMark3-RTX.cmd') $InstallDir -Force

Write-Host ''
Write-Host "Done. Start: $InstallDir\Start-AquaMark3-RTX.cmd (then run the benchmark from the menu)" -ForegroundColor Green
