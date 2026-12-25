// FerroStatik kurulumu. Yonetici izni istemez. Kaldirma yalniz kendi kurdugu dosyalari siler (kurulum.lst).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

static class Kur
{
    public const string Ad = "FerroStatik";
    const string Liste = "kurulum.lst", Kaldirici = "Kaldir.exe", Anahtar = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\FerroStatik",
        Tur = @"Software\Classes\FerroStatik.Project", Uzanti = @"Software\Classes\.fstatik";

    [STAThread]
    static int Main(string[] a)
    {
        bool sessiz = false, kaldir = false; string d = null;
        foreach (string s in a)
        {
            string u = s.ToUpperInvariant();
            if (u == "/S") sessiz = true; else if (u == "/KALDIR") kaldir = true; else if (u.StartsWith("/D=")) d = s.Substring(3).Trim('"');
        }
        Application.EnableVisualStyles();
        if (kaldir) return Kaldir(sessiz);
        if (d == null)
        {
            object v = Registry.GetValue(@"HKEY_CURRENT_USER\" + Anahtar, "InstallLocation", null);
            d = v as string ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", Ad);
        }
        if (sessiz) { try { Yukle(d, false, null); return 0; } catch (Exception x) { Console.Error.WriteLine(x.Message); return 1; } }
        Application.Run(new Pencere(d)); return 0;
    }

    static bool Acik(string d)
    {
        foreach (Process p in Process.GetProcessesByName(Ad))
            try { if (p.MainModule.FileName.StartsWith(d + "\\", StringComparison.OrdinalIgnoreCase)) return true; } catch { }
        return false;
    }

    public static void Yukle(string d, bool masaustu, Action<int> ilerle)
    {
        d = Path.GetFullPath(d).TrimEnd('\\');
        if (Acik(d)) throw new InvalidOperationException("FerroStatik açık. Kapatıp tekrar deneyin.");
        Eskileri(d);
        Directory.CreateDirectory(d);
        List<string> l = new List<string>();
        using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("paket.zip"))
        using (ZipArchive z = new ZipArchive(s, ZipArchiveMode.Read))
        {
            int n = 0;
            foreach (ZipArchiveEntry e in z.Entries)
            {
                n++;
                if (e.Name == "") continue;
                string y = e.FullName.Replace('/', '\\'), h = Path.GetFullPath(Path.Combine(d, y));
                if (!h.StartsWith(d + "\\", StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Paket bozuk.");
                Directory.CreateDirectory(Path.GetDirectoryName(h)); e.ExtractToFile(h, true); l.Add(y);
                if (ilerle != null && n % 10 == 0) ilerle(95 * n / z.Entries.Count);
            }
        }
        string ben = Assembly.GetExecutingAssembly().Location, k = Path.Combine(d, Kaldirici), exe = Path.Combine(d, Ad + ".exe");
        // kaldirici kucuk olsun diye paketin icindeki ayri kopya kullanilir
        if (!File.Exists(k)) { File.Copy(ben, k, true); l.Add(Kaldirici); }
        l.Add(Liste); File.WriteAllLines(Path.Combine(d, Liste), l.ToArray(), Encoding.UTF8);
        Kisayol(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), Ad + ".lnk"), exe, d);
        if (masaustu) Kisayol(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), Ad + ".lnk"), exe, d);
        using (RegistryKey r = Registry.CurrentUser.CreateSubKey(Anahtar))
        {
            r.SetValue("DisplayName", Ad); r.SetValue("DisplayVersion", Surum.No); r.SetValue("Publisher", "ADLMedia"); r.SetValue("InstallLocation", d);
            r.SetValue("DisplayIcon", exe); r.SetValue("UninstallString", "\"" + k + "\" /KALDIR"); r.SetValue("NoModify", 1); r.SetValue("NoRepair", 1);
        }
        using (RegistryKey r = Registry.CurrentUser.CreateSubKey(Tur)) r.SetValue("", "FerroStatik projesi");
        using (RegistryKey r = Registry.CurrentUser.CreateSubKey(Tur + @"\DefaultIcon")) r.SetValue("", exe);
        using (RegistryKey r = Registry.CurrentUser.CreateSubKey(Tur + @"\shell\open\command")) r.SetValue("", "\"" + exe + "\" \"%1\"");
        using (RegistryKey r = Registry.CurrentUser.CreateSubKey(Uzanti)) r.SetValue("", "FerroStatik.Project");
        if (ilerle != null) ilerle(100);
    }

    // Onceki kurulumun yalniz kendi listesindeki dosyalarini siler; baska dosya varsa klasor kalir.
    static void Eskileri(string d)
    {
        string f = Path.Combine(d, Liste); if (!File.Exists(f)) return;
        HashSet<string> dizin = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        string ben = Assembly.GetExecutingAssembly().Location;
        foreach (string y in File.ReadAllLines(f, Encoding.UTF8))
        {
            if (y.Trim() == "") continue;
            string h = Path.GetFullPath(Path.Combine(d, y));
            if (!h.StartsWith(d + "\\", StringComparison.OrdinalIgnoreCase)) continue;
            if (!string.Equals(h, ben, StringComparison.OrdinalIgnoreCase) && File.Exists(h)) File.Delete(h);
            for (string p = Path.GetDirectoryName(h); p.Length > d.Length; p = Path.GetDirectoryName(p)) dizin.Add(p);
        }
        List<string> s = new List<string>(dizin); s.Sort(delegate(string x, string y) { return y.Length - x.Length; });
        foreach (string p in s) if (Directory.Exists(p) && Directory.GetFileSystemEntries(p).Length == 0) Directory.Delete(p);
    }

    static int Kaldir(bool sessiz)
    {
        string ben = Assembly.GetExecutingAssembly().Location, d = Path.GetDirectoryName(ben);
        if (!File.Exists(Path.Combine(d, Liste))) return 1;
        if (Acik(d)) { if (!sessiz) MessageBox.Show("FerroStatik açık. Kapatıp tekrar deneyin.", Ad); return 1; }
        if (!sessiz && MessageBox.Show("FerroStatik kaldırılsın mı?\n\nÇektiğiniz projeler (FerroStatikProjeler klasörü) silinmez.", Ad, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return 0;
        Eskileri(d);
        foreach (Environment.SpecialFolder k in new[] { Environment.SpecialFolder.Programs, Environment.SpecialFolder.DesktopDirectory })
        { string y = Path.Combine(Environment.GetFolderPath(k), Ad + ".lnk"); if (File.Exists(y)) File.Delete(y); }
        Registry.CurrentUser.DeleteSubKeyTree(Anahtar, false);
        Registry.CurrentUser.DeleteSubKeyTree(Tur, false);
        Registry.CurrentUser.DeleteSubKeyTree(Uzanti, false);
        // calisan kaldiriciyi ve (bossa) klasoru program kapaninca sil; /S yok, dolu klasor silinmez
        ProcessStartInfo i = new ProcessStartInfo("cmd.exe", "/C ping 127.0.0.1 -n 3 >nul & del /Q \"" + ben + "\" & rmdir \"" + d + "\"");
        i.CreateNoWindow = true; i.UseShellExecute = false; i.WorkingDirectory = Path.GetTempPath(); Process.Start(i);
        if (!sessiz) MessageBox.Show("FerroStatik kaldırıldı.", Ad);
        return 0;
    }

    static void Kisayol(string y, string exe, string d)
    {
        Type t = Type.GetTypeFromProgID("WScript.Shell"); object s = Activator.CreateInstance(t);
        object k = t.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, s, new object[] { y });
        k.GetType().InvokeMember("TargetPath", BindingFlags.SetProperty, null, k, new object[] { exe });
        k.GetType().InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, k, new object[] { d });
        k.GetType().InvokeMember("Save", BindingFlags.InvokeMethod, null, k, null);
    }
}

