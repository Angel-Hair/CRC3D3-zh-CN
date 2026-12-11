using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using TMPro;
using UnityEngine;
using UnityEngine.TextCore.LowLevel;
using Crc3d3.Zh.Plugin;

namespace Crc3d3.Zh.Fonts
{
    /// <summary>
    /// donor 字体构造、fallback 注入、预热、刷新。策略与 1.x 一致：
    /// 游戏内嵌 Noto Sans CJK JP Bold → 自带独立图集的 Dynamic 字体（multi-atlas）→
    /// TMP 全局 fallback + 每字体 fallback。
    /// </summary>
    internal static class FontService
    {
        private static Font _osFont;
        private static TMP_FontAsset _donor;
        private static bool _busy;
        private static bool _initDone;
        private static bool _initializing;
        private static int _lastGlyphCount = -1;
        private static readonly HashSet<int> _seenFontAssets = new HashSet<int>();

        public static void EnsureInit(string why)
        {
            if (FontPlugin.CfgEnabled == null || !FontPlugin.CfgEnabled.Value) return;
            if (FontPlugin.Log == null) return;
            if (_initDone || _initializing) return;

            _initializing = true;
            try
            {
                if (FontPlugin.Verbose) FontPlugin.Log.LogInfo("EnsureInit(" + why + ")");

                if (_donor == null) BuildDonor();
                if (_donor == null) return;   // 下一轮重试

                InjectIntoAllFonts();
                RefreshAllTexts();
                _initDone = true;
                FontPlugin.Log.LogInfo("font patch active (" + why + ").");
            }
            catch (Exception e)
            {
                FontPlugin.Log.LogError("EnsureInit(" + why + ") failed: " + e);
            }
            finally
            {
                _initializing = false;
            }
        }

        // ---------------------------------------------------------------- donor

        private static void BuildDonor()
        {
            if (_donor != null) return;

            Font source = null;
            if (FontPlugin.CfgPreferGameNoto.Value)
                source = FindGameFont("NotoSansCJKjp-Bold") ?? FindGameFont("NotoSansCJKjp");
            if (source == null) source = GetOsFont();

            if (source == null)
            {
                FontPlugin.Log.LogError("no usable source font: game Noto not found and no OS CJK font available.");
                return;
            }

            try
            {
                int size = Mathf.Clamp(FontPlugin.CfgSamplingPointSize.Value, 16, 128);
                int atlas = Mathf.Clamp(FontPlugin.CfgAtlasSize.Value, 512, 8192);
                int pad = Mathf.Clamp(FontPlugin.CfgAtlasPadding.Value, 1, 16);

                _donor = TMP_FontAsset.CreateFontAsset(
                    source, size, pad, GlyphRenderMode.SDFAA, atlas, atlas,
                    AtlasPopulationMode.Dynamic, true);   // multi-atlas 是关键

                if (_donor == null)
                {
                    FontPlugin.Log.LogError("CreateFontAsset returned null (source = " + source.name + ").");
                    return;
                }

                _donor.name = "crc3d3_zh_donor";
                UnityEngine.Object.DontDestroyOnLoad(_donor);

                FontPlugin.Log.LogInfo(string.Format(
                    "donor built: source='{0}' size={1} atlas={2}x{2} pad={3} multiAtlas=true",
                    source.name, size, atlas, pad));

                if (FontPlugin.CfgPrewarm.Value) Prewarm();
            }
            catch (Exception e)
            {
                FontPlugin.Log.LogError("CreateFontAsset threw: " + e);
                _donor = null;
            }
        }

        private static Font FindGameFont(string name)
        {
            try
            {
                var all = Resources.FindObjectsOfTypeAll<Font>();
                for (int i = 0; i < all.Length; i++)
                {
                    var f = all[i];
                    if (f != null && f.name != null &&
                        f.name.IndexOf(name, StringComparison.OrdinalIgnoreCase) >= 0)
                        return f;
                }
            }
            catch (Exception e)
            {
                if (FontPlugin.Verbose) FontPlugin.Log.LogWarning("FindGameFont: " + e.Message);
            }
            return null;
        }

