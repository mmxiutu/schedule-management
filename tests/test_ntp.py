import struct
import time

from schedule_assistant.domain.clock import clear_sync, now, set_offset
from schedule_assistant.domain.ntp import NTP_UNIX_EPOCH, ntp_offset


def _stamp(unix: float) -> bytes:
    ntp = unix + NTP_UNIX_EPOCH
    seconds = int(ntp)
    return struct.pack("!II", seconds, 0)


def _packet(received: float, sent: float, stratum: int = 1) -> bytes:
    packet = bytearray(48)
    packet[0] = 0x24
    packet[1] = stratum
    packet[32:40] = _stamp(received)
    packet[40:48] = _stamp(sent)
    return bytes(packet)


def test_ntp_offset_uses_both_directions():
    packet = _packet(received=1002, sent=1002)
    assert ntp_offset(packet, sent_at=1000, received_at=1000) == 2


def test_ntp_offset_rejects_unsynchronized_server():
    packet = _packet(received=1002, sent=1002, stratum=0)
    try:
        ntp_offset(packet, sent_at=1000, received_at=1000)
    except ValueError as exc:
        assert "没有可用时间" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_set_offset_moves_now():
    clear_sync()
    try:
        set_offset(10_000)
        assert abs(now().timestamp() - (time.time() + 10_000)) < 2
    finally:
        clear_sync()