class Pencere : Form
{
    public Pencere(string d)
    {
        Text = "FerroStatik " + Surum.No + " Kurulumu"; ClientSize = new Size(500, 236); FormBorderStyle = FormBorderStyle.FixedDialog; MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen; Font = new Font("Segoe UI", 9.5f); BackColor = Color.White;
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
        Label b = new Label { Text = "FerroStatik " + Surum.No, Font = new Font("Segoe UI", 15f, FontStyle.Bold), Location = new Point(20, 14), AutoSize = true };
        Label k = new Label { Text = "Kurulum klasörü", Location = new Point(22, 58), AutoSize = true };
        TextBox t = new TextBox { Text = d, Location = new Point(24, 80), Width = 360 };
        Button g = new Button { Text = "Gözat…", Location = new Point(392, 78), Size = new Size(84, 28) };
        g.Click += delegate { using (FolderBrowserDialog f = new FolderBrowserDialog()) if (f.ShowDialog() == DialogResult.OK) t.Text = Path.Combine(f.SelectedPath, Kur.Ad); };
        CheckBox m = new CheckBox { Text = "Masaüstüne kısayol koy", Checked = true, Location = new Point(24, 116), AutoSize = true };
        ProgressBar p = new ProgressBar { Location = new Point(24, 150), Size = new Size(452, 16) };
        Button q = new Button { Text = "Kur", Location = new Point(376, 186), Size = new Size(100, 32) };
        q.Click += delegate
        {
            q.Enabled = g.Enabled = t.Enabled = m.Enabled = false; string h = t.Text.Trim(); bool ms = m.Checked;
            Thread th = new Thread(delegate()
            {
                string hata = null;
                try { Kur.Yukle(h, ms, delegate(int v) { BeginInvoke((Action)delegate { p.Value = v; }); }); } catch (Exception x) { hata = x.Message; }
                BeginInvoke((Action)delegate
                {
                    if (hata != null) { MessageBox.Show(hata, "Kurulamadı", MessageBoxButtons.OK, MessageBoxIcon.Warning); q.Enabled = g.Enabled = t.Enabled = m.Enabled = true; return; }
                    Process.Start(Path.Combine(h, Kur.Ad + ".exe")); Close();
                });
            });
            th.SetApartmentState(ApartmentState.STA); th.IsBackground = true; th.Start();
        };
        Controls.AddRange(new Control[] { b, k, t, g, m, p, q });
    }
}
