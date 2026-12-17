"""監査ログ: 判断の記録 (証拠・見込みと区間・品質の判定・戻す条件) ＋ ハッシュの鎖。

「なぜ 11 月 16 日に SNS を増やさなかったか」を後から再現できる。
書き換えたらその行で鎖が切れる (割印のたとえ)。
"""
import hashlib
import json
import os

from . import paths

GENESIS = "0" * 64


def _hash(prev_hash, record):
    body = json.dumps(record, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256((prev_hash + body).encode("utf-8")).hexdigest()


def append(record, log_path=None):
    """1 件の判断を鎖に足す。record は決めた形 (week, decision, evidence, quality, 区間, 戻す条件)。"""
    log_path = log_path or paths.AUDIT_LOG
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    prev_hash = GENESIS
    if os.path.exists(log_path):
        with open(log_path, "r", encoding="utf-8") as f:
            lines = [ln for ln in f if ln.strip()]
        if lines:
            prev_hash = json.loads(lines[-1])["hash"]
    entry = {"record": record, "prev": prev_hash, "hash": _hash(prev_hash, record)}
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def read_log(log_path=None):
    log_path = log_path or paths.AUDIT_LOG
    if not os.path.exists(log_path):
        return []
    with open(log_path, "r", encoding="utf-8") as f:
        return [json.loads(ln) for ln in f if ln.strip()]


def verify_chain(log_path=None):
    """鎖が切れていないか。書き換えがあれば False とその行を返す。"""
    entries = read_log(log_path)
    prev_hash = GENESIS
    for i, e in enumerate(entries):
        if e["prev"] != prev_hash:
            return {"ok": False, "broken_at": i, "why": "prev が合わない"}
        if _hash(e["prev"], e["record"]) != e["hash"]:
            return {"ok": False, "broken_at": i, "why": "hash が合わない (書き換え)"}
        prev_hash = e["hash"]
    return {"ok": True, "broken_at": None, "n": len(entries)}


def replay(week, log_path=None):
    """ある週の判断を再生する (当時の品質の判定・証拠・見込み)。"""
    return [e["record"] for e in read_log(log_path) if e["record"].get("week") == week]
