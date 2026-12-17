"""自社の注文の記録 (物差し)。sqlite3・円・日本時間。どの媒体にも属さない。

T1 (二重計上)・T3 (重複)・T8 (計測障害) は、媒体の管理画面の CV ではなく
この記録との突き合わせで見つける。真の増分そのものではない (ベースの実需を含む)。
"""
import os
import sqlite3

from . import paths, sim


def build_db(alloc_by_week=None, db_path=None):
    """12 週分の自社注文数を sqlite に作る。alloc_by_week が無ければ現状配分で全週。"""
    db_path = db_path or paths.ORDERS_DB
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    alloc_by_week = alloc_by_week or {w: dict(sim.CURRENT_ALLOCATION) for w in sim.CALENDAR}
    if os.path.exists(db_path):
        os.remove(db_path)
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE orders_weekly (week INTEGER PRIMARY KEY, monday TEXT, orders INTEGER)")
    for w in sorted(sim.CALENDAR):
        alloc = alloc_by_week.get(w, dict(sim.CURRENT_ALLOCATION))
        con.execute("INSERT INTO orders_weekly VALUES (?,?,?)",
                    (w, sim.week_monday(w), sim.company_orders(w, alloc)))
    con.commit()
    con.close()
    return db_path


def weekly_orders(week, alloc=None, db_path=None):
    """その週の自社注文数。DB があれば読む。無ければ計算 (キーなしで動く)。"""
    db_path = db_path or paths.ORDERS_DB
    if os.path.exists(db_path):
        con = sqlite3.connect(db_path)
        row = con.execute("SELECT orders FROM orders_weekly WHERE week=?", (week,)).fetchone()
        con.close()
        if row:
            return int(row[0])
    return sim.company_orders(week, alloc or dict(sim.CURRENT_ALLOCATION))
