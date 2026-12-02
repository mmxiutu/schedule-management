from __future__ import annotations

import socket
import struct
import time

NTP_SERVERS = ("ntp.ntsc.ac.cn", "210.72.145.44")
NTP_PORT = 123
NTP_UNIX_EPOCH = 2_208_988_800
NTP_TIMEOUT = 2.0


def unix_at(packet: bytes, offset: int) -> float:
    seconds, fraction = struct.unpack_from("!II", packet, offset)
    return seconds - NTP_UNIX_EPOCH + fraction / 2**32


def ntp_offset(packet: bytes, sent_at: float, received_at: float) -> float:
    if len(packet) < 48:
        raise ValueError("NTP 响应太短")
    if packet[0] >> 6 == 3 or packet[1] == 0:
        raise ValueError("NTP 服务器没有可用时间")
    server_received = unix_at(packet, 32)
    server_sent = unix_at(packet, 40)
    return ((server_received - sent_at) + (server_sent - received_at)) / 2


def query_offset(host: str, timeout: float = NTP_TIMEOUT, port: int = NTP_PORT) -> float:
    packet = bytearray(48)
    packet[0] = 0x23
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(timeout)
        sent_at = time.time()
        sock.sendto(bytes(packet), (host, port))
        data, _addr = sock.recvfrom(128)
        received_at = time.time()
    finally:
        sock.close()
    return ntp_offset(data, sent_at, received_at)


def query_first(hosts: tuple[str, ...] = NTP_SERVERS, timeout: float = NTP_TIMEOUT) -> float:
    last_error: Exception | None = None
    for host in hosts:
        try:
            return query_offset(host, timeout=timeout)
        except (OSError, ValueError) as exc:
            last_error = exc
    if last_error is None:
        raise OSError("没有配置 NTP 服务器")
    raise OSError("NTP 对时失败") from last_error
