"""adops — ROAS を信じない広告予算 AI エージェント (架空・手元のみ)。

株式会社シロツメ寝具の 12 週の運用を、模擬広告媒体 (5 媒体 6 枠) で動かす。
すべて架空。外部サービスは使わない。127.0.0.1 のみに bind する。
エージェントは提案だけ。媒体 API への書き込み権限は持たない (人の承認の後、実行役が書く模擬)。
MMM は**回さない**。`data/mmm_priors.json` を入力として受け取るだけ。
"""

__all__ = ["sim", "orders", "platforms", "quality", "evidence", "allocate",
           "policy", "approval", "executor", "monitor", "audit", "agent",
           "providers", "attacks", "measure", "journey", "net_guard", "paths"]
