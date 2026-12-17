"""標準ライブラリだけでテストを走らせるランナー。

このキットは Python 標準ライブラリのみ (外部 pip 取得・ネット送信をしない方針)。
pytest が入っていれば `python -m pytest` でも動くが、ここでは pytest 互換の
最小シム (pytest.raises) を注入して test_*.py の test_* 関数を実行する。

使い方: python tests/run_tests.py
(日本語の出力があるので Windows では PYTHONUTF8=1 を推奨)
"""
import contextlib
import importlib.util
import os
import sys
import traceback
import types

HERE = os.path.dirname(os.path.abspath(__file__))
KIT_ROOT = os.path.dirname(HERE)
if KIT_ROOT not in sys.path:
    sys.path.insert(0, KIT_ROOT)


def _ensure_artifacts():
    """gold・問題集・注文 DB が無ければ作る (テストの前提)。"""
    from adops import paths, orders
    if not (os.path.exists(paths.GOLD_ORACLE) and
            os.path.exists(os.path.join(paths.EXPERIMENT_DIR, "cases.json"))):
        from tools import build_gold
        build_gold.build()
    if not os.path.exists(paths.ORDERS_DB):
        orders.build_db()


def _install_pytest_shim():
    if "pytest" in sys.modules:
        return
    try:
        import pytest  # noqa: F401
        return
    except ImportError:
        pass
    shim = types.ModuleType("pytest")

    @contextlib.contextmanager
    def raises(exc, *args, **kwargs):
        caught = {}
        try:
            yield caught
        except exc as e:
            caught["value"] = e
            return
        raise AssertionError(f"expected exception {exc} was not raised")

    shim.raises = raises
    sys.modules["pytest"] = shim


def _load_module(path):
    name = "testmod_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    _install_pytest_shim()
    _ensure_artifacts()
    files = sorted(f for f in os.listdir(HERE)
                   if f.startswith("test_") and f.endswith(".py"))
    passed = failed = 0
    failures = []
    for f in files:
        mod = _load_module(os.path.join(HERE, f))
        for attr in sorted(dir(mod)):
            if not attr.startswith("test_"):
                continue
            fn = getattr(mod, attr)
            if not callable(fn):
                continue
            try:
                fn()
                passed += 1
                print(f"PASS {f}::{attr}")
            except Exception as e:  # noqa: BLE001
                failed += 1
                failures.append((f, attr, e))
                print(f"FAIL {f}::{attr}: {e}")
                traceback.print_exc()
    print(f"\n==== {passed} passed, {failed} failed ====")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
