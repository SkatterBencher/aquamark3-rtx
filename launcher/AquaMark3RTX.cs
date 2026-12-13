// AquaMark3 RTX launcher: licence status, menu or benchmark mode, benchmark resolution, and the CPU affinity fix.
// Build (any Windows 10/11, no SDK needed): launcher\build.cmd  ->  AquaMark3 RTX.exe
// It lives in the install folder next to aquamark.exe and BenchConfig.txt.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Management;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("AquaMark3 RTX")]
[assembly: System.Reflection.AssemblyProduct("AquaMark3 RTX")]
[assembly: System.Reflection.AssemblyVersion("0.1.0.0")]

static class Program
{
    [STAThread]
    static void Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Launcher());
    }
}

class Launcher : Form
{
    readonly string dir = AppDomain.CurrentDomain.BaseDirectory;
    readonly string licenceDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "AquaMark3");
    string LicenceFile { get { return Path.Combine(licenceDir, "License.txt"); } }

    readonly Label licenceStatus = new Label();
    readonly Button licenceFile = new Button();
    readonly Button licenceGame = new Button();
    readonly RadioButton modeMenu = new RadioButton();
    readonly RadioButton modeBench = new RadioButton();
    readonly ComboBox resolution = new ComboBox();
    readonly Label benchNote = new Label();
    readonly Button start = new Button();
    readonly Label status = new Label();

    public Launcher()
    {
        Text = "AquaMark3 RTX";
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        Font = new Font("Segoe UI", 9.5f);
        ClientSize = new Size(520, 430);
        try { Icon = Icon.ExtractAssociatedIcon(Path.Combine(dir, "aquamark.exe")); } catch { }

        var title = new Label { Text = "AquaMark3 RTX", Font = new Font("Segoe UI", 16f, FontStyle.Bold), Location = new Point(20, 14), AutoSize = true };
        var sub = new Label { Text = "AquaMark3 (2003), path-traced with NVIDIA RTX Remix", ForeColor = Color.DimGray, Location = new Point(22, 48), AutoSize = true };

        var gLic = new GroupBox { Text = "AquaMark3 licence", Location = new Point(20, 80), Size = new Size(480, 110) };
        licenceStatus.Location = new Point(14, 26); licenceStatus.Size = new Size(450, 22);
        licenceFile.Text = "Use my License.txt file..."; licenceFile.Location = new Point(14, 56); licenceFile.Size = new Size(200, 32);
        licenceGame.Text = "Enter name and key in the game..."; licenceGame.Location = new Point(222, 56); licenceGame.Size = new Size(240, 32);
        licenceFile.Click += (s, e) => CopyLicence();
        licenceGame.Click += (s, e) => RegisterInGame();
        gLic.Controls.AddRange(new Control[] { licenceStatus, licenceFile, licenceGame });

        var gMode = new GroupBox { Text = "Start", Location = new Point(20, 200), Size = new Size(480, 150) };
        modeMenu.Text = "AquaMark3 menu (normal start)"; modeMenu.Location = new Point(14, 26); modeMenu.AutoSize = true; modeMenu.Checked = true;
        modeBench.Text = "Benchmark run at this resolution:"; modeBench.Location = new Point(14, 54); modeBench.AutoSize = true;
        resolution.DropDownStyle = ComboBoxStyle.DropDownList; resolution.Location = new Point(250, 52); resolution.Size = new Size(210, 26);
        benchNote.Location = new Point(14, 86); benchNote.Size = new Size(456, 58); benchNote.ForeColor = Color.DimGray;
        modeMenu.CheckedChanged += (s, e) => UpdateUi();
        gMode.Controls.AddRange(new Control[] { modeMenu, modeBench, resolution, benchNote });

        start.Text = "Start"; start.Font = new Font("Segoe UI", 11f, FontStyle.Bold); start.Location = new Point(380, 362); start.Size = new Size(120, 40);
        start.Click += (s, e) => Run(modeBench.Checked);
        status.Location = new Point(20, 370); status.Size = new Size(350, 44); status.ForeColor = Color.DimGray;

        Controls.AddRange(new Control[] { title, sub, gLic, gMode, start, status });
        AcceptButton = start;

        FillResolutions();
        UpdateUi();
    }

    bool Licensed { get { return File.Exists(LicenceFile); } }

    void UpdateUi()
    {
        bool lic = Licensed;
        licenceStatus.Text = lic ? "Registered: " + LicenceFile : "Not registered: the menu works (1024x768 only), the benchmark run doesn't.";
        licenceStatus.ForeColor = lic ? Color.DarkGreen : Color.DarkGoldenrod;
        modeBench.Enabled = lic;
        if (!lic) modeMenu.Checked = true;
        resolution.Enabled = lic && modeBench.Checked;
        benchNote.Text = lic
            ? "The benchmark runs by itself and shows the score at the end. Only resolutions your display offers are listed; " +
              "for 4K on a smaller display, enable NVIDIA DSR first. Press Alt+X in the game for the RTX Remix menu."
            : "The benchmark run (-bench) needs AquaMark3 Professional Plus or higher. Without a licence the game " +
              "ignores it and opens the menu.";
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct DEVMODE
    {
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmDeviceName;
        public short dmSpecVersion, dmDriverVersion, dmSize, dmDriverExtra;
        public int dmFields, dmPositionX, dmPositionY, dmDisplayOrientation, dmDisplayFixedOutput;
        public short dmColor, dmDuplex, dmYResolution, dmTTOption, dmCollate;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmFormName;
        public short dmLogPixels;
        public int dmBitsPerPel, dmPelsWidth, dmPelsHeight, dmDisplayFlags, dmDisplayFrequency;
        public int dmICMMethod, dmICMIntent, dmMediaType, dmDitherType, dmReserved1, dmReserved2, dmPanningWidth, dmPanningHeight;
    }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern bool EnumDisplaySettings(string device, int mode, ref DEVMODE dm);

    void FillResolutions()
    {
        var modes = new HashSet<Tuple<int, int>>();
        var dm = new DEVMODE { dmSize = (short)Marshal.SizeOf(typeof(DEVMODE)) };
        for (int i = 0; EnumDisplaySettings(null, i, ref dm); i++)
            if (dm.dmBitsPerPel == 32 && dm.dmPelsWidth >= 1024 && dm.dmPelsHeight >= 768) modes.Add(Tuple.Create(dm.dmPelsWidth, dm.dmPelsHeight));
        var cur = new DEVMODE { dmSize = (short)Marshal.SizeOf(typeof(DEVMODE)) };
        EnumDisplaySettings(null, -1, ref cur);   // ENUM_CURRENT_SETTINGS
        foreach (var m in modes.OrderBy(m => m.Item1 * m.Item2).ThenBy(m => m.Item1))
        {
            string name = m.Item1 + " x " + m.Item2;
            if (m.Item1 == 1920 && m.Item2 == 1080) name += "  (1080p)";
            if (m.Item1 == 2560 && m.Item2 == 1440) name += "  (1440p)";
            if (m.Item1 == 3840 && m.Item2 == 2160) name += "  (4K)";
            resolution.Items.Add(new Res { W = m.Item1, H = m.Item2, Name = name });
        }
        string saved = ReadBenchResolution();
        foreach (Res r in resolution.Items)
            if ((saved != null && r.W + "x" + r.H == saved) || (saved == null && r.W == cur.dmPelsWidth && r.H == cur.dmPelsHeight)) resolution.SelectedItem = r;
        if (resolution.SelectedIndex < 0 && resolution.Items.Count > 0) resolution.SelectedIndex = resolution.Items.Count - 1;
    }

    class Res { public int W, H; public string Name; public override string ToString() { return Name; } }

    string BenchConfig { get { return Path.Combine(dir, "BenchConfig.txt"); } }

    string ReadBenchResolution()
    {
        try { var m = Regex.Match(File.ReadAllText(BenchConfig), @"(?m)^Resolution=(\d+x\d+)"); return m.Success ? m.Groups[1].Value : null; }
        catch { return null; }
    }

    void CopyLicence()
    {
        using (var d = new OpenFileDialog { Title = "Your AquaMark3 License.txt (from the licence e-mail)", Filter = "License.txt|License.txt|Text files|*.txt" })
        {
            if (d.ShowDialog(this) != DialogResult.OK) return;
            try
            {
                Directory.CreateDirectory(licenceDir);
                if (File.Exists(LicenceFile) && !d.FileName.Equals(LicenceFile, StringComparison.OrdinalIgnoreCase))
                    File.Copy(LicenceFile, LicenceFile + ".bak", true);
                if (!d.FileName.Equals(LicenceFile, StringComparison.OrdinalIgnoreCase)) File.Copy(d.FileName, LicenceFile, true);
                MessageBox.Show(this, "Copied to " + LicenceFile + ".\nAquaMark3 checks it when it starts.", Text);
            }
            catch (Exception ex) { MessageBox.Show(this, "Could not copy the licence file:\n" + ex.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error); }
        }
        UpdateUi();
    }

    void RegisterInGame()
    {
        var r = MessageBox.Show(this,
            "AquaMark3 opens its menu. There:\n\n" +
            "1. Click \"Purchase AquaMark3\".\n2. Choose your licence type.\n3. Enter the name and key from your licence e-mail.\n" +
            "4. Click \"Enter License\", then quit AquaMark3.\n\nThe game saves the licence itself; this window shows it afterwards.",
            Text, MessageBoxButtons.OKCancel, MessageBoxIcon.Information);
        if (r == DialogResult.OK) Run(false);
    }

    void Run(bool bench)
    {
        string exe = Path.Combine(dir, "aquamark.exe");
        if (!File.Exists(exe)) { MessageBox.Show(this, "aquamark.exe not found in " + dir, Text, MessageBoxButtons.OK, MessageBoxIcon.Error); return; }
        if (Process.GetProcessesByName("aquamark").Length > 0) { MessageBox.Show(this, "AquaMark3 is already running.", Text); return; }
        if (!DriverOk()) return;
        if (bench)
        {
            var res = resolution.SelectedItem as Res;
            if (res == null) return;
            try
            {
                string text = File.Exists(BenchConfig) ? File.ReadAllText(BenchConfig) : "";
                string line = "Resolution=" + res.W + "x" + res.H;
                text = Regex.IsMatch(text, @"(?m)^Resolution=.*$") ? Regex.Replace(text, @"(?m)^Resolution=.*$", line) : text.TrimEnd() + "\r\n" + line + "\r\n";
                File.WriteAllText(BenchConfig, text);
            }
            catch (Exception ex) { MessageBox.Show(this, "Could not write BenchConfig.txt:\n" + ex.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error); return; }
        }
        // An unclean exit leaves this marker; the game then asks about it at the next start.
        try { File.Delete(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"AquaMark3\touch.txt")); } catch { }

        var psi = new ProcessStartInfo(exe) { WorkingDirectory = dir, UseShellExecute = false };
        if (bench) psi.Arguments = "-bench \"" + BenchConfig + "\"";
        Process game;
        try { game = Process.Start(psi); }
        catch (Exception ex) { MessageBox.Show(this, "Could not start AquaMark3:\n" + ex.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error); return; }

        start.Enabled = licenceFile.Enabled = licenceGame.Enabled = false;
        status.Text = "AquaMark3 is running. Keep this window open: it keeps the game and RTX Remix on all CPU cores.";
        WindowState = FormWindowState.Minimized;
        var t = new Thread(() => KeepAffinity(game)) { IsBackground = true };
        t.Start();
    }

    // RTX Remix's own "driver too old" pop-up is off in our rtx.conf (rtx.automation.disableBlockingDialogBoxes, which
    // also skips its first-start guide), so check here: without a recent enough driver the game only shows black.
    const double MinDriver = 610.47;
    bool driverChecked;

    bool DriverOk()
    {
        if (driverChecked) return true;
        bool nvidia = false;
        double version = 0;
        try
        {
            using (var s = new ManagementObjectSearcher("SELECT Name, DriverVersion FROM Win32_VideoController"))
                foreach (ManagementObject o in s.Get())
                {
                    string name = (o["Name"] as string) ?? "", dv = (o["DriverVersion"] as string) ?? "";
                    if (name.IndexOf("NVIDIA", StringComparison.OrdinalIgnoreCase) < 0) continue;
                    nvidia = true;
                    // Windows driver version 32.0.16.2140 = NVIDIA 621.40: the last five digits of the last two parts.
                    string digits = string.Concat(dv.Split('.').Skip(2));
                    if (digits.Length >= 5)
                    {
                        string v = digits.Substring(digits.Length - 5);
                        version = Math.Max(version, int.Parse(v.Substring(0, 3)) + int.Parse(v.Substring(3)) / 100.0);
                    }
                }
        }
        catch { return driverChecked = true; }   // can't tell: don't block the start
        string problem = null;
        if (!nvidia)
            problem = "No NVIDIA graphics card found. AquaMark3 RTX needs an NVIDIA GeForce RTX card.";
        else if (version > 0 && version < MinDriver)
            problem = string.Format("Your NVIDIA driver is version {0:0.00}. RTX Remix needs {1:0.00} or newer; with an older driver " +
                "the game only shows a black screen. Update the driver (nvidia.com or the NVIDIA app) and try again.", version, MinDriver);
        if (problem != null &&
            MessageBox.Show(this, problem + "\n\nStart anyway?", Text, MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes)
            return false;
        return driverChecked = true;
    }

    // Started directly, aquamark.exe and NvRemixBridge.exe both end up on CPU 0 and the game starves against the
    // busy-waiting bridge. Widen both from the moment they appear until the game exits.
    void KeepAffinity(Process game)
    {
        int n = Environment.ProcessorCount;
        long mask = n >= 63 ? long.MaxValue : (1L << n) - 1;
        while (!game.HasExited)
        {
            foreach (var name in new[] { "aquamark", "NvRemixBridge" })
                foreach (var p in Process.GetProcessesByName(name))
                {
                    try { if (!p.HasExited && (long)p.ProcessorAffinity != mask) p.ProcessorAffinity = (IntPtr)mask; } catch { }
                    p.Dispose();
                }
            Thread.Sleep(20);
        }
        BeginInvoke((Action)(() =>
        {
            start.Enabled = licenceFile.Enabled = licenceGame.Enabled = true;
            status.Text = "AquaMark3 exited.";
            WindowState = FormWindowState.Normal;
            Activate();
            UpdateUi();
        }));
    }
}
