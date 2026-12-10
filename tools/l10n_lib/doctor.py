"""`l10n.py doctor`：一条命令自检环境。

换机器、换游戏目录、给 Issue 排障时先跑它：游戏目录解析结果、关键文件、
Python 依赖、译文表规模一次看全。
"""
import importlib
import io
import json
import os
import sys

from . import catalog
from .paths import ROOT, TRANS_DIR, GameDirNotFound, resolve_game_dir_info

CHECK_FILES = (
    ('CRC 3D 3.exe', '游戏主程序'),
    (os.path.join('CRC 3D 3_Data', 'Managed', 'Unity.TextMeshPro.dll'), '游戏程序集（编译 / 代码字面量）'),
    (os.path.join('GameData', 'script.arc'), '剧本对白'),
    (os.path.join('GameData', 'assets', 'csv.aba'), '数据表'),
    (os.path.join('CRC 3D 3_Data', 'data.unity3d'), 'UI 预制体'),
    (os.path.join('kcesplg_crc3d3', 'GameData', 'assets', 'language.aba'), '角色编辑器语言表'),
    (os.path.join('BepInEx', 'core', 'BepInEx.dll'), 'BepInEx 5'),
)

DEPS = ('UnityPy', 'msgpack', 'lz4', 'TypeTreeGeneratorAPI', 'fontTools')


def _dep_version(name):
    try:
        mod = importlib.import_module(name)
    except Exception as e:
        return None, str(e)
    ver = getattr(mod, '__version__', None) or getattr(mod, 'version', None)
    if isinstance(ver, tuple):
        ver = '.'.join(str(x) for x in ver)
    return str(ver or 'ok'), None


def _read_build_info():
    path = os.path.join(ROOT, 'dist', 'BepInEx', 'plugins', 'Crc3d3ChineseFont', 'build-info.json')
    try:
        with io.open(path, encoding='utf-8') as f:
            return json.load(f).get('version', '?')
    except Exception:
        return None


def run(game_arg=None):
    print('== CRC3D3 汉化工具箱自检 ==')
    print('仓库目录    %s' % ROOT)
    print('Python      %s (%s)' % (sys.version.split()[0], sys.executable))

    ok = True
    game = None
    try:
        game, source = resolve_game_dir_info(game_arg)
    except GameDirNotFound as e:
        print('游戏目录    未找到')
        print(str(e))
        ok = False

    if game:
        print('游戏目录    %s  （来源：%s）' % (game, source))
        for rel, desc in CHECK_FILES:
            hit = os.path.exists(os.path.join(game, rel))
            print('  %s %-52s %s' % ('✓' if hit else '✗', rel, desc))
            if not hit and rel in ('CRC 3D 3.exe', os.path.join('GameData', 'script.arc')):
                ok = False

    print('依赖')
    for name in DEPS:
        ver, err = _dep_version(name)
        print('  %s %-22s %s' % ('✓' if ver else '✗', name, ver or ('未安装：%s' % err)))
        if name in ('UnityPy', 'msgpack', 'lz4'):
            ok = ok and bool(ver)

    files = catalog.jsonl_files()
    try:
        keys = len(catalog.load_table())
    except Exception:
        keys = 0
    print('译文        %d 文件 / %d 键  （%s）' % (len(files), keys, os.path.relpath(TRANS_DIR, ROOT)))
    version = _read_build_info()
    print('dist        %s' % (version or '缺少 build-info.json（先跑 build\\build.ps1）'))
    print('结果        %s' % ('就绪' if ok else '有问题，见上面的 ✗'))
    return 0 if ok else 1