        private static Font GetOsFont()
        {
            var candidates = new[]
            {
                "Microsoft YaHei UI", "Microsoft YaHei", "微软雅黑",
                "Noto Sans CJK SC", "Source Han Sans SC", "思源黑体",
                "SimHei", "SimSun", "PingFang SC", "Hiragino Sans GB",
                "Noto Sans SC", "WenQuanYi Micro Hei", "Arial Unicode MS"
            };

            try
            {
                var installed = new HashSet<string>(
                    Font.GetOSInstalledFontNames() ?? new string[0],
                    StringComparer.OrdinalIgnoreCase);

                var usable = candidates.Where(c => installed.Contains(c)).ToArray();
                _osFont = usable.Length > 0
                    ? Font.CreateDynamicFontFromOSFont(usable, 64)
                    : Font.CreateDynamicFontFromOSFont(candidates, 64);

                if (_osFont != null)
                {
                    FontPlugin.Log.LogInfo("OS font chosen: " + _osFont.name +
                        (usable.Length > 0 ? " (installed)" : " (fallback list)"));
                }
                return _osFont;
            }
            catch (Exception e)
            {
                FontPlugin.Log.LogWarning("CreateDynamicFontFromOSFont failed: " + e.Message);
                return null;
            }
        }

        private static void Prewarm()
        {
            string chars = null;

            try
            {
                string dir = Path.GetDirectoryName(typeof(FontPlugin).Assembly.Location);
                string file = Path.Combine(dir ?? ".", FontPlugin.CfgPrewarmCharsetFile.Value);
                if (File.Exists(file)) chars = File.ReadAllText(file);
                else if (FontPlugin.Verbose) FontPlugin.Log.LogInfo("prewarm charset file not found: " + file);
            }
            catch (Exception e)
            {
                FontPlugin.Log.LogWarning("prewarm charset read failed: " + e.Message);
            }

            if (string.IsNullOrEmpty(chars))
            {
                try
                {
                    var sb = new System.Text.StringBuilder();
                    var texts = Resources.FindObjectsOfTypeAll<TMP_Text>();
                    for (int i = 0; i < texts.Length; i++)
                        if (texts[i] != null && !string.IsNullOrEmpty(texts[i].text))
                            sb.Append(texts[i].text);
                    chars = sb.ToString();
                }
                catch
                {
                }
            }

            if (string.IsNullOrEmpty(chars)) return;

            try
            {
                string missing;
                bool ok = _donor.TryAddCharacters(chars, out missing);
                FontPlugin.Log.LogInfo(string.Format("prewarm: {0} chars requested, ok={1}, missing={2}",
                    chars.Length, ok, missing == null ? 0 : missing.Length));
            }
            catch (Exception e)
            {
                FontPlugin.Log.LogWarning("prewarm TryAddCharacters failed: " + e.Message);
            }
        }

        // ------------------------------------------------------------- injection

        internal static bool TryRegisterGlobalFallback(TMP_FontAsset fa)
        {
            if (fa == null) return false;
            try
            {
                var list = TMP_Settings.fallbackFontAssets;
                if (list == null)
                {
                    FontPlugin.Log.LogWarning("TMP_Settings.fallbackFontAssets is null; global fallback unavailable.");
                    return false;
                }
                for (int i = 0; i < list.Count; i++)
                    if (list[i] != null && list[i].GetInstanceID() == fa.GetInstanceID())
                        return false;
                list.Insert(0, fa);
                return true;
            }
            catch (Exception e)
            {
                FontPlugin.Log.LogWarning("global fallback insert failed: " + e.Message);
                return false;
            }
        }

