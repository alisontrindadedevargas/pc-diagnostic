// Separate test entry. Never linked into the distributed installer.
using System;
using System.Collections.Generic;
using System.IO;

internal static class Checks
{
    static void Expect(bool result)
    {
        if (!result) throw new InvalidOperationException("Unexpected deployment result");
    }

    static void Reject(Action action, int code)
    {
        try { action(); }
        catch (Deployment.Refused e) { Expect(e.Code == code); return; }
        throw new InvalidOperationException("Unsafe path accepted");
    }

    [STAThread]
    static int Main(string[] args)
    {
        try
        {
            if (args.Length == 0) Basic();
            else
            {
                Environment.Home = Path.Combine(Environment.Home, Guid.NewGuid().ToString("N"));
                Removal(args[0]);
            }
            return 0;
        }
        catch (Exception error)
        {
            Console.WriteLine("FAIL: " + error.Message);
            return 1;
        }
    }

    // Each invocation gets an empty, private tree. Only the known folders and
    // registry are substituted. The real removal entry and file operations run.
    static int Remove()
    {
        var main = typeof(Deployment).GetMethod("Main",
            System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.NonPublic);
        return (int)main.Invoke(null, new object[] { new[] { "remove" } });
    }

    static void Removal(string scenario)
    {
        string home = Environment.Home;
        string root = Path.Combine(home, "PC Diagnostic");
        string un = Path.Combine(root, "Uninstall.exe");
        string menu = Path.Combine(home, "Programs", "PC Diagnostic.lnk");
        string desk = Path.Combine(home, "DesktopDirectory", "PC Diagnostic.lnk");
        string owned = Path.Combine(root, @"Data\0.bin");
        string modified = Path.Combine(root, @"Data\1.bin");
        string pdf = Path.Combine(root, @"Data\personal.pdf");
        bool preserve = scenario == "preserve" || scenario == "partial";
        if (Directory.Exists(home)) throw new IOException("Test directory exists");
        Directory.CreateDirectory(Path.GetDirectoryName(owned));
        Directory.CreateDirectory(Path.GetDirectoryName(menu));
        Directory.CreateDirectory(Path.GetDirectoryName(desk));
        File.WriteAllText(owned, "original");
        File.WriteAllText(un, "synthetic executable");
        File.WriteAllText(menu, "synthetic menu");
        File.WriteAllText(desk, "synthetic desktop");
        File.WriteAllText(pdf, "personal");
        string digest = Deployment.Hash(un);
        var store = Registry.CurrentUser = new MemoryKey();
        string receipt = digest + "|" + Deployment.Hash(menu) + "|" + Deployment.Hash(desk);
        store.SetValue("OwnedHashes", receipt);
        store.SetValue("DisplayName", "PC Diagnostic");
        store.SetValue("DisplayVersion", "0.1.0.dev0");
        store.SetValue("InstallLocation", root);
        store.SetValue("UninstallString", "\"" + un + "\"");
        store.SetValue("DisplayIcon", Path.Combine(root, "PCDiagnostic.exe") + ",0");
        store.SetValue("NoModify", 1);
        store.SetValue("NoRepair", 1);
        if (preserve)
        {
            store.SetValue("Foreign", "keep");
            store.SubKeyCount = 1;
            File.WriteAllText(modified, "edited");
            File.WriteAllText(desk, "replaced");
        }

        if (scenario == "before" || scenario == "repeat" || scenario == "tamper"
            || scenario == "marker" || scenario == "conflict") store.FailAt = 0;
        if (scenario == "partial") store.FailAt = 3;
        if (scenario == "key") store.FailKey = true;
        bool locked = scenario == "locked";
        int code;
        using (var guard = locked ? File.Open(un, FileMode.Open, FileAccess.Read, FileShare.Read) : null)
            code = Remove();
        if (store.FailAt >= 0 || store.FailKey || locked)
        {
            Console.WriteLine("{0}: first={1}, deleted values={2}, uninstaller present={3}",
                              scenario, code, store.Deletions, File.Exists(un));
            Expect(code == 16 && !File.Exists(owned) && !File.Exists(menu));
            if (!File.Exists(un)) throw new Exception("Uninstall.exe missing after " + scenario);
            Expect(Deployment.Hash(un) == digest);
            string pending = Path.Combine(root, ".pcdiagnostic-remove-v1");
            Expect(File.Exists(pending));
            if (store.FailAt >= 0) Expect(store.Deletions == store.FailAt);
            if (store.FailKey) Expect(store.KeyAttempted);
            if (locked) Expect(!store.Exists);
            if (scenario == "repeat")
            {
                // A retry cannot remove personal content created after the first pass.
                File.WriteAllText(menu, "replacement");
                Expect(Remove() == 16 && File.Exists(un) && store.ValueCount == 8);
            }
            store.FailKey = false;
            store.FailAt = -1;
            if (scenario == "tamper")
            {
                byte[] saved = File.ReadAllBytes(pending);
                File.WriteAllBytes(pending, new byte[saved.Length]);
                Expect(Remove() == 12 && store.Deletions == 0 && Deployment.Hash(un) == digest);
                File.WriteAllBytes(pending, saved);
                File.WriteAllText(un, "changed");
                Expect(Remove() == 12 && store.Deletions == 0 && File.ReadAllText(un) == "changed");
                File.WriteAllText(un, "synthetic executable");
            }
            if (scenario == "conflict")
            {
                store.SetValue("DisplayName", "another application");
                Expect(Remove() == 12 && store.Deletions == 0 && File.Exists(un));
                store.SetValue("DisplayName", "PC Diagnostic");
            }
            if (scenario == "marker")
            {
                using (File.Open(pending, FileMode.Open, FileAccess.Read, FileShare.Read))
                    Expect(Remove() == 16 && !store.Exists && Deployment.Hash(un) == digest);
            }
            code = Remove();
        }
        Expect(code == (preserve ? 15 : 0));
        Expect(!File.Exists(un) && !File.Exists(owned));
        Expect(File.ReadAllText(pdf) == "personal");
        Expect(Directory.GetFiles(root, "*", SearchOption.AllDirectories).Length == (preserve ? 2 : 1));
        if (scenario == "repeat") Expect(File.ReadAllText(menu) == "replacement");
        Expect(Directory.GetFiles(Path.GetDirectoryName(menu)).Length == (scenario == "repeat" ? 1 : 0));
        Expect(Directory.GetFiles(Path.GetDirectoryName(desk)).Length == (preserve ? 1 : 0));
        if (preserve)
        {
            Expect(store.Exists && store.ValueCount == 1 && store.SubKeyCount == 1);
            Expect((string)store.GetValue("Foreign") == "keep");
            Expect(File.ReadAllText(modified) == "edited" && File.ReadAllText(desk) == "replaced");
        }
        else Expect(!store.Exists && store.ValueCount == 0);
        Console.WriteLine("{0}: final={1}, ownership, shortcuts and personal files OK", scenario, code);
    }

