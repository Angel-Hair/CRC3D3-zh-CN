using System;
using System.Collections.Generic;
using System.Linq;
using Crc3d3.Zh.Plugin;
using UnityEngine;
using UnityEngine.UI;

namespace Crc3d3.Zh.Kces.Fonts
{
    /// <summary>
    /// 编辑器的中文显示。它不用 TextMeshPro，用的是 UGUI Text + 内置 legacy Font，
    /// 那几款字体（DFPUDGothic / NewRodin）是日文的，简体专用字（你、们、说）没有字形，
    /// 表现仍是方框。
    ///
    /// legacy Font 没有 TMP 那种"注入一个 donor 资产挂到回落表"的做法：它的字形只来自
    /// 自身内嵌的字体数据。所以这里换个思路——用系统已装的中文字体造一个动态 Font，
    /// 把场上 Text 的 font 换过去。CreateDynamicFontFromOSFont 接受字体名数组，按顺序
    /// 逐字回落，于是"日文字形优先、缺字再用中文字体"可以靠一个数组表达出来。
    ///
    /// 代价是风格变化：NewRodin / DFPUDGothic 是商用字体，用户机器上不会装，无法原样复现。
    /// 字体栈里把日文字体排在前面，日文界面观感损失可以压到最低。
    /// </summary>
    internal static class LegacyFontService
    {
        /// <summary>日文优先、中文兜底。系统里没有的会被自动跳过。</summary>
        private static readonly string[] DefaultStack =
        {
            "Yu Gothic UI", "Yu Gothic", "Meiryo UI", "Meiryo",
            "Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "SimSun",
            "Noto Sans CJK SC", "Source Han Sans SC",
        };

        private static Font _font;
        private static bool _tried;
        private static bool _enabled;
        private static string[] _stack = DefaultStack;
        private static readonly HashSet<int> _done = new HashSet<int>();

        public static bool Active { get { return _enabled && _font != null; } }

        public static void Configure(bool enabled, string nameStack)
        {
            _enabled = enabled;
            if (!string.IsNullOrEmpty(nameStack))
            {
                var parts = nameStack.Split(new[] { ',', ';', '|' }, StringSplitOptions.RemoveEmptyEntries)
                    .Select(s => s.Trim()).Where(s => s.Length > 0).ToArray();
                if (parts.Length > 0) _stack = parts;
            }
        }

        /// <summary>构造字体。系统里一个候选都没有时返回 false，界面保持原状。</summary>
        public static bool EnsureFont()
        {
            if (!_enabled) return false;
            if (_font != null) return true;
            if (_tried) return false;
            _tried = true;

            try
            {
                var installed = new HashSet<string>(
                    Font.GetOSInstalledFontNames() ?? new string[0],
                    StringComparer.OrdinalIgnoreCase);
                var usable = _stack.Where(installed.Contains).ToArray();
                if (usable.Length == 0)
                {
                    // 一个都没装：交给 Unity 按名字自己找，找不到会回落系统默认字体
                    usable = _stack;
                }

                _font = Font.CreateDynamicFontFromOSFont(usable, 16);
                if (_font == null)
                {
                    Services.Warn("font: CreateDynamicFontFromOSFont 返回 null，界面文字保持原字体");
                    return false;
                }
                _font.name = "crc3d3_kces_zh";
                UnityEngine.Object.DontDestroyOnLoad(_font);
                Services.Info("font active: " + string.Join(", ", usable));
                return true;
            }
            catch (Exception e)
            {
                Services.Warn("font: 构造系统字体失败：" + e.Message);
                return false;
            }
        }

        /// <summary>把单个 Text 的字体换掉；已经是我们的就跳过。</summary>
        public static void ApplyTo(Text text)
        {
            if (!Active || text == null) return;
            try
            {
                int id = text.GetInstanceID();
                if (_done.Contains(id)) return;

                Font current = text.font;
                if (ReferenceEquals(current, _font))
                {
                    _done.Add(id);
                    return;
                }

                text.font = _font;
                text.SetAllDirty();
                _done.Add(id);
            }
            catch
            {
                // 换字体失败不能影响 UI
            }
        }

        /// <summary>场景切换后实例全换，记忆要作废。</summary>
        public static void Invalidate()
        {
            _done.Clear();
        }

        /// <summary>场上全部 Text 换一遍。只在启动与场景加载后调用。</summary>
        public static int SweepAll()
        {
            if (!Active) return 0;
            int n = 0;
            try
            {
                Text[] all = UnityEngine.Object.FindObjectsByType<Text>(
                    FindObjectsInactive.Include, FindObjectsSortMode.None);
                for (int i = 0; i < all.Length; i++)
                {
                    if (all[i] == null) continue;
                    ApplyTo(all[i]);
                    n++;
                }
            }
            catch (Exception e)
            {
                Services.Warn("font: sweep 失败：" + e.Message);
            }
            return n;
        }
    }
}
