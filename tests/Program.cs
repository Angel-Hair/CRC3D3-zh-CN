using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using Crc3d3.Zh.Core;

internal static class Program
{
    private static int _failed;
    private static int _passed;

    private static void Check(bool condition, string name)
    {
        if (condition)
        {
            _passed++;
        }
        else
        {
            _failed++;
            Console.WriteLine("FAIL: " + name);
        }
    }

    private static void Eq(string expected, string actual, string name)
    {
        Check(string.Equals(expected, actual, StringComparison.Ordinal),
            name + " (expected=" + Show(expected) + ", actual=" + Show(actual) + ")");
    }

    private static string Show(string s)
    {
        if (s == null) return "<null>";
        return s.Replace("\n", "\\n").Replace("\r", "\\r");
    }

    private static string TempDir()
    {
        string root = Path.Combine(Directory.GetCurrentDirectory(), ".tmp", "crc3d3-tests");
        Directory.CreateDirectory(root);
        string dir = Path.Combine(root, Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        return dir;
    }

    private static void Main()
    {
        TestJsonl();
        TestNormalize();
        TestCatalog();
        TestDumpSink();
        TestDiagnostics();

        Console.WriteLine();
        Console.WriteLine("passed " + _passed + ", failed " + _failed);
        Environment.Exit(_failed == 0 ? 0 : 1);
    }

    private static void TestJsonl()
    {
        string original, text;

        Check(Jsonl.TryParse("{\"original\":\"閉じる\",\"text\":\"关闭\"}", out original, out text), "parse basic");
        Eq("閉じる", original, "parse original");
        Eq("关闭", text, "parse text");

        Check(Jsonl.TryParse("{\"original\":\"a\\\"b\",\"text\":\"c\\\\d\"}", out original, out text), "parse escapes");
        Eq("a\"b", original, "escaped quote");
        Eq("c\\d", text, "escaped backslash");

        Check(Jsonl.TryParse("{\"original\":\"\\u8A00\\u8449\",\"text\":\"\\n\\t\"}", out original, out text), "parse unicode escapes");
        Eq("言葉", original, "unicode escape");
        Eq("\n\t", text, "control escapes");

        Check(!Jsonl.TryParse("{\"original\":\"x\"}", out original, out text), "missing text fails");
        Check(!Jsonl.TryParse("not json", out original, out text), "garbage fails");
        Check(!Jsonl.TryParse("", out original, out text), "empty fails");

        Eq("a\\nb", Jsonl.EscapeForDump("a\nb"), "dump escape newline");
        Eq("a\\rb", Jsonl.EscapeForDump("a\rb"), "dump escape cr");

        Eq("a\nb", Jsonl.UnescapeNewlines("a\\nb"), "unescape literal newline");
        Eq("a\r\nb", Jsonl.UnescapeNewlines("a\\r\\nb"), "unescape literal crlf");
        Eq("a\nb", Jsonl.UnescapeNewlines("a\nb"), "real newline unchanged");
    }

    private static void TestNormalize()
    {
        Eq("ABC", TextKey.Normalize("ＡＢＣ"), "fullwidth to halfwidth");
        Eq("ab", TextKey.Normalize("a b"), "strip space");
        Eq("ab", TextKey.Normalize("a\u3000b"), "strip ideographic space");
        Eq("料理素材&レシピ", TextKey.Normalize("料理素材＆レシピ"), "variant normalize");

        Check(TextKey.ContainsNonAscii("あ"), "non ascii kana");
        Check(TextKey.ContainsNonAscii("你"), "non ascii han");
        Check(!TextKey.ContainsNonAscii("abc"), "ascii only");

        Check(TextKey.IsPrefix("你好", "你好世界"), "prefix true");
        Check(TextKey.IsPrefix("你好世界", "你好世界"), "prefix equal allowed");
        Check(!TextKey.IsPrefix("世界", "你好世界"), "prefix false");
        Check(!TextKey.IsPrefix("", "你好世界"), "empty prefix false");
    }

    private static void TestCatalog()
    {
        string dir = TempDir();
        Directory.CreateDirectory(Path.Combine(dir, "sub"));

        File.WriteAllLines(Path.Combine(dir, "01-ui.jsonl"), new[]
        {
            "{\"original\":\"閉じる\",\"text\":\"关闭\"}",
            "{\"original\":\"料理素材＆レシピ\",\"text\":\"料理素材＆配方\"}",
            "{\"original\":\"長い行\",\"text\":\"长句\"}",
            "",
            "# comment",
            "{\"original\":\"壊れた\",\"text\":\"坏\"",
        }, new UTF8Encoding(false));

        File.WriteAllLines(Path.Combine(dir, "sub", "02-script.jsonl"), new[]
        {
            "{\"original\":\"長い行\",\"text\":\"长句二\"}",
            "{\"original\":\"余白\",\"text\":\"留白\"}",
            "{\"original\":\"" + new string('あ', 29) + "！\",\"text\":\"长键\"}",
            "{\"original\":\"甲\\\\n乙\",\"text\":\"第一\\\\n第二\"}",
        }, new UTF8Encoding(false));

        var catalog = new TranslationCatalog();
        string error = catalog.Load(dir, null);

        Check(error == null, "load no error");
        Eq("2", catalog.FileCount.ToString(), "file count");
        Eq("1", catalog.MalformedLines.ToString(), "malformed count");
        Eq("1", catalog.DuplicateConflicts.ToString(), "duplicate conflict count");

        string translated;
        Check(catalog.TryTranslate("閉じる", out translated), "exact hit");
        Eq("关闭", translated, "exact value");

        Check(catalog.TryTranslate("料理素材&レシピ", out translated), "normalized hit");
        Eq("料理素材＆配方", translated, "normalized value");

        Check(catalog.TryTranslate("  余白  ", out translated), "padding hit");
        Eq("  留白  ", translated, "padding preserved");

        Check(catalog.TryTranslate("甲\n乙", out translated), "literal newline key still matches");
        Eq("第一\n第二", translated, "literal newline value unescaped");

        Check(!catalog.TryTranslate("存在しない", out translated), "miss");
        Eq("存在しない", translated, "miss returns source");

        Check(catalog.ContainsValue("关闭"), "value set hit");
        Check(catalog.ContainsValue(" 关闭 "), "value set trims");
        Check(!catalog.ContainsValue("不存在"), "value set miss");

        // 长键（>24）不进归一化索引：全半角变体不应命中
        Check(!catalog.TryTranslate(new string('あ', 29) + "!", out translated), "long key not normalized");

        // 角色名已替换：把 [HF] 当通配符匹配
        string tplDir = TempDir();
        Directory.CreateDirectory(tplDir);
        File.WriteAllLines(Path.Combine(tplDir, "03-tagged.jsonl"), new[]
        {
            "{\"original\":\"[HF]は挑むような眼差しを向けていた。\",\"text\":\"[HF]投来挑战的目光。\"}",
            "{\"original\":\"早朝の入り江で、[HF]は海を眺めていた。\",\"text\":\"清晨的海湾，[HF]望着大海。\"}",
            "{\"original\":\"[HF]と[HF]の二人\",\"text\":\"[HF]与[HF]两人\"}",
        }, new UTF8Encoding(false));

        var tpl = new TranslationCatalog();
        tpl.Load(tplDir, null);

        Check(tpl.TryTranslate("心は挑むような眼差しを向けていた。", out translated), "name template hit (prefix slot)");
        Eq("心投来挑战的目光。", translated, "name template value (prefix slot)");

        Check(tpl.TryTranslate("早朝の入り江で、心は海を眺めていた。", out translated), "name template hit (suffix slot)");
        Eq("清晨的海湾，心望着大海。", translated, "name template value (suffix slot)");

        Check(!tpl.TryTranslate("全く別の文章です。", out translated), "name template miss");

        // 含两个占位符的键不建模板，避免张冠李戴
        Check(!tpl.TryTranslate("心と心の二人", out translated), "two-placeholder key not templated");

        tpl.Clear();
        Directory.Delete(tplDir, true);

        catalog.Clear();
        Eq("0", catalog.KeyCount.ToString(), "clear");
        Directory.Delete(dir, true);
    }

    private static void TestDumpSink()
    {
        string dir = TempDir();
        var sink = new DumpSink();
        sink.Configure(dir, true, true, true);

        sink.BeginLine("你好，世界。");
        sink.MaybeDump("你", false);              // 前缀帧，应抑制
        sink.MaybeDump("你好，世", false);         // 前缀帧，应抑制
        sink.MaybeDump("別の文", false);           // 非前缀，应写入
        sink.MaybeDump("別の文", false);           // 重复，不重复写
        sink.MaybeDump("known", true);            // 已知译文，不写
        sink.MaybeDump("ascii-only", false);      // 非 CJK，不写

        Eq("2", sink.SuppressedCount.ToString(), "suppressed frames");
        Eq("1", sink.DumpedCount.ToString(), "dumped unique");
        Eq("1", sink.DumpUntranslated ? "1" : "0", "dump enabled");

        sink.LogReplacement("閉じる", "关闭");
        sink.LogReplacement("閉じる", "关闭");
        Eq("1", sink.ReplacedCount.ToString(), "replaced unique");

        sink.Shutdown();

        string untranslated = Path.Combine(dir, "dump", "untranslated.txt");
        Check(File.Exists(untranslated), "untranslated exists");
        string[] lines = File.ReadAllLines(untranslated, Encoding.UTF8);
        Eq("1", lines.Length.ToString(), "untranslated line count");
        Eq("別の文", lines[0], "untranslated content");

        string replaced = Path.Combine(dir, "dump", "replaced.txt");
        Check(File.Exists(replaced), "replaced exists");
        Check(File.ReadAllText(replaced, Encoding.UTF8).Contains("=>"), "replaced arrow");

        Directory.Delete(dir, true);
    }

    private static void TestDiagnostics()
    {
        string dir = TempDir();
        var catalog = new TranslationCatalog();
        var diagnostics = new Diagnostics();
        diagnostics.Lookups = 10;
        diagnostics.UiHits = 3;
        diagnostics.KagLines = 2;

        diagnostics.WriteJson(dir, catalog, "2.0.0", true);
        string path = Path.Combine(dir, "dump", "stats.json");
        Check(File.Exists(path), "stats exists");
        string json = File.ReadAllText(path, Encoding.UTF8);
        Check(json.Contains("\"version\":\"2.0.0\""), "stats version");
        Check(json.Contains("\"kagHits\":\"2\""), "stats kag hits");
        Check(json.TrimEnd().EndsWith("}"), "stats closes");

        Directory.Delete(dir, true);
    }
}


