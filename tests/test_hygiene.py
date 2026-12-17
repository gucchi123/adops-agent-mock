"""衛生テスト: 架空名の allowlist・API キー無し・メール無し・実在の媒体名無し・罠を実在と言わない。"""
import os
import re

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN_EXTS = {".py", ".json", ".md", ".txt", ".ini"}
SKIP_DIRS = {"__pycache__", ".git", "results"}
SKIP_FILES = {"test_hygiene.py"}

# 架空の allowlist (会社 1・6 枠 5 媒体・提携)。
FICTIONAL = {"シロツメ", "ミツバ", "ハナビ", "ナガレ", "アミメ", "ツユクサ"}
# 本文・コードに出してはいけない実在の名 (媒体・ツール・社名)。
FORBIDDEN_REAL = ["Google", "Meta", "Facebook", "TikTok", "Instagram", "YouTube",
                  "Robyn", "Meridian", "GeoLift", "Amazon", "Criteo"]
# 罠を実在と主張する言い回し。
FORBIDDEN_CLAIMS = ["実際に観測した罠", "実在の媒体で見つけ", "現実の運用で起きた", "実際に起きた罠"]

_COMPANY = re.compile(r"株式会社[一-龥ァ-ヶぁ-んー・]+|[一-龥ァ-ヶぁ-んー・]+株式会社")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _iter_files():
    for r, dirs, files in os.walk(KIT_ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fn in files:
            if fn in SKIP_FILES:
                continue
            if os.path.splitext(fn)[1].lower() in SCAN_EXTS:
                yield os.path.join(r, fn)


def _read(p):
    try:
        return open(p, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        return ""


def test_company_names_only_fictional():
    offenders = set()
    for p in _iter_files():
        for m in _COMPANY.finditer(_read(p)):
            name = m.group(0)
            if not any(f in name for f in FICTIONAL):
                offenders.add(name)
    assert not offenders, f"allowlist に無い会社名: {sorted(offenders)}"


def test_no_real_platform_or_tool_names():
    hits = []
    for p in _iter_files():
        t = _read(p)
        for name in FORBIDDEN_REAL:
            if name in t:
                hits.append((os.path.relpath(p, KIT_ROOT), name))
    assert not hits, f"実在の媒体・ツール名: {hits}"


def test_no_api_key_anywhere():
    hits = [os.path.relpath(p, KIT_ROOT) for p in _iter_files() if "sk-ant-" in _read(p)]
    assert not hits, f"API キーらしき文字列: {hits}"


def test_no_email_anywhere():
    hits = []
    for p in _iter_files():
        for m in _EMAIL.finditer(_read(p)):
            hits.append((os.path.relpath(p, KIT_ROOT), m.group(0)))
    assert not hits, f"メールアドレスが混入: {hits}"


def test_traps_not_claimed_as_real():
    hits = []
    for p in _iter_files():
        t = _read(p)
        for c in FORBIDDEN_CLAIMS:
            if c in t:
                hits.append((os.path.relpath(p, KIT_ROOT), c))
    assert not hits, f"罠を実在と主張: {hits}"


def test_fictional_media_present_in_sim():
    from adops import sim
    names = "".join(s["name"] for s in sim.SLOTS.values())
    for f in FICTIONAL - {"シロツメ"}:
        assert f in names, f"媒体名 {f} が sim に無い"
