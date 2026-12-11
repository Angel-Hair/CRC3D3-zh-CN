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

        /// <summary>占位符展开后允许的人名长度上限。</summary>
        private const int MaxNameChars = 24;

        /// <summary>
        /// prefix 是否是"template 展开后字符串"的前缀，把 `[HF]`/`[HF1]`/`[SF]` 当通配符。
        ///
        /// 打字机发出的帧是**人名已替换**的（`心は`、`心は挑`），而 DumpSink 里存的
        /// 译文仍带 `[HF]`（`[HF]は挑むような…`），普通 IsPrefix 永远不成立，
        /// 于是每行旁白都往 dump 里漏几十条中文前缀帧。
        /// </summary>
        public static bool IsTemplatePrefix(string prefix, string template)
        {
            if (string.IsNullOrEmpty(prefix) || string.IsNullOrEmpty(template)) return false;
            if (template.IndexOf('[') < 0) return IsPrefix(prefix, template);
            return MatchTemplatePrefix(prefix, 0, template, 0, 0, false);
        }

        /// <summary>
        /// 逐段比对。`confirmed` 表示"上一个占位符之后已经比对掉至少一个字面字符"——
        /// 只有确认过字面段才算命中，否则模板以占位符开头时任何短前缀都会被误当成合法人名。
        /// </summary>
        private static bool MatchTemplatePrefix(
            string prefix, int pp, string tpl, int tp, int depth, bool confirmed)
        {
            if (depth > 8) return false;

            while (true)
            {
                if (pp >= prefix.Length) return confirmed;
                if (tp >= tpl.Length) return false;

                int tokenLen = TokenLengthAt(tpl, tp);
                if (tokenLen > 0)
                {
                    tp += tokenLen;
                    int max = Math.Min(MaxNameChars, prefix.Length - pp);
                    for (int k = 1; k <= max; k++)
                    {
                        if (!IsNameChunk(prefix, pp, k)) continue;
                        if (MatchTemplatePrefix(prefix, pp + k, tpl, tp, depth + 1, false)) return true;
                    }
                    return false;
                }

                if (tpl[tp] != prefix[pp]) return false;
                tp++;
                pp++;
                confirmed = true;
            }
        }

        /// <summary>截出来的人名片段像不像人名：不含句读、括号、空白。</summary>
        private static bool IsNameChunk(string s, int start, int len)
        {
            for (int i = start; i < start + len; i++)
            {
                char c = s[i];
                if (c == '[' || c == ']') return false;
                if (c == '。' || c == '、' || c == '，' || c == '．') return false;
                if (c == '！' || c == '？' || c == '!' || c == '?') return false;
                if (c == '…' || c == '‥' || c == '「' || c == '」' || c == '『' || c == '』') return false;
                if (c == '（' || c == '）' || c == '(' || c == ')' || c == '・' || c == '／' || c == '/')
                    return false;
                if (c == ' ' || c == '\u3000' || c == '\t' || c == '\n' || c == '\r') return false;
            }
            return true;
        }

        /// <summary>引擎支持的名字占位符，见 TranslationCatalog.TokenLengthAt 的说明。</summary>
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
    }
}
