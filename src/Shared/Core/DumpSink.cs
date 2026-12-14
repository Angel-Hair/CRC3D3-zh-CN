using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace Crc3d3.Zh.Core
{
    /// <summary>
    /// dump 输出：未命中的原文、实际替换记录。
    /// 对话逐字显示会产生大量前缀帧；<see cref="BeginLine"/> 之后，凡是当前译文前缀的串都不写盘。
    /// </summary>
    internal sealed class DumpSink
    {
        private readonly object _lock = new object();
        private readonly HashSet<string> _dumped = new HashSet<string>(StringComparer.Ordinal);
        private readonly HashSet<string> _replacedSeen = new HashSet<string>(StringComparer.Ordinal);

        private string _dir;
        private StreamWriter _untranslated;
        private StreamWriter _replaced;
        private StreamWriter _missSites;
        private string _currentLine;
        private int _missSiteCount;
        private const int MaxMissSites = 3000;

        public bool DumpUntranslated { get; set; }
        public bool DumpReplaced { get; set; }
        public bool SuppressDialogueFrames { get; set; }
        public int DumpedCount { get; private set; }
        public int SuppressedCount { get; private set; }
        public int ReplacedCount { get; private set; }

        public void Configure(string pluginDir, bool dumpUntranslated, bool dumpReplaced, bool suppressFrames)
        {
            _dir = Path.Combine(pluginDir, "dump");
            DumpUntranslated = dumpUntranslated;
            DumpReplaced = dumpReplaced;
            SuppressDialogueFrames = suppressFrames;
        }

        /// <summary>由对白入口调用：当前行已有译文，逐字帧不再 dump。</summary>
        public void BeginLine(string translated)
        {
            if (!SuppressDialogueFrames) return;
            _currentLine = translated;
        }

        /// <summary>新的一行开始或动画结束时调用，结束上一行的逐字帧抑制窗口。</summary>
        public void EndLine()
        {
            _currentLine = null;
        }

        public void MaybeDump(string source, bool knownValue)
        {
            if (!DumpUntranslated || string.IsNullOrEmpty(source)) return;
            if (!TextKey.ContainsNonAscii(source)) return;
            if (knownValue) return;

            // 逐字帧抑制：译文里带 `[HF]` 时，运行时发出的是"人名已替换"的前缀，
            // 普通前缀比较对不上，必须按模板（占位符当通配符）比。
            if (SuppressDialogueFrames && _currentLine != null
                && (TextKey.IsPrefix(source, _currentLine)
                    || TextKey.IsTemplatePrefix(source, _currentLine)))
            {
                SuppressedCount++;
                return;
            }

            lock (_lock)
            {
                if (_dumped.Contains(source)) return;
                try
                {
                    if (_untranslated == null)
                        _untranslated = Open("untranslated.txt");
                    _untranslated.WriteLine(Jsonl.EscapeForDump(source));
                    _dumped.Add(source);
                    DumpedCount++;

                    // 记录"是谁把这条文本交给我们的"，用来定位钩子覆盖不到的界面。
                    if (_missSiteCount < MaxMissSites)
                    {
                        if (_missSites == null)
                            _missSites = Open("miss-sites.txt");
                        _missSites.WriteLine(Jsonl.EscapeForDump(source) + "\t" + CallerSite());
                        _missSiteCount++;
                    }
                }
                catch
                {
                    // dump 失败绝不能影响游戏
                }
            }
        }

        public void LogReplacement(string original, string translated)
        {
            if (!DumpReplaced || original == null || translated == null) return;
            lock (_lock)
            {
                if (_replacedSeen.Contains(original)) return;
                try
                {
                    if (_replaced == null)
                        _replaced = Open("replaced.txt");
                    _replaced.WriteLine(Jsonl.EscapeForDump(original) + "\t=>\t" + Jsonl.EscapeForDump(translated));
                    _replacedSeen.Add(original);
                    ReplacedCount++;
                }
                catch
                {
                }
            }
        }

        /// <summary>找一个本程序集之外的栈帧，说明这条文本是从哪个游戏方法进来的。</summary>
        private static string CallerSite()
        {
            try
            {
                var own = typeof(DumpSink).Assembly;
                var st = new System.Diagnostics.StackTrace(false);
                for (int i = 0; i < st.FrameCount; i++)
                {
                    var m = st.GetFrame(i).GetMethod();
                    if (m == null) continue;
                    var t = m.DeclaringType;
                    if (t == null) continue;
                    if (t.Assembly == own) continue;

                    // Harmony 补丁会在目标程序集里生成 DMD<...> 这类包装方法，
                    // 取到它没有意义，继续往下一帧找真正的游戏调用方。
                    string name = m.Name ?? string.Empty;
                    if (name.StartsWith("DMD<", StringComparison.Ordinal)
                        || name.StartsWith("Orig<", StringComparison.Ordinal)
                        || name.Contains("<Original>"))
                        continue;

                    return t.FullName + "." + name;
                }
            }
            catch
            {
            }
            return "?";
        }

        private StreamWriter Open(string name)
        {
            if (string.IsNullOrEmpty(_dir)) throw new InvalidOperationException("DumpSink 未配置");
            Directory.CreateDirectory(_dir);
            var w = new StreamWriter(Path.Combine(_dir, name), true, new UTF8Encoding(false));
            w.AutoFlush = true;
            return w;
        }

        public void Reset()
        {
            lock (_lock)
            {
                Close(ref _untranslated);
                Close(ref _replaced);
                Close(ref _missSites);
                _missSiteCount = 0;
                _dumped.Clear();
                _replacedSeen.Clear();
                _currentLine = null;
                DumpedCount = 0;
                SuppressedCount = 0;
                ReplacedCount = 0;
            }
        }

        public void Shutdown()
        {
            lock (_lock)
            {
                Close(ref _untranslated);
                Close(ref _replaced);
                Close(ref _missSites);
            }
        }

        private static void Close(ref StreamWriter w)
        {
            if (w == null) return;
            try { w.Dispose(); } catch { }
            w = null;
        }
    }
}
