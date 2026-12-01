using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using Mono.Cecil;
using Mono.Cecil.Cil;

internal static class Program
{
    private static IEnumerable<TypeDefinition> Flatten(TypeDefinition t)
    {
        yield return t;
        foreach (var n in t.NestedTypes.SelectMany(Flatten)) yield return n;
    }

    private static void Main(string[] args)
    {
        if (args.Length < 2)
        {
            Console.WriteLine("ildump <assembly> <typeRegex> [--list] [--find memberRegex] [--fields]");
            Console.WriteLine("ildump <assembly> --calls <memberRegex> [--limit N]");
            Console.WriteLine("ildump <assembly> --str <ldstrRegex> [--limit N]");
            return;
        }

        string path = args[0];
        var asm = AssemblyDefinition.ReadAssembly(path);
        var module = asm.MainModule;

        int limit = 200;
        int li = Array.IndexOf(args, "--limit");
        if (li >= 0 && li + 1 < args.Length) limit = int.Parse(args[li + 1]);

        int ci = Array.IndexOf(args, "--calls");
        if (ci >= 0)
        {
            var rx = new Regex(args[ci + 1], RegexOptions.IgnoreCase);
            int shown = 0;
            foreach (var type in module.Types.SelectMany(Flatten))
            {
                foreach (var m in type.Methods)
                {
                    if (!m.HasBody) continue;
                    foreach (var ins in m.Body.Instructions)
                    {
                        string op = ins.Operand as string;
                        if (op == null && ins.Operand is MemberReference mr) op = mr.FullName;
                        if (op == null || !rx.IsMatch(op)) continue;
                        Console.WriteLine(m.FullName + "\n    " + ins);
                        if (++shown >= limit) return;
                        break;
                    }
                }
            }
            Console.WriteLine("total shown: " + shown);
            return;
        }

        int so = Array.IndexOf(args, "--strings-out");
        if (so >= 0)
        {
            DumpStrings(module, args[so + 1]);
            return;
        }

        int si = Array.IndexOf(args, "--str");
        if (si >= 0)
        {
            var rx = new Regex(args[si + 1], RegexOptions.IgnoreCase);
            int shown = 0;
            foreach (var type in module.Types.SelectMany(Flatten))
            {
                foreach (var m in type.Methods)
                {
                    if (!m.HasBody) continue;
                    foreach (var ins in m.Body.Instructions)
                    {
                        if (ins.OpCode != OpCodes.Ldstr) continue;
                        var s = ins.Operand as string;
                        if (s == null || !rx.IsMatch(s)) continue;
                        Console.WriteLine(m.FullName + "\n    " + ins);
                        if (++shown >= limit) return;
                        break;
                    }
                }
            }
            Console.WriteLine("total shown: " + shown);
            return;
        }

        var rx2 = new Regex(args[1], RegexOptions.IgnoreCase);
        bool listOnly = args.Contains("--list");
        string find = null;
        int idx = Array.IndexOf(args, "--find");
        if (idx >= 0 && idx + 1 < args.Length) find = args[idx + 1];
        var findRx = find == null ? null : new Regex(find, RegexOptions.IgnoreCase);

        foreach (var type in module.Types.SelectMany(Flatten))
        {
            if (!rx2.IsMatch(type.FullName)) continue;
            Console.WriteLine("== " + type.FullName + (type.BaseType != null ? " : " + type.BaseType.Name : ""));
            foreach (var f in type.Fields)
                Console.WriteLine("  field " + f.FieldType.Name + " " + f.Name);
            foreach (var m in type.Methods)
            {
                if (findRx != null && !findRx.IsMatch(m.Name)) continue;
                Console.WriteLine("  -- " + m.FullName);
                if (listOnly || findRx != null) continue;
                if (!m.HasBody) continue;
                foreach (var ins in m.Body.Instructions)
                    Console.WriteLine("     " + ins);
            }
        }
    }

    private static bool HasJp(string s)
    {
        foreach (char c in s)
            if ((c >= '\u3040' && c <= '\u30ff') || (c >= '\u4e00' && c <= '\u9fff')) return true;
        return false;
    }

    private static string Esc(string s)
    {
        return s.Replace("\\", "\\\\").Replace("\t", "\\t").Replace("\r", "\\r").Replace("\n", "\\n");
    }

    private static void DumpStrings(ModuleDefinition module, string outPath)
    {
        int n = 0;
        using (var w = new StreamWriter(outPath, false, new UTF8Encoding(false)))
        {
            w.WriteLine("# type\tmethod\tstring");
            foreach (var type in module.Types.SelectMany(Flatten))
            {
                foreach (var m in type.Methods)
                {
                    if (!m.HasBody) continue;
                    foreach (var ins in m.Body.Instructions)
                    {
                        if (ins.OpCode != OpCodes.Ldstr) continue;
                        var s = ins.Operand as string;
                        if (string.IsNullOrEmpty(s) || s.Length < 2 || s.Length > 300) continue;
                        if (!HasJp(s)) continue;
                        w.WriteLine(type.FullName + "\t" + m.Name + "\t" + Esc(s));
                        n++;
                    }
                }
            }
        }
        Console.WriteLine("wrote " + n + " JP string literal(s) -> " + outPath);
    }
}
