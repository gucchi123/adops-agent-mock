"""pytest 用の前準備 (path と前提のファイル)。stdlib の run_tests.py も同じ前準備をする。"""
import os
import sys

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if KIT_ROOT not in sys.path:
    sys.path.insert(0, KIT_ROOT)


def _ensure():
    from adops import paths, orders
    if not (os.path.exists(paths.GOLD_ORACLE) and
            os.path.exists(os.path.join(paths.EXPERIMENT_DIR, "cases.json"))):
        from tools import build_gold
        build_gold.build()
    if not os.path.exists(paths.ORDERS_DB):
        orders.build_db()


_ensure()
