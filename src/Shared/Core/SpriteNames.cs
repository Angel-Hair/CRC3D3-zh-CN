using System;
using System.Collections.Generic;

namespace Crc3d3.Zh.Core
{
    /// <summary>
    /// sprite 名与贴图文件名的对应规则（纯逻辑，可单测）。
    ///
    /// 本作有三个坑：sprite 名可能带空格（`sns_button_check 1`）；1.3.7 把
    /// gacha_* 改名成 capsuletoy_*；导出清单里还有 `_1234` 这种同一张图的重复项。
    /// </summary>
    internal static class SpriteNames
    {
        public const string GachaPrefix = "gacha_";
        public const string CapsuleToyPrefix = "capsuletoy_";

        public static string Normalize(string name)
        {
            if (string.IsNullOrEmpty(name)) return string.Empty;
            string s = name.Trim();
            if (s.IndexOf(' ') >= 0) s = s.Replace(' ', '_');
            return s;
        }

        /// <summary>去掉结尾的 `_数字`（只用于兜底查找，不改变实际文件名）。</summary>
        public static string StripIndexSuffix(string name)
        {
            if (string.IsNullOrEmpty(name)) return name;
            int i = name.Length - 1;
            while (i >= 0 && name[i] >= '0' && name[i] <= '9') i--;
            if (i >= 0 && i < name.Length - 1 && name[i] == '_')
                return name.Substring(0, i);
            return name;
        }

        public static string ToggleAlias(string name)
        {
            if (string.IsNullOrEmpty(name)) return null;
            if (name.StartsWith(CapsuleToyPrefix, StringComparison.Ordinal))
                return GachaPrefix + name.Substring(CapsuleToyPrefix.Length);
            if (name.StartsWith(GachaPrefix, StringComparison.Ordinal))
                return CapsuleToyPrefix + name.Substring(GachaPrefix.Length);
            return null;
        }

        /// <summary>按 精确 → 改名别名 → 去编号后缀 的顺序查文件。</summary>
        public static bool TryResolve(IDictionary<string, string> files, string spriteName, out string file)
        {
            file = null;
            if (files == null || files.Count == 0) return false;
            string key = Normalize(spriteName);
            if (key.Length == 0) return false;

            if (files.TryGetValue(key, out file)) return true;

            string alias = ToggleAlias(key);
            if (alias != null && files.TryGetValue(alias, out file)) return true;

            string bare = StripIndexSuffix(key);
            if (bare != key)
            {
                if (files.TryGetValue(bare, out file)) return true;
                alias = ToggleAlias(bare);
                if (alias != null && files.TryGetValue(alias, out file)) return true;
            }
            return false;
        }
    }
}
