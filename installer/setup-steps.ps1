<#
  Install steps run by the AquaMark3 RTX setup (installer\AquaMark3-RTX.iss). Not meant to be started by hand.
  -Stage copy    copy the player's AquaMark3 folder into the install folder (before setup adds its own files)
  -Stage finish  terrain setting in pak\data1.pak, terrain height file, rtx.conf from its template
  Writes a log to <InstallDir>\AquaMark3-RTX-setup.log and exits 1 with the message on stderr when a step fails.
#>
param(
  [Parameter(Mandatory = $true)][ValidateSet('copy', 'finish')][string]$Stage,
  [Parameter(Mandatory = $true)][string]$InstallDir,
  [string]$GameDir
)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $InstallDir | Out-Null
$log = Join-Path $InstallDir 'AquaMark3-RTX-setup.log'
function Log($t) { Add-Content -Path $log -Value ((Get-Date -Format 'HH:mm:ss') + ' ' + $t) }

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

try {
  if ($Stage -eq 'copy') {
    Log "copy: $GameDir -> $InstallDir"
    foreach ($f in 'aquamark.exe', 'fmod.dll', 'direcpll.dll', 'pak\data0.pak', 'pak\data1.pak') {
      if (-not (Test-Path (Join-Path $GameDir $f))) { throw "$f not found in $GameDir" }
    }
    # The game folder only; skip anything a previous Remix setup left in it.
    $skip = 'd3d9.dll', 'd3d9.dll.bak', 'd3d9.ini', 'dxwrapper.dll', 'dxwrapper.ini', 'rtx.conf', 'user.conf', 'dxvk.conf', '.trex', 'rtx-remix'
    Get-ChildItem -LiteralPath $GameDir -Force | Where-Object { $skip -notcontains $_.Name } | ForEach-Object {
      Copy-Item -LiteralPath $_.FullName -Destination $InstallDir -Recurse -Force
    }
    Log 'copy: done'
  } else {
    $exe = Join-Path $InstallDir 'aquamark.exe'
    $pak = Join-Path $InstallDir 'pak\data1.pak'
    $md5 = (Get-FileHash $pak -Algorithm MD5).Hash.ToLower()
    if ($md5 -ne $StockData1) { Log "data1.pak is not the known stock file (MD5 $md5); trying anyway" }
    Log ('terrain setting: ' + [Am3Pak]::PatchTerrainResolution($pak))
    $height = Join-Path $InstallDir 'am3_terrain_height.bin'
    [Am3Pak]::WriteHeightFile($exe, $pak, $height)
    Log "height file: $height"
    $tpl = Join-Path $InstallDir 'rtx.conf.template'
    $conf = [System.IO.File]::ReadAllText($tpl).Replace('@HEIGHT_FILE@', $height.Replace('\', '/'))
    [System.IO.File]::WriteAllText((Join-Path $InstallDir 'rtx.conf'), $conf)
    Log 'rtx.conf written'
  }
} catch {
  Log ('FAILED: ' + $_.Exception.Message)
  [Console]::Error.WriteLine($_.Exception.Message)
  exit 1
}
exit 0
