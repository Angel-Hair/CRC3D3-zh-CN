"""`l10n.py doctor`：一条命令自检环境。

换机器、换游戏目录、给 Issue 排障时先跑它：两个目录的解析结果、关键文件、
Python 依赖、译文表规模一次看全。

游戏本体与角色编辑器是两套目录，分别报告；编辑器没配好不影响本体那部分。
"""
import importlib
import io
import json
import os
import sys

from . import catalog
from .paths import (ROOT, TRANS_DIR, GameDirNotFound, KcesDirNotFound,
                    resolve_game_dir_info, resolve_kces_dir_info)

GAME_FILES = (
    ('CRC 3D 3.exe', '游戏主程序'),
    (os.path.join('CRC 3D 3_Data', 'Managed', 'Unity.TextMeshPro.dll'), '游戏程序集（编译 / 代码字面量）'),
    (os.path.join('GameData', 'script.arc'), '剧本对白'),
    (os.path.join('GameData', 'assets', 'csv.aba'), '数据表'),
    (os.path.join('CRC 3D 3_Data', 'data.unity3d'), 'UI 预制体'),
    (os.path.join('BepInEx', 'core', 'BepInEx.dll'), 'BepInEx 5（本体的）'),
)

KCES_FILES = (
    ('CR EditSystem.exe', '编辑器主程序'),
    (os.path.join('CR EditSystem_Data', 'Managed', 'Assembly-CSharp.dll'), '程序集（字面量提取 / 编译）'),
    (os.path.join('CR EditSystem_Data', 'Managed', 'Unity.TextMeshPro.dll'), '编译用程序集'),
    (os.path.join('GameData', 'assets', 'language.aba'), 'I2 语言表'),
    (os.path.join('BepInEx', 'core', 'BepInEx.dll'), 'BepInEx 5（编辑器的，可选）'),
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


def _build_info(product):
    path = os.path.join(ROOT, 'dist', 'BepInEx', 'plugins', 'Crc3d3ChineseFont', 'build-info.json')
    if product == 'kces':
        path = os.path.join(ROOT, 'dist', 'kces', 'BepInEx', 'plugins', 'Crc3d3KcesZh', 'build-info.json')
    try:
        with io.open(path, encoding='utf-8') as f:
            return json.load(f).get('version', '?')
    except Exception:
        return None


def _report_dir(title, resolver, not_found, files, required):
    """打印一个目录的解析结果与关键文件。返回 (目录或 None, 是否必需项齐全)。"""
    print(title)
    try:
        path, source = resolver()
    except not_found as e:
        print('  未找到')
        print(str(e))
        return None, False

    print('  %s  （来源：%s）' % (path, source))
    ok = True
    for rel, desc in files:
        hit = os.path.exists(os.path.join(path, rel))
        print('  %s %-52s %s' % ('✓' if hit else '✗', rel, desc))
        if not hit and rel in required:
            ok = False
    return path, ok


def run(game_arg=None, kces_arg=None):
    print('== CRC3D3 汉化工具箱自检 ==')
    print('仓库目录    %s' % ROOT)
    print('Python      %s (%s)' % (sys.version.split()[0], sys.executable))

    ok = True
    _, game_ok = _report_dir(
        '游戏目录', lambda: resolve_game_dir_info(game_arg), GameDirNotFound, GAME_FILES,
        required=('CRC 3D 3.exe', os.path.join('GameData', 'script.arc')))
    ok = ok and game_ok

    _, kces_ok = _report_dir(
        '编辑器目录', lambda: resolve_kces_dir_info(kces_arg), KcesDirNotFound, KCES_FILES,
        required=('CR EditSystem.exe', os.path.join('GameData', 'assets', 'language.aba')))
    # 编辑器是可选的：没配不算失败，但配了却缺文件要报出来
    if not kces_ok and (kces_arg or os.environ.get('CRC3D3_KCES_DIR')):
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
    for product, label in (('crc', 'dist'), ('kces', 'dist/kces')):
        version = _build_info(product)
        print('%-11s %s' % (label, version or '缺少 build-info.json（先跑 build\\build.ps1）'))
    print('结果        %s' % ('就绪' if ok else '有问题，见上面的 ✗'))
    return 0 if ok else 1
