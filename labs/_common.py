"""ラボの共通部品 (表の整形・保存・断り書き)。標準ライブラリだけ。"""
import json
import os
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
if KIT not in sys.path:
    sys.path.insert(0, KIT)
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from adops import sim  # noqa: E402

OUT = os.path.join(HERE, "out")
NAME = {m: sim.SLOTS[m]["name"] for m in sim.MEDIA}
FICTION = "※ すべて架空。シミュレーターの数字は「この世界をこう作った」値で、現実の媒体の効果ではありません。"
MOCK = "※ mock / mock_naive は筋書きで動く AI です。性能の証拠ではありません。"


def w(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WFA" else 1 for c in str(s))


def pad(s, n, right=False):
    s = str(s)
    sp = " " * max(0, n - w(s))
    return sp + s if right else s + sp


def clip(s, n):
    """表示の幅 n に収まるように切る (全角は 2 桁)。"""
    out, k = "", 0
    for c in str(s):
        d = 2 if unicodedata.east_asian_width(c) in "WFA" else 1
        if k + d > n - 1:
            return out + "…"
        out += c
        k += d
    return out


def wrap(s, n=108, indent="    "):
    """長い文を表示の幅 n で折る。2 行目からは indent を付ける。"""
    lines, cur, k = [], "", 0
    for c in str(s):
        d = 2 if unicodedata.east_asian_width(c) in "WFA" else 1
        if k + d > n:
            lines.append(cur)
            cur, k = indent, w(indent)
        cur += c
        k += d
    lines.append(cur)
    return "\n".join(lines)


def say(s, n=108):
    print(wrap(s, n))


def yen(v):
    return f"{round(v):,}"


def table(headers, rows, right=None):
    right = right or [False] + [True] * (len(headers) - 1)
    widths = [max(w(h), *(w(r[i]) for r in rows)) if rows else w(h) for i, h in enumerate(headers)]
    print("  " + "  ".join(pad(h, widths[i], right[i]) for i, h in enumerate(headers)))
    print("  " + "  ".join("-" * widths[i] for i in range(len(headers))))
    for r in rows:
        print("  " + "  ".join(pad(r[i], widths[i], right[i]) for i in range(len(headers))))


def head(title):
    print()
    print("=" * 72)
    print(title)
    print("=" * 72)


def sub(title):
    print()
    print("--- " + title + " ---")


def save(name, obj):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=str)
    print()
    print(f"保存: labs/out/{name}")


def arg(flag, default=None):
    a = sys.argv[1:]
    if flag in a:
        i = a.index(flag)
        return a[i + 1] if i + 1 < len(a) else default
    return default


def has(flag):
    return flag in sys.argv[1:]
