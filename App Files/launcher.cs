// EllisLM launcher: starts Ollama (models from the Models folder) and opens the app window.
using System;
using System.Diagnostics;
using System.IO;

[assembly: System.Reflection.AssemblyTitle("EllisLM")]
[assembly: System.Reflection.AssemblyProduct("EllisLM")]
class Launcher
{
    [STAThread]
    static void Main()
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        string files = Path.Combine(baseDir, "App Files");
        string models = Path.Combine(baseDir, "Models");
        string py = Path.Combine(files, "python", "EllisLM.exe");
        if (!File.Exists(py)) py = Path.Combine(files, "python", "AI App.exe");   // older installs

        string setupExe = Path.Combine(baseDir, "Setup.exe");
        if (!File.Exists(py) && File.Exists(setupExe))
        {
            Process.Start(new ProcessStartInfo(setupExe) { WorkingDirectory = baseDir, UseShellExecute = true });   // not installed yet
            return;
        }
        if (!File.Exists(py))
        {
            // first run on a fresh copy: build the app's Python, then make the branded copy of pythonw
            var setup = new ProcessStartInfo("powershell", "-NoProfile -ExecutionPolicy Bypass -File \"" + Path.Combine(files, "Setup.ps1") + "\"");
            setup.UseShellExecute = false;
            setup.CreateNoWindow = true;
            Process.Start(setup).WaitForExit();
            string pyw = Path.Combine(files, "python", "pythonw.exe");
            if (File.Exists(pyw)) File.Copy(pyw, py, true);
        }

        if (Process.GetProcessesByName("ollama").Length == 0)
        {
            string local = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "Ollama", "ollama.exe");
            var o = new ProcessStartInfo(File.Exists(local) ? local : "ollama", "serve");
            o.UseShellExecute = false;
            o.CreateNoWindow = true;
            o.WindowStyle = ProcessWindowStyle.Hidden;
            o.EnvironmentVariables["OLLAMA_MODELS"] = models;
            try { Process.Start(o); } catch { }
        }

        var app = new ProcessStartInfo(py, "\"" + Path.Combine(files, "app", "server.py") + "\"");
        app.WorkingDirectory = files;
        app.UseShellExecute = false;
        Process.Start(app);
    }
}
