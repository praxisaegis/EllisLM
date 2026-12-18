// EllisLM Setup: a small native window around "App Files\Install.ps1", which runs hidden in the background.
// Built with the csc.exe that ships with Windows (.NET Framework 4, C# 5), so nothing extra is needed to run it.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;

[assembly: AssemblyTitle("EllisLM Setup")]
[assembly: AssemblyProduct("EllisLM")]
[assembly: AssemblyCopyright("MIT License")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Look
{
    public static readonly Color Bg = Color.FromArgb(0x14, 0x13, 0x13), Rail = Color.FromArgb(0x10, 0x0f, 0x0f), Panel = Color.FromArgb(0x1e, 0x1c, 0x1c),
        Raised = Color.FromArgb(0x30, 0x2c, 0x2c), Line = Color.FromArgb(0x45, 0x40, 0x40), Text = Color.FromArgb(0xf0, 0xec, 0xe8),
        Dim = Color.FromArgb(0xc3, 0xbc, 0xba), Faint = Color.FromArgb(0xa2, 0x9a, 0x99), Accent = Color.FromArgb(0xec, 0xb4, 0xb7),
        Ok = Color.FromArgb(0x84, 0xdc, 0xa5), Warn = Color.FromArgb(0xf8, 0xca, 0x6e), Err = Color.FromArgb(0xff, 0x86, 0x7d);
    public static Font Head = new Font("Bahnschrift", 17f), Body = new Font("Segoe UI", 9.75f), Small = new Font("Segoe UI", 8.75f), Bold = new Font("Segoe UI Semibold", 9.75f);
    public static float Scale = 1f;
    public static int S(int px) { return (int)Math.Round(px * Scale); }
}

// Flat button: accent for the main action, outline for the rest.
class Btn : Button
{
    public bool Main;
    bool over, down;
    public Btn(string text, bool main)
    {
        Text = text; Main = main; Font = Look.Bold; Cursor = Cursors.Hand; BackColor = Look.Bg;
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true);
    }
    protected override void OnMouseEnter(EventArgs e) { over = true; Invalidate(); base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { over = down = false; Invalidate(); base.OnMouseLeave(e); }
    protected override void OnMouseDown(MouseEventArgs e) { down = true; Invalidate(); base.OnMouseDown(e); }
    protected override void OnMouseUp(MouseEventArgs e) { down = false; Invalidate(); base.OnMouseUp(e); }
    protected override void OnEnabledChanged(EventArgs e) { Invalidate(); base.OnEnabledChanged(e); }
    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.Clear(Parent == null ? Look.Bg : Parent.BackColor);
        Color fill = Main ? Look.Accent : Look.Panel, text = Main ? Color.FromArgb(0x1b, 0x15, 0x12) : Look.Text;
        if (!Enabled) { fill = Look.Panel; text = Color.FromArgb(0x6e, 0x67, 0x65); }
        else if (down) fill = ControlPaint.Dark(fill, 0.02f);
        else if (over) fill = Main ? ControlPaint.Light(fill, 0.4f) : Look.Raised;
        var r = new Rectangle(0, 0, Width - 1, Height - 1);
        using (var b = new SolidBrush(fill)) e.Graphics.FillRectangle(b, r);
        using (var p = new Pen(Focused ? Look.Text : (Main && Enabled ? fill : Look.Line))) e.Graphics.DrawRectangle(p, r);
        TextRenderer.DrawText(e.Graphics, Text, Font, r, text, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
    }
}

// Thin progress line. Percent below zero means "working, no total yet".
class Bar : Control
{
    int pct; float phase; Color color = Look.Accent;
    readonly Timer t = new Timer { Interval = 40 };
    public Bar()
    {
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true);
        t.Tick += delegate { phase = (phase + 0.015f) % 1f; Invalidate(); };
    }
    public void Set(int p, Color c) { pct = Math.Min(100, p); color = c; t.Enabled = p < 0 && Visible; Invalidate(); }
    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.Clear(Look.Raised);
        using (var b = new SolidBrush(color))
        {
            if (pct < 0) { int w = Width / 4; e.Graphics.FillRectangle(b, (int)(phase * (Width + w)) - w, 0, w, Height); }
            else e.Graphics.FillRectangle(b, 0, 0, Width * pct / 100, Height);
        }
    }
}

