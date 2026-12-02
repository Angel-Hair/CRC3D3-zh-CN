"""Python 工具的最小回归测试：python -m unittest discover -s tests"""
import io
import json
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tools'))

from l10n_lib import catalog, dump, script, verify  # noqa: E402

WORK = os.path.join(REPO, '.tmp', 'py-tests')


def write_jsonl(name, rows):
    path = os.path.join(WORK, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    return path


class TestDump(unittest.TestCase):
    def test_prefix_frames(self):
        pool = sorted(['abc', 'abcd', 'abcde', 'zzz'])
        self.assertEqual(dump.prefix_frame_count(pool, 'abc'), 2)
        self.assertEqual(dump.prefix_frame_count(pool, 'abcd'), 1)
        self.assertEqual(dump.prefix_frame_count(pool, 'zzz'), 0)

    def test_noise(self):
        self.assertTrue(dump.is_noise('■□'))
        self.assertTrue(dump.is_noise('12345'))
        self.assertTrue(dump.is_noise('ｱｱｱｱｱｱｱｱｱｱ'))
        self.assertFalse(dump.is_noise('閉じる'))

    def test_analyze_drops_frames(self):
        path = os.path.join(WORK, 'dump.txt')
        os.makedirs(WORK, exist_ok=True)
        with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('かしこまりました\nかしこまり\nかしこま\nかしこ\n設定画面\n')
        kept = dump.analyze([path], out=os.path.join(WORK, 'out.tsv'), max_report=0)
        self.assertIn('かしこまりました', kept)
        self.assertIn('設定画面', kept)
        self.assertNotIn('かしこま', kept)


class TestVerify(unittest.TestCase):
    def test_clean(self):
        target = os.path.join(WORK, 'clean')
        os.makedirs(target, exist_ok=True)
        write_jsonl(os.path.join('clean', 'a.jsonl'), [{'original': '閉じる', 'text': '关闭'}])
        errors, warns, total, unique = verify.check(target)
        self.assertEqual(errors, [])
        self.assertEqual(total, 1)
        self.assertEqual(unique, 1)

    def test_duplicate_conflict_and_kana(self):
        target = os.path.join(WORK, 'bad')
        os.makedirs(target, exist_ok=True)
        write_jsonl(os.path.join('bad', 'a.jsonl'), [
            {'original': '閉じる', 'text': '关闭'},
            {'original': '閉じる', 'text': '关上'},
            {'original': '次へ', 'text': 'つぎへ'},
        ])
        errors, _warns, _total, _unique = verify.check(target)
        joined = '\n'.join(errors)
        self.assertIn('同键不同译', joined)
        self.assertIn('残留假名', joined)

    def test_placeholder_mismatch(self):
        target = os.path.join(WORK, 'ph')
        os.makedirs(target, exist_ok=True)
        write_jsonl(os.path.join('ph', 'a.jsonl'), [{'original': '{0}枚', 'text': '张'}])
        errors, _warns, _total, _unique = verify.check(target)
        self.assertTrue(any('占位符' in e for e in errors))

    def test_literal_newline_escape(self):
        target = os.path.join(WORK, 'nl')
        os.makedirs(target, exist_ok=True)
        write_jsonl(os.path.join('nl', 'a.jsonl'), [{'original': '甲\\n乙', 'text': '第一\\n第二'}])
        errors, _warns, _total, _unique = verify.check(target)
        self.assertTrue(any('字面量' in e for e in errors))


class TestClassify(unittest.TestCase):
    """`classify` 决定一行会不会进对白批次，判错就等于永远不翻。"""

    def test_short_dialogue_is_not_moan(self):
        # 这些以前被旧判据（len<=4 或 小假名>=12%）判成拟声，一直显示日文
        for s in ('なんで？', 'え？', 'はい。', 'そっか。', 'わかったよ。それじゃ――',
                  'あ、そうだ。コースってどうなってるんだっけ？'):
            self.assertEqual(script.classify(s), 'dialogue', s)

    def test_real_moan_still_moan(self):
        for s in ('んっ', 'あぁぁ', 'はぁっ'):
            self.assertEqual(script.classify(s), 'moan', s)

    def test_kanji_or_engine_code(self):
        self.assertEqual(script.classify('容姿設定'), 'dialogue')
        self.assertEqual(script.classify('……。'), 'junk')
        self.assertEqual(script.classify('endif'), 'junk')


class TestScriptParsing(unittest.TestCase):
    """script.arc 里的系统消息与装饰分隔行。"""

    def test_js_unescape(self):
        self.assertEqual(script.js_unescape(r'一行目\n二行目'), '一行目\n二行目')
        self.assertEqual(script.js_unescape(r"it\'s"), "it's")
        self.assertEqual(script.js_unescape(r'a\\b'), 'a\\b')
        self.assertEqual(script.js_unescape('そのまま'), 'そのまま')

    def test_system_call(self):
        line = r'''@eval exp="CallSystemMessage('◆ミッション\nバーの店内で')"'''
        m = script.SYSTEM_CALL.search(line)
        self.assertIsNotNone(m)
        self.assertEqual(script.js_unescape(m.group(1)), '◆ミッション\nバーの店内で')

    def test_separator_detection(self):
        self.assertEqual(script.separator_text('--------オプション--------'), 'オプション')
        self.assertEqual(script.separator_text('〓〓女1人、男1人〓〓'), '女1人、男1人')
        self.assertIsNone(script.separator_text('普通の選択肢'))
        # `─`(U+2500) 在本作剧本里是正常破折号对白，不能被当成装饰分隔行
        self.assertIsNone(script.separator_text('──でも、気づいたの。怖いのは──'))

    def test_tsv_escape_roundtrip(self):
        for s in ('a\tb', 'a\nb', 'a\\b', '日本語\n二行目', '一行目\r\n二行目'):
            self.assertEqual(script._unesc(script._esc(s)), s)


class TestCatalog(unittest.TestCase):
    def test_load_table(self):
        target = os.path.join(WORK, 'cat')
        os.makedirs(target, exist_ok=True)
        write_jsonl(os.path.join('cat', 'a.jsonl'), [
            {'original': '閉じる', 'text': '关闭'},
            {'original': '開く', 'text': '打开'},
        ])
        table = catalog.load_table(target)
        self.assertEqual(table['閉じる'], '关闭')
        self.assertEqual(len(table), 2)


if __name__ == '__main__':
    unittest.main()
