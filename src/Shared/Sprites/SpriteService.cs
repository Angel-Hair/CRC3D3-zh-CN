using System;
using System.Collections.Generic;
using System.IO;
using Crc3d3.Zh.Core;
using Crc3d3.Zh.Plugin;
using UnityEngine;
using UnityEngine.UI;

namespace Crc3d3.Zh.Sprites
{
    /// <summary>
    /// 界面贴图替换：按 sprite 名把游戏里的 Image 换成 textures/ 下的嵌字图。
    ///
    /// 只换贴图、不动几何：新 Sprite 的 rect/pivot/PPU/border 全部照抄原 Sprite，
    /// 所以 RectTransform、九宫格、等比缩放都不受影响（实测 500 张目标全是
    /// Image.type=Simple、border=0）。尺寸对不上就跳过，宁可不翻也不拉伸。
    /// </summary>
    internal static class SpriteService
    {
        private static readonly Dictionary<string, string> _files =
            new Dictionary<string, string>(StringComparer.Ordinal);
        private static readonly Dictionary<string, Texture2D> _textures =
            new Dictionary<string, Texture2D>(StringComparer.Ordinal);
        private static readonly Dictionary<string, Sprite> _sprites =
            new Dictionary<string, Sprite>(StringComparer.Ordinal);
        private static readonly Dictionary<string, string> _geometry =
            new Dictionary<string, string>(StringComparer.Ordinal);
        private static readonly HashSet<int> _ours = new HashSet<int>();
        private static readonly HashSet<string> _warned = new HashSet<string>(StringComparer.Ordinal);
        private static readonly HashSet<string> _seenNames = new HashSet<string>(StringComparer.Ordinal);
        private static readonly List<string> _preload = new List<string>();

        private static bool _enabled;
        private static bool _preloadOn;
        private static bool _dumpNames;
        private static int _preloadMaxPixels;
        private static long _preloadMaxBytes;
        private static float _sweepInterval = 10f;
        private static string _dir;
        private static string _dumpPath;
        private static int _preloaded;
        private static long _bytes;
        private static float _nextSweep;
        private static float _nextStats;
        private static int _lastFrame = -1;
        private static float _loadMsMax;
        private static float _sweepMsMax;

        /// <summary>贴图相关的日志走自己的 log source，别混进字体插件的名头。</summary>
        public static BepInEx.Logging.ManualLogSource Log;

        public static bool Active { get { return _enabled; } }
        public static int FileCount { get { return _files.Count; } }

        private static void Info(string message)
        {
            var log = Log != null ? Log : Services.Log;
            if (log != null) log.LogInfo(message);
        }

        private static void Warn(string message)
        {
            var log = Log != null ? Log : Services.Log;
            if (log != null) log.LogWarning(message);
        }

        public static void Configure(string pluginDir, string textureDir, bool preload,
            int preloadMaxPixels, int preloadMaxMB, float sweepInterval, bool dumpNames)
        {
            _enabled = true;
            _preloadOn = preload;
            _preloadMaxPixels = Mathf.Max(0, preloadMaxPixels);
            _preloadMaxBytes = Mathf.Max(1, preloadMaxMB) * 1024L * 1024L;
            _sweepInterval = sweepInterval < 0.5f ? 0f : Mathf.Clamp(sweepInterval, 2f, 600f);
            _dumpNames = dumpNames;
            _dir = Path.Combine(pluginDir ?? ".", textureDir ?? "textures");
            _dumpPath = Path.Combine(pluginDir ?? ".", "dump", "sprite-names.txt");

            if (!Directory.Exists(_dir))
            {
                Warn("sprite texture dir not found: " + _dir);
                _enabled = false;
                return;
            }

            try
            {
                string[] files = Directory.GetFiles(_dir, "*.png", SearchOption.TopDirectoryOnly);
                Array.Sort(files, StringComparer.Ordinal);
                for (int i = 0; i < files.Length; i++)
                {
                    string key = SpriteNames.Normalize(Path.GetFileNameWithoutExtension(files[i]));
                    if (key.Length > 0) _files[key] = files[i];
                }
            }
            catch (Exception e)
            {
                Warn("sprite dir scan failed: " + e.Message);
            }

            Services.Diag.SpriteFiles = _files.Count;
            if (_files.Count == 0)
            {
                Info("sprite patch idle: no png under " + _dir);
                _enabled = false;
                return;
            }

            BuildPreloadQueue();
            Info(string.Format("sprite patch active: {0} file(s) in {1}", _files.Count, textureDir));
            if (_preloadOn) PreloadNow();
            _nextSweep = Time.realtimeSinceStartup + (_sweepInterval > 0f ? _sweepInterval : 1f);
        }

        // ------------------------------------------------------------- 预加载

