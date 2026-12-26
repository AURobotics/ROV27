"""COBS( id | seq | payload | crc16 LE ) 0x00. Must match firmware/Core/Inc/proto.h"""
import struct
from dataclasses import astuple, dataclass
from typing import ClassVar


@dataclass
class Msg:
    ID: ClassVar[int]
    FMT: ClassVar[str]


@dataclass
class CmdVel(Msg):
    ID: ClassVar[int] = 0x01
    FMT: ClassVar[str] = "<6h"
    x: int = 0
    y: int = 0
    z: int = 0
    roll: int = 0
    pitch: int = 0
    yaw: int = 0


@dataclass
class Actuator(Msg):
    ID: ClassVar[int] = 0x02
    FMT: ClassVar[str] = "<Bh"
    id: int
    value: int


@dataclass
class Imu(Msg):
    ID: ClassVar[int] = 0x81
    FMT: ClassVar[str] = "<6hB"
    heading: int
    roll: int
    pitch: int
    gx: int
    gy: int
    gz: int
    calib: int


@dataclass
class Heartbeat(Msg):
    ID: ClassVar[int] = 0x82
    FMT: ClassVar[str] = "<IB"
    uptime_ms: int
    imu_ok: int


TYPES = {c.ID: c for c in (CmdVel, Actuator, Imu, Heartbeat)}


def crc16(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


def cobs_encode(data):  # payloads are < 254 bytes
    return b"".join(bytes([len(p) + 1]) + p for p in data.split(b"\x00"))


def cobs_decode(data):
    out, i = bytearray(), 0
    while i < len(data):
        n = data[i]
        if n == 0 or i + n > len(data):
            raise ValueError("bad COBS")
        out += data[i + 1:i + n]
        i += n
        if n < 0xFF and i < len(data):
            out.append(0)
    return bytes(out)


def encode(msg, seq=0):
    body = bytes([msg.ID, seq & 0xFF]) + struct.pack(msg.FMT, *astuple(msg))
    return cobs_encode(body + struct.pack("<H", crc16(body))) + b"\x00"


def decode(frame):  # without the trailing 0x00
    raw = cobs_decode(frame)
    if len(raw) < 4 or crc16(raw[:-2]) != int.from_bytes(raw[-2:], "little"):
        raise ValueError("bad CRC")
    cls = TYPES.get(raw[0])
    if cls is None or len(raw) - 4 != struct.calcsize(cls.FMT):
        raise ValueError("unknown id or length")
    return cls(*struct.unpack(cls.FMT, raw[2:-2]))
