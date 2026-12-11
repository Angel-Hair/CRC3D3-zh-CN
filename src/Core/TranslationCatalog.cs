using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace Crc3d3.Zh.Core
{
    /// <summary>
    /// 译文目录：加载 translations/**/*.jsonl，提供精确匹配、短键归一化匹配、值集合。
    /// 纯逻辑，不依赖 Unity，便于单元测试。
    /// </summary>
    internal sealed class TranslationCatalog
    {
        private readonly Dictionary<string, string> _exact =
            new Dictionary<string, string>(StringComparer.Ordinal);

        private readonly Dictionary<string, string> _normalized =
            new Dictionary<string, string>(StringComparer.Ordinal);

        private readonly HashSet<string> _values =
            new HashSet<string>(StringComparer.Ordinal);

        private readonly List<string> _files = new List<string>();

        /// <summary>
        /// 查找结果缓存：源串 → 译文，null 表示"确实没有译文"。
        ///
        /// 译文目录在运行期不可变，所以同一个源串的结果是确定的，缓存语义等价。
        /// 周期性补扫会对同一批文本反复查表，未命中路径原本每次要做 2 次 Substring
        /// 和一次 StringBuilder 归一化，一秒扫一次就会持续制造垃圾、把 Boehm GC
        /// 的整堆扫描拽进帧里。缓存命中后稳态扫描不再产生新分配。
        /// </summary>
        private readonly Dictionary<string, string> _memo =
            new Dictionary<string, string>(StringComparer.Ordinal);

        private const int MemoLimit = 50000;

        /// <summary>缓存命中次数（含"确认没有译文"的命中），排障用。</summary>
        public long MemoHits { get; private set; }

        /// <summary>
        /// 含角色名占位符的译文，按"字面段"拆开建模板。
        ///
        /// 游戏会把 `[HF]` / `[HF1]` / `[SF]` 在文本交到我们手里**之前**就换成人名，
        /// 于是 `[HF]は挑むような…` 这样的键永远匹配不上 `心は挑むような…`。
        /// 早期实现只支持"单个 [HF] 且后缀 ≥4 字符"，实测有 744 条译文因此完全失效
        /// （`……[HF]。`、`[HF]と話し、[HF]の…`、`[SF]様ですね？` 全在里面）。
        ///
        /// 现在：token 家族（HF/SF + 可选编号）、任意个占位符、任意长度的字面段都支持。
        /// 索引按首段前 4 字符建（首段短则退到末段后 4 字符），实测最大桶 237/114。
        /// </summary>
        private readonly Dictionary<string, List<NameTemplate>> _tplByHead =
            new Dictionary<string, List<NameTemplate>>(StringComparer.Ordinal);

        private readonly Dictionary<string, List<NameTemplate>> _tplByTail =
            new Dictionary<string, List<NameTemplate>>(StringComparer.Ordinal);

        /// <summary>首尾字面段都短于索引宽度的模板（实测个位数），线性兜底。</summary>
        private readonly List<NameTemplate> _tplRare = new List<NameTemplate>();

        private const int IndexChars = 4;
        private const int MinNameLength = 1;
        private const int MaxNameLength = 16;

        private sealed class NameTemplate
        {
            public string[] Segments;   // 占位符切开的字面段，数量 = 占位符数 + 1
            public string[] Tokens;     // 原键里的占位符，按出现顺序
            public string Translation;
            public int LiteralLength;   // 字面段总长，用于"越具体越优先"
            public int MinLength;       // 字面段总长 + 占位符数（人名至少 1 字）
        }

        [ThreadStatic] private static string[] _captureBuf;
        [ThreadStatic] private static StringBuilder _matchBuilder;

        public int KeyCount { get { return _exact.Count; } }
        public int FileCount { get { return _files.Count; } }
        /// <summary>名字模板命中次数，排障用：为 0 说明占位符那条路完全没走通。</summary>
        public long TemplateHits { get; private set; }
        public int MalformedLines { get; private set; }
        public int DuplicateConflicts { get; private set; }
        public int NormalizedCollisions { get; private set; }
        public long LoadMilliseconds { get; private set; }

        public IList<string> Files { get { return _files; } }

        public void Clear()
        {
            _exact.Clear();
            _normalized.Clear();
            _values.Clear();
            _tplByHead.Clear();
            _tplByTail.Clear();
            _tplRare.Clear();
            _files.Clear();
            _memo.Clear();
            MemoHits = 0;
            TemplateHits = 0;
            MalformedLines = 0;
            DuplicateConflicts = 0;
            NormalizedCollisions = 0;
            LoadMilliseconds = 0;
        }

        /// <summary>加载目录下全部 jsonl。返回错误信息（无错误时为 null）。</summary>
        public string Load(string root, Action<string> warn)
        {
            Clear();
            if (string.IsNullOrEmpty(root)) return "译文目录为空";
            if (!Directory.Exists(root)) return "译文目录不存在: " + root;

            var files = new List<string>(Directory.GetFiles(root, "*.jsonl", SearchOption.AllDirectories));
            files.Sort(StringComparer.Ordinal);

            var started = DateTime.UtcNow;
            StringBuilder firstConflicts = null;

            foreach (var file in files)
            {
                _files.Add(file);
                string[] lines;
                try
                {
                    lines = File.ReadAllLines(file, Encoding.UTF8);
                }
                catch (Exception e)
                {
                    if (warn != null) warn("读取失败 " + file + ": " + e.Message);
                    continue;
                }

                for (int n = 0; n < lines.Length; n++)
                {
                    string raw = lines[n].Trim();
                    if (raw.Length == 0 || raw[0] == '#') continue;

                    string src, dst;
                    if (!Jsonl.TryParse(raw, out src, out dst)
                        || string.IsNullOrEmpty(src) || string.IsNullOrEmpty(dst))
                    {
                        MalformedLines++;
                        continue;
                    }

                    // 兼容历史数据：译文表里可能残留字面量 \n / \r（从 dump 抄来的）
                    src = Jsonl.UnescapeNewlines(src);
                    dst = Jsonl.UnescapeNewlines(dst);

                    string existing;
                    if (_exact.TryGetValue(src, out existing))
                    {
                        if (!string.Equals(existing, dst, StringComparison.Ordinal))
                        {
                            DuplicateConflicts++;
                            if (firstConflicts == null) firstConflicts = new StringBuilder();
                            if (firstConflicts.Length < 512)
                                firstConflicts.Append(Path.GetFileName(file)).Append(':').Append(n + 1).Append(' ');
                        }
                    }

                    _exact[src] = dst;
                    _values.Add(dst);
                    AddNameTemplate(src, dst);

                    if (src.Length <= TextKey.MaxNormalizedKeyLength)
                    {
                        string nk = TextKey.Normalize(src);
                        if (nk.Length > 0)
                        {
                            string normExisting;
                            if (_normalized.TryGetValue(nk, out normExisting)
                                && !string.Equals(TextKey.Normalize(normExisting),
                                    TextKey.Normalize(dst), StringComparison.Ordinal))
                            {
                                NormalizedCollisions++;
                            }
                            _normalized[nk] = dst;
                        }
                    }
                }
            }

            LoadMilliseconds = (long)(DateTime.UtcNow - started).TotalMilliseconds;
            SortTemplates();

            if (DuplicateConflicts > 0 && warn != null)
                warn("同键不同译 " + DuplicateConflicts + " 处，后加载覆盖先加载；示例: " + firstConflicts);
            if (NormalizedCollisions > 0 && warn != null)
                warn("短键归一化冲突 " + NormalizedCollisions + " 处（仅影响全半角/空格变体兜底）");

            return null;
        }

        public bool TryTranslate(string source, out string translated)
        {
            translated = source;
            if (string.IsNullOrEmpty(source) || _exact.Count == 0) return false;

            string cached;
            if (_memo.TryGetValue(source, out cached))
            {
                MemoHits++;
                if (cached == null) return false;
                translated = cached;
                return true;
            }

            bool hit = TryTranslateCore(source, out translated);
            if (_memo.Count >= MemoLimit) _memo.Clear();
            _memo[source] = hit ? translated : null;
            return hit;
        }

        private bool TryTranslateCore(string source, out string translated)
        {
            string hit;
            if (_exact.TryGetValue(source, out hit))
            {
                translated = hit;
                return true;
            }

            // 先尝试去掉首尾空白后的精确命中，命中则把原有空白补回去（保住排版）
            string trimmed = source.Trim();
            if (trimmed.Length > 0 && trimmed.Length != source.Length
                && _exact.TryGetValue(trimmed, out hit))
            {
                translated = RebuildWithPadding(source, hit);
                return true;
            }

            if (source.Length <= TextKey.MaxNormalizedKeyLength)
            {
                // 有首尾空白时先按去空白的形式查，命中后把空白补回去
                if (trimmed.Length > 0 && trimmed.Length != source.Length
                    && trimmed.Length <= TextKey.MaxNormalizedKeyLength)
                {
                    string tnk = TextKey.Normalize(trimmed);
                    if (tnk.Length > 0 && _normalized.TryGetValue(tnk, out hit))
                    {
                        translated = RebuildWithPadding(source, hit);
                        return true;
                    }
                }

                string nk = TextKey.Normalize(source);
                if (nk.Length > 0 && _normalized.TryGetValue(nk, out hit))
                {
                    translated = hit;
                    return true;
                }
            }

            if (TryTranslateNameTemplate(source, out translated)) return true;

            return false;
        }

        /// <summary>把含角色名占位符的键拆成模板。没有占位符的键直接返回。</summary>
        private void AddNameTemplate(string src, string dst)
        {
            List<string> segs;
            List<string> tokens;
            if (!SplitTemplate(src, out segs, out tokens)) return;

            int literal = 0;
            for (int i = 0; i < segs.Count; i++) literal += segs[i].Length;

            var item = new NameTemplate
            {
                Segments = segs.ToArray(),
                Tokens = tokens.ToArray(),
                Translation = dst,
                LiteralLength = literal,
                MinLength = literal + tokens.Count * MinNameLength
            };

            string head = item.Segments[0];
            string tail = item.Segments[item.Segments.Length - 1];
            if (head.Length >= IndexChars)
                AddTo(_tplByHead, head.Substring(0, IndexChars), item);
            else if (tail.Length >= IndexChars)
                AddTo(_tplByTail, tail.Substring(tail.Length - IndexChars), item);
            else
                _tplRare.Add(item);
        }

        private static void AddTo(Dictionary<string, List<NameTemplate>> map, string key, NameTemplate item)
        {
            List<NameTemplate> list;
            if (!map.TryGetValue(key, out list))
            {
                list = new List<NameTemplate>();
                map[key] = list;
            }
            list.Add(item);
        }

        /// <summary>越具体的模板越先试：字面段越长，误命中的概率越低。</summary>
        private void SortTemplates()
        {
            Comparison<NameTemplate> cmp = delegate (NameTemplate a, NameTemplate b)
            {
                return b.LiteralLength.CompareTo(a.LiteralLength);
            };
            foreach (var kv in _tplByHead) kv.Value.Sort(cmp);
            foreach (var kv in _tplByTail) kv.Value.Sort(cmp);
            _tplRare.Sort(cmp);
        }

        private bool TryTranslateNameTemplate(string source, out string translated)
        {
            translated = source;
            if (_tplByHead.Count == 0 && _tplByTail.Count == 0 && _tplRare.Count == 0) return false;
            if (source.Length < 3) return false;
            // 运行时字符串里不该还留着占位符；有就说明不是这条路，交给别的钩子
            if (source.IndexOf('[') >= 0) return false;

            List<NameTemplate> byHead = null;
            List<NameTemplate> byTail = null;
            if (source.Length >= IndexChars)
            {
                _tplByHead.TryGetValue(source.Substring(0, IndexChars), out byHead);
                _tplByTail.TryGetValue(source.Substring(source.Length - IndexChars), out byTail);
            }

            if (TryTemplateList(byHead, source, out translated)) { TemplateHits++; return true; }
            if (TryTemplateList(byTail, source, out translated)) { TemplateHits++; return true; }
            if (_tplRare.Count > 0 && TryTemplateList(_tplRare, source, out translated))
            {
                TemplateHits++;
                return true;
            }

            translated = source;
            return false;
        }

        private static bool TryTemplateList(List<NameTemplate> list, string source, out string translated)
        {
            translated = null;
            if (list == null || list.Count == 0) return false;
            for (int i = 0; i < list.Count; i++)
            {
                string hit;
                if (TryMatch(list[i], source, out hit))
                {
                    translated = hit;
                    return true;
                }
            }
            return false;
        }

        private static bool TryMatch(NameTemplate t, string source, out string translated)
        {
            translated = null;
            string[] segs = t.Segments;
            if (source.Length < t.MinLength) return false;
            if (!source.StartsWith(segs[0], StringComparison.Ordinal)) return false;

            int slots = segs.Length - 1;
            string[] caps = _captureBuf;
            if (caps == null || caps.Length < slots)
            {
                caps = new string[Math.Max(slots, 4)];
                _captureBuf = caps;
            }

            int pos = segs[0].Length;
            for (int i = 1; i < segs.Length - 1; i++)
            {
                int idx = source.IndexOf(segs[i], pos, StringComparison.Ordinal);
                if (idx < 0) return false;
                string cap = source.Substring(pos, idx - pos);
                if (!IsPlausibleName(cap)) return false;
                caps[i - 1] = cap;
                pos = idx + segs[i].Length;
            }

            string last = segs[segs.Length - 1];
            if (!source.EndsWith(last, StringComparison.Ordinal)) return false;
            int endStart = source.Length - last.Length;
            if (endStart < pos) return false;
            string tailCap = source.Substring(pos, endStart - pos);
            if (!IsPlausibleName(tailCap)) return false;
            caps[slots - 1] = tailCap;

            translated = Backfill(t, caps, slots);
            return translated != null;
        }

        /// <summary>
        /// 把捕获到的人名填回译文。优先按占位符身份对应（`[HF]`→`[HF]`、`[HF1]`→`[HF1]`），
        /// 对不上时退化为按出现顺序填入。
        /// </summary>
        private static string Backfill(NameTemplate t, string[] caps, int slots)
        {
            string tr = t.Translation;
            if (tr == null) return null;

            StringBuilder sb = _matchBuilder;
            if (sb == null) sb = _matchBuilder = new StringBuilder(64);
            sb.Length = 0;

            string[] tokens = t.Tokens;
            int mask = 0;
            int sequential = 0;
            int p = 0;
            while (p < tr.Length)
            {
                int len = TokenLengthAt(tr, p);
                if (len <= 0)
                {
                    sb.Append(tr[p]);
                    p++;
                    continue;
                }

                string token = tr.Substring(p, len);
                string name = null;
                if (slots <= 30)
                {
                    for (int j = 0; j < slots; j++)
                    {
                        if ((mask & (1 << j)) != 0) continue;
                        if (j < tokens.Length && string.Equals(tokens[j], token, StringComparison.Ordinal))
                        {
                            name = caps[j];
                            mask |= 1 << j;
                            break;
                        }
                    }
                }
                if (name == null && sequential < slots) name = caps[sequential];

                sb.Append(name ?? token);
                p += len;
                sequential++;
            }
            return sb.ToString();
        }

        private static bool IsPlausibleName(string s)
        {
            if (string.IsNullOrEmpty(s)) return false;
            if (s.Length < MinNameLength || s.Length > MaxNameLength) return false;
            for (int i = 0; i < s.Length; i++)
                if (s[i] == '[' || s[i] == ']') return false;
            return true;
        }

        /// <summary>把键按占位符切成字面段与占位符。没有占位符时返回 false。</summary>
        private static bool SplitTemplate(string s, out List<string> segments, out List<string> tokens)
        {
            segments = null;
            tokens = null;
            var segs = new List<string>(3);
            var toks = new List<string>(2);
            int last = 0;
            int i = 0;
            while (i < s.Length)
            {
                int len = TokenLengthAt(s, i);
                if (len > 0)
                {
                    segs.Add(s.Substring(last, i - last));
                    toks.Add(s.Substring(i, len));
                    i += len;
                    last = i;
                    continue;
                }
                i++;
            }
            if (toks.Count == 0) return false;
            segs.Add(s.Substring(last));
            segments = segs;
            tokens = toks;
            return true;
        }

        /// <summary>
        /// s[i] 起若是角色名占位符，返回其长度（含方括号），否则返回 0。
        ///
        /// 引擎（`AdvSystem.Utility.ReplaceCharaName`）实际支持 5 个：
        ///   [HF]  女仆的 callName（按 CallNameType 取 名/姓/昵称）
        ///   [HL]  女仆的姓
        ///   [HLF] 女仆全名（姓 + 空格 + 名）
        ///   [HN]  女仆昵称
        ///   [SF]  玩家的 callName（同样按 CallNameType 三选一）
        /// 每个都可带数字后缀（[HF1]、[HF6]），由爪机小游戏等入口动态生成。
        /// 本作剧本正文只用到 [HF]/[HF1]/[HF3]/[SF]，其余三个纯属兼容。
        /// </summary>
        private static readonly string[] NameTokens = { "HLF", "HF", "HL", "HN", "SF" };

        private static int TokenLengthAt(string s, int i)
        {
            if (s == null || i + 2 >= s.Length || s[i] != '[') return 0;
            for (int t = 0; t < NameTokens.Length; t++)
            {
                string tok = NameTokens[t];
                int body = i + 1 + tok.Length;
                if (body >= s.Length) continue;
                if (string.CompareOrdinal(s, i + 1, tok, 0, tok.Length) != 0) continue;
                int j = body;
                while (j < s.Length && s[j] >= '0' && s[j] <= '9') j++;
                if (j < s.Length && s[j] == ']') return j + 1 - i;
            }
            return 0;
        }

        private static string RebuildWithPadding(string source, string hit)
        {
            int lead = source.Length - source.TrimStart().Length;
            int tail = source.Length - source.TrimEnd().Length;
            return source.Substring(0, lead) + hit + source.Substring(source.Length - tail);
        }

        public bool ContainsValue(string s)
        {
            if (string.IsNullOrEmpty(s)) return false;
            if (_values.Contains(s)) return true;
            string trimmed = s.Trim();
            return trimmed.Length != s.Length && _values.Contains(trimmed);
        }
    }
}
