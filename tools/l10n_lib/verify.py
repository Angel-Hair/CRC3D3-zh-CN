"""校验 translations/zh-CN/*.jsonl。

错误（必须修）：
  J1 JSON 非法 / 字段缺失
  J2 同一 original 在不同文件里译文不同（加载顺序会决定结果）
  J3 译文残留日文假名（`・` 分隔符与「原文即译文」的占位串除外）
  J4 占位符 / 富文本标签数量与原文不一致
  J5 换行数量与原文不一致
  J6 文件带 BOM 或使用 CRLF

警告（可忽略）：
  W1 重复但译文相同
  W2 译文明显偏长
  W3 译文含零宽/控制字符
"""
import io
import os
import re

from .catalog import KANA, PLACEHOLDER, jsonl_files
from .pairing import ENGINE_TOKEN
from .paths import TRANS_DIR

BRACKET = re.compile(r'\[[^\[\]\n]{1,60}\]')


def _kces_file(name):
    """角色编辑器的译文文件：方括号是显示文本，不是占位符。

    这套文件单独发一个包，与本体译文互不可见，所以重键判定要分开做：
    两边对同一个日文串给出不同译法是设计允许的（语境不同），见 kces_overrides.tsv。
    """
    return name.startswith('kces_')


def check(target=None):
    target = target or TRANS_DIR
    errors = []
    warns = []
    seen = {}
    total = 0

    files = jsonl_files(target)
    if not files:
        return [], [f'目录下没有 jsonl：{target}'], 0, 0

    for path in files:
        name = os.path.basename(path)
        with io.open(path, 'rb') as fh:
            raw = fh.read()

        if raw[:3] == b'\xef\xbb\xbf':
            errors.append(f'{name}: 文件带 BOM')
        if b'\r\n' in raw:
            errors.append(f'{name}: 使用 CRLF 换行')

        for idx, line in enumerate(raw.decode('utf-8').split('\n'), 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            total += 1
            try:
                import json
                obj = json.loads(line)
            except Exception as e:
                errors.append(f'{name}:{idx} JSON 解析失败 {e}')
                continue

            src = obj.get('original')
            dst = obj.get('text')
            if not isinstance(src, str) or not isinstance(dst, str) or not src or not dst:
                errors.append(f'{name}:{idx} 字段缺失或为空')
                continue

            where = f'{name}:{idx}'
            slot = (1 if _kces_file(name) else 0, src)
            if slot in seen:
                prev_where, prev_dst = seen[slot]
                if prev_dst != dst:
                    errors.append(f'{where} 与 {prev_where} 同键不同译：{src[:24]}')
                else:
                    warns.append(f'{where} 与 {prev_where} 重复（译文相同）')
            else:
                seen[slot] = (where, dst)

            if src != dst and KANA.search(dst):
                errors.append(f'{where} 译文残留假名：{dst[:30]}')

            if len(PLACEHOLDER.findall(src)) != len(PLACEHOLDER.findall(dst)):
                errors.append(f'{where} 占位符/标签数量不一致：{src[:40]}')

            # 从 dump 直接抄来的条目常带字面量 \n；游戏里是多行文本，键永远匹配不上
            if '\\n' in src or '\\r' in src or '\\n' in dst or '\\r' in dst:
                errors.append(f'{where} 含字面量 \\n/\\r，应改成真实换行：{src[:40]}')

            # 方括号：剧本里是 [HF]/[SF] 这类引擎占位符，必须原样保留；
            # 角色编辑器文本里的方括号是给人看的（`[F1で開閉]`），要跟着译。
            if _kces_file(name):
                if sorted(ENGINE_TOKEN.findall(src)) != sorted(ENGINE_TOKEN.findall(dst)):
                    errors.append(f'{where} 占位符不一致：{src[:40]}')
            elif sorted(BRACKET.findall(src)) != sorted(BRACKET.findall(dst)):
                errors.append(f'{where} 方括号占位符不一致：{src[:40]}')

            if src.count('\n') != dst.count('\n'):
                errors.append(f'{where} 换行数量不一致：{src[:40]}')

            if len(dst) > max(12, int(len(src) * 1.6)):
                warns.append(f'{where} 译文偏长 {len(src)}→{len(dst)}：{dst[:24]}')

            bad = [c for c in dst if (ord(c) < 0x20 and c not in '\n\t') or c in ('\u200b', '\u200c', '\u200d')]
            if bad:
                warns.append(f'{where} 译文含零宽/控制字符 {len(bad)} 个')

    return errors, warns, total, len(seen)


def run(target=None, show=40):
    errors, warns, total, unique = check(target)
    print(f'合计 {total} 条，唯一原文 {unique} 条')
    print(f'错误 {len(errors)}，警告 {len(warns)}')

    if errors:
        print('\n错误：')
        for e in errors[:show]:
            print('  -', e)
    if warns:
        print('\n警告（前 10 条）：')
        for w in warns[:10]:
            print('  -', w)

    return 1 if errors else 0
