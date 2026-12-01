"""字符集：GB2312 一级常用字 + 全部译文用字，用于字体预热。"""
import io
import os

from .catalog import iter_rows
from .paths import CHARSET, KCES_TSV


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
    for _path, _idx, obj, err in iter_rows(target):
        if err or not isinstance(obj, dict):
            continue
        chars |= set(obj.get('text') or '')
    if os.path.exists(KCES_TSV):
        for line in io.open(KCES_TSV, encoding='utf-8'):
            if not line.strip() or line.startswith('#'):
                continue
            parts = line.rstrip('\n').split('\t')
            if len(parts) >= 2:
                chars |= set(parts[1])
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
