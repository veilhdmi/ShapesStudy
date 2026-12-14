# Opens ShapesStudy in its own Edge app window and pins it always-on-top.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
          "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $edge) { throw 'Microsoft Edge was not found.' }

# A dedicated profile keeps this window separate from your normal browsing and lets the flags below apply.
$profileDir = Join-Path $env:LOCALAPPDATA 'ShapesStudy\edge-profile'
$url = ([System.Uri](Join-Path $here 'index.html')).AbsoluteUri
Start-Process $edge -ArgumentList @(
  "--app=$url", "--user-data-dir=`"$profileDir`"", '--allow-file-access-from-files',
  '--window-size=600,800', '--no-first-run', '--no-default-browser-check')

Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text;
public static class ShapesStudyWin {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr l);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
  public static IntPtr Find(string title) {
    IntPtr found = IntPtr.Zero;
    EnumWindows((h, l) => {
      if (!IsWindowVisible(h)) return true;
      var sb = new StringBuilder(256); GetWindowText(h, sb, 256);
      if (sb.ToString().StartsWith(title)) { found = h; return false; }
      return true;
    }, IntPtr.Zero);
    return found;
  }
}
"@

# Wait for the window to show the page title, then set HWND_TOPMOST (no move, no resize).
for ($i = 0; $i -lt 80; $i++) {
  $h = [ShapesStudyWin]::Find('ShapesStudy')
  if ($h -ne [IntPtr]::Zero) { [void][ShapesStudyWin]::SetWindowPos($h, [IntPtr](-1), 0, 0, 0, 0, 0x0003); exit 0 }
  Start-Sleep -Milliseconds 250
}
Write-Warning 'Window not found; it opened but is not pinned on top.'
