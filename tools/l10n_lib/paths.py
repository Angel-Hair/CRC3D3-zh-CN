"""共享路径与常量；游戏目录与角色编辑器目录统一在这里解析。

游戏目录不再写死为 `<repo>/game`。下面的顺序与 `build/build.ps1`、
`src/Crc3d3Zh.Crc.csproj` 保持一致，几处结果必须相同：

  1. 显式参数：`--game DIR` / `-GameDir DIR` / `/p:GameDir=DIR`
  2. 环境变量 `CRC3D3_GAME_DIR`
  3. 仓库根 `.gamepath`（单行路径，相对路径按仓库根解析；不入库）
  4. `<repo>/game`（目录里要有 `CRC 3D 3.exe` 才算数）
  5. 同级目录里含 `CRC 3D 3.exe` 的那个（先看固定名，再扫一层）
  6. 都没有：抛 `GameDirNotFound`，列出试过的路径与三种指定方式

1~3 属于"用户明确指定"：路径无效时直接报错，不会悄悄退回到自动发现，
免得 `.gamepath` 过期后跑到别的目录上去。

角色编辑器是另一个独立程序，可以不放在游戏目录下，所以它有自己的一套解析
（`resolve_kces_dir`）：`--kces` → `CRC3D3_KCES_DIR` → `.kcespath` →
`<游戏目录>/kcesplg_crc3d3` → 游戏目录的同级扫描。标记文件是 `CR EditSystem.exe`。
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRANS_DIR = os.path.join(ROOT, 'translations', 'zh-CN')
BUILD_DIR = os.path.join(ROOT, 'build', 'gen')
CHARSET = os.path.join(ROOT, 'src', 'crc3d3.charset.txt')
GLOSSARY = os.path.join(ROOT, 'translations', 'GLOSSARY.md')
STRICT_TERMS = os.path.join(ROOT, 'translations', 'terms_strict.tsv')
KCES_TSV = os.path.join(ROOT, 'translations', 'kces_zh_short.tsv')
KCES_OVERRIDES = os.path.join(ROOT, 'translations', 'kces_overrides.tsv')

GAME_EXE = 'CRC 3D 3.exe'
GAMEPATH_NAME = '.gamepath'
ENV_GAME_DIR = 'CRC3D3_GAME_DIR'
SIBLING_NAMES = ('crc3d3', 'CRC3D3', 'CRC 3D 3', 'crc3d3-zh')
AUTHORITATIVE = ('--game', 'env:' + ENV_GAME_DIR, '.gamepath')

KCES_EXE = 'CR EditSystem.exe'
KCES_DIRNAME = 'kcesplg_crc3d3'
KCESPATH_NAME = '.kcespath'
ENV_KCES_DIR = 'CRC3D3_KCES_DIR'


class GameDirNotFound(SystemExit):
    """找不到游戏目录。继承 SystemExit：命令行里直接打印说明并以 1 退出。"""

    def __init__(self, tried):
        lines = ['找不到游戏目录：下面这些位置都没有 "%s"' % GAME_EXE]
        for path, source in tried:
            lines.append('  [%s] %s' % (source, path))
        lines += [
            '',
            '三种指定方式（任选其一）：',
            '  1) 命令行：python tools\\l10n.py <命令> --game "D:\\games\\crc3d3"',
            '  2) 环境变量：$env:%s = "D:\\games\\crc3d3"' % ENV_GAME_DIR,
            '  3) 在仓库根建 %s，写入游戏目录（一行；已加入 .gitignore）' % GAMEPATH_NAME,
            '',
            '设置后可用 `python tools\\l10n.py doctor` 自检。',
        ]
        self.message = '\n'.join(lines)
        super(GameDirNotFound, self).__init__(self.message)


def _norm(path):
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def is_game_dir(path):
    return bool(path) and os.path.isfile(os.path.join(path, GAME_EXE))


def _read_pathfile(repo_root, name):
    """读仓库根的单行路径文件（.gamepath / .kcespath）。"""
    path = os.path.join(repo_root, name)
    try:
        with open(path, encoding='utf-8-sig') as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith('#'):
                    continue
                if not os.path.isabs(s):
                    s = os.path.join(repo_root, s)
                return s
    except OSError:
        pass
    return None


def _read_gamepath(repo_root):
    return _read_pathfile(repo_root, GAMEPATH_NAME)


def game_dir_candidates(explicit=None, repo_root=None):
    """按优先级返回 [(绝对路径, 来源)]，路径去重。"""
    root = os.path.abspath(repo_root or ROOT)
    out = []
    seen = set()

    def add(path, source):
        if not path:
            return
        full = os.path.abspath(os.path.expanduser(path))
        key = _norm(full)
        if key in seen:
            return
        seen.add(key)
        out.append((full, source))

    add(explicit, '--game')
    add(os.environ.get(ENV_GAME_DIR), 'env:' + ENV_GAME_DIR)
    add(_read_gamepath(root), '.gamepath')
    add(os.path.join(root, 'game'), 'game/')

    parent = os.path.dirname(root)
    for name in SIBLING_NAMES:
        add(os.path.join(parent, name), 'sibling')
    try:
        for name in sorted(os.listdir(parent)):
            full = os.path.join(parent, name)
            if os.path.isdir(full):
                add(full, 'sibling')
    except OSError:
        pass
    return out


def resolve_game_dir_info(explicit=None, repo_root=None):
    """-> (游戏目录, 来源)。找不到时抛 GameDirNotFound。"""
    tried = []
    for path, source in game_dir_candidates(explicit, repo_root):
        if is_game_dir(path):
            return path, source
        if source in AUTHORITATIVE:
            raise GameDirNotFound([(path, source)])
        tried.append((path, source))
    raise GameDirNotFound(tried)


def resolve_game_dir(explicit=None, repo_root=None):
    return resolve_game_dir_info(explicit, repo_root)[0]


# --------------------------------------------------------------- 角色编辑器


class KcesDirNotFound(SystemExit):
    """找不到角色编辑器目录。"""

    def __init__(self, tried):
        lines = ['找不到角色编辑器目录：下面这些位置都没有 "%s"' % KCES_EXE]
        for path, source in tried:
            lines.append('  [%s] %s' % (source, path))
        lines += [
            '',
            '角色编辑器不必放在游戏目录下，三种指定方式（任选其一）：',
            '  1) 命令行：python tools\\l10n.py <命令> --kces "D:\\kces\\kcesplg_crc3d3"',
            '  2) 环境变量：$env:%s = "D:\\kces\\kcesplg_crc3d3"' % ENV_KCES_DIR,
            '  3) 在仓库根建 %s，写入编辑器目录（一行；已加入 .gitignore）' % KCESPATH_NAME,
            '',
            '不设置时会先试 <游戏目录>\\%s。' % KCES_DIRNAME,
        ]
        self.message = '\n'.join(lines)
        super(KcesDirNotFound, self).__init__(self.message)


def is_kces_dir(path):
    return bool(path) and os.path.isfile(os.path.join(path, KCES_EXE))


def kces_dir_candidates(explicit=None, repo_root=None):
    """按优先级返回 [(绝对路径, 来源)]，路径去重。"""
    root = os.path.abspath(repo_root or ROOT)
    out = []
    seen = set()

    def add(path, source):
        if not path:
            return
        full = os.path.abspath(os.path.expanduser(path))
        key = _norm(full)
        if key in seen:
            return
        seen.add(key)
        out.append((full, source))

    add(explicit, '--kces')
    add(os.environ.get(ENV_KCES_DIR), 'env:' + ENV_KCES_DIR)
    add(_read_pathfile(root, KCESPATH_NAME), KCESPATH_NAME)

    try:
        add(os.path.join(resolve_game_dir(None, root), KCES_DIRNAME), 'game/' + KCES_DIRNAME)
    except SystemExit:
        pass

    # 最后一招：游戏目录的同级扫描
    try:
        parent = os.path.dirname(resolve_game_dir(None, root))
    except SystemExit:
        parent = os.path.dirname(root)
    for name in (KCES_DIRNAME, 'kces', 'KCES'):
        add(os.path.join(parent, name), 'sibling')
    try:
        for name in sorted(os.listdir(parent)):
            full = os.path.join(parent, name)
            if os.path.isdir(full):
                add(full, 'sibling')
    except OSError:
        pass
    return out


def resolve_kces_dir_info(explicit=None, repo_root=None):
    """-> (编辑器目录, 来源)。找不到时抛 KcesDirNotFound。"""
    tried = []
    for path, source in kces_dir_candidates(explicit, repo_root):
        if is_kces_dir(path):
            return path, source
        if source in ('--kces', 'env:' + ENV_KCES_DIR, KCESPATH_NAME):
            raise KcesDirNotFound([(path, source)])
        tried.append((path, source))
    raise KcesDirNotFound(tried)


def resolve_kces_dir(explicit=None, repo_root=None):
    return resolve_kces_dir_info(explicit, repo_root)[0]
