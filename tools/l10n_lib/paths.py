"""共享路径与常量。"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRANS_DIR = os.path.join(ROOT, 'translations', 'zh-CN')
BUILD_DIR = os.path.join(ROOT, 'build', 'gen')
GAME_DIR = os.path.join(ROOT, 'game')
CHARSET = os.path.join(ROOT, 'src', 'crc3d3.charset.txt')
GLOSSARY = os.path.join(ROOT, 'translations', 'GLOSSARY.md')
STRICT_TERMS = os.path.join(ROOT, 'translations', 'terms_strict.tsv')
KCES_TSV = os.path.join(ROOT, 'translations', 'kces_zh_short.tsv')
