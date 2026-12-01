using System;
using System.Text;

namespace Crc3d3.Zh.Core
{
    /// <summary>与文本键相关的纯函数。</summary>
    internal static class TextKey
    {
        /// <summary>只有短键才建立归一化索引，避免 5 万条长对白互相覆盖。</summary>
        public const int MaxNormalizedKeyLength = 24;

        /// <summary>全角 ASCII → 半角，去掉所有空格（含全角空格）。</summary>
        public static string Normalize(string s)
        {
            if (string.IsNullOrEmpty(s)) return string.Empty;
            var sb = new StringBuilder(s.Length);
            for (int i = 0; i < s.Length; i++)
            {
                char c = s[i];
                if (c >= '\uFF01' && c <= '\uFF5E') c = (char)(c - 0xFEE0);
                else if (c == '\u3000' || c == ' ' || c == '\t') continue;
                sb.Append(c);
            }
            return sb.ToString();
        }

        public static bool ContainsNonAscii(string s)
        {
            if (string.IsNullOrEmpty(s)) return false;
            for (int i = 0; i < s.Length; i++)
                if (s[i] > 127) return true;
            return false;
        }

        /// <summary>prefix 是 full 的严格/非严格前缀（按 UTF-16 码元比较，与 TMP 截取方式一致）。</summary>
        public static bool IsPrefix(string prefix, string full)
        {
            if (string.IsNullOrEmpty(prefix) || string.IsNullOrEmpty(full)) return false;
            return full.Length >= prefix.Length
                && full.StartsWith(prefix, StringComparison.Ordinal);
        }
    }
}
