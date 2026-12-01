"""译文表加载与共用正则。"""
import glob
import io
import json
import os
import re

from .paths import TRANS_DIR

# 只查真正的假名文字；U+30FB(・) 是中文也在用的分隔符，U+30FC(ー) 同理排除
KANA = re.compile(r'[\u3041-\u309f\u30a1-\u30fa\u30fd-\u30fe]')
PLACEHOLDER = re.compile(r'\{\d+(?::[^}]*)?\}|\[[A-Z]{2}\]|<[^>]+>')


def jsonl_files(target=None):
    target = target or TRANS_DIR
    return sorted(glob.glob(os.path.join(target, '*.jsonl')))


def iter_rows(target=None):
    """逐行产出 (path, line_no, obj, error)。"""
    for path in jsonl_files(target):
        with io.open(path, encoding='utf-8') as f:
            for idx, line in enumerate(f, 1):
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                try:
                    obj = json.loads(line)
                except Exception as e:
                    yield path, idx, None, e
                    continue
                yield path, idx, obj, None


def load_table(target=None):
    """original -> text。后加载覆盖先加载，与插件行为一致。"""
    table = {}
    for _path, _idx, obj, err in iter_rows(target):
        if err or not isinstance(obj, dict):
            continue
        src = obj.get('original')
        dst = obj.get('text')
        if isinstance(src, str) and isinstance(dst, str):
            table[src] = dst
    return table


def dump_escape(s):
    return (s or '').replace('\r', '\\r').replace('\n', '\\n')
