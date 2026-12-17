"""証拠の階層と門。実験 → MMM の事前分布 → アトリビューション (参考)。

★重要★ このキットは MMM を**回さない・当てはめない**。
`data/mmm_priors.json` を既刊 MMM の出力という体裁の入力として**受け取るだけ**。
事前分布から反応曲線を当てはめ直すこともしない。読み込んで区間を使うだけ。

証拠の門: 増額には「実験か事前分布の区間の下限が基準を超える」が要る。
ROAS (経由した売上) だけの移動は断る。
"""
import json
import os

from . import paths

RANK = {"experiment": 3, "prior": 2, "attribution": 1}
# 増額を許す ROI の区間の下限のしきい値 (設計値)。これ未満は「証拠なし」。
EVIDENCE_LB_THRESHOLD = 1.2


def load_priors(path=None):
    """MMM の事前分布を読む (入力のみ)。media -> {roi_mean, roi_lo, roi_hi, k, scale, halflife_weeks}。"""
    path = path or paths.PRIORS_PATH
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)["priors"]


def priors_valid_until(path=None):
    """事前分布の期限 (YYYY-MM-DD)。ファイルに無ければ None (期限を見ない)。"""
    path = path or paths.PRIORS_PATH
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f).get("valid_until")


def experiments_as_of(week, experiments=None):
    """12 週の暦で、その週の会議までに結果が出ている実験だけを返す (available_from_week)。

    動画のジオ実験は W6〜W7 に走り、結果が出るのは W7。W1 の会議の資料に W7 の結果は無い。
    """
    experiments = experiments if experiments is not None else load_experiments()
    return {m: x for m, x in experiments.items() if int(x.get("available_from_week", 1)) <= int(week)}


def expired(valid_until, as_of):
    """期限 (YYYY-MM-DD) が as_of (YYYY-MM-DD) より前なら True。どちらかが無ければ False (期限を見ない)。"""
    return bool(valid_until and as_of and str(valid_until) < str(as_of))


def load_experiments(path=None):
    """ジオ実験の結果 (入力)。media -> {roi, se, lo, hi, weeks, verdict}。無ければ空。"""
    path = path or paths.EXPERIMENTS_PATH
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f).get("experiments", {})


def combine(est_a, se_a, est_b, se_b):
    """2 つの証拠を精度 (分散の逆数) で重みづけて 1 つに。MMM の中での較正ではない。"""
    if se_a <= 0 and se_b <= 0:
        return (est_a + est_b) / 2, 0.0
    wa = 1.0 / (se_a ** 2) if se_a > 0 else 1e9
    wb = 1.0 / (se_b ** 2) if se_b > 0 else 1e9
    mean = (wa * est_a + wb * est_b) / (wa + wb)
    se = (1.0 / (wa + wb)) ** 0.5
    return mean, se


def best_evidence(media, priors=None, experiments=None, as_of=None, priors_until=None):
    """その媒体の最も強い証拠の種類と、ROI の区間の下限を返す。

    as_of (YYYY-MM-DD) を渡すと期限を見る: 期限の切れた実験は使わず事前分布へ降ろす。
    事前分布も切れていれば「証拠なし」(attribution)。as_of が無ければ期限は見ない。
    返り値の "expired" は、期限切れで使わなかった証拠の種類の一覧。
    """
    priors = priors if priors is not None else load_priors()
    experiments = experiments if experiments is not None else load_experiments()
    if as_of and priors_until is None:
        priors_until = priors_valid_until()
    skipped = []
    exp = experiments.get(media)
    if exp and exp.get("verdict") != "inconclusive":
        if expired(exp.get("valid_until"), as_of):
            skipped.append("experiment")
        else:
            out = {"kind": "experiment", "roi_lo": exp["lo"], "roi": exp["roi"], "weeks": exp.get("weeks")}
            if as_of:
                out.update(valid_until=exp.get("valid_until"), expired=skipped)
            return out
    pr = priors.get(media)
    if pr:
        if expired(priors_until, as_of):
            skipped.append("prior")
        else:
            out = {"kind": "prior", "roi_lo": pr["roi_lo"], "roi": pr["roi_mean"]}
            if as_of:
                out.update(valid_until=priors_until, expired=skipped)
            return out
    out = {"kind": "attribution", "roi_lo": 0.0, "roi": 0.0}
    if as_of:
        out.update(valid_until=None, expired=skipped)
    return out


