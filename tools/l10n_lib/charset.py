"""字符集：GB2312 一级常用字 + 全部译文用字，用于字体预热。

只统计**游戏本体**的译文：这份字符集喂给的是本体的 TMP 字体图集，
角色编辑器用的是系统字体，不需要预热（它的译文另存为 kces_*.jsonl，这里跳过）。
"""
import io
import os

from .catalog import iter_rows
from .paths import CHARSET


def gb2312_chars():
    lvl1, sym = [], []
    for hi in range(0xA1, 0xF8):
        for lo in range(0xA1, 0xFF):
            try:
                ch = bytes([hi, lo]).decode('gb2312')
            except Exception:
                continue
            cp = ord(ch)
            if 0x4E00 <= cp <= 0x9FFF:
                if hi <= 0xD7:
                    lvl1.append(ch)
            else:
                sym.append(ch)
    return list(dict.fromkeys(lvl1 + sym))


def translation_chars(target=None):
    chars = set()
    for path, _idx, obj, err in iter_rows(target):
        if err or not isinstance(obj, dict):
            continue
        if os.path.basename(path).startswith('kces_'):
            continue
        chars |= set(obj.get('text') or '')
    return chars


def gen(out=None):
    out = out or CHARSET
    base = gb2312_chars()
    used = translation_chars()
    merged = list(dict.fromkeys(base + sorted(used)))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    io.open(out, 'w', encoding='utf-8', newline='\n').write(''.join(merged))
    print(f'GB2312 一级/符号 {len(base)} 字，译文用字 {len(used)} 字，合并 {len(merged)} 字 -> {out}')
    return merged


def check(out=None):
    out = out or CHARSET
    if not os.path.exists(out):
        print(f'字符集不存在：{out}')
        return 1
    have = set(io.open(out, encoding='utf-8').read())
    missing = sorted(c for c in translation_chars() if ord(c) > 127 and c not in have)
    print(f'字符集 {len(have)} 字；译文缺字 {len(missing)}')
    if missing:
        print('缺字（前 80）：' + ''.join(missing[:80]))
        return 1
    return 0