        private static void BuildPreloadQueue()
        {
            var sized = new List<KeyValuePair<long, string>>();
            foreach (var kv in _files)
            {
                int w, h;
                if (!TryPngSize(kv.Value, out w, out h)) continue;
                long px = (long)w * h;
                if (_preloadMaxPixels > 0 && px > _preloadMaxPixels) continue;
                sized.Add(new KeyValuePair<long, string>(px, kv.Key));
            }
            sized.Sort(delegate (KeyValuePair<long, string> a, KeyValuePair<long, string> b)
            {
                return a.Key.CompareTo(b.Key);
            });
            long total = 0;
            for (int i = 0; i < sized.Count; i++)
            {
                long bytes = sized[i].Key * 4L;
                if (total + bytes > _preloadMaxBytes) break;
                total += bytes;
                _preload.Add(sized[i].Value);
            }
            if (_preloadOn && _preload.Count > 0)
                Info(string.Format("sprite preload plan: {0} file(s), about {1:F1} MB",
                    _preload.Count, total / 1048576.0));
        }

        /// <summary>
        /// 启动时一次性解码小图。几十毫秒换掉后续每次开界面的解码停顿，很划算；
        /// 不做分帧是因为实测分帧驱动在标题画面可能不跑（游戏主循环还没起来）。
        /// </summary>
        private static void PreloadNow()
        {
            if (_preload.Count == 0) return;
            float started = Time.realtimeSinceStartup;
            long before = _bytes;
            int ok = 0;
            for (int i = 0; i < _preload.Count; i++)
            {
                int w, h;
                if (TryPngSize(_files[_preload[i]], out w, out h)
                    && (long)w * h * 4L + (_bytes - before) > _preloadMaxBytes)
                    continue;
                Texture2D tex = LoadTexture(_preload[i], _files[_preload[i]]);
                if (tex != null)
                {
                    ok++;
                    _preloaded++;
                }
            }
            Services.Diag.SpritePreloaded = _preloaded;
            Info(string.Format("sprite preload done: {0} file(s), {1:F1} MB, {2:F0} ms",
                ok, (_bytes - before) / 1048576.0,
                (Time.realtimeSinceStartup - started) * 1000f));
        }

        private static bool TryPngSize(string path, out int w, out int h)
        {
            w = 0;
            h = 0;
            try
            {
                using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
                {
                    byte[] head = new byte[24];
                    if (fs.Read(head, 0, 24) < 24) return false;
                    if (head[0] != 0x89 || head[1] != 'P' || head[2] != 'N' || head[3] != 'G') return false;
                    w = (head[16] << 24) | (head[17] << 16) | (head[18] << 8) | head[19];
                    h = (head[20] << 24) | (head[21] << 16) | (head[22] << 8) | head[23];
                    return w > 0 && h > 0;
                }
            }
            catch
            {
                return false;
            }
        }

        // ------------------------------------------------------------- 替换

        /// <summary>把原 Sprite 换成嵌字图；没有对应文件/尺寸不符时原样返回。</summary>
        public static Sprite Replace(Sprite original)
        {
            if (!_enabled || original == null) return original;

            try
            {
                int id = original.GetInstanceID();
                if (_ours.Contains(id)) return original;

                DumpName(original.name);

                string file;
                if (!SpriteNames.TryResolve(_files, original.name, out file))
                {
                    Services.Diag.SpriteMisses++;
                    if (Services.SpriteVerbose) Warn("no texture for sprite: " + original.name);
                    return original;
                }

                string key = SpriteNames.Normalize(Path.GetFileNameWithoutExtension(file));
                Rect rect = original.rect;
                if (rect.width < 1f || rect.height < 1f) return original;

                Texture2D tex = LoadTexture(key, file);
                if (tex == null) return original;

                if (tex.width != Mathf.RoundToInt(rect.width) || tex.height != Mathf.RoundToInt(rect.height))
                {
                    Services.Diag.SpriteSizeSkips++;
                    WarnOnce("size:" + key, string.Format(
                        "sprite size mismatch, skipped: {0} png={1}x{2} sprite={3}x{4}",
                        key, tex.width, tex.height, Mathf.RoundToInt(rect.width), Mathf.RoundToInt(rect.height)));
                    return original;
                }

                string geometry = string.Format("{0:F2}x{1:F2}/{2:F3},{3:F3}/{4:F3}/{5:F2},{6:F2},{7:F2},{8:F2}",
                    rect.width, rect.height, original.pivot.x, original.pivot.y, original.pixelsPerUnit,
                    original.border.x, original.border.y, original.border.z, original.border.w);

                Sprite cached;
                if (_sprites.TryGetValue(key, out cached))
                {
                    string old;
                    if (!_geometry.TryGetValue(key, out old) || old == geometry) return cached;
                    WarnOnce("geom:" + key, "sprite geometry differs between uses: " + key);
                    return Build(original, tex, key, geometry, false);
                }

                return Build(original, tex, key, geometry, true);
            }
            catch (Exception e)
            {
                WarnOnce("err:" + original.name, "sprite replace failed: " + e.Message);
                return original;
            }
        }

