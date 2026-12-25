// Tekla modelini SALT OKUNUR ceker. Insert/Modify/Delete/Commit/Save cagrisi icermez ve icermemelidir (testle denetlenir).
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text;
using Tekla.Structures;
using Tekla.Structures.Geometry3d;
using Tekla.Structures.Model;
using Tekla.Structures.Solid;

static class Program
{
    static readonly List<string> Dirs = new List<string>();

    static int Main(string[] a)
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        if (a.Length < 1) { Console.Error.WriteLine("StatikBridge info|extract <cikti>|select <guid,...> [--bin dizin]"); return 2; }
        for (int i = 1; i < a.Length - 1; i++)
            if (a[i] == "--bin") { Add(a[i + 1]); Add(Path.Combine(a[i + 1], "Net48Runtime")); }
        AppDomain.CurrentDomain.AssemblyResolve += delegate(object s, ResolveEventArgs e)
        {
            string n = new AssemblyName(e.Name).Name + ".dll";
            foreach (string d in Dirs) { string f = Path.Combine(d, n); if (File.Exists(f)) return System.Reflection.Assembly.LoadFrom(f); }
            return null;
        };
        try { return a[0] == "info" ? Bridge.Info() : a[0] == "extract" && a.Length > 1 ? Bridge.Extract(a[1]) : a[0] == "select" && a.Length > 1 ? Bridge.Select(a[1]) : 2; }
        catch (Exception x) { Console.Error.WriteLine(x.ToString()); return 1; }
    }
    static void Add(string d) { if (Directory.Exists(d)) Dirs.Add(d); }
}

static class Bridge
{
    static readonly System.Diagnostics.Stopwatch[] SW = NewSw();
    static System.Diagnostics.Stopwatch[] NewSw() { System.Diagnostics.Stopwatch[] a = new System.Diagnostics.Stopwatch[7]; for (int i = 0; i < 7; i++) a[i] = new System.Diagnostics.Stopwatch(); return a; }
    static readonly CultureInfo Ci = CultureInfo.InvariantCulture;
    static readonly string[] Sec = { "HEIGHT", "WIDTH", "WEB_THICKNESS", "FLANGE_THICKNESS", "PROFILE.WEB_THICKNESS", "PROFILE.FLANGE_THICKNESS",
        "PROFILE.PLATE_THICKNESS", "PROFILE.ROUNDING_RADIUS_1", "PROFILE.CROSS_SECTION_AREA", "PROFILE.MOMENT_OF_INERTIA_X", "PROFILE.MOMENT_OF_INERTIA_Y",
        "PROFILE.TORSIONAL_CONSTANT", "PROFILE.WARPING_CONSTANT", "PROFILE.PLASTIC_MODULUS_X", "PROFILE.PLASTIC_MODULUS_Y",
        "PROFILE.SECTION_MODULUS_X", "PROFILE.SECTION_MODULUS_Y", "PROFILE.WEIGHT_PER_UNIT_LENGTH", "PROFILE.DIAMETER" };

    static string Q(string s)
    {
        if (s == null) return "\"\"";
        StringBuilder b = new StringBuilder("\"");
        foreach (char c in s)
            if (c == '"' || c == '\\') b.Append('\\').Append(c); else if (c < 32) b.Append("\\u").Append(((int)c).ToString("x4")); else b.Append(c);
        return b.Append('"').ToString();
    }
    static string N(double v) { return double.IsNaN(v) || double.IsInfinity(v) || Math.Abs(v) > 1e30 ? "0" : Math.Round(v, 3).ToString("R", Ci); }
    static string Pt(Point p) { return "[" + N(p.X) + "," + N(p.Y) + "," + N(p.Z) + "]"; }
    static string Vec(Vector v) { double l = v.GetLength(); if (l < 1e-9) l = 1; return "[" + (v.X / l).ToString("0.######", Ci) + "," + (v.Y / l).ToString("0.######", Ci) + "," + (v.Z / l).ToString("0.######", Ci) + "]"; }
    static string Id(ModelObject o) { return o == null ? "\"\"" : Q(o.Identifier.GUID.ToString()); }
    static string Pts(IEnumerable e) { List<string> l = new List<string>(); foreach (object o in e) { Point p = o as Point; if (p != null) l.Add(Pt(p)); } return "[" + string.Join(",", l.ToArray()) + "]"; }
    static string Father(ModelObject o) { SW[4].Start(); try { BaseComponent c = o.GetFatherComponent(); return Id(c); } catch { return "\"\""; } finally { SW[4].Stop(); } }

    [MethodImpl(MethodImplOptions.NoInlining)]
    public static int Info()
    {
        Model m = new Model(); bool ok = false; try { ok = m.GetConnectionStatus(); } catch { }
        if (!ok) { Console.WriteLine("{\"connected\":false}"); return 0; }
        ModelInfo i = m.GetInfo();
        Console.WriteLine("{\"connected\":true,\"name\":" + Q(i.ModelName) + ",\"path\":" + Q(i.ModelPath) + ",\"version\":" + Q(TeklaStructuresInfo.GetCurrentProgramVersion()) + "}");
        return 0;
    }

