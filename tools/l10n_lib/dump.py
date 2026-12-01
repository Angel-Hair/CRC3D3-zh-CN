"""dump 清洗：剔除噪声、已译条目、打字机中间帧。"""
import bisect
import io
import os
import re

from .catalog import dump_escape, load_table

BAD_CHARS = set('■□●○▲△◆◇★☆')
ZW = ('\u200b', '\u200c', '\u200d')


def is_noise(s):
    if len(s) < 2:
        return True
    if any(ch in BAD_CHARS for ch in s):
        return True
    if any(z in s for z in ZW):
        return True
    if re.fullmatch(r'フィールドイベント\d+', s):
        return True
    if re.fullmatch(r'[\d:：～~\-/\s\.]+', s):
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


def analyze(files, out=None, max_report=40):
    lines = []
    for path in files:
        with io.open(path, encoding='utf-8', errors='replace') as f:
            for ln in f:
                s = ln.rstrip('\n')
                if s.strip():
                    lines.append(s)

    uniq = sorted(set(lines))
    translated = set()
    for src in load_table():
        translated.add(src)
        translated.add(dump_escape(src))

    keep = [s for s in uniq if not is_noise(s) and s not in translated]
    after_noise = len(keep)

    pool = sorted(keep)
    kept = [s for s in keep if prefix_frame_count(pool, s) < 2]
    pruned = after_noise - len(kept)
    kept.sort(key=len)

    print(f'原始行 {len(lines)}，唯一 {len(uniq)}')
    print(f'去噪声/已译后 {after_noise}，剔打字机中间帧 {pruned}，最终 {len(kept)}')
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