// One thing being installed: name, status, progress line.
class Row : Panel
{
    readonly Label name = new Label(), status = new Label();
    readonly Bar bar = new Bar();
    public string State = "wait";
    public Row(string title)
    {
        Height = Look.S(42); BackColor = Look.Bg;
        name.Text = title; name.Font = Look.Body; name.ForeColor = Look.Faint; name.AutoEllipsis = true;
        status.Text = "Waiting"; status.Font = Look.Small; status.ForeColor = Look.Faint; status.TextAlign = ContentAlignment.TopRight; status.AutoEllipsis = true;
        Controls.Add(name); Controls.Add(status); Controls.Add(bar);
    }
    protected override void OnResize(EventArgs e)
    {
        base.OnResize(e);
        int half = State == "warn" ? Width / 3 : Width * 11 / 20;
        name.SetBounds(0, Look.S(8), half, Look.S(20)); status.SetBounds(half, Look.S(9), Width - half, Look.S(20)); bar.SetBounds(0, Look.S(32), Width, Look.S(3));
    }
    public void Set(string state, string text)
    {
        State = state; status.Text = text;
        name.ForeColor = state == "wait" ? Look.Faint : Look.Text;
        status.ForeColor = state == "done" ? Look.Ok : state == "warn" ? Look.Warn : state == "fail" ? Look.Err : Look.Dim;
        if (state == "run") bar.Set(-1, Look.Accent); else bar.Set(state == "wait" ? 0 : 100, state == "done" ? Look.Ok : state == "warn" ? Look.Warn : Look.Err);
        OnResize(EventArgs.Empty);
    }
    public void Progress(int pct, string text) { status.Text = pct >= 0 ? pct + "%   " + text : text; bar.Set(pct, Look.Accent); }
}

