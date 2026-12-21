using System;

namespace Crc3d3.Zh.Core
{
    /// <summary>
    /// SNS 运行时文案的匹配规则（纯逻辑，便于单测）。
    ///
    /// 动态正文、评论、通知、话题获取提示在进 TMP 前都会先经过
    /// SNSUIManager.LineBreakText：它按每 20 字插入一个换行。译文表存的是不带换行的原文，
    /// 所以插件必须在折行前查表；这里只负责这一步以及两类运行时拼接文案的填充。
    /// </summary>
    internal static class SnsText
    {
        public const string PostNotificationKey = "{0}が投稿しました。";
        public const string TopicNotificationKey = "「{0}」を入手しました";

        private const string PostSuffix = "が投稿しました。";
        private const string TopicPrefix = "「";
        private const string TopicSuffix = "」を入手しました";
        private const string Slot = "{0}";

        /// <summary>
        /// 先精确查原文，再尝试 SNS 通知与话题获取两类拼接模板。
        /// 命中返回 true，translated 是可直接交给 LineBreakText 的未折行文本。
        /// </summary>
        public static bool TryTranslate(TranslationCatalog catalog, string source, out string translated)
        {
            translated = source;
            if (catalog == null || string.IsNullOrEmpty(source)) return false;

            string exact;
            if (catalog.TryTranslate(source, out exact)
                && !string.Equals(exact, source, StringComparison.Ordinal))
            {
                translated = exact;
                return true;
            }

            string name;
            if (TryExtractName(source, out name))
            {
                string template;
                if (catalog.TryTranslate(PostNotificationKey, out template) && HasSlot(template))
                {
                    string filled = Fill(template, name);
                    if (!string.Equals(filled, source, StringComparison.Ordinal))
                    {
                        translated = filled;
                        return true;
                    }
                }
            }

            string title;
            if (TryExtractTopicTitle(source, out title))
            {
                string template;
                if (catalog.TryTranslate(TopicNotificationKey, out template) && HasSlot(template))
                {
                    // 话题名本身也是数据表文案：先翻话题名，再填进整句模板。
                    string localizedTitle = title;
                    string titleHit;
                    if (catalog.TryTranslate(title, out titleHit) && !string.IsNullOrEmpty(titleHit))
                        localizedTitle = titleHit;

                    string filled = Fill(template, localizedTitle);
                    if (!string.Equals(filled, source, StringComparison.Ordinal))
                    {
                        translated = filled;
                        return true;
                    }
                }
            }

            return false;
        }

        private static bool TryExtractName(string source, out string name)
        {
            name = null;
            if (source.Length <= PostSuffix.Length) return false;
            if (!source.EndsWith(PostSuffix, StringComparison.Ordinal)) return false;

            string candidate = source.Substring(0, source.Length - PostSuffix.Length);
            if (candidate.Length == 0) return false;
            name = candidate;
            return true;
        }

        private static bool TryExtractTopicTitle(string source, out string title)
        {
            title = null;
            if (!source.StartsWith(TopicPrefix, StringComparison.Ordinal)) return false;
            if (!source.EndsWith(TopicSuffix, StringComparison.Ordinal)) return false;

            int start = TopicPrefix.Length;
            int end = source.Length - TopicSuffix.Length;
            if (end <= start) return false;
            title = source.Substring(start, end - start);
            return true;
        }

        private static bool HasSlot(string template)
        {
            return !string.IsNullOrEmpty(template)
                && template.IndexOf(Slot, StringComparison.Ordinal) >= 0;
        }

        /// <summary>
        /// 用简单替换而不是 string.Format：昵称/话题名里可能自带花括号，
        /// 不能把玩家数据当成格式串解析。
        /// </summary>
        private static string Fill(string template, string value)
        {
            return template.Replace(Slot, value ?? string.Empty);
        }
    }
}
