using System;
using System.Globalization;
using System.IO;
using System.Text;

namespace Crc3d3.Zh.Core
{
    /// <summary>运行期计数与 dump/stats.json。排障时比几万行 dump 有用。</summary>
    internal sealed class Diagnostics
    {
        private readonly DateTime _startedUtc = DateTime.UtcNow;

        public long Lookups;
        public long UiHits;
        public long SnsHits;
        public long KagLines;
        public long AnimLines;
        public long DepthSkips;
        public long SubstLines;

        // 界面贴图（SpritePlugin）
        public long SpriteFiles;
        public long SpriteHits;
        public long SpriteMisses;
        public long SpriteSizeSkips;
        public long SpriteBytes;
        public long SpritePreloaded;
        public float SpriteLoadMsMax;
        public float SpriteSweepMsMax;

        // 由 DumpSink 提供，统计里原样带上
        public int Dumped;
        public int Suppressed;

        // 周期性补扫（0.5 起：分帧增量 + 实例记忆）
        public long SweepPasses;
        public long SweepObjects;
        public long SweepVisits;
        public long SweepSkips;
        public long SweepHits;
        public float SweepMsMax;

        // 宿主与帧时长：用来确认"切场景不再叠加刷新"和主观卡顿是否真的消失
        public int Hosts;
        public float FrameMaxMs;

        public string Summary(TranslationCatalog catalog)
        {
            return string.Format(CultureInfo.InvariantCulture,
                "catalog {0} keys / {1} files / {2} malformed / {3} dup-conflict / {4} norm-collision in {5} ms; " +
                "lookups {6}, ui-hits {7}, kag-lines {8}, anim-lines {9}, name-tpl-hits {10}, " +
                "dumped {11}, suppressed {12}, depth-skips {13}, sns-hits {14}",
                catalog.KeyCount, catalog.FileCount, catalog.MalformedLines,
                catalog.DuplicateConflicts, catalog.NormalizedCollisions, catalog.LoadMilliseconds,
                Lookups, UiHits, KagLines, AnimLines, catalog.TemplateHits,
                Dumped, Suppressed, DepthSkips, SnsHits);
        }

        public void WriteJson(string pluginDir, TranslationCatalog catalog, string version, bool enabled)
        {
            try
            {
                if (string.IsNullOrEmpty(pluginDir)) return;
                string dir = Path.Combine(pluginDir, "dump");
                Directory.CreateDirectory(dir);
                var sb = new StringBuilder();
                sb.Append('{');
                Append(sb, "version", version).Append(',');
                Append(sb, "enabled", enabled ? "true" : "false").Append(',');
                Append(sb, "startedUtc", _startedUtc.ToString("o", CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "elapsedSec", ((long)(DateTime.UtcNow - _startedUtc).TotalSeconds).ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "catalogKeys", catalog.KeyCount.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "catalogFiles", catalog.FileCount.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "malformed", catalog.MalformedLines.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "duplicateConflicts", catalog.DuplicateConflicts.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "normalizedCollisions", catalog.NormalizedCollisions.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "lookups", Lookups.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "uiHits", UiHits.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "snsHits", SnsHits.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "kagHits", KagLines.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "tplHits", catalog.TemplateHits.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "memoHits", catalog.MemoHits.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "animHits", AnimLines.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "depthSkips", DepthSkips.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "substLines", SubstLines.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "dumped", Dumped.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "suppressed", Suppressed.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "spriteFiles", SpriteFiles.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "spriteHits", SpriteHits.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "spriteMisses", SpriteMisses.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "spriteSizeSkips", SpriteSizeSkips.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "spriteBytes", SpriteBytes.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "spritePreloaded", SpritePreloaded.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "spriteLoadMsMax", SpriteLoadMsMax.ToString("0.0", CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "spriteSweepMsMax", SpriteSweepMsMax.ToString("0.0", CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "sweepPasses", SweepPasses.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "sweepObjects", SweepObjects.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "sweepVisits", SweepVisits.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "sweepSkips", SweepSkips.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "sweepHits", SweepHits.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "sweepMsMax", SweepMsMax.ToString("0.00", CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "hosts", Hosts.ToString(CultureInfo.InvariantCulture)).Append(',');
                Append(sb, "frameMaxMs", FrameMaxMs.ToString("0.0", CultureInfo.InvariantCulture));
                sb.Append('}');
                File.WriteAllText(Path.Combine(dir, "stats.json"), sb.ToString(), new UTF8Encoding(false));
            }
            catch
            {
                // 统计写失败不影响游戏
            }
        }

        private static StringBuilder Append(StringBuilder sb, string key, string value)
        {
            sb.Append('"').Append(key).Append("\":\"").Append(value.Replace("\\", "\\\\").Replace("\"", "\\\"")).Append('"');
            return sb;
        }
    }
}