class Setup : Form
{
    [DllImport("uxtheme.dll", CharSet = CharSet.Unicode)] static extern int SetWindowTheme(IntPtr h, string app, string ids);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int attr, ref int val, int size);

    readonly string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    readonly string script;
    readonly bool isolated;
    readonly Panel rail = new Panel(), page = new Panel(), foot = new Panel();
    readonly Label[] steps = new Label[7];
    readonly Btn back = new Btn("Cancel", false), next = new Btn("Next", true), copy = new Btn("Copy log", false);
    readonly StringBuilder log = new StringBuilder();
    readonly Dictionary<string, Row> rows = new Dictionary<string, Row>();
    readonly List<RadioButton> tierBtns = new List<RadioButton>();
    readonly CheckBox agree = Check("I am 18 or older and I accept everything on these pages"),
        std = Check("Standard model"), abl = Check("Abliterated (uncensored) model"), vm = Check("Linux VM for the AI (about 2 GB)"), open = Check("Open EllisLM now");
    Label diskNote; Label status;
    Dictionary<string, object> scan;
    System.Collections.ArrayList tiers;
    Process proc; int ollamaPid; bool running, cancelled; string failText; int stage;
    Action onNext;

    static CheckBox Check(string t) { return new CheckBox { Text = t, ForeColor = Look.Text, Font = Look.Body, AutoSize = true, Cursor = Cursors.Hand }; }

    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using (var g = Graphics.FromHwnd(IntPtr.Zero)) Look.Scale = g.DpiX / 96f;
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        if (!File.Exists(Path.Combine(dir, "App Files", "Install.ps1")))
        {
            MessageBox.Show("Some setup files are missing.\n\nRight-click the zip, choose Extract All, then run Setup.exe from the extracted folder.", "EllisLM Setup", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        Application.Run(new Setup(Array.IndexOf(args, "/isolated") >= 0));
    }

    Setup(bool isolatedRun)
    {
        isolated = isolatedRun;
        script = Path.Combine(root, "App Files", "Install.ps1");
        Text = "EllisLM Setup"; BackColor = Look.Bg; ForeColor = Look.Text; Font = Look.Body;
        AutoScaleMode = AutoScaleMode.None; FormBorderStyle = FormBorderStyle.FixedSingle; MaximizeBox = false; StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(Look.S(780), Look.S(560));
        var ico = Assembly.GetExecutingAssembly().GetManifestResourceStream("logo.ico");
        Icon = new Icon(ico, 32, 32); ico.Position = 0;

        rail.SetBounds(0, 0, Look.S(190), ClientSize.Height); rail.BackColor = Look.Rail;
        var logo = new PictureBox { Image = LargestImage(ico), SizeMode = PictureBoxSizeMode.Zoom, Bounds = new Rectangle(Look.S(24), Look.S(26), Look.S(56), Look.S(56)) };
        var brand = new Label { Text = "EllisLM", Font = Look.Head, ForeColor = Look.Text, AutoSize = true, Location = new Point(Look.S(20), Look.S(92)) };
        rail.Controls.Add(logo); rail.Controls.Add(brand);
        string[] names = { "Terms of Use", "License", "Notices", "Agreement", "Your PC", "Install", "Done" };
        for (int i = 0; i < 7; i++)
        {
            steps[i] = new Label { Text = names[i], Font = Look.Body, Bounds = new Rectangle(Look.S(24), Look.S(146 + i * 30), Look.S(150), Look.S(24)), TextAlign = ContentAlignment.MiddleLeft };
            rail.Controls.Add(steps[i]);
        }
        page.SetBounds(Look.S(190), 0, ClientSize.Width - Look.S(190), ClientSize.Height - Look.S(64)); page.BackColor = Look.Bg;
        foot.SetBounds(Look.S(190), page.Height, page.Width, Look.S(64)); foot.BackColor = Look.Bg;
        int bw = Look.S(112), bh = Look.S(34), y = Look.S(14), right = foot.Width - Look.S(28);
        next.SetBounds(right - bw, y, bw, bh); back.SetBounds(right - bw * 2 - Look.S(10), y, bw, bh); copy.SetBounds(Look.S(28), y, bw, bh); copy.Visible = false;
        foot.Controls.Add(copy); foot.Controls.Add(back); foot.Controls.Add(next);
        foot.Paint += delegate(object s, PaintEventArgs e) { using (var p = new Pen(Look.Raised)) e.Graphics.DrawLine(p, Look.S(28), 0, foot.Width - Look.S(28), 0); };
        Controls.Add(rail); Controls.Add(page); Controls.Add(foot);
        next.Click += delegate { if (onNext != null) onNext(); };
        back.Click += delegate { Close(); };
        copy.Click += delegate { try { Clipboard.SetText(log.ToString()); copy.Text = "Copied"; } catch { copy.Text = "Try again"; } };
        std.Checked = abl.Checked = open.Checked = true;
        agree.CheckedChanged += delegate { if (stage == 3) next.Enabled = atEnd && !legalMissing && agree.Checked; };
        std.CheckedChanged += delegate { Totals(); }; abl.CheckedChanged += delegate { Totals(); }; vm.CheckedChanged += delegate { Totals(); };
        FormClosing += OnClosingAsk;
        Terms();
    }

    static Image LargestImage(Stream ico)      // the 256 px PNG inside the .ico
    {
        var r = new BinaryReader(ico); r.ReadBytes(4); int n = r.ReadInt16(); int best = -1, size = 0, off = 0;
        for (int i = 0; i < n; i++) { int w = r.ReadByte(); if (w == 0) w = 256; r.ReadBytes(7); int len = r.ReadInt32(), o = r.ReadInt32(); if (w > best) { best = w; size = len; off = o; } }
        ico.Position = off; return Image.FromStream(new MemoryStream(r.ReadBytes(size)));
    }

    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        int on = 1, bar = 0x131314;     // dark title bar (ignored on older Windows)
        try { DwmSetWindowAttribute(Handle, 20, ref on, 4); DwmSetWindowAttribute(Handle, 35, ref bar, 4); } catch { }
    }

    // ------------------------------------------------------------ pages
    int Begin(int step, string title, string sub)
    {
        stage = step;
        page.SuspendLayout();
        page.Controls.Clear();
        for (int i = 0; i < 7; i++) { steps[i].ForeColor = i == step ? Look.Accent : i < step ? Look.Dim : Color.FromArgb(0x6e, 0x67, 0x65); steps[i].Font = i == step ? Look.Bold : Look.Body; }
        int y = Look.S(24);
        Put(new Label { Text = title, Font = Look.Head, ForeColor = Look.Text, AutoSize = true }, Look.S(25), y);
        y += Look.S(36);
        if (sub != null) { Put(new Label { Text = sub, ForeColor = Look.Dim, AutoSize = true, MaximumSize = new Size(Wide, 0) }, Look.S(26), y); y += Look.S(30); }
        return y;
    }
    int Wide { get { return page.Width - Look.S(56); } }
    Control Put(Control c, int x, int y) { c.Location = new Point(x, y); page.Controls.Add(c); return c; }
    void Buttons(string b, string n, bool on, Action go) { back.Text = b; next.Text = n; next.Enabled = on; next.Visible = n != null; onNext = go; copy.Text = "Copy log"; }

    [StructLayout(LayoutKind.Sequential)] struct SCROLLINFO { public int cbSize, fMask, nMin, nMax, nPage, nPos, nTrackPos; }
    [DllImport("user32.dll")] static extern bool GetScrollInfo(IntPtr h, int bar, ref SCROLLINFO si);
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h, int msg, IntPtr w, IntPtr l);

    TextBox legalBox; Label legalHint; Timer legalTimer; bool atEnd, legalMissing;

    const string NoticeText =
        "IMPORTANT NOTICE. READ THIS BEFORE YOU INSTALL.\r\n\r\n" +
        "By continuing you confirm that:\r\n\r\n" +
        "1. You are 18 or older.\r\n\r\n" +
        "2. EllisLM is free software provided \"as is\". The Author gives no warranty of any kind.\r\n\r\n" +
        "3. AI models, including abliterated (uncensored) ones, can produce harmful, false, offensive or illegal content. The Author does not make or control them.\r\n\r\n" +
        "4. EllisLM can let an AI run commands, change or delete files, browse the web and use accounts you connect. It can damage your data or your system. Back up first.\r\n\r\n" +
        "5. You alone are responsible for everything you do with EllisLM, every model you run, and everything it makes.\r\n\r\n" +
        "6. The Author is not responsible or liable for anything you do, or for anything that happens to you, your computer, your data or other people as a result of using EllisLM. You release the Author from all claims over it and agree not to sue. You also agree not to use EllisLM, or these terms, as an excuse or as evidence against the Author in any dispute or proceeding about your own conduct.\r\n\r\n" +
        "7. You will follow the laws that apply to you and the license of every model you download.\r\n\r\n" +
        "8. Some laws do not allow some of these terms. Where that is so, the terms apply as far as the law allows.\r\n\r\n" +
        "This notice adds to, and does not replace, the Terms of Use, License and third-party notices on the earlier pages.\r\n";

    static string Clean(string md)
    {
        var o = new StringBuilder();
        foreach (string raw in md.Replace("\r\n", "\n").Split('\n'))
        {
            string l = raw;
            if (l.StartsWith("|"))
            {
                if (l.Replace("|", "").Replace("-", "").Replace(":", "").Trim().Length == 0) continue;
                l = l.Trim().Trim('|').Replace(" | ", "   |   ").Trim();
            }
            o.Append(l.Replace("**", "").Replace("`", "")).Append("\r\n");
        }
        return o.ToString().Replace("\r\n## ", "\r\n\r\n").Replace("\r\n### ", "\r\n\r\n").Replace("# ", "");
    }

    bool AtEnd()
    {
        if (legalBox == null || !legalBox.IsHandleCreated) return false;
        var si = new SCROLLINFO(); si.cbSize = Marshal.SizeOf(si); si.fMask = 0x17;
        if (!GetScrollInfo(legalBox.Handle, 1, ref si) || si.nPage == 0) return true;
        return si.nPos + si.nPage - 1 >= si.nMax;
    }

    void Legal(int step, string title, string file, string text, string btn, Action go)
    {
        int y = Begin(step, title, null), x = Look.S(28);
        bool last = step == 3;
        legalMissing = false;
        if (file != null)
        {
            string p = Path.Combine(root, file);
            if (File.Exists(p)) text = Clean(File.ReadAllText(p, Encoding.UTF8)); else { text = "Missing file: " + file + "\r\nSetup can't continue without it. Download Setup again."; legalMissing = true; }
        }
        var box = new TextBox { Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, BorderStyle = BorderStyle.None, BackColor = Look.Panel, ForeColor = Look.Text, Font = Look.Body, Text = text, TabStop = false };
        var wrap = new Panel { BackColor = Look.Panel, Size = new Size(Wide, page.Height - y - Look.S(last ? 82 : 52)), Padding = new Padding(Look.S(14), Look.S(12), Look.S(4), Look.S(12)) };
        box.Dock = DockStyle.Fill; wrap.Controls.Add(box); Put(wrap, x, y);
        legalBox = box; atEnd = false;
        legalHint = new Label { Text = "Scroll to the end to continue.", ForeColor = Look.Faint, AutoSize = true };
        Put(legalHint, x, page.Height - Look.S(last ? 70 : 38));
        if (last) { agree.Checked = false; Put(agree, x, page.Height - Look.S(38)); }
        page.ResumeLayout();
        try { SetWindowTheme(box.Handle, "DarkMode_Explorer", null); } catch { }
        Buttons("Cancel", btn, false, go);
        if (legalTimer == null)
        {
            legalTimer = new Timer { Interval = 150 };
            legalTimer.Tick += delegate
            {
                if (stage > 3 || legalHint == null) { legalTimer.Stop(); return; }
                if (!legalMissing && AtEnd()) atEnd = true;
                bool ok = atEnd && !legalMissing && (stage != 3 || agree.Checked);
                next.Enabled = ok;
                legalHint.Text = legalMissing ? "A required file is missing." : !atEnd ? "Scroll to the end to continue." : (stage == 3 && !agree.Checked) ? "Tick the box to continue." : "You can continue.";
                legalHint.ForeColor = ok ? Look.Accent : Look.Faint;
            };
        }
        legalTimer.Start();
        box.Select(0, 0);
    }

    void Terms() { Legal(0, "Terms of Use", "TERMS.md", null, "I accept", Licence); }
    void Licence() { Legal(1, "License", "LICENSE", null, "I accept", Notices); }
    void Notices() { Legal(2, "Third-party notices", "THIRD-PARTY-NOTICES.md", null, "I accept", Agreement); }
    void Agreement() { Legal(3, "Final notice", null, NoticeText, "I agree", Scan); }

    void Scan()
    {
        int y = Begin(4, "Checking your PC", "This takes a few seconds.");
        var b = new Bar { Size = new Size(Wide, Look.S(3)) }; Put(b, Look.S(28), y); b.Set(-1, Look.Accent);
        page.ResumeLayout();
        Buttons("Cancel", "Install", false, null);
        failText = null;
        Start("-Action Scan", delegate(int code) { if (scan != null) Choose(); else Failed("Setup couldn't check this PC.", Scan); });
    }

    static string Str(Dictionary<string, object> d, string k) { return Convert.ToString(d[k]); }
    static double Num(Dictionary<string, object> d, string k) { return Convert.ToDouble(d[k]); }

    void Choose()
    {
        int x = Look.S(28), y = Begin(4, "Your PC", null);
        string gpu = Str(scan, "gpu");
        var spec = new[] { new[] { "GPU", gpu == "" ? "None found" : gpu + ", " + scan["vram"] + " GB" }, new[] { "Memory", scan["ram"] + " GB" }, new[] { "CPU", Str(scan, "cpu") }, new[] { "Free space", scan["free"] + " GB on " + scan["drive"] } };
        foreach (var s in spec)
        {
            Put(new Label { Text = s[0], ForeColor = Look.Faint, AutoSize = true }, x, y);
            Put(new Label { Text = s[1], ForeColor = Look.Text, Size = new Size(Wide - Look.S(100), Look.S(20)), AutoEllipsis = true }, x + Look.S(100), y); y += Look.S(22);
        }
        if ((bool)scan["slow"]) { Put(new Label { Text = "No NVIDIA or AMD graphics card found. Models will run on the CPU, which is slower.", ForeColor = Look.Warn, Font = Look.Small, AutoSize = true }, x, y); y += Look.S(20); }
        y += Look.S(14);
        Put(new Label { Text = "Model size", Font = Look.Bold, AutoSize = true }, x, y); y += Look.S(26);
        tiers = (System.Collections.ArrayList)scan["tiers"]; tierBtns.Clear();
        int pick = Convert.ToInt32(scan["pick"]);
        for (int i = 0; i < tiers.Count; i++)
        {
            var t = (Dictionary<string, object>)tiers[i];
            var rb = new RadioButton { Text = Str(t, "name"), Checked = i == pick, AutoSize = true, Cursor = Cursors.Hand };
            rb.CheckedChanged += delegate { Totals(); };
            tierBtns.Add(rb); Put(rb, x, y);
            string note = i == pick ? "Recommended" : !(bool)t["runs"] ? "Too big for this PC" : "";
            Put(new Label { Text = note, Font = Look.Small, ForeColor = i == pick ? Look.Accent : Look.Faint, AutoSize = true }, x + Look.S(130), y + Look.S(2)); y += Look.S(25);
        }
        y += Look.S(10);
        Put(std, x, y); y += Look.S(26);
        Put(abl, x, y); y += Look.S(22);
        Put(new Label { Text = "Refusals are removed, so it can produce harmful or wrong content. You're responsible for how you use it.", Font = Look.Small, ForeColor = Look.Faint, AutoSize = true, MaximumSize = new Size(Wide - Look.S(20), 0) }, x + Look.S(18), y); y += Look.S(42);
        bool wsl = (bool)scan["wsl"]; vm.Enabled = wsl; if (!wsl) vm.Checked = false; Put(vm, x, y); y += Look.S(22);
        if (!wsl) { Put(new Label { Text = "Needs Windows Subsystem for Linux. Run \"wsl --install\" as administrator, restart, then run Setup again.", Font = Look.Small, ForeColor = Look.Faint, AutoSize = true }, x + Look.S(18), y); }
        diskNote = new Label { AutoSize = true, Font = Look.Small }; Put(diskNote, x, page.Height - Look.S(26));
        page.ResumeLayout();
        Buttons("Cancel", "Install", true, Install);
        Totals();
    }

    List<string> Wanted()      // the abliterated model comes first: it becomes the default
    {
        var m = new List<string>();
        for (int i = 0; i < tierBtns.Count; i++) if (tierBtns[i].Checked) { var t = (Dictionary<string, object>)tiers[i]; if (abl.Checked) m.Add(Str(t, "abl")); if (std.Checked) m.Add(Str(t, "std")); }
        return m;
    }

    void Totals()
    {
        if (diskNote == null || scan == null || stage != 4) return;
        double gb = 1.5 + (vm.Checked ? 2 : 0) + ((bool)scan["ollama"] ? 0 : 6);       // app + packages, VM, Ollama
        foreach (var rb in tierBtns) rb.Enabled = std.Checked || abl.Checked;
        for (int i = 0; i < tierBtns.Count; i++) if (tierBtns[i].Checked) { var t = (Dictionary<string, object>)tiers[i]; gb += (abl.Checked ? Num(t, "ablGb") : 0) + (std.Checked ? Num(t, "stdGb") : 0); }
        bool fits = gb + 3 <= Num(scan, "free");
        diskNote.ForeColor = fits ? Look.Dim : Look.Err;
        diskNote.Text = fits ? "Uses about " + Math.Round(gb) + " GB." + (std.Checked || abl.Checked ? "" : " No model selected. You can download one later in Settings.")
                             : "Needs about " + Math.Round(gb + 3) + " GB free. Pick a smaller size or free up space.";
        next.Enabled = fits;
    }

    static string Nice(string model)
    {
        bool a = model.Contains("abliterated"); string tag = model.Substring(model.LastIndexOf(':') + 1);
        return (a ? "Abliterated model" : "Standard model") + "  (" + tag.ToUpper() + ")";
    }

    void Install()
    {
        var want = Wanted();
#if SELFTEST
        want = new List<string>(Environment.GetEnvironmentVariable("ELLIS_MODELS").Split(','));
#endif
        int x = Look.S(28), y = Begin(5, "Installing", null);
        rows.Clear();
        AddRow("ollama", "Ollama (runs the models)", ref y); AddRow("app", "EllisLM", ref y); AddRow("voice", "Dictation", ref y);
        for (int i = 0; i < want.Count; i++) AddRow("model" + i, Nice(want[i]), ref y);
        if (vm.Checked) AddRow("vm", "Linux VM", ref y);
        status = new Label { ForeColor = Look.Dim, Bounds = new Rectangle(0, 0, Wide, Look.S(60)), Text = "You can keep using your PC. Big models can take an hour or more." };
        Put(status, x, y + Look.S(14));
        page.ResumeLayout();
        Buttons("Cancel", "Finish", false, null); copy.Visible = true;
        failText = null; cancelled = false;
        Start("-Action Install -Models \"" + string.Join(",", want.ToArray()) + "\"" + (vm.Checked ? " -Vm" : "") + (isolated ? " -Isolated" : ""),
              delegate(int code) { if (code == 0 && failText == null) Done(); else if (!cancelled) Failed(failText ?? "Setup stopped unexpectedly.", Install); });
    }
    void AddRow(string id, string title, ref int y) { var r = new Row(title); rows[id] = r; Put(r, Look.S(28), y); r.Width = Wide; y += Look.S(44); }

    void Failed(string text, Action again)
    {
        foreach (var r in rows.Values) if (r.State == "run") r.Set("fail", "Stopped");
        if (stage == 4) { int y = Begin(4, "Something went wrong", null); status = new Label { Bounds = new Rectangle(0, 0, Wide, Look.S(80)) }; Put(status, Look.S(28), y); page.ResumeLayout(); }
        status.ForeColor = Look.Err; status.Text = text;
        copy.Visible = true; Buttons("Close", "Try again", true, again);
    }

    void Done()
    {
        bool warn = false; foreach (var r in rows.Values) warn |= r.State == "warn";
        int y = Begin(6, "EllisLM is installed", "Shortcuts are on your Desktop and in the Start menu."), x = Look.S(28);
        y += Look.S(4);
        Put(new Label { Text = "The first message takes longer while the model loads into memory.", ForeColor = Look.Dim, AutoSize = true }, x, y); y += Look.S(30);
        if (warn) { Put(new Label { Text = "One optional part didn't finish. Run Setup again later to retry it.", ForeColor = Look.Warn, AutoSize = true }, x, y); y += Look.S(30); }
        Put(open, x, y);
        page.ResumeLayout();
        Buttons("Close", "Finish", true, delegate { if (open.Checked) OpenApp(); Close(); });
        back.Visible = false;
    }
    void OpenApp()
    {
        try { Process.Start(new ProcessStartInfo(Path.Combine(root, "EllisLM.exe")) { WorkingDirectory = root, UseShellExecute = true }); }
        catch (Exception ex) { MessageBox.Show("Couldn't open EllisLM: " + ex.Message, "EllisLM Setup"); }
    }

    // ------------------------------------------------------------ running Install.ps1
    void Start(string args, Action<int> finished)
    {
        var p = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"), "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"" + script + "\" " + args)
        { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, WorkingDirectory = root };
        Log("> " + args);
        running = true; ollamaPid = 0;
        var mine = proc = new Process { StartInfo = p, EnableRaisingEvents = true };
        mine.OutputDataReceived += delegate(object s, DataReceivedEventArgs e) { if (e.Data != null) Ui(delegate { Line(e.Data); }); };
        mine.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e) { if (e.Data != null) Ui(delegate { Log(e.Data); }); };
        mine.Exited += delegate
        {
            System.Threading.Thread.Sleep(300);        // let the last lines arrive
            int code = mine.ExitCode; Ui(delegate { if (proc != mine) return; running = false; Log("exit code " + code); Save(); finished(code); });
        };
        try { mine.Start(); mine.BeginOutputReadLine(); mine.BeginErrorReadLine(); }
        catch (Exception ex) { running = false; Log(ex.ToString()); failText = "Couldn't start PowerShell: " + ex.Message; finished(1); }
    }
    void Ui(MethodInvoker m) { try { if (!IsDisposed && IsHandleCreated) BeginInvoke(m); } catch { } }
    void Log(string s) { if (log.Length < 2000000) log.AppendLine(DateTime.Now.ToString("HH:mm:ss ") + s); }
    void Save() { try { File.WriteAllText(Path.Combine(root, "App Files", "setup.log"), log.ToString()); } catch { } }

    void Line(string l)
    {
        if (!l.StartsWith("@@")) { Log(l); return; }
        var a = l.Substring(2).Split(new[] { '|' }, 2);
        string rest = a.Length > 1 ? a[1] : "";
        if (a[0] == "scan") { Log(l); scan = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(rest); return; }
        if (a[0] == "fail") { Log(l); failText = rest; return; }
        if (a[0] == "ollama") { int.TryParse(rest, out ollamaPid); return; }
        var f = rest.Split(new[] { '|' }, 3); Row r;
        if (f.Length < 3 || !rows.TryGetValue(f[0], out r)) return;
        if (a[0] == "step") { Log(l); r.Set(f[1], f[2]); }
        else { int pct; if (int.TryParse(f[1], out pct)) r.Progress(pct, f[2]); }
    }

    void OnClosingAsk(object s, FormClosingEventArgs e)
    {
        if (running && stage == 5)
        {
            if (e.CloseReason == CloseReason.UserClosing && MessageBox.Show(this, "Stop installing?\n\nDownloads that finished are kept. Run Setup again to continue.", "EllisLM Setup", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) { e.Cancel = true; return; }
        }
        if (running) Kill();
        Save();
    }
    void Kill()
    {
        cancelled = true; running = false;
        try
        {
            var k = Process.Start(new ProcessStartInfo("taskkill", "/T /F /PID " + proc.Id) { UseShellExecute = false, CreateNoWindow = true });      // the script and whatever it started
            k.WaitForExit(8000);
        }
        catch { }
        if (isolated && ollamaPid > 0) try { Process.GetProcessById(ollamaPid).Kill(); } catch { }
        Log("cancelled");
    }

#if SELFTEST
    // Test build only (never shipped): clicks through by itself and saves a picture of every page.
    readonly string shots = Environment.GetEnvironmentVariable("ELLIS_SHOTS");
    int ticks, last = -1; readonly bool[] scrolled = new bool[4];
    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        string cancelAt = Environment.GetEnvironmentVariable("ELLIS_CANCEL");
        var t = new Timer { Interval = 1000 }; t.Tick += delegate
        {
            ticks++;
            string key = stage + (next.Enabled ? "b" : "a"); int h = key.GetHashCode();
            if (h != last || (stage == 5 && ticks % 12 == 0)) { last = h; Shot(key + "-" + ticks.ToString("000")); return; }
            if (stage <= 3 && !scrolled[stage]) { scrolled[stage] = true; SendMessage(legalBox.Handle, 0x115, (IntPtr)7, IntPtr.Zero); return; }
            if (stage == 3 && !agree.Checked) { agree.Checked = true; return; }
            if (cancelAt != null && stage == 5 && ticks > int.Parse(cancelAt)) { Kill(); Save(); Environment.Exit(5); }
            if (stage == 5 && next.Enabled) { Save(); Environment.Exit(3); }
            if (stage == 6) { Save(); Environment.Exit(0); }
            if (stage == 4 && next.Enabled && Environment.GetEnvironmentVariable("ELLIS_STOP") != null) { Save(); Environment.Exit(0); }
            if (next.Enabled) next.PerformClick();
        };
        t.Start();
    }
    void Shot(string n) { using (var b = new Bitmap(Width, Height)) { DrawToBitmap(b, new Rectangle(0, 0, Width, Height)); b.Save(Path.Combine(shots, n + ".png")); } }
#endif
}
