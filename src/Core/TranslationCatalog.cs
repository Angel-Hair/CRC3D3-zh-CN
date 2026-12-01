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

            return false;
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
