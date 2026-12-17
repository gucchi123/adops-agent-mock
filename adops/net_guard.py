"""127.0.0.1 以外の bind を拒否する起動時 self-check。

コンソール (8830) と模擬広告媒体 API (8831) は起動前に必ずこれを通す。
外部へは何も送らない。許すポートも 8830 / 8831 だけに絞る。
"""

LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}
ALLOWED_PORTS = {8830, 8831}

CONSOLE_PORT = 8830
PLATFORM_PORT = 8831


class NonLoopbackBindError(SystemExit):
    pass


class DisallowedPortError(SystemExit):
    pass


def assert_loopback(host: str) -> str:
    """host が loopback でなければ起動を止める。戻り値は正規化した host。"""
    h = (host or "").strip()
    if h not in LOOPBACK_HOSTS:
        raise NonLoopbackBindError(
            f"[net_guard] 拒否: {host!r} は loopback ではない。"
            " このキットは 127.0.0.1 のみに bind する (外部公開しない)。"
        )
    return h


def assert_allowed_port(port: int) -> int:
    """8830 / 8831 以外のポートを拒否する。"""
    if int(port) not in ALLOWED_PORTS:
        raise DisallowedPortError(
            f"[net_guard] 拒否: ポート {port} は許されていない。"
            f" 使ってよいのは {sorted(ALLOWED_PORTS)} だけ (8830=コンソール / 8831=媒体 API)。"
        )
    return int(port)


def assert_bind(host: str, port: int):
    """host と port の両方を検査する。起動の前に必ず呼ぶ。"""
    return assert_loopback(host), assert_allowed_port(port)


def is_loopback(host: str) -> bool:
    return (host or "").strip() in LOOPBACK_HOSTS
