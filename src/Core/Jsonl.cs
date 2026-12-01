using System;
using System.Text;

namespace Crc3d3.Zh.Core
{
    /// <summary>
    /// 译文表的极简 JSONL 读写。只处理本项目的固定格式：
    ///   {"original":"...","text":"..."}
    /// 不引入 Newtonsoft，避免额外依赖。
    /// </summary>
    internal static class Jsonl
    {
        public static bool TryParse(string line, out string original, out string text)
        {
            original = null;
            text = null;
            if (string.IsNullOrEmpty(line)) return false;
            // 本项目每行都是一条完整对象；缺右括号的残行直接判坏
            string body = line.TrimEnd();
            if (body.Length == 0 || body[body.Length - 1] != '}') return false;
            return TryGetString(line, "original", out original)
                && TryGetString(line, "text", out text);
        }

        public static bool TryGetString(string line, string key, out string value)
        {
            value = null;
            int k = line.IndexOf("\"" + key + "\"", StringComparison.Ordinal);
            if (k < 0) return false;
            int i = line.IndexOf(':', k + key.Length + 2);
            if (i < 0) return false;
            i++;
            while (i < line.Length && char.IsWhiteSpace(line[i])) i++;
            if (i >= line.Length || line[i] != '"') return false;
            i++;

            var sb = new StringBuilder();
            while (i < line.Length)
            {
                char c = line[i++];
                if (c == '\\' && i < line.Length)
                {
                    char e = line[i++];
                    switch (e)
                    {
                        case 'n': sb.Append('\n'); break;
                        case 'r': sb.Append('\r'); break;
                        case 't': sb.Append('\t'); break;
                        case 'b': sb.Append('\b'); break;
                        case 'f': sb.Append('\f'); break;
                        case '"': sb.Append('"'); break;
                        case '\\': sb.Append('\\'); break;
                        case '/': sb.Append('/'); break;
                        case 'u':
                            if (i + 4 <= line.Length)
                            {
                                int code;
                                if (int.TryParse(line.Substring(i, 4),
                                        System.Globalization.NumberStyles.HexNumber, null, out code))
                                    sb.Append((char)code);
                                i += 4;
                            }
                            break;
                        default: sb.Append(e); break;
                    }
                }
                else if (c == '"') break;
                else sb.Append(c);
            }
            value = sb.ToString();
            return true;
        }

        /// <summary>dump 文件用：换行转义成字面 \n，与既有 dump 格式保持一致。</summary>
        public static string EscapeForDump(string s)
        {
            if (s == null) return string.Empty;
            return s.Replace("\r", "\\r").Replace("\n", "\\n");
        }

        /// <summary>
        /// 把从 dump 抄进译文表的字面量 \n / \r 还原成真实换行。
        /// 游戏里多行 UI 传进来的是真实换行，键里躺着的却是两个字符，会永远匹配不上。
        /// </summary>
        public static string UnescapeNewlines(string s)
        {
            if (string.IsNullOrEmpty(s)) return s;
            if (s.IndexOf("\\n", StringComparison.Ordinal) < 0
                && s.IndexOf("\\r", StringComparison.Ordinal) < 0) return s;
            return s.Replace("\\r\\n", "\r\n").Replace("\\n", "\n").Replace("\\r", "\r");
        }
    }
}
