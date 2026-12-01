"""术语表：从 GLOSSARY.md 生成 terms.tsv，以及严格术语一致性检查。"""
import io
import os
import re

from .catalog import iter_rows
from .paths import BUILD_DIR, GLOSSARY, STRICT_TERMS, TRANS_DIR

SKIP_NOTE = re.compile(r'保留原文|勿译|不译|不要翻|原文即可|identity')
CELL_SPLIT = re.compile(r'(?<!\\)\|')
KANJI = re.compile(r'[\u4e00-\u9fff]')
KATAKANA = re.compile(r'[\u30a0-\u30ff]')
BAD_JA = re.compile(r'[/\\`（）()\[\]<>「」『』=×·\d\s]')
BAD_ZH = re.compile(r'[/\\`\[\]<>=a-zA-Z0-9]')


def _ok_ja(s):
    if not (2 <= len(s) <= 12) or BAD_JA.search(s):
        return False
    if KANJI.search(s):
        return True
    return bool(KATAKANA.search(s)) and len(s) >= 4 and not re.search(r'[\u3040-\u309f]', s)


def _ok_zh(s):
    return 1 <= len(s) <= 12 and not BAD_ZH.search(s)


def build_terms(glossary=None, out=None):
    glossary = glossary or GLOSSARY
    out = out or os.path.join(BUILD_DIR, 'terms.tsv')
    rows = []
    for line in io.open(glossary, encoding='utf-8'):
        s = line.strip()
        if not s.startswith('|') or set(s) <= set('|-: '):
            continue
        cells = [c.strip() for c in CELL_SPLIT.split(s)[1:-1]]
        if len(cells) < 2:
            continue
        ja, zh = cells[0].strip('`* '), cells[1].strip('`* ')
        note = cells[2] if len(cells) > 2 else ''
        if SKIP_NOTE.search(note):
            continue
        if not _ok_ja(ja) or not _ok_zh(zh) or ja == zh:
            continue
        rows.append((ja, zh))

    seen = set()
    uniq = []
    for ja, zh in rows:
        if ja in seen:
            continue
        seen.add(ja)
        uniq.append((ja, zh))
    uniq.sort(key=lambda kv: -len(kv[0]))

    os.makedirs(os.path.dirname(out), exist_ok=True)
    with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# 日文\t中文\n')
        for ja, zh in uniq:
            f.write(f'{ja}\t{zh}\n')
    print(f'写出 {len(uniq)} 条术语 -> {out}')
    return uniq


def load_strict(path=None):
    path = path or STRICT_TERMS
    terms = []
    if not os.path.exists(path):
        return terms
    for line in io.open(path, encoding='utf-8'):
        line = line.rstrip('\n')
        if not line or line.startswith('#'):
            continue
        p = line.split('\t')
        if len(p) >= 2 and p[0] and p[1] and p[0] != p[1]:
            terms.append((p[0], p[1]))
    terms.sort(key=lambda kv: -len(kv[0]))
    return terms


def check_strict(target=None, top=20, all_files=False):
    target = target or TRANS_DIR
    terms = load_strict()
    total = 0
    hit = {}
    samples = {}

    for path, idx, obj, err in iter_rows(target):
        if err or not isinstance(obj, dict):
            continue
        if not all_files and not os.path.basename(path).startswith('script_'):
            continue
        src, dst = obj.get('original', ''), obj.get('text', '')
        if not src or not dst:
            continue
        total += 1
        if not KANJI.search(src):
            continue
        present = [(ja, zh) for ja, zh in terms if ja in src]
        if not present:
            continue
        for ja, zh in present:
            # 复合词优先：短词是另一个更长术语的一部分，且长术语的译法已出现时，不再单独要求短词
            if any(ja != j2 and ja in j2 and z2 in dst for j2, z2 in present):
                continue
            if zh not in dst:
                hit[ja] = hit.get(ja, 0) + 1
                samples.setdefault(ja, []).append((os.path.basename(path), idx, src, dst))
                break

    bad = sum(hit.values())
    print(f'术语 {len(terms)} 条，检查译文 {total} 条')
    print(f'疑似不一致 {bad} 条，涉及 {len(hit)} 个术语')
    if hit:
        print()
        for ja, n in sorted(hit.items(), key=lambda kv: -kv[1])[:top]:
            zh = dict(terms)[ja]
            print(f'  「{ja}」应译「{zh}」  未命中 {n} 处')
            for name, idx, src, dst in samples[ja][:1]:
                print(f'      {name}:{idx}')
                print(f'      原 {src[:56]}')
                print(f'      译 {dst[:56]}')
    return 1 if bad > 0 else 0
