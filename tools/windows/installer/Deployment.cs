// Temporary x64 installer helper. The only accepted targets are Windows known folders.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Threading;
using Microsoft.Win32;

internal static class Deployment
{
    const string Product = "PC Diagnostic";
    const string Version = "0.1.0.dev0";
    const string Key = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\PCDiagnostic";
    const string Uninstaller = "Uninstall.exe";
    const string Archive = "7ff6f2c73e949286021c3eda34191d36fc96cf31f06b31b5d0e2f97c3bc57a9d";
    static readonly string Temp = AppDomain.CurrentDomain.BaseDirectory;
    static readonly string Root = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), Product);
    static readonly string Uninstall = Path.Combine(Root, Uninstaller);
    static readonly string App = Path.Combine(Root, "PCDiagnostic.exe");

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool CreateDirectory(string path, IntPtr security);

    internal sealed class Refused : Exception
    {
        internal int Code;
        internal Refused(int code) { Code = code; }
    }

    // Inspect each component first, including the final file, even on uninstallation.
    internal static bool Inspect(string path, bool folder)
    {
        if (path.Length > 248 || path.Length < 3 || path[1] != ':' || path[2] != '\\'
            || path.IndexOf(':', 2) >= 0 || path != Path.GetFullPath(path)
            || new DriveInfo(path.Substring(0, 3)).DriveType != DriveType.Fixed)
            throw new Refused(11);
        string current = path.Substring(0, 3);
        foreach (string part in path.Substring(3).Split('\\'))
        {
            if (part.Length == 0 || part.TrimEnd(' ', '.') != part) throw new Refused(11);
            current = Path.Combine(current, part);
            FileAttributes attributes;
            try { attributes = File.GetAttributes(current); }
            catch (FileNotFoundException) { return false; }
            catch (DirectoryNotFoundException) { return false; }
            if ((attributes & FileAttributes.ReparsePoint) != 0 ||
                ((attributes & FileAttributes.Directory) != 0) != (current != path || folder))
                throw new Refused(11);
        }
        return true;
    }

    internal static string Hash(string path)
    {
        using (var file = File.OpenRead(path))
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "").ToLowerInvariant();
    }

    static string Hash(byte[] data)
    {
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(data)).Replace("-", "").ToLowerInvariant();
    }

    internal static bool RemoveOwned(string path, string digest)
    {
        if (!Inspect(path, false)) return true;
        if (digest.Length != 64 || Hash(path) != digest) return false;
        File.Delete(path);
        return true;
    }

    internal static void CheckRunning(string root)
    {
        foreach (string name in new[] { "PCDiagnostic", "pc-diagnostic", "PCDiagnosticWorker" })
        {
            foreach (Process process in Process.GetProcessesByName(name))
            using (process)
            {
                try
                {
                    if (String.Equals(process.MainModule.FileName, Path.Combine(root, name + ".exe"),
                                      StringComparison.OrdinalIgnoreCase))
                        throw new Refused(10);
                }
                catch (InvalidOperationException) { if (!process.HasExited) throw; }
                catch (System.ComponentModel.Win32Exception) { throw new Refused(10); }
            }
        }
    }

    static Dictionary<string,string> Payload()
    {
        var files = new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        using (var input = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload"))
        using (var reader = new StreamReader(input, Encoding.UTF8))
        {
            string line;
            while ((line = reader.ReadLine()) != null)
            {
                var fields = line.Split('\t');
                files.Add(fields[1].Replace('/', '\\'), fields[0]);
            }
        }
        if (files.Count != 253) throw new Refused(13);
        return files;
    }

    internal static void EmptyDirectories(string root, IEnumerable<string> names)
    {
        var dirs = new HashSet<string>();
        foreach (string name in names)
        {
            string dir = Path.GetDirectoryName(Path.Combine(root, name));
            while (dir != root)
            {
                dirs.Add(dir);
                dir = Path.GetDirectoryName(dir);
            }
        }
        var ordered = new List<string>(dirs);
        ordered.Sort((a,b) => b.Length.CompareTo(a.Length));
        ordered.Add(root);
        foreach (string dir in ordered) RemoveEmpty(dir);
    }

    static void RemoveEmpty(string dir)
    {
        if (!Inspect(dir, true)) return;
        using (var entries = Directory.EnumerateFileSystemEntries(dir).GetEnumerator())
            if (entries.MoveNext()) return;
        Directory.Delete(dir, false);
    }

    internal static void AddFile(Stream source, string path, string digest, List<string> added)
    {
        if (Inspect(path, false)) throw new Refused(12);
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        if (Inspect(path, false)) throw new Refused(12);
        using (var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None))
        {
            added.Add(path);
            source.CopyTo(output);
        }
        if (Hash(path) != digest) throw new Refused(13);
    }

    internal static string Shortcut(string path, string known, List<string> added)
    {
        if (Inspect(path, false))
        {
            if (Hash(path) != known) throw new Refused(12);
            return known;
        }
        string tempLink = Path.Combine(Temp, Guid.NewGuid().ToString("N") + ".lnk");
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
        dynamic link = shell.CreateShortcut(tempLink);
        link.TargetPath = App;
        link.WorkingDirectory = Root;
        link.IconLocation = App + ",0";
        link.Description = Product;
        link.Save();
        string digest = Hash(tempLink);
        using (var input = File.OpenRead(tempLink)) AddFile(input, path, digest, added);
        File.Delete(tempLink);
        return digest;
    }

    static string LinkPath(Environment.SpecialFolder folder)
    {
        string dir = Environment.GetFolderPath(folder);
        if (!Inspect(dir, true)) throw new Refused(11);
        return Path.Combine(dir, Product + ".lnk");
    }

    static void Register(string[] receipt, bool repair)
    {
        using (var key = Registry.CurrentUser.CreateSubKey(Key))
        {
            if (!repair)
            {
                key.SetValue("DisplayName", Product);
                key.SetValue("DisplayVersion", Version);
                key.SetValue("InstallLocation", Root);
                key.SetValue("DisplayIcon", App + ",0");
                key.SetValue("UninstallString", "\"" + Uninstall + "\"");
                key.SetValue("NoModify", 1);
                key.SetValue("NoRepair", 1);
            }
            key.SetValue("OwnedHashes", String.Join("|", receipt));
        }
    }

    static void Unregister()
    {
        using (var key = Registry.CurrentUser.OpenSubKey(Key, true))
        {
            if (key == null) return;
            foreach (string value in new[] { "DisplayName", "DisplayVersion", "InstallLocation",
                "DisplayIcon", "UninstallString", "NoModify", "NoRepair", "OwnedHashes" })
            {
                key.DeleteValue(value, false);
                if (key.GetValue(value) != null) throw new IOException();
            }
            if (key.ValueCount != 0 || key.SubKeyCount != 0) return;
        }
        Registry.CurrentUser.DeleteSubKey(Key, false);
        using (var remaining = Registry.CurrentUser.OpenSubKey(Key))
            if (remaining != null) throw new IOException();
    }

    // The checkpoint has no commands or paths to follow. It binds completion
    // to the same root, package, uninstaller and preservation result.
    static readonly string Pending = Path.Combine(Root, ".pcdiagnostic-remove-v1");

    static byte[] Checkpoint(string digest, int result)
    {
        string identity = String.Join("\n", Product, Version, Archive, Root, digest,
            result.ToString(System.Globalization.CultureInfo.InvariantCulture));
        return Encoding.ASCII.GetBytes(Hash(Encoding.UTF8.GetBytes(identity)));
    }

    static void BeginRemoval(string digest, int result)
    {
        if (!Inspect(Uninstall, false) || Hash(Uninstall) != digest || Inspect(Pending, false))
            throw new Refused(12);
        string temp = Pending + "." + Guid.NewGuid().ToString("N");
        bool created = false;
        try
        {
            using (var stream = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                created = true;
                byte[] data = Checkpoint(digest, result);
                stream.Write(data, 0, data.Length);
                stream.Flush(true);
            }
            File.Move(temp, Pending);
        }
        catch
        {
            if (created && Inspect(temp, false)) File.Delete(temp);
            throw;
        }
    }

    static void CheckRemainingRegistration(string digest)
    {
        using (var key = Registry.CurrentUser.OpenSubKey(Key))
        {
            if (key == null) return;
            // Only missing values may be the result of an interrupted removal.
            var expected = new Dictionary<string,object> {
                {"DisplayName", Product}, {"DisplayVersion", Version}, {"InstallLocation", Root},
                {"UninstallString", "\"" + Uninstall + "\""}, {"DisplayIcon", App + ",0"},
                {"NoModify", 1}, {"NoRepair", 1}
            };
            bool hasFields = false;
            foreach (var pair in expected)
            {
                object value = key.GetValue(pair.Key);
                if (value != null) hasFields = true;
                if (value != null && !Object.Equals(value, pair.Value)) throw new Refused(12);
            }
            object owned = key.GetValue("OwnedHashes");
            // OwnedHashes is removed last. Never adopt a newly conflicting key.
            if (owned == null && !hasFields) return;
            string[] hashes = (owned as string ?? "").Split('|');
            if (hashes.Length != 3 || hashes[0] != digest) throw new Refused(12);
        }
    }

    static int FinishRemoval()
    {
        if (!Inspect(Pending, false) || !Inspect(Uninstall, false)) throw new Refused(12);
        if (new FileInfo(Pending).Length != 64) throw new Refused(12);
        string digest = Hash(Uninstall);
        string marker = Hash(Pending);
        int result = marker == Hash(Checkpoint(digest, 0)) ? 0 : 15;
        if (marker != Hash(Checkpoint(digest, result))) throw new Refused(12);
        CheckRemainingRegistration(digest);

        // Retain a verified copy until the last cleanup step. If cleanup
        // fails, put the launcher back without overwriting a replacement.
        byte[] backup = File.ReadAllBytes(Uninstall);
        if (Hash(backup) != digest) throw new Refused(12);
        Unregister();
        if (!Inspect(Uninstall, false) || !RemoveOwned(Uninstall, digest)) throw new Refused(12);
        try
        {
            if (!RemoveOwned(Pending, marker)) throw new Refused(12);
            RemoveEmpty(Root);
        }
        catch
        {
            using (var input = new MemoryStream(backup))
                AddFile(input, Uninstall, digest, new List<string>());
            if (!Inspect(Pending, false)) BeginRemoval(digest, result);
            throw;
        }
        return result;
    }

    static int Deploy(string mode)
    {
        bool remove = mode == "remove";
        bool desktop = mode == "desktop";
        bool exists = Inspect(Root, true);
        if (exists && Inspect(Pending, false))
        {
            if (!remove) throw new Refused(12);
            CheckRunning(Root);
            return FinishRemoval();
        }
        string[] receipt = { "", "", "" };
        using (var key = Registry.CurrentUser.OpenSubKey(Key))
        {
            if (exists != (key != null) || (!exists && remove)) throw new Refused(12);
            if (exists)
            {
                if ((string)key.GetValue("InstallLocation") != Root ||
                    (string)key.GetValue("DisplayVersion") != Version ||
                    (string)key.GetValue("DisplayName") != Product ||
                    (string)key.GetValue("UninstallString") != "\"" + Uninstall + "\"")
                    throw new Refused(12);
                receipt = ((string)key.GetValue("OwnedHashes", "")).Split('|');
                if (receipt.Length != 3 || !Inspect(Uninstall, false)
                    || Hash(Uninstall) != receipt[0]) throw new Refused(12);
                CheckRunning(Root);
            }
        }

        var files = Payload();
        var missing = new List<string>();
        foreach (var item in files)
        {
            string path = Path.Combine(Root, item.Key);
            if (!Inspect(path, false)) missing.Add(item.Key);
            else if (!remove && Hash(path) != item.Value) throw new Refused(12);
        }

        string menu = LinkPath(Environment.SpecialFolder.Programs);
        string desk = null;
        if (desktop || (remove && receipt[2] != ""))
        {
            try { desk = LinkPath(Environment.SpecialFolder.DesktopDirectory); }
            catch (Refused) { if (!remove) throw new Refused(14); }
        }

        if (remove)
        {
            CheckRemainingRegistration(receipt[0]);
            bool complete = true;
            foreach (var item in files)
                complete &= RemoveOwned(Path.Combine(Root, item.Key), item.Value);
            complete &= RemoveOwned(menu, receipt[1]);
            if (receipt[2] != "") complete &= desk != null && RemoveOwned(desk, receipt[2]);
            EmptyDirectories(Root, files.Keys);
            BeginRemoval(receipt[0], complete ? 0 : 15);
            return FinishRemoval();
        }

        string zip = Path.Combine(Temp, "portable.zip");
        if (Hash(zip) != Archive) throw new Refused(13);
        if (!exists && !CreateDirectory(Root, IntPtr.Zero)) throw new Refused(12);
        var added = new List<string>();
        bool registering = false;
        try
        {
            using (var input = File.OpenRead(zip))
            using (var package = new ZipArchive(input, ZipArchiveMode.Read))
            {
                foreach (string name in missing)
                {
                    var entry = package.GetEntry("PC-Diagnostic/" + name.Replace('\\', '/'));
                    using (var stream = entry.Open())
                        AddFile(stream, Path.Combine(Root, name), files[name], added);
                }
            }
            if (!exists)
            {
                string un = Path.Combine(Temp, Uninstaller);
                receipt[0] = Hash(un);
                using (var input = File.OpenRead(un)) AddFile(input, Uninstall, receipt[0], added);
            }
            receipt[1] = Shortcut(menu, receipt[1], added);
            if (desktop) receipt[2] = Shortcut(desk, receipt[2], added);
            registering = true;
            Register(receipt, exists);
            return 0;
        }
        catch
        {
            foreach (string path in added)
                if (Inspect(path, false)) File.Delete(path);
            if (!exists)
            {
                if (registering) Unregister();
                EmptyDirectories(Root, files.Keys);
            }
            throw;
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        try
        {
            if (args.Length != 1 || (args[0] != "install" && args[0] != "desktop"
                && args[0] != "remove")) return 16;
            if (new WindowsPrincipal(WindowsIdentity.GetCurrent())
                .IsInRole(WindowsBuiltInRole.Administrator)) return 17;
            bool acquired;
            using (var mutex = new Mutex(true, @"Local\PCDiagnostic.Deployment", out acquired))
            {
                if (!acquired) return 10;
                try { return Deploy(args[0]); }
                finally { mutex.ReleaseMutex(); }
            }
        }
        catch (Refused error) { return error.Code; }
        catch (Exception) { return 16; }
    }
}
