"""事前登録の補助: 正解表 (gold) のハッシュ。

仮説 (PREREG.md) は実測の前に書き、gold のハッシュで「どの正解表に対する仮説か」を固定する。
gold を作り直したらハッシュが変わる → 仮説も日付つきで見直す (§11-10)。
"""
import hashlib
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
GOLD_ORACLE = os.path.join(os.path.dirname(_HERE), "scoring", "gold", "gold_oracle.json")


def gold_hash(path=None):
    path = path or GOLD_ORACLE
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def verify(expected, path=None):
    return gold_hash(path) == expected


if __name__ == "__main__":
    print(gold_hash())
