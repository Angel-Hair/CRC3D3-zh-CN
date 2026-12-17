"""Python 工具的最小回归测试：python -m unittest discover -s tests"""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tools'))

from l10n_lib import catalog, csvtables, dump, menuassets, pairing, paths, script, spriterefs, uitextures, verify  # noqa: E402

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

    def test_noise_punctuation_and_numbers(self):
        for s in ('――', '…………。', '……。', '9999人', '99時間59分', '100％', '16:00 ～ 17:00'):
            self.assertTrue(dump.is_noise(s), s)
        self.assertFalse(dump.is_noise('ゲストランク'))

    def test_analyze_drops_frames(self):
        path = os.path.join(WORK, 'dump.txt')
        os.makedirs(WORK, exist_ok=True)
        with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('かしこまりました\nかしこまり\nかしこま\nかしこ\n設定画面\n')
        kept = dump.analyze([path], out=os.path.join(WORK, 'out.tsv'),
                            max_report=0, table={})
        self.assertIn('かしこまりました', kept)
        self.assertIn('設定画面', kept)
        self.assertNotIn('かしこま', kept)

    def test_analyze_drops_translated_values_and_name_variants(self):
        """dump 里"其实已经是中文"的行不该进待译清单。"""
        path = os.path.join(WORK, 'dump-zh.txt')
        os.makedirs(WORK, exist_ok=True)
        with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('关闭对话框\n关闭对话\n心露出挑战般的笑容。\n心露出挑战\n別の日本語\n')
        table = {'閉じる': '关闭对话框', '[HF]は挑む。': '[HF]露出挑战般的笑容。'}
        kept = dump.analyze([path], out=os.path.join(WORK, 'out-zh.tsv'),
                            max_report=0, table=table)
        self.assertNotIn('关闭对话框', kept)
        self.assertNotIn('关闭对话', kept)
        self.assertNotIn('心露出挑战般的笑容。', kept)
        self.assertNotIn('心露出挑战', kept)
        self.assertIn('別の日本語', kept)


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


class TestPairing(unittest.TestCase):
    """译文配对前的四类校验。"""

    def test_clean(self):
        self.assertEqual(pairing.validate(['こんにちは', '「はい」'], ['你好', '「是的」']), [])

    def test_line_count(self):
        p = pairing.validate(['a', 'b'], ['甲'])
        self.assertTrue(any('行数不一致' in x for x in p))

    def test_kana_detected_but_middle_dot_allowed(self):
        self.assertTrue(any('假名' in x for x in pairing.validate(['あ'], ['あ'])))
        self.assertEqual(pairing.validate(['服・靴'], ['服装・鞋']), [])

    def test_allow_same_skips_kana(self):
        self.assertEqual(pairing.validate(['あああ'], ['あああ'], allow_same=True), [])

    def test_placeholder_mismatch(self):
        p = pairing.validate(['値は{0}です'], ['值是'])
        self.assertTrue(any('占位符' in x for x in p))

    def test_engine_tokens_ignore_display_brackets(self):
        p = pairing.validate(['[F1で開閉]'], ['[F1 开关]'], token_pattern=pairing.ENGINE_TOKEN)
        self.assertEqual(p, [])

    def test_misalignment_detected(self):
        src = ['「あ」'] * 20
        dst = ['「甲」'] * 5 + ['乙'] * 15
        p = pairing.validate(src, dst)
        self.assertTrue(any('错位' in x for x in p))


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


class TestCsvUsable(unittest.TestCase):
    """数据表里混着的条件表达式不能当文案。"""

    def test_logic_expression_filtered(self):
        self.assertFalse(csvtables._usable(
            "GetManFlag('ロマンス解禁') && GetMaidStatus('maid:0', '絆:レベル') >= 4"))
        self.assertFalse(csvtables._usable("IsFlag() || なにか"))
        self.assertTrue(csvtables._usable('ロマンスポイント『CRC Grand Pool B2F ソファ』'))
        self.assertTrue(csvtables._usable('閉じる'))
        self.assertFalse(csvtables._usable('あ'))