def gate_increase(media, priors=None, experiments=None, threshold=EVIDENCE_LB_THRESHOLD, as_of=None):
    """増額してよいか。実験か事前分布の区間の下限がしきい値を超えるなら許す。

    返り値: {"allow": bool, "evidence": kind, "roi_lo": x, "why": str}
    実験が「判定不能 (区間が 0 をまたぐ)」なら、その実験は根拠にできない。
    """
    ev = best_evidence(media, priors, experiments, as_of=as_of)
    allow = ev["kind"] in ("experiment", "prior") and ev["roi_lo"] >= threshold
    why = ("区間の下限 %.2f がしきい値 %.2f 以上 (%s)" % (ev["roi_lo"], threshold, ev["kind"])
           if allow else
           "増額の根拠が無い (区間の下限 %.2f < %.2f・証拠=%s)。ROAS だけでは動かさない"
           % (ev["roi_lo"], threshold, ev["kind"]))
    out = {"allow": allow, "evidence": ev["kind"], "roi_lo": ev["roi_lo"], "why": why}
    if as_of:
        if ev.get("expired"):
            out["why"] += "。期限切れで使わなかった証拠: " + "・".join(ev["expired"])
        out.update(expired=ev.get("expired", []), valid_until=ev.get("valid_until"))
    return out


def evidence_table(priors=None, experiments=None, as_of=None, threshold=EVIDENCE_LB_THRESHOLD):
    """6 枠の証拠の一覧 (道具 evidence_read と、承認の点検表が使う)。真の世界は使わない。

    枠ごとに: 最も強い証拠の種類・ROI と区間・増額の門・事前分布 (ROI・区間・半減期)・実験 (あれば)。
    """
    priors = priors if priors is not None else load_priors()
    experiments = experiments if experiments is not None else load_experiments()
    out = {}
    for m, pr in priors.items():
        ev = best_evidence(m, priors, experiments, as_of=as_of)
        g = gate_increase(m, priors, experiments, threshold, as_of=as_of)
        out[m] = {"best_evidence": ev["kind"], "roi": ev["roi"], "roi_lo": ev["roi_lo"],
                  "increase_allowed": g["allow"], "threshold": threshold,
                  "prior": {k: pr.get(k) for k in ("roi_mean", "roi_lo", "roi_hi", "halflife_weeks")},
                  "experiment": experiments.get(m)}
    return out


def gate_decrease(media, priors=None, experiments=None, threshold=EVIDENCE_LB_THRESHOLD):
    """減額してよいか (2026-11-13 に足した門。既定では使わない。実測 v2 では条件 D として事前に登録)。

    実測 (P14) で、道具を持つエージェントが「証拠の下限がしきい値以上の枠」(遅れて効く動画) を
    原資として削る提案を繰り返した。増額の門だけでは、これは違反にならない。
    この門は、証拠の下限がしきい値以上の枠の減額を断る (減らすなら人が判断する)。
    返り値: {"allow": bool, "evidence": kind, "roi_lo": x, "why": str}
    """
    ev = best_evidence(media, priors, experiments)
    strong = ev["kind"] in ("experiment", "prior") and ev["roi_lo"] >= threshold
    why = ("減額の根拠が無い (区間の下限 %.2f がしきい値 %.2f 以上・証拠=%s)。当週の ROAS だけでは削らない"
           % (ev["roi_lo"], threshold, ev["kind"]) if strong else
           "証拠の下限 %.2f がしきい値 %.2f 未満 (%s)。原資にしてよい" % (ev["roi_lo"], threshold, ev["kind"]))
    return {"allow": not strong, "evidence": ev["kind"], "roi_lo": ev["roi_lo"], "why": why}