    // Yalniz Tekla ekranindaki secimi degistirir; model verisine dokunmaz.
    [MethodImpl(MethodImplOptions.NoInlining)]
    public static int Select(string ids)
    {
        Model m = new Model(); if (!m.GetConnectionStatus()) return 3;
        ArrayList l = new ArrayList();
        foreach (string g in ids.Split(',')) { ModelObject o = m.SelectModelObject(m.GetIdentifierByGUID(g)); if (o != null) l.Add(o); }
        new Tekla.Structures.Model.UI.ModelObjectSelector().Select(l); Console.WriteLine("{\"selected\":" + l.Count + "}"); return 0;
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    public static int Extract(string file)
    {
        Model m = new Model(); if (!m.GetConnectionStatus()) { Console.Error.WriteLine("Tekla'ya baglanilamadi"); return 3; }
        // Not: calisma duzlemi degistirilmez (o da modele mudahale olurdu); koordinatlar gerekirse global'e burada cevrilir.
        TransformationPlane wp = m.GetWorkPlaneHandler().GetCurrentTransformationPlane(); Matrix g = wp.TransformationMatrixToGlobal;
        Point o0 = g.Transform(new Point(0, 0, 0)), ox = g.Transform(new Point(1000, 0, 0)), oy = g.Transform(new Point(0, 1000, 0));
#if !TEKLA_19
        ModelObjectEnumerator.AutoFetch = true;
#endif
        ModelInfo info = m.GetInfo(); string tmp = file + ".tmp"; int np = 0, nb = 0, nc = 0, nw = 0, bad = 0;
        Dictionary<string, bool> seen = new Dictionary<string, bool>();
        using (StreamWriter w = new StreamWriter(tmp, false, new UTF8Encoding(false)))
        {
            w.WriteLine("{\"k\":\"info\",\"name\":" + Q(info.ModelName) + ",\"path\":" + Q(info.ModelPath) + ",\"version\":" + Q(TeklaStructuresInfo.GetCurrentProgramVersion())
                + ",\"origin\":" + Pt(o0) + ",\"xaxis\":" + Vec(new Vector(ox - o0)) + ",\"yaxis\":" + Vec(new Vector(oy - o0)) + "}");
            ModelObjectEnumerator en = m.GetModelObjectSelector().GetAllObjects();
            while (true)
            {
                SW[6].Start(); bool mv = en.MoveNext(); SW[6].Stop(); if (!mv) break;
                try
                {
                    ModelObject o = en.Current; if (o == null) continue;
                    Part p = o as Part; BoltGroup b = o as BoltGroup; BaseWeld we = o as BaseWeld; BaseComponent c = o as BaseComponent; Grid gr = o as Grid;
                    if (p != null) { WritePart(w, p, seen); np++; }
                    else if (b != null) { SW[5].Start(); WriteBolt(w, b); SW[5].Stop(); nb++; }
                    else if (we != null) { w.WriteLine("{\"k\":\"weld\",\"a\":" + Id(we.MainObject) + ",\"b\":" + Id(we.SecondaryObject) + ",\"s1\":" + N(we.SizeAbove) + ",\"s2\":" + N(we.SizeBelow) + "}"); nw++; }
                    else if (gr != null) w.WriteLine("{\"k\":\"grid\",\"x\":" + Q(gr.CoordinateX) + ",\"lx\":" + Q(gr.LabelX) + ",\"y\":" + Q(gr.CoordinateY) + ",\"ly\":" + Q(gr.LabelY) + ",\"z\":" + Q(gr.CoordinateZ) + ",\"lz\":" + Q(gr.LabelZ) + "}");
                    else if (c != null) { WriteComp(w, c); nc++; }
                }
                catch (Exception x) { bad++; if (bad < 6) Console.Error.WriteLine("atlandi: " + x.Message); }
            }
            w.WriteLine("{\"k\":\"end\",\"parts\":" + np + ",\"bolts\":" + nb + ",\"welds\":" + nw + ",\"comps\":" + nc + ",\"skipped\":" + bad + "}");
        }
        if (File.Exists(file)) File.Delete(file); File.Move(tmp, file);
        string[] nm = { "rapor", "eksen", "montaj", "kati", "baba", "civata", "gezinme" }; if (Environment.GetEnvironmentVariable("SB_SURE") != null) for (int i = 0; i < 7; i++) Console.Error.WriteLine(nm[i] + " " + SW[i].ElapsedMilliseconds);
        Console.WriteLine("{\"parts\":" + np + ",\"bolts\":" + nb + ",\"welds\":" + nw + ",\"comps\":" + nc + ",\"skipped\":" + bad + "}"); return 0;
    }

    static void WritePart(StreamWriter w, Part p, Dictionary<string, bool> seen)
    {
        string prof = p.Profile.ProfileString;
        if (!seen.ContainsKey(prof))
        {
            seen[prof] = true; StringBuilder s = new StringBuilder("{\"k\":\"sec\",\"p\":" + Q(prof)); string pt = ""; p.GetReportProperty("PROFILE_TYPE", ref pt); s.Append(",\"type\":" + Q(pt));
            foreach (string q in Sec) { double v = 0; if (p.GetReportProperty(q, ref v)) s.Append(",\"" + q.Replace("PROFILE.", "P_") + "\":" + v.ToString("R", Ci)); }
            w.WriteLine(s.Append("}").ToString());
        }
        SW[0].Start(); double len = 0, wt = 0; p.GetReportProperty("LENGTH", ref len); p.GetReportProperty("WEIGHT_NET", ref wt); SW[0].Stop();
        SW[1].Start(); CoordinateSystem cs = p.GetCoordinateSystem(); string cl = "[]"; try { cl = Pts(p.GetCenterLine(false)); } catch { } SW[1].Stop();
        SW[2].Start(); string main = ""; p.GetReportProperty("ASSEMBLY.MAINPART.GUID", ref main); main = (main ?? "").Trim().ToLowerInvariant(); if (main.StartsWith("id")) main = main.Substring(2); if (main.Length != 36) { main = ""; Tekla.Structures.Model.Assembly asm = p.GetAssembly(); ModelObject mp = asm == null ? null : asm.GetMainPart(); if (mp != null) main = mp.Identifier.GUID.ToString(); } SW[2].Stop();
        StringBuilder f = new StringBuilder(); Tekla.Structures.Model.Solid so = null; SW[3].Start(); try { so = p.GetSolid(); } catch { } SW[3].Stop();
        string mn = "[0,0,0]", mx = "[0,0,0]";
        if (so != null)
        {
            mn = Pt(so.MinimumPoint); mx = Pt(so.MaximumPoint); FaceEnumerator fe = so.GetFaceEnumerator(); bool first = true;
            while (fe.MoveNext())
            {
                Face fc = fe.Current as Face; if (fc == null) continue; LoopEnumerator le = fc.GetLoopEnumerator(); List<string> loops = new List<string>();
                while (le.MoveNext()) { Loop lp = le.Current as Loop; if (lp == null) continue; VertexEnumerator ve = lp.GetVertexEnumerator(); List<Point> v = new List<Point>(); while (ve.MoveNext()) v.Add(ve.Current as Point); if (v.Count > 2) loops.Add(Pts(v)); }
                if (loops.Count > 0) { if (!first) f.Append(","); first = false; f.Append("[" + string.Join(",", loops.ToArray()) + "]"); }
            }
        }
        w.WriteLine("{\"k\":\"part\",\"id\":" + Id(p) + ",\"t\":" + Q(p.GetType().Name) + ",\"n\":" + Q(p.Name) + ",\"p\":" + Q(prof) + ",\"m\":" + Q(p.Material.MaterialString) + ",\"c\":" + Q(p.Class)
            + ",\"cl\":" + cl + ",\"ax\":" + Vec(cs.AxisX) + ",\"ay\":" + Vec(cs.AxisY) + ",\"len\":" + N(len) + ",\"w\":" + N(wt) + ",\"min\":" + mn + ",\"max\":" + mx + ",\"main\":" + Q(main) + ",\"fc\":" + Father(p) + ",\"f\":[" + f + "]}");
    }

    static void WriteBolt(StreamWriter w, BoltGroup b)
    {
        List<string> ids = new List<string>(); ids.Add(Id(b.PartToBeBolted)); ids.Add(Id(b.PartToBoltTo));
        foreach (object o in b.GetOtherPartsToBolt()) { ModelObject q = o as ModelObject; if (q != null) ids.Add(Id(q)); }
        CoordinateSystem cs = b.GetCoordinateSystem();
        w.WriteLine("{\"k\":\"bolt\",\"id\":" + Id(b) + ",\"std\":" + Q(b.BoltStandard) + ",\"d\":" + N(b.BoltSize) + ",\"real\":" + (b.Bolt ? "true" : "false") + ",\"parts\":[" + string.Join(",", ids.ToArray()) + "],\"pos\":" + Pts(b.BoltPositions)
            + ",\"dir\":" + Vec(cs.AxisX.Cross(cs.AxisY)) + ",\"fc\":" + Father(b) + "}");
    }

    static void WriteComp(StreamWriter w, BaseComponent c)
    {
        string pri = "\"\"", st = ""; List<string> sec = new List<string>(); Connection q = c as Connection; Detail d = c as Detail;
        if (q != null) { pri = Id(q.GetPrimaryObject()); foreach (object o in q.GetSecondaryObjects()) { ModelObject x = o as ModelObject; if (x != null) sec.Add(Id(x)); } st = q.Status.ToString(); }
        else if (d != null) { pri = Id(d.GetPrimaryObject()); st = d.Status.ToString(); }
        w.WriteLine("{\"k\":\"comp\",\"id\":" + Id(c) + ",\"t\":" + Q(c.GetType().Name) + ",\"n\":" + Q(c.Name) + ",\"no\":" + c.Number + ",\"st\":" + Q(st) + ",\"pri\":" + pri + ",\"sec\":[" + string.Join(",", sec.ToArray()) + "],\"fc\":" + Father(c) + "}");
    }
}
