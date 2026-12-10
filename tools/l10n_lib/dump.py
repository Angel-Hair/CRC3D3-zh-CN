"""dump 清洗：剔除噪声、已译条目、打字机中间帧。

dump 里混着三类"其实不需要翻译"的东西，全部要在这里挡掉：

  1. 纯符号 / 数字 / 占位样张（`――`、`9999人`）
  2. 已译文本的**逐字帧**（翻译后中文的前缀）
  3. 已译文本**人名替换后**的整行（译文里是 `[HF]`，运行时是「心」）

2、3 以前几乎全漏过去：它们不在译文表的 key 里，逐字帧计数也只比对 dump
自身，于是待译清单里塞满「你好」「我们」「……正是心所选择的形式。」这类行。
"""
import bisect
import io
import os
import re

from .catalog import dump_escape, load_table
from .paths import resolve_game_dir

BAD_CHARS = set('■□●○▲△◆◇★☆')
ZW = ('\u200b', '\u200c', '\u200d')

PUNCT_ONLY = re.compile(r'^[―—‥…。、，．・ー「」『』（）()\[\]【】〈〉《》<>\s\-–]+$')
NUMBERISH = re.compile(r'^[\d０-９%％\s\.\-:：/～~円人時間分秒日目回歳枚個点]+$')
KANA = re.compile(r'[\u3040-\u30fa\u30fd-\u30ff]')

# 与插件 TranslationCatalog 支持的名字占位符保持一致
TOKEN = re.compile(r'\[(?:HLF|HF|HL|HN|SF)\d*\]')
HEAD = 4          # 模板按首段前 4 字建索引
MAX_NAME = 16     # 占位符展开后允许的人名长度


def is_noise(s):
    if len(s) < 2:
        return True
    if any(ch in BAD_CHARS for ch in s):
        return True
    if any(z in s for z in ZW):
        return True
    if re.fullmatch(r'フィールドイベント\d+', s):
        return True
    if PUNCT_ONLY.match(s):
        return True
    if NUMBERISH.match(s):
        return True
    if re.fullmatch(r'[A-Za-z0-9\s\.\-_/×:]+', s):
        return True
    u = set(s)
    if len(s) >= 5 and len(u) / len(s) < 0.3:
        return True
    return False


def prefix_frame_count(pool, s):
    """pool 中严格以 s 开头的条数（O(log n)）。"""
    lo = bisect.bisect_left(pool, s)
    hi = bisect.bisect_left(pool, s + '\U0010FFFF')
    same = 1 if lo < len(pool) and pool[lo] == s else 0
    return max(0, hi - lo - same)


class _TranslatedValues(object):
    """已译文本索引：识别"已经是中文"的 dump 行。"""

    def __init__(self, values):
        self.exact = set(values)
        self.sorted = sorted(v for v in values if v)
        self.by_head = {}
        self.rare = []       # 首段不足 4 字（常见于以 [HF] 开头的译文），线性兜底
        for v in self.sorted:
            if '[' not in v:
                continue
            segs = TOKEN.split(v)
            if len(segs) < 2:
                continue
            if len(segs[0]) >= HEAD:
                self.by_head.setdefault(segs[0][:HEAD], []).append(segs)
            else:
                self.rare.append(segs)

    def is_value_prefix(self, s):
        """s 是某条已译文本本身或它的前缀（打字机逐字帧）。"""
        i = bisect.bisect_left(self.sorted, s)
        return i < len(self.sorted) and self.sorted[i].startswith(s)

    def is_name_variant(self, s):
        """s 是某条含占位符的译文"填上人名之后"的样子（或它的前缀）。"""
        if len(s) < HEAD or s in self.exact or '[' in s:
            return False
        for segs in self.by_head.get(s[:HEAD], ()):
            if _match_prefix(segs, s):
                return True
        for segs in self.rare:
            if _match_prefix(segs, s):
                return True
        return False


def _match_prefix(segs, s):
    """s 是否是「segs 用任意人名展开」后字符串的前缀。"""
    first = segs[0]
    if not s.startswith(first):
        return first.startswith(s)      # 停在第一个字面段中间
    pos = len(first)
    if pos >= len(s):
        return True
    for seg in segs[1:]:
        idx = s.find(seg, pos) if seg else pos
        if idx < 0:
            rest = s[pos:]
            if len(rest) <= MAX_NAME:
                return True             # 停在人名里
            return bool(seg) and seg.startswith(rest[:len(seg)])
        if idx - pos > MAX_NAME:
            return False                # 人名过长，不是同一条
        pos = idx + len(seg)
        if pos >= len(s):
            return True
    return True


def default_path(game_dir=None):
    """游戏里插件写出的 dump 文件。"""
    return os.path.join(resolve_game_dir(game_dir), 'BepInEx', 'plugins',
                        'Crc3d3ChineseFont', 'dump', 'untranslated.txt')


def analyze(files, out=None, max_report=40, table=None):
    lines = []
    for path in files:
        with io.open(path, encoding='utf-8', errors='replace') as f:
            for ln in f:
                s = ln.rstrip('\n')
                if s.strip():
                    lines.append(s)

    uniq = sorted(set(lines))
    table = load_table() if table is None else table
    translated = set()
    for src in table:
        translated.add(src)
        translated.add(dump_escape(src))

    keep = [s for s in uniq if not is_noise(s) and s not in translated]
    after_noise = len(keep)

    pool = sorted(keep)
    kept = [s for s in keep if prefix_frame_count(pool, s) < 2]
    pruned = after_noise - len(kept)

    # 已译文本的帧/人名变体：只对"无假名"的串做，避免误伤真日文
    index = _TranslatedValues(table.values())
    clean = []
    dropped_frames = 0
    for s in kept:
        if not KANA.search(s) and (index.is_value_prefix(s) or index.is_name_variant(s)):
            dropped_frames += 1
            continue
        clean.append(s)
    kept = clean
    kept.sort(key=len)

    print(f'原始行 {len(lines)}，唯一 {len(uniq)}')
    print(f'去噪声/已译后 {after_noise}，剔打字机中间帧 {pruned}，'
          f'剔已译帧/人名变体 {dropped_frames}，最终 {len(kept)}')
    print()

    out = out or (os.path.splitext(files[0])[0] + '.todo.tsv')
    with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# 原文\n')
        for s in kept:
            f.write(s + '\n')
    print(f'待译清单 -> {out}')

    if kept:
        print(f'\n前 {min(max_report, len(kept))} 条：')
        for s in kept[:max_report]:
            print(f'  [{len(s):3d}] {s[:90]}')
    return kept