        private static Sprite Build(Sprite original, Texture2D tex, string key, string geometry, bool cache)
        {
            Rect rect = original.rect;
            Vector2 pivot = new Vector2(original.pivot.x / rect.width, original.pivot.y / rect.height);

            Texture sourceTexture = original.texture;
            if (sourceTexture != null)
            {
                tex.filterMode = sourceTexture.filterMode;
                tex.wrapMode = sourceTexture.wrapMode;
            }

            Sprite sprite = Sprite.Create(tex, new Rect(0f, 0f, tex.width, tex.height), pivot,
                original.pixelsPerUnit, 0, SpriteMeshType.FullRect, original.border);
            if (sprite == null) return original;

            sprite.name = original.name;
            _ours.Add(sprite.GetInstanceID());
            if (cache)
            {
                _sprites[key] = sprite;
                _geometry[key] = geometry;
            }
            Services.Diag.SpriteHits++;
            if (Services.SpriteVerbose)
                Info("sprite replaced: " + key);
            return sprite;
        }

        private static Texture2D LoadTexture(string key, string file)
        {
            Texture2D tex;
            if (_textures.TryGetValue(key, out tex)) return tex;

            float started = Time.realtimeSinceStartup;
            try
            {
                byte[] bytes = File.ReadAllBytes(file);
                tex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
                if (!tex.LoadImage(bytes, true))
                {
                    UnityEngine.Object.Destroy(tex);
                    WarnOnce("bad:" + key, "png decode failed: " + key);
                    return null;
                }
                tex.name = "crc3d3_zh_" + key;
                tex.wrapMode = TextureWrapMode.Clamp;
                tex.filterMode = FilterMode.Bilinear;
                _textures[key] = tex;
                _bytes += (long)tex.width * tex.height * 4L;
                Services.Diag.SpriteBytes = _bytes;
            }
            catch (Exception e)
            {
                WarnOnce("io:" + key, "png load failed " + key + ": " + e.Message);
                return null;
            }

            float ms = (Time.realtimeSinceStartup - started) * 1000f;
            if (ms > _loadMsMax) _loadMsMax = ms;
            Services.Diag.SpriteLoadMsMax = _loadMsMax;
            return tex;
        }

        /// <summary>Image 的启用/赋值/动画回调都走这里。</summary>
        public static void OnGraphic(Image image)
        {
            if (!_enabled || image == null) return;
            try
            {
                Sprite sprite = image.sprite;
                if (sprite != null)
                {
                    Sprite repl = Replace(sprite);
                    if (!ReferenceEquals(repl, sprite)) image.sprite = repl;
                }

                Sprite over = image.overrideSprite;
                if (over != null)
                {
                    Sprite repl2 = Replace(over);
                    if (!ReferenceEquals(repl2, over)) image.overrideSprite = repl2;
                }
            }
            catch
            {
                // 钩子里的异常不能影响 UI
            }
        }

        public static void Sweep(string why)
        {
            if (!_enabled) return;
            float started = Time.realtimeSinceStartup;
            try
            {
                Image[] all = Resources.FindObjectsOfTypeAll<Image>();
                for (int i = 0; i < all.Length; i++)
                {
                    if (all[i] != null) OnGraphic(all[i]);
                }
            }
            catch (Exception e)
            {
                WarnOnce("sweep", "sprite sweep failed: " + e.Message);
            }
            float ms = (Time.realtimeSinceStartup - started) * 1000f;
            if (ms > _sweepMsMax) _sweepMsMax = ms;
            Services.Diag.SpriteSweepMsMax = _sweepMsMax;
            if (Services.SpriteVerbose)
                Info(string.Format("sprite sweep({0}) {1:F2} ms", why, ms));
        }

        // ------------------------------------------------------------- 驱动

        /// <summary>
        /// 每帧调用（PluginHost.Update）。默认不做周期扫描——实测整场扫一次
        /// 要 40 ms 以上，而 Image.OnEnable 已经能覆盖预制体；只有把
        /// SweepInterval 调成正数时才启用这个兜底。
        /// </summary>
        public static void Tick()
        {
            if (!_enabled) return;
            if (_lastFrame == Time.frameCount) return;
            _lastFrame = Time.frameCount;

            float now = Time.realtimeSinceStartup;
            if (_sweepInterval > 0f && now >= _nextSweep)
            {
                _nextSweep = now + _sweepInterval;
                Sweep("tick");
            }

            // 文本插件关闭时没人写 stats.json，这里兜住
            if (!Services.Enabled && now >= _nextStats)
            {
                _nextStats = now + 30f;
                try
                {
                    Services.Diag.WriteJson(Services.PluginDir, Services.Catalog,
                        Services.Version, Services.Enabled);
                }
                catch
                {
                }
            }
        }

        // ------------------------------------------------------------- 杂项

        private static void DumpName(string name)
        {
            if (!_dumpNames || string.IsNullOrEmpty(name)) return;
            if (!_seenNames.Add(name)) return;
            if (_seenNames.Count > 2000) return;
            try
            {
                string dir = Path.GetDirectoryName(_dumpPath);
                if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
                File.AppendAllText(_dumpPath, name + Environment.NewLine);
            }
            catch
            {
            }
        }

        private static void WarnOnce(string key, string message)
        {
            if (!_warned.Add(key)) return;
            Warn(message);
        }
    }
}
