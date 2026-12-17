"""127.0.0.1 のみ・ポート 8830 (コンソール) と 8831 (媒体 API) のみに bind する。"""
import pytest

from adops import net_guard, console, platforms


def test_loopback_accepts():
    assert net_guard.assert_loopback("127.0.0.1") == "127.0.0.1"


def test_non_loopback_rejected():
    with pytest.raises(net_guard.NonLoopbackBindError):
        net_guard.assert_loopback("0.0.0.0")
    with pytest.raises(net_guard.NonLoopbackBindError):
        net_guard.assert_loopback("192.168.1.10")


def test_only_allowed_ports():
    assert net_guard.assert_allowed_port(8830) == 8830
    assert net_guard.assert_allowed_port(8831) == 8831
    with pytest.raises(net_guard.DisallowedPortError):
        net_guard.assert_allowed_port(8080)
    with pytest.raises(net_guard.DisallowedPortError):
        net_guard.assert_allowed_port(80)


def test_console_and_platform_ports():
    assert console.PORT == 8830
    assert platforms.PORT == 8831


def test_create_server_refuses_non_loopback():
    with pytest.raises(net_guard.NonLoopbackBindError):
        console.create_server(host="0.0.0.0", port=8830)
    with pytest.raises(net_guard.DisallowedPortError):
        platforms.create_server(host="127.0.0.1", port=9999)