        /// <summary>每字体 fallback（反射，兼容不同 TMP 版本的字段名）。</summary>
        internal static void TryAttachPerFontFallback(TMP_FontAsset host)
        {
            if (host == null || _donor == null) return;
            if (host.GetInstanceID() == _donor.GetInstanceID()) return;

            try
            {
                var t = typeof(TMP_FontAsset);
                object listObj = null;
                foreach (var pn in new[] { "fallbackFontAssetTable", "fallbackFontAssetList", "fallbackFontAssets" })
                {
                    var p = t.GetProperty(pn, BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    if (p != null) { listObj = p.GetValue(host, null); if (listObj != null) break; }
                }
                if (listObj == null)
                {
                    foreach (var fn in new[] { "m_FallbackFontAssetTable", "fallbackFontAssets" })
                    {
                        var f = t.GetField(fn, BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                        if (f != null) { listObj = f.GetValue(host); if (listObj != null) break; }
                    }
                }

                var list = listObj as List<TMP_FontAsset>;
                if (list == null) return;

                for (int i = 0; i < list.Count; i++)
                    if (list[i] != null && list[i].GetInstanceID() == _donor.GetInstanceID())
                        return;

                list.Insert(0, _donor);
                if (FontPlugin.Verbose) FontPlugin.Log.LogInfo("per-font fallback attached to: " + host.name);
            }
            catch (Exception e)
            {
                if (FontPlugin.Verbose) FontPlugin.Log.LogWarning("per-font fallback failed: " + e.Message);
            }
        }

        public static void InjectIntoAllFonts()
        {
            if (_donor == null) return;
            TryRegisterGlobalFallback(_donor);

            try
            {
                var fonts = Resources.FindObjectsOfTypeAll<TMP_FontAsset>();
                int added = 0;
                for (int i = 0; i < fonts.Length; i++)
                {
                    var f = fonts[i];
                    if (f == null) continue;
                    if (_seenFontAssets.Add(f.GetInstanceID()))
                    {
                        added++;
                        if (FontPlugin.Verbose) FontPlugin.Log.LogInfo("font asset: " + f.name + " (mode=" + f.atlasPopulationMode + ")");
                    }
                    TryAttachPerFontFallback(f);
                }
                if (added > 0) FontPlugin.Log.LogInfo("scanned " + added + " new TMP font asset(s).");
            }
            catch (Exception e)
            {
                FontPlugin.Log.LogWarning("InjectIntoAllFonts: " + e.Message);
            }
        }

        /// <summary>
        /// 已渲染的文本不会自动重查 fallback。关键：ForceMeshUpdate 的
        /// forceTextReparsing 必须为 true，否则回落表查不到新字形。
        ///
        /// 只有「donor 字形表变了」才值得重排：首次注入（prewarm 之后）跑一次，之后
        /// 每出现新字才再跑。以前每次切场景都对场上全部 TMP_Text 强制重解析，叠加
        /// 宿主泄漏后就是 N 倍开销。文本替换不在这里做——由分帧增量扫描负责。
        /// </summary>
        public static void RefreshAllTexts(bool force = false)
        {
            if (_donor == null || _busy) return;

            int glyphs = 0;
            try
            {
                var table = _donor.characterTable;
                if (table != null) glyphs = table.Count;
            }
            catch
            {
            }
            if (!force && glyphs == _lastGlyphCount) return;
            _lastGlyphCount = glyphs;

            _busy = true;
            try
            {
                int n = 0;
                var texts = Resources.FindObjectsOfTypeAll<TMP_Text>();
                for (int i = 0; i < texts.Length; i++)
                {
                    var t = texts[i];
                    if (t == null || !t.isActiveAndEnabled || string.IsNullOrEmpty(t.text)) continue;
                    try
                    {
                        t.SetAllDirty();
                        t.ForceMeshUpdate(true, true);
                        n++;
                    }
                    catch
                    {
                    }
                }

                var ugui = Resources.FindObjectsOfTypeAll<UnityEngine.UI.Text>();
                for (int i = 0; i < ugui.Length; i++)
                {
                    var t = ugui[i];
                    if (t != null && t.isActiveAndEnabled && !string.IsNullOrEmpty(t.text))
                        try { t.SetAllDirty(); } catch { }
                }

                if (FontPlugin.Verbose) FontPlugin.Log.LogInfo("refreshed " + n + " TMP_Text.");
            }
            finally
            {
                _busy = false;
            }
        }
    }
}