    static void Basic()
    {
        string folder = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "Synthetic");
        Directory.CreateDirectory(folder);
        string file = Path.Combine(folder, @"Data\payload.bin");
        string pdf = Path.Combine(folder, @"Data\personal.pdf");
        var added = new List<string>();
        var bytes = new byte[] { 1, 2, 3 };
        string hash = "039058c6f2c0cb492c533b0a4d14ef77cc0f78abccced5287d84a1a2011cfb81";
        Reject(() => Deployment.Inspect(@"\\host\share\file", false), 11);
        Reject(() => Deployment.Inspect(@"relative\file", false), 11);
        Reject(() => Deployment.Inspect(Path.Combine(folder, @"..\escape"), false), 11);
        Reject(() => Deployment.Inspect(file + ":other", false), 11);
        Deployment.AddFile(new MemoryStream(bytes), file, hash, added);
        Expect(Deployment.Hash(file) == hash && added.Count == 1);
        Reject(() => Deployment.AddFile(new MemoryStream(bytes), file, hash, added), 12);
        File.WriteAllText(pdf, "synthetic");
        Expect(!Deployment.RemoveOwned(pdf, hash));
        Expect(Deployment.RemoveOwned(file, hash));
        Deployment.EmptyDirectories(folder, new[] { @"Data\payload.bin" });
        Expect(File.ReadAllText(pdf) == "synthetic");
        Console.WriteLine("Unsafe paths rejected, overwrite blocked, personal file preserved");
        string shortcut = Path.Combine(folder, "PC Diagnostic.lnk");
        string digest = Deployment.Shortcut(shortcut, "", added);
        Expect(Deployment.Shortcut(shortcut, digest, added) == digest);
        Reject(() => Deployment.Shortcut(shortcut, "", added), 12);
        Expect(Deployment.RemoveOwned(shortcut, digest));
        Console.WriteLine("Synthetic local shortcut, ownership and removal OK");
    }
}

// These types are linked only by --test. They cannot access HKCU or user folders.
internal static class Environment
{
    public enum SpecialFolder { LocalApplicationData, Programs, DesktopDirectory }
    public static string Home = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "Removal");
    public static string GetFolderPath(SpecialFolder folder)
    {
        return folder == SpecialFolder.LocalApplicationData ? Home : Path.Combine(Home, folder.ToString());
    }
}

internal static class Registry
{
    public static MemoryKey CurrentUser;
}

// Model the standard-user role in the isolated test binary, including on CI.
internal sealed class WindowsPrincipal
{
    public WindowsPrincipal(System.Security.Principal.WindowsIdentity identity) {}
    public bool IsInRole(System.Security.Principal.WindowsBuiltInRole role) { return false; }
}

internal class MemoryKey : IDisposable
{
    readonly Dictionary<string,object> values = new Dictionary<string,object>();
    public int Deletions, SubKeyCount, FailAt = -1;
    public bool Exists = true, FailKey, KeyAttempted;
    public int ValueCount { get { return values.Count; } }
    public object GetValue(string name, object fallback = null)
    {
        return values.ContainsKey(name) ? values[name] : fallback;
    }
    public void SetValue(string name, object value) { values[name] = value; }
    public MemoryKey OpenSubKey(string key, bool write = false) { return Exists ? this : null; }
    public MemoryKey CreateSubKey(string key) { Exists = true; return this; }
    public void DeleteValue(string name, bool required)
    {
        if (Deletions == FailAt) throw new UnauthorizedAccessException();
        if (values.Remove(name)) Deletions++;
    }
    public void DeleteSubKey(string key, bool required)
    {
        KeyAttempted = true;
        if (FailKey) throw new UnauthorizedAccessException();
        if (SubKeyCount != 0 || ValueCount != 0) throw new InvalidOperationException();
        Exists = false;
    }
    public void Dispose() {}
}
