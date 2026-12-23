"""Diagnostic scope is selected explicitly, never inferred from an adapter."""
from analysis import SCENARIOS

CAR = "Opel Insignia A Facelift · 2015 · A20DTR · 2.0 CDTI BiTurbo · 195 л.с. · 400 Н·м · АКПП"
PROFILES = {
    "expert": "Insignia · Эксперт",
    "gm": "Диагностика GM",
    "obd": "Универсальный OBD-II",
}
GM_BRANDS = ("Opel", "Vauxhall", "Chevrolet", "Saab", "Holden", "Cadillac", "Buick", "GMC", "Другая GM")
GENERIC = {"idle", "heat", "charge"}
RULE_IDS = {
    "expert": None,
    "gm": GENERIC | {"oil", "start", "gear", "slip", "shift", "atf", "egr", "air", "rail", "regen"},
    "obd": GENERIC,
}
OBD_KEYS = {"time", "load", "ect", "map", "rpm", "speed", "iat", "maf", "baro", "volts"}


def scenarios(profile):
    if profile == "expert":
        return SCENARIOS
    result = {"all": ("Обзор параметров", "Любая существующая запись", "all", "")}
    if profile == "gm":
        result.update({k: SCENARIOS[k] for k in ("at", "egr", "electric")})
    return result


def vehicle_name(payload):
    profile = payload.get("profile")
    brand = str(payload.get("brand") or "").strip()
    model = str(payload.get("model") or "").strip()
    if profile not in ("gm", "obd"):
        raise ValueError("Выберите профиль GM или OBD-II")
    if profile == "gm" and brand not in GM_BRANDS:
        raise ValueError("Выберите марку из списка GM")
    if not brand or not model or len(brand)>40 or len(model)>80 or not (brand+model).isprintable():
        raise ValueError("Укажите марку и модель автомобиля")
    return f"{brand} {model}"
