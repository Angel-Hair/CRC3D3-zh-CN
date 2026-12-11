"""译文配对的公共校验。

剧本对白和角色编辑器词条都走同一条路：译者只写纯译文（一行对一行），
由脚本与原文配对。配对必须挡住四类问题，否则译文表会静默错乱：

  1. 行数不一致 / 有空行          —— 转录过程出错
  2. 译文残留日文假名              —— 漏译或没译完
  3. 占位符数量或种类变了          —— 运行时会缺参数或露出标记
  4. 整段错位（行数对但内容挪了位）—— 比较每行的结构标点特征，失配率突升

第 4 条是这套校验里唯一能发现"行数对得上但整批跑偏"的手段，代价极低。
"""
import collections
import io
import json
import re

from .catalog import KANA

BRACKET = re.compile(r'\[[^\[\]\n]{1,60}\]')
# 剧本里的占位符有三种写法：方括号（[HF]、[tmp[0]]）、花括号、百分号。
PLACEHOLDER_ANY = re.compile(r'\[[^\]]*\]|\{[^}]*\}|%[^%\s]{1,24}%')
# 只认引擎真的会替换的那几个。编辑器文本里的方括号是给人看的（如 `[F1で開閉]`），
# 按方括号内容比对会误报。
ENGINE_TOKEN = re.compile(r'\[(?:HLF|HF|HL|HN|SF)\d*\]|\{[^}]*\}|%[^%\s]{1,24}%')
STRUCT = '「」『』…！？'
STRIP = re.compile(r'[\s…。、・！？!?ー~～「」『』,.\-—]+')

# 结构失配率超过这个比例就判定为整段错位
MISALIGN_RATE = 0.10


def token_signature(s, pattern=PLACEHOLDER_ANY):
    """占位符的多重集合，用来逐行比对。"""
    return collections.Counter(pattern.findall(s))


def signature(s):
    return tuple(s.count(c) for c in STRUCT)


def find_shift(src, dst, window=12):
    """找到错位的起点行号（0 起）；没有成片的失配就返回 None。"""
    mism = [i for i in range(min(len(src), len(dst))) if signature(src[i]) != signature(dst[i])]
    if not mism:
        return None
    run_start = mism[0]
    prev = mism[0]
    for i in mism[1:]:
        if i - prev > 3:
            run_start = i
        elif i - run_start + 1 >= window:
            return run_start
        prev = i
    return run_start if len(mism) >= window else None


def validate(src, dst, allow_same=False, token_pattern=PLACEHOLDER_ANY):
    """返回问题描述列表；空列表表示通过。src/dst 行数可以不等，会先报行数。

    allow_same=True 时，与原文完全相同的行跳过残留假名与占位符检查：
    术语表里明确要求保留原文的串（拟声、字符集样本、英文店名）属于这类。
    token_pattern 决定哪些记号算占位符：剧本对白用 PLACEHOLDER_ANY，编辑器文本用 ENGINE_TOKEN。
    """
    problems = []
    if len(src) != len(dst):
        problems.append('行数不一致：原文 %d 行，译文 %d 行' % (len(src), len(dst)))

    def kept(i):
        return allow_same and i < len(src) and dst[i].strip() == src[i].strip()

    empty = [i + 1 for i, d in enumerate(dst) if not d.strip()]
    if empty:
        problems.append('译文有 %d 行为空：%s' % (len(empty), empty[:10]))

    kana = [i + 1 for i, d in enumerate(dst) if KANA.search(d) and not kept(i)]
    if kana:
        problems.append('译文含日文假名 %d 行：%s' % (len(kana), kana[:10]))

    if len(src) == len(dst):
        bad = [i + 1 for i in range(len(src))
               if token_signature(src[i], token_pattern) != token_signature(dst[i], token_pattern)
               and not kept(i)]
        if bad:
            problems.append('占位符不一致 %d 行：%s' % (len(bad), bad[:10]))

        n = sum(1 for i in range(len(src)) if signature(src[i]) != signature(dst[i])
                and not kept(i))
        rate = n / max(1, len(src))
        if rate > MISALIGN_RATE:
            shift = find_shift(src, dst)
            problems.append('疑似行错位：结构失配 %d/%d = %.1f%%' % (n, len(src), rate * 100)
                            + ('，错位起点约第 %d 行' % (shift + 1) if shift is not None else ''))
    return problems


def read_plain_lines(path):
    lines = [ln.rstrip('\n').strip() for ln in io.open(path, encoding='utf-8')]
    while lines and lines[-1] == '':
        lines.pop()
    return lines


def write_jsonl(path, src, dst):
    n = min(len(src), len(dst))
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        for i in range(n):
            f.write(json.dumps({'original': src[i], 'text': dst[i]}, ensure_ascii=False) + '\n')
    return n