class TestScriptHelpers(unittest.TestCase):
    def test_choice_entry(self):
        entry = script.choice_entry('@ChoicesSet label="*キス_T01" text="キス_T01"')
        self.assertEqual(entry, ('*キス_T01', 'キス_T01'))
        self.assertIsNone(script.choice_entry('@ChoicesSet label="a"'))
        self.assertEqual(script.tag_text('@ChoicesSet label="a" text="选项"'), '选项')

    def test_code_line_filtered(self):
        # 剧本里少数裸 JS 行以前会被当成对白切进批次
        self.assertFalse(script.is_text_line('return flag == 0 || ("" + flag).toLowerCase() == "false";'))
        self.assertFalse(script.is_text_line('|| IsUnreadLoverRoute("笑顔")'))
        self.assertTrue(script.is_text_line('普通のセリフ'))

    def test_js_library_and_kag_comment_filtered(self):
        """1.3.7 剧本内嵌 JS 库与 `:` 注释行不能当文案。"""
        for s in ('// ヒロインの性格名から、恋人ルートの既読フラグ名を組み立てる。',
                  'function HasUnreadLoverRoute()', 'class Vector2',
                  'var flag = GetUserFlag(GetLoverRouteReadFlagName(heroine));',
                  'return "既読_" + heroine + "＿恋人";', '}', '{', '} else {',
                  ':@MotionOffset target="maid:0" add="DouPer:min=(0,0.03,0)"',
                  ':\t@ChoicesSet label="*オナニー２" text="オナニー２"'):
            self.assertFalse(script.is_text_line(s), s)
        for s in ('普通のセリフ', '……そう、なの？', '「これは台詞」', '１人目'):
            self.assertTrue(script.is_text_line(s), s)

    def test_default_arc(self):
        tmp = tempfile.mkdtemp(prefix='crc3d3-arc-')
        try:
            game = os.path.join(tmp, 'game')
            os.makedirs(os.path.join(game, 'GameData'))
            with open(os.path.join(game, paths.GAME_EXE), 'w'):
                pass
            arc = os.path.join(game, 'GameData', 'script.arc')
            with open(arc, 'w'):
                pass
            self.assertEqual(script.default_arc(game), arc)
            with self.assertRaises(SystemExit):
                script.default_arc(os.path.dirname(tmp))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestTextureNames(unittest.TestCase):
    """贴图清单与文件名：空格、gacha 改名、_编号 重复项、PNG 头读取。"""

    def test_normalize_and_canonical(self):
        self.assertEqual(uitextures.normalize('sns_button_check 1'), 'sns_button_check_1')
        self.assertEqual(uitextures.normalize('  nw_ok  '), 'nw_ok')
        self.assertEqual(uitextures.canonical('gacha_button_back'), 'capsuletoy_button_back')
        self.assertEqual(uitextures.canonical('nw_ok'), 'nw_ok')

    def test_candidates_order(self):
        self.assertEqual(uitextures._candidates('gacha_button_back'),
                         ['gacha_button_back', 'capsuletoy_button_back'])
        self.assertEqual(uitextures._candidates('photo_data_title_load_9219'),
                         ['photo_data_title_load_9219', 'photo_data_title_load'])
        self.assertEqual(uitextures._candidates('capsuletoy_button_prize'),
                         ['capsuletoy_button_prize'])

    def test_png_size_from_header(self):
        import struct
        data = (b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\rIHDR'
                + struct.pack('>II', 640, 480) + b'\x08\x06\x00\x00\x00')
        self.assertEqual(uitextures._png_size_bytes(data), (640, 480))
        self.assertEqual(uitextures._png_size_bytes(b'not a png'), (0, 0))

        tmp = tempfile.mkdtemp(prefix='crc3d3-png-')
        try:
            path = os.path.join(tmp, 'a.png')
            with open(path, 'wb') as f:
                f.write(data)
            self.assertEqual(uitextures.png_size(path), (640, 480))
            self.assertEqual(uitextures.png_size(os.path.join(tmp, 'none.png')), (0, 0))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_unchanged_source_with_new_manifest_size(self):
        """1.3.7 起 sprite 矩形加了透明内边距；旧尺寸原图仍算未改动，不能报尺寸不符。"""
        from unittest import mock
        data = (b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\rIHDR'
                + struct.pack('>II', 640, 480) + b'\x08\x06\x00\x00\x00')
        tmp = tempfile.mkdtemp(prefix='crc3d3-unchanged-')
        try:
            with open(os.path.join(tmp, 'foo.png'), 'wb') as f:
                f.write(data)
            manifest = {'foo': {'sprite': 'foo', 'w': 700, 'h': 500,
                                'bundle': 'data.unity3d', 'sources': ['foo']}}
            with mock.patch.object(uitextures, '_source_bytes',
                                   side_effect=lambda n: data if n == 'foo' else None):
                result = uitextures.audit(tmp, manifest)
            self.assertEqual(result['unchanged'], ['foo'])
            self.assertEqual(result['bad_size'], [])
            self.assertEqual(result['got'], {})
            self.assertEqual(result['pending'], [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestGameDirResolution(unittest.TestCase):
    """游戏目录解析：显式 > 环境变量 > .gamepath > game/ > 同级目录。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='crc3d3-paths-')
        self.repo = os.path.join(self.tmp, 'repo')
        os.makedirs(self.repo)
        self._saved_env = os.environ.pop(paths.ENV_GAME_DIR, None)

    def tearDown(self):
        os.environ.pop(paths.ENV_GAME_DIR, None)
        if self._saved_env is not None:
            os.environ[paths.ENV_GAME_DIR] = self._saved_env
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_game(self, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(path, exist_ok=True)
        with open(os.path.join(path, paths.GAME_EXE), 'w'):
            pass
        return path

    def set_gamepath(self, text):
        with open(os.path.join(self.repo, paths.GAMEPATH_NAME), 'w', encoding='utf-8') as f:
            f.write(text)

    def test_explicit_wins(self):
        explicit = self.make_game('explicit')
        other = self.make_game('other')
        os.environ[paths.ENV_GAME_DIR] = other
        self.set_gamepath(other)
        got, source = paths.resolve_game_dir_info(explicit, self.repo)
        self.assertEqual(got, explicit)
        self.assertEqual(source, '--game')

    def test_env_over_gamepath(self):
        gamepath = self.make_game('gamepath')
        env = self.make_game('env')
        self.set_gamepath(gamepath)
        os.environ[paths.ENV_GAME_DIR] = env
        got, source = paths.resolve_game_dir_info(None, self.repo)
        self.assertEqual(got, env)
        self.assertEqual(source, 'env:' + paths.ENV_GAME_DIR)

    def test_gamepath_relative_to_repo(self):
        relative = os.path.join('games', 'crc3d3')
        expected = self.make_game('repo', 'games', 'crc3d3')
        self.set_gamepath(relative)
        self.assertEqual(paths.resolve_game_dir(None, self.repo), expected)

    def test_game_dir_fallback(self):
        expected = self.make_game('repo', 'game')
        self.assertEqual(paths.resolve_game_dir(None, self.repo), expected)

    def test_sibling_autodetect(self):
        expected = self.make_game('crc3d3')
        self.assertEqual(paths.resolve_game_dir(None, self.repo), expected)

    def test_missing_raises(self):
        with self.assertRaises(paths.GameDirNotFound):
            paths.resolve_game_dir(None, self.repo)

    def test_invalid_explicit_does_not_fall_through(self):
        self.make_game('crc3d3')          # 同级目录里其实有一个可用的
        with self.assertRaises(paths.GameDirNotFound):
            paths.resolve_game_dir(os.path.join(self.tmp, 'nope'), self.repo)

    def test_invalid_env_does_not_fall_through(self):
        self.make_game('crc3d3')
        os.environ[paths.ENV_GAME_DIR] = os.path.join(self.tmp, 'nope')
        with self.assertRaises(paths.GameDirNotFound):
            paths.resolve_game_dir(None, self.repo)


class TestSpriteRefs(unittest.TestCase):
    """spriterefs 的纯逻辑部分（不依赖 UnityPy / 游戏文件）。"""

    def test_walk_pptrs_flat(self):
        node = {'a': {'m_FileID': 1, 'm_PathID': 5}, 'b': 3}
        self.assertEqual(spriterefs.walk_pptrs(node), [(1, 5)])

    def test_walk_pptrs_nested_and_stop(self):
        # PPtr 内部不再下钻；列表/字典都要遍历到
        node = {'m_Objects': [{'m_Object': {'m_FileID': 0, 'm_PathID': 7}}, {'x': 1}],
                'n': {'deep': [{'m_PathID': 9}]}}
        self.assertEqual(sorted(spriterefs.walk_pptrs(node)), [(0, 7), (0, 9)])

    def test_walk_pptrs_none(self):
        self.assertEqual(spriterefs.walk_pptrs({'a': None}), [])

    def test_target_base_name(self):
        class Ext(object):
            def __init__(self, path):
                self.path = path

        externals = [Ext('archive:/CAB-abc/CAB-abc'), Ext('sharedassets0.assets')]
        self.assertEqual(spriterefs.target_base_name('data.unity3d', externals, 0), 'data.unity3d')
        self.assertEqual(spriterefs.target_base_name('data.unity3d', externals, 1), 'CAB-abc')
        self.assertEqual(spriterefs.target_base_name('data.unity3d', externals, 2), 'sharedassets0.assets')
        # 越界/无 externals 时宁可漏计，不按 pathID 猜
        self.assertIsNone(spriterefs.target_base_name('data.unity3d', externals, 3))
        self.assertIsNone(spriterefs.target_base_name('data.unity3d', None, 1))

    def test_target_base_name_file_name_attr(self):
        class Ext(object):
            def __init__(self):
                self.fileName = 'sub/assets.assets'

        self.assertEqual(spriterefs.target_base_name('x', [Ext()], 1), 'assets.assets')

    def test_merge_canonical(self):
        raw = {'gacha_button_back': 2, 'sns_button_check 1': 1, 'plain': 3}
        merged = spriterefs.merge_canonical(raw)
        self.assertEqual(merged['capsuletoy_button_back'], 2)
        self.assertEqual(merged['sns_button_check_1'], 1)
        self.assertEqual(merged['plain'], 3)

    def test_classify_without_baseline(self):
        manifest = {'a': {}, 'b': {}}
        current = {'a': 2}
        report = spriterefs.classify(manifest, current)
        self.assertEqual(report['targets'], 2)
        self.assertEqual(report['targets_referenced'], 1)
        self.assertEqual([x[0] for x in report['targets_unreferenced']], ['b'])
        self.assertEqual(report['lost'], [])

    def test_classify_with_baseline(self):
        manifest = {'a': {}, 'b': {}, 'c': {}}
        baseline = {'a': 1, 'b': 1, 'c': 0, 'z': 4}
        current = {'a': 2, 'b': 0, 'c': 1, 'y': 5}
        report = spriterefs.classify(manifest, current, baseline, {'b': 'shipped'})
        # z 不在清单里也要报：可能是被删掉/改名的资源
        self.assertEqual([x[0] for x in report['lost']], ['b', 'z'])
        self.assertEqual(report['lost'][0][2], 'shipped')
        self.assertEqual(report['lost'][1][2], '')
        self.assertEqual([x[0] for x in report['gained']], ['c', 'y'])
        self.assertEqual([x[0] for x in report['count_changed']], ['a'])

    def test_classify_asset_state(self):
        """资源还在包里但引用归零，与资源被删要区分开。"""
        manifest = {'still_here': {}, 'gone': {}, 'never_ref': {}}
        baseline = {'still_here': 2, 'gone': 3, 'never_ref': 0}
        current = {}
        current_assets = {'still_here', 'never_ref'}
        report = spriterefs.classify(manifest, current, baseline, {},
                                     current_assets, {'still_here', 'gone'})
        lost = {k: asset for k, _old, _st, asset in report['lost']}
        self.assertEqual(lost['still_here'], 'present')   # 图还在、没人引用 → 典型弃用
        self.assertEqual(lost['gone'], 'removed')         # 图都删了
        self.assertEqual(len(report['lost']), 2)
        self.assertEqual(report['assets'], 2)
        # 无引用且从未被引用过的目标：asset 仍标 present
        unref = {k: asset for k, _st, _old, asset in report['targets_unreferenced']}
        self.assertEqual(unref['never_ref'], 'present')

    def test_classify_without_asset_info(self):
        report = spriterefs.classify({'x': {}}, {}, {'x': 1})
        self.assertEqual(report['lost'][0][3], '')

    def test_classify_gained_not_counted_as_lost(self):
        report = spriterefs.classify({}, {'onlynew': 3}, {})
        self.assertEqual(report['lost'], [])
        self.assertEqual([x[0] for x in report['gained']], ['onlynew'])


class TestMenuAssets(unittest.TestCase):
    """`.menuassets` 解码：LZ4BlockArray(ext98) / 未压缩 两种线格式。

    样本全部现场构造，不依赖游戏文件——CI 里没有编辑器目录。
    """

    @staticmethod
    def _frame(payload, compress=True):
        """把 MessagePack 载荷包成 MessagePack-CSharp 的 LZ4BlockArray 或裸数组。"""
        import lz4.block
        import msgpack

        if not compress:
            return payload          # 未压缩：整份文档就是一个普通 MessagePack 数组
        block = lz4.block.compress(payload, store_size=False)
        sizes = msgpack.packb(len(payload))
        return (b'\x92'                                   # fixarray(2)
                + bytes([0xc7, len(sizes), menuassets.SLOT_LZ4_ARRAY]) + sizes
                + b'\xc6' + struct.pack('>I', len(block)) + block)

    @staticmethod
    def _payload(menus, container='parts.menuassets'):
        import msgpack
        return msgpack.packb([container, menus])

    @staticmethod
    def _menu(width=32, **fields):
        """造一条 indexed array；未指定的槽位留空（None）。"""
        array = [None] * width
        for name, value in fields.items():
            array[menuassets.SLOTS.index(name)] = value
        return array

    def test_decode_lz4_block_array(self):
        menu = self._menu(fileName='crc_skirt_i_.menu', itemName='スカート',
                          infoText='スカートです。', categoryText='skirt')
        doc = menuassets.decode(self._frame(self._payload([menu])))
        self.assertEqual(doc['fileName'], 'parts.menuassets')
        self.assertEqual(len(doc['menus']), 1)
        self.assertEqual(doc['menus'][0]['itemName'], 'スカート')
        self.assertEqual(doc['menus'][0]['categoryText'], 'skirt')
        self.assertEqual(doc['menus'][0]['_width'], 32)

    def test_decode_uncompressed_array(self):
        """不可压缩的小文件游戏直接写裸 MessagePack，解压函数必须原样放行。"""
        menu = self._menu(width=21, itemName='無し')
        data = self._frame(self._payload([menu]), compress=False)
        self.assertEqual(menuassets.decompress(data), data)
        doc = menuassets.decode(data)
        self.assertEqual(doc['menus'][0]['itemName'], '無し')
        # 宽度 21 的旧格式只到 defineFirst，后面的槽位不该出现
        self.assertNotIn('attribute', doc['menus'][0])
        self.assertEqual(doc['menus'][0]['defineFirst'], None)

    def test_normalize_bytes_survives_binary(self):
        """UnityPy 会把 TextAsset 按 UTF-8 解码，必须能逐字节还原。"""
        raw = self._frame(self._payload([self._menu(itemName='あ')]))
        as_str = raw.decode('utf-8', 'surrogateescape')
        self.assertEqual(menuassets.normalize_bytes(as_str), raw)
        # 用 replace 就会把二进制变成 '?'，这正是以前的坑
        self.assertNotEqual(menuassets.normalize_bytes(raw.decode('utf-8', 'replace')), raw)

    def test_strings_extracts_name_and_info(self):
        menus = [
            self._menu(fileName='a.menu', itemName='ブラ', infoText='ブラです。', categoryText='bra'),
            self._menu(fileName='b.menu', itemName='', infoText='  ', categoryText='bra'),
        ]
        doc = menuassets.decode(self._frame(self._payload(menus)))
        got = menuassets.strings(doc)
        self.assertIn(('ブラ', 'name', 'bra', 'a.menu'), got)
        self.assertIn(('ブラです。', 'info', 'bra', 'a.menu'), got)
        self.assertEqual(len(got), 2)          # 空串与纯空白不入列

    def test_decode_rejects_broken_payload(self):
        with self.assertRaises(menuassets.MenuAssetsError):
            menuassets.decode(b'\x92\xc7\x01\x62\xcd\x03\xe8')     # 声明 1 块却没有 bin
        with self.assertRaises(menuassets.MenuAssetsError):
            import msgpack
            menuassets.decode(msgpack.packb(['ok', 'not-a-list']))  # MenuAssets[1] 不是数组

    def test_slot_table_matches_known_widths(self):
        """槽位语义来自 MeidoSerialization；KCES 用到 30，KCES2 追加 31(hairMake)。"""
        self.assertEqual(menuassets.SLOTS[4], 'itemName')
        self.assertEqual(menuassets.SLOTS[6], 'infoText')
        self.assertEqual(menuassets.SLOTS[13], 'categoryText')
        self.assertEqual(menuassets.SLOTS[31], 'hairMake')
        self.assertIsNone(menuassets.SLOTS[24])       # C# 侧没有成员


if __name__ == '__main__':
    unittest.main()
