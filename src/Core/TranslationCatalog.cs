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
        /// 含一个角色名占位符的译文，按"键的最后 4 个字符"建索引。
        ///
        /// 游戏会把 `[HF]` 提前换成人名，之后才把文本交给 TMP，于是
        /// `[HF]は挑むような…` 这样的键永远匹配不上 `心は挑むような…`。
        /// 数量统计、恋爱场景旁白、选项都可能走这类路径，逐个找钩子不现实，
        /// 直接把占位符当通配符匹配更省事。
        /// </summary>
        private readonly Dictionary<string, List<NameTemplate>> _templates =
            new Dictionary<string, List<NameTemplate>>(StringComparer.Ordinal);

        private sealed class NameTemplate
        {
            public string Prefix;
            public string Suffix;
            public string Translation;
            public string Token;
        }

        public int KeyCount { get { return _exact.Count; } }
        public int FileCount { get { return _files.Count; } }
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
            _templates.Clear();
            _files.Clear();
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

        /// <summary>含且仅含一个角色名占位符的键，建成通配符模板。</summary>
        private void AddNameTemplate(string src, string dst)
        {
            int first = IndexOfToken(src, 0);
            if (first < 0) return;
            int tokenLen = TokenLength(src, first);
            if (IndexOfToken(src, first + tokenLen) >= 0) return;   // 多个占位符，留给精确匹配

            string token = src.Substring(first, tokenLen);
            string prefix = src.Substring(0, first);
            string suffix = src.Substring(first + tokenLen);
            if (suffix.Length < 4) return;                          // 索引需要末 4 字符

            var item = new NameTemplate
            {
                Prefix = prefix,
                Suffix = suffix,
                Translation = dst,
                Token = token
            };
            string bucket = suffix.Substring(suffix.Length - 4);
            List<NameTemplate> list;
            if (!_templates.TryGetValue(bucket, out list))
            {
                list = new List<NameTemplate>();
                _templates[bucket] = list;
            }
            list.Add(item);
        }

        private bool TryTranslateNameTemplate(string source, out string translated)
        {
            translated = source;
            if (source.Length < 8 || _templates.Count == 0) return false;

            List<NameTemplate> list;
            if (!_templates.TryGetValue(source.Substring(source.Length - 4), out list)) return false;

            for (int i = 0; i < list.Count; i++)
            {
                var t = list[i];
                if (source.Length <= t.Prefix.Length + t.Suffix.Length) continue;
                if (source.Length > t.Prefix.Length + t.Suffix.Length + 40) continue;   // 人名不会太长
                if (!source.StartsWith(t.Prefix, StringComparison.Ordinal)) continue;
                if (!source.EndsWith(t.Suffix, StringComparison.Ordinal)) continue;

                string name = source.Substring(
                    t.Prefix.Length, source.Length - t.Prefix.Length - t.Suffix.Length);
                if (name.Length == 0) continue;

                translated = t.Translation.Replace(t.Token, name);
                return true;
            }
            return false;
        }

        private static int IndexOfToken(string s, int from)
        {
            for (int i = from; i + 3 < s.Length; i++)
            {
                if (s[i] != '[') continue;
                if (s[i + 1] == 'H' && s[i + 2] == 'F')
                {
                    int j = i + 3;
                    while (j < s.Length && s[j] >= '0' && s[j] <= '9') j++;
                    if (j < s.Length && s[j] == ']') return i;
                }
            }
            return -1;
        }

        private static int TokenLength(string s, int start)
        {
            int j = start + 3;
            while (j < s.Length && s[j] >= '0' && s[j] <= '9') j++;
            return j + 1 - start;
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
