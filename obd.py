"""Offline SAE J1979 Mode 01 service payloads. No transport or ECU commands."""
import csv
from dataclasses import dataclass

from providers import OpComCsvProvider, Record, number

# PID -> normalized channel, byte count, divisor, offset
PIDS = {
    0x04: ("load", 1, 2.55, 0),
    0x05: ("ect", 1, 1, -40),
    0x0B: ("map", 1, 1, 0),
    0x0C: ("rpm", 2, 4, 0),
    0x0D: ("speed", 1, 1, 0),
    0x0F: ("iat", 1, 1, -40),
    0x10: ("maf", 2, 100, 0),
    0x33: ("baro", 1, 1, 0),
    0x42: ("volts", 2, 1000, 0),
}


def decode_response(value: str):
    try:
        raw = bytes.fromhex(value)
    except ValueError as exc:
        raise ValueError("Ожидается ответ OBD-II в шестнадцатеричном формате") from exc
    if len(raw)<2 or raw[0]!=0x41:
        raise ValueError("Нужен ответ 41 PID без заголовка CAN и байта длины")
    if raw[1] not in PIDS:
        return None, f"PID {raw[1]:02X}"
    key, width, divisor, offset = PIDS[raw[1]]
    if len(raw)!=width+2:
        raise ValueError("Неверная длина ответа OBD-II")
    return key, round(int.from_bytes(raw[2:], "big") / divisor + offset, 6)


@dataclass
class ObdCsvProvider:
    data: bytes

    def read(self) -> Record:
        lines = OpComCsvProvider(self.data).lines()
        first = next((line for line in lines if line.strip()), "")
        sep = max(",;\t", key=first.count)
        header = [v.strip().lower().strip('"') for v in first.split(sep)]
        if header != ["time","response"]:
            return OpComCsvProvider(self.data).read()
        rec = Record()
        previous = None
        for row in csv.reader(lines[lines.index(first)+1:], delimiter=sep):
            if not row:
                continue
            if len(row)!=2:
                raise ValueError("Ожидаются два столбца Time и Response")
            t = number(row[0],"time","sec")
            if t is None or (previous is not None and t<previous):
                raise ValueError("Проверьте время в секундах и порядок ответов OBD-II")
            previous = t
            key, value = decode_response(row[1])
            if key is None:
                if value not in rec.ignored:
                    rec.ignored.append(value)
                continue
            if not rec.rows or rec.rows[-1]["time"]!=t:
                rec.rows.append({"time":t})
            if key in rec.rows[-1]:
                raise ValueError("Повтор параметра в одной метке времени. Разделите записи разных блоков")
            rec.rows[-1][key] = value
        if not rec.rows:
            raise ValueError("Нет поддерживаемых ответов OBD-II")
        return rec
