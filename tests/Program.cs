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
        TestMemo();
        TestNameTemplateGeneral();
        TestSnsText();
        TestTemplatePrefix();
        TestDumpSink();
        TestDiagnostics();
        TestSpriteNames();

        Console.WriteLine();
        Console.WriteLine("passed " + _passed + ", failed " + _failed);
        Environment.Exit(_failed == 0 ? 0 : 1);
    }

    /// <summary>
    /// 人名占位符模板的泛化：句末占位符、多占位符、[SF]、[HF1]。
    /// 这几类以前全部匹配不上，实机表现为"说话人是中文、对白是日文"。
    /// </summary>
    private static void TestNameTemplateGeneral()
    {
        string dir = TempDir();
        File.WriteAllLines(Path.Combine(dir, "10-names.jsonl"), new[]
        {
            "{\"original\":\"まだまだ半人前のメイド、[HF]。\",\"text\":\"还是个半吊子女仆的[HF]。\"}",
            "{\"original\":\"手強いな、[HF]は。\",\"text\":\"[HF]真是难对付啊。\"}",
            "{\"original\":\"[HF]と話し、[HF]の事を知る事ができた。\",\"text\":\"我和[HF]说了话，也了解了[HF]的事。\"}",
            "{\"original\":\"こんにちは、[SF]様ですね？\",\"text\":\"您好，是[SF]大人吧？\"}",
            "{\"original\":\"ああ、頼むよ。それにしても、[HF]は[HF1]のことをよく見てるようだね。\",\"text\":\"啊，拜托了。话说回来，[HF]好像很照顾[HF1]呢。\"}",
            "{\"original\":\"[HL]さんは[HF]の上司だ。\",\"text\":\"[HL]小姐是[HF]的上司。\"}",
            "{\"original\":\"[HLF]がこちらを見ている。\",\"text\":\"[HLF]正看着这边。\"}",
            "{\"original\":\"おかえりなさい、[HN]。\",\"text\":\"欢迎回来，[HN]。\"}",
        }, new UTF8Encoding(false));

        var tpl = new TranslationCatalog();
        Check(tpl.Load(dir, null) == null, "names: load ok");

        string t;
        Check(tpl.TryTranslate("まだまだ半人前のメイド、音々。", out t), "names: placeholder at end");
        Eq("还是个半吊子女仆的音々。", t, "names: value at end");

        Check(tpl.TryTranslate("手強いな、心は。", out t), "names: short suffix (は。)");
        Eq("心真是难对付啊。", t, "names: value short suffix");

        Check(tpl.TryTranslate("乃亜と話し、乃亜の事を知る事ができた。", out t), "names: two placeholders");
        Eq("我和乃亜说了话，也了解了乃亜的事。", t, "names: value two placeholders");

        Check(tpl.TryTranslate("こんにちは、無常様ですね？", out t), "names: [SF] token");
        Eq("您好，是無常大人吧？", t, "names: value [SF]");

        Check(tpl.TryTranslate("ああ、頼むよ。それにしても、心は音々のことをよく見てるようだね。", out t),
            "names: [HF] + [HF1] mixed");
        Eq("啊，拜托了。话说回来，心好像很照顾音々呢。", t, "names: value mixed tokens");

        // 引擎另外三种：姓 / 全名（带空格）/ 昵称。本作剧本没用到，纯兼容
        Check(tpl.TryTranslate("田中さんは心の上司だ。", out t), "names: [HL] surname");
        Eq("田中小姐是心的上司。", t, "names: value [HL]");

        Check(tpl.TryTranslate("田中 心がこちらを見ている。", out t), "names: [HLF] full name with space");
        Eq("田中 心正看着这边。", t, "names: value [HLF]");

        Check(tpl.TryTranslate("おかえりなさい、にゃん。", out t), "names: [HN] nickname");
        Eq("欢迎回来，にゃん。", t, "names: value [HN]");

        // 反例：结尾对不上、人名过长
        Check(!tpl.TryTranslate("手強いな、心は", out t), "names: missing trailing 。 must miss");
        Check(!tpl.TryTranslate("まだまだ半人前のメイド、" + new string('あ', 30) + "。", out t),
            "names: overlong name must miss");

        Check(tpl.TemplateHits > 0, "names: template hit counter");
        tpl.Clear();
        Directory.Delete(dir, true);
    }

    /// <summary>
    /// SNS 折行前匹配：正文精确命中，以及两类运行时拼接文案的模板填充。
    /// 游戏会把正文按 20 字折行，所以带换行的运行期键不能走这里。
    /// </summary>
    private static void TestSnsText()
    {
        string dir = TempDir();
        File.WriteAllLines(Path.Combine(dir, "90-sns.jsonl"), new[]
        {
            "{\"original\":\"ビーチでくつろぎ中の一枚。波の音聞いてると時間の感覚なくなる。\",\"text\":\"在海滩休息中的一张。听着海浪声就失去了时间感。\"}",
            "{\"original\":\"{0}が投稿しました。\",\"text\":\"{0}发布了动态。\"}",
            "{\"original\":\"「{0}」を入手しました\",\"text\":\"已获得话题「{0}」。\"}",
            "{\"original\":\"甘いもの\",\"text\":\"甜食\"}",
            "{\"original\":\"しゅじんこうくんが投稿しました。\",\"text\":\"主人公君发布了动态。\"}",
        }, new UTF8Encoding(false));

        var catalog = new TranslationCatalog();
        Check(catalog.Load(dir, null) == null, "sns: load ok");

        string t;
        const string body = "ビーチでくつろぎ中の一枚。波の音聞いてると時間の感覚なくなる。";
        Check(SnsText.TryTranslate(catalog, body, out t), "sns: body exact hit");
        Eq("在海滩休息中的一张。听着海浪声就失去了时间感。", t, "sns: body value");

        Check(SnsText.TryTranslate(catalog, "老公が投稿しました。", out t), "sns: post notification");
        Eq("老公发布了动态。", t, "sns: post notification value");

        Check(SnsText.TryTranslate(catalog, "しゅじんこうくんが投稿しました。", out t),
            "sns: exact notification wins");
        Eq("主人公君发布了动态。", t, "sns: exact notification value");

        Check(SnsText.TryTranslate(catalog, "「甘いもの」を入手しました", out t), "sns: topic notification");
        Eq("已获得话题「甜食」。", t, "sns: topic notification value");

        Check(SnsText.TryTranslate(catalog, "「知らない話題」を入手しました", out t),
            "sns: topic title fallback");
        Eq("已获得话题「知らない話題」。", t, "sns: topic title kept");

        const string wrapped = "ビーチでくつろぎ中の一枚。波の音聞いてる\nと時間の感覚なくなる。";
        Check(!SnsText.TryTranslate(catalog, wrapped, out t), "sns: wrapped key must not match");
        Eq(wrapped, t, "sns: wrapped key unchanged");

        Check(!SnsText.TryTranslate(catalog, "知らない", out t), "sns: miss");
        Eq("知らない", t, "sns: miss unchanged");

        catalog.Clear();
        Directory.Delete(dir, true);
    }

    /// <summary>dump 的逐字帧抑制：译文带占位符时要当通配符比前缀。</summary>
    private static void TestTemplatePrefix()
    {
        const string tpl = "[HF]は挑むような眼差しを向けていた。";

        // 只有「人名」时无法确认边界，保守不抑制（最多漏一帧单字，不会掩盖真实缺口）
        Check(!TextKey.IsTemplatePrefix("心", tpl), "tpl-prefix: bare name not confirmed");
        Check(TextKey.IsTemplatePrefix("心は", tpl), "tpl-prefix: name + literal");
        Check(TextKey.IsTemplatePrefix("心は挑", tpl), "tpl-prefix: mid literal");
        Check(TextKey.IsTemplatePrefix("名前は挑む", tpl), "tpl-prefix: multi-char name");
        Check(!TextKey.IsTemplatePrefix("心が", tpl), "tpl-prefix: wrong literal");
        Check(!TextKey.IsTemplatePrefix("心は挑むような眼差しを向けていた。余計", tpl),
            "tpl-prefix: longer than template");
        Check(TextKey.IsTemplatePrefix("心展開", "心展開"), "tpl-prefix: no placeholder falls back");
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

        // 含两个占位符的键现在也建模板：旧实现整条跳过，`[HF]と話し、[HF]の…` 永远不翻
        Check(tpl.TryTranslate("心と心の二人", out translated), "two-placeholder key templated");
        Eq("心与心两人", translated, "two-placeholder value");

        tpl.Clear();
        Directory.Delete(tplDir, true);

        catalog.Clear();
        Eq("0", catalog.KeyCount.ToString(), "clear");
        Directory.Delete(dir, true);
    }

    /// <summary>
    /// 查找结果缓存：命中与未命中都缓存，Clear 后必须失效。
    /// 周期补扫靠它把"稳态零分配"做实，缓存语义错了会直接导致漏翻。
    /// </summary>
    private static void TestMemo()
    {
        string dir = TempDir();
        File.WriteAllLines(Path.Combine(dir, "01-ui.jsonl"), new[]
        {
            "{\"original\":\"閉じる\",\"text\":\"关闭\"}",
            "{\"original\":\"[HF]は笑った。\",\"text\":\"[HF]笑了。\"}",
        }, new UTF8Encoding(false));

        var catalog = new TranslationCatalog();
        catalog.Load(dir, null);

        string translated;
        Check(catalog.TryTranslate("閉じる", out translated), "memo first hit");
        Eq("关闭", translated, "memo first value");
        Check(catalog.TryTranslate("閉じる", out translated), "memo second hit");
        Eq("关闭", translated, "memo second value");
        Check(catalog.MemoHits >= 1, "memo hit counted");

        // 未命中也要缓存，且返回值仍是原文
        Check(!catalog.TryTranslate("存在しない。", out translated), "memo miss first");
        Eq("存在しない。", translated, "memo miss returns source");
        Check(!catalog.TryTranslate("存在しない。", out translated), "memo miss second");
        Eq("存在しない。", translated, "memo miss second returns source");

        // 人名模板路径同样走缓存
        Check(catalog.TryTranslate("心は笑った。", out translated), "memo template hit");
        Eq("心笑了。", translated, "memo template value");
        Check(catalog.TryTranslate("心は笑った。", out translated), "memo template cached");
        Eq("心笑了。", translated, "memo template cached value");

        catalog.Clear();
        Check(!catalog.TryTranslate("閉じる", out translated), "memo cleared");
        Eq("0", catalog.MemoHits.ToString(), "memo counter reset");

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

        sink.EndLine();
        sink.MaybeDump("你", false);              // 窗口已关闭，同样的前缀现在应写入
        Eq("2", sink.SuppressedCount.ToString(), "suppressed frames after EndLine");
        Eq("2", sink.DumpedCount.ToString(), "dumped after EndLine");

        sink.LogReplacement("閉じる", "关闭");
        sink.LogReplacement("閉じる", "关闭");
        Eq("1", sink.ReplacedCount.ToString(), "replaced unique");

        sink.Shutdown();

        string untranslated = Path.Combine(dir, "dump", "untranslated.txt");
        Check(File.Exists(untranslated), "untranslated exists");
        string[] lines = File.ReadAllLines(untranslated, Encoding.UTF8);
        Eq("2", lines.Length.ToString(), "untranslated line count");
        Eq("別の文", lines[0], "untranslated content");
        Eq("你", lines[1], "untranslated after EndLine");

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
        diagnostics.SnsHits = 4;
        diagnostics.KagLines = 2;
        diagnostics.SpriteHits = 7;
        diagnostics.SpriteSweepMsMax = 1.5f;

        diagnostics.WriteJson(dir, catalog, "2.0.0", true);
        string path = Path.Combine(dir, "dump", "stats.json");
        Check(File.Exists(path), "stats exists");
        string json = File.ReadAllText(path, Encoding.UTF8);
        Check(json.Contains("\"version\":\"2.0.0\""), "stats version");
        Check(json.Contains("\"kagHits\":\"2\""), "stats kag hits");
        Check(json.Contains("\"snsHits\":\"4\""), "stats sns hits");
        Check(!json.Contains("\"replacements\""), "stats has no dead replacements key");
        Check(json.Contains("\"spriteHits\":\"7\""), "stats sprite hits");
        Check(json.Contains("\"spriteSweepMsMax\":\"1.5\""), "stats sprite sweep");
        Check(json.TrimEnd().EndsWith("}"), "stats closes");

        Directory.Delete(dir, true);
    }

    /// <summary>贴图文件名解析：空格、gacha 改名、导出清单的 _编号 重复项。</summary>
    private static void TestSpriteNames()
    {
        Eq("sns_button_check_1", SpriteNames.Normalize("sns_button_check 1"), "sprite space to underscore");
        Eq("plain", SpriteNames.Normalize("  plain  "), "sprite trim");

        Eq("photo_data_title_load", SpriteNames.StripIndexSuffix("photo_data_title_load_9219"),
            "sprite strip suffix");
        Eq("abc", SpriteNames.StripIndexSuffix("abc"), "sprite no suffix");
        Eq("a_12b", SpriteNames.StripIndexSuffix("a_12b"), "sprite suffix not at end");

        Eq("capsuletoy_button_back", SpriteNames.ToggleAlias("gacha_button_back"), "alias gacha to capsule");
        Eq("gacha_button_back", SpriteNames.ToggleAlias("capsuletoy_button_back"), "alias capsule to gacha");
        Check(SpriteNames.ToggleAlias("nw_ok") == null, "alias none");

        var files = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            { "nw_ok", "nw_ok.png" },
            { "sns_button_check_1", "sns_button_check_1.png" },
            { "capsuletoy_button_prize", "capsuletoy_button_prize.png" },
            { "photo_data_title_load", "photo_data_title_load.png" },
        };

        string file;
        Check(SpriteNames.TryResolve(files, "nw_ok", out file), "resolve exact");
        Eq("nw_ok.png", file, "resolve exact value");
        Check(SpriteNames.TryResolve(files, "sns_button_check 1", out file), "resolve space name");
        Check(SpriteNames.TryResolve(files, "gacha_button_prize", out file), "resolve renamed sprite");
        Eq("capsuletoy_button_prize.png", file, "resolve renamed value");
        Check(SpriteNames.TryResolve(files, "photo_data_title_load_9219", out file),
            "resolve indexed sprite");
        Check(!SpriteNames.TryResolve(files, "missing", out file), "resolve miss");
        Check(!SpriteNames.TryResolve(null, "nw_ok", out file), "resolve null files");
    }
}
