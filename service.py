import base64
import assistant_local
import csv
import io
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from statistics import median

from analysis import META, MODES, SCENARIOS, analyze
from obd import ObdCsvProvider
from vehicles import CAR, GM_BRANDS, PROFILES, RULE_IDS, OBD_KEYS, scenarios, vehicle_name
from providers import MockDataProvider, OpComCsvProvider, OpComUsbProvider, Provider, Record, ReplayDataProvider

DB=Path(os.environ.get("INSIGNIA_DB","insignia.sqlite"))
try:
    from sqlalchemy import create_engine
except ImportError:
    create_engine=None


@contextmanager
def database():
    engine=create_engine("sqlite:///"+DB.resolve().as_posix()) if create_engine else None
    db=engine.raw_connection() if engine else sqlite3.connect(DB)
    try:
        if db.execute("PRAGMA user_version").fetchone()[0]<2:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0]==0:
            db.execute("""CREATE TABLE IF NOT EXISTS sessions(
                id INTEGER PRIMARY KEY, summary TEXT NOT NULL, data TEXT NOT NULL)""")
        if db.execute("PRAGMA user_version").fetchone()[0]<2:
            db.execute("CREATE TABLE vehicles(id INTEGER PRIMARY KEY, profile TEXT NOT NULL, car TEXT NOT NULL)")
            db.execute("INSERT INTO vehicles VALUES(1,'expert',?)",(CAR,))
            db.execute("ALTER TABLE sessions ADD COLUMN vehicle_id INTEGER NOT NULL DEFAULT 1 REFERENCES vehicles(id)")
            db.execute("CREATE INDEX sessions_vehicle ON sessions(vehicle_id,id)")
            db.execute("PRAGMA user_version=2")
        if db.execute("PRAGMA foreign_keys").fetchone()[0]==0:
            db.commit()
        db.execute("PRAGMA foreign_keys=ON")
        yield db
        db.commit()
    finally:
        db.close()
        if engine: engine.dispose()


def garage():
    with database() as db:
        return [dict(id=i,profile=p,car=c) for i,p,c in
                db.execute("SELECT id,profile,car FROM vehicles ORDER BY id")]


def add_vehicle(payload):
    name = vehicle_name(payload)
    with database() as db:
        i = db.execute("INSERT INTO vehicles(profile,car) VALUES(?,?)",
                       (payload["profile"],name)).lastrowid
    return dict(id=i,car=name,profile=payload["profile"])


def vehicle(i):
    selected = next((v for v in garage() if v["id"]==i),None)
    if selected is None:
        raise ValueError("Автомобиль не найден")
    return selected


def history(vehicle_id=1):
    with database() as db:
        return [dict(json.loads(raw),id=i,vehicle_id=vehicle_id,profile=p)
                for i,raw,p in db.execute("""SELECT s.id,s.summary,v.profile FROM sessions s
                JOIN vehicles v ON s.vehicle_id=v.id WHERE s.vehicle_id=? ORDER BY s.id DESC""",(vehicle_id,))]


def get(i:int):
    with database() as db:
        row=db.execute("""SELECT summary,data,vehicle_id,profile FROM sessions
                        JOIN vehicles ON vehicle_id=vehicles.id WHERE sessions.id=?""",(i,)).fetchone()
    if not row: raise ValueError("Сессия не найдена")
    return dict(json.loads(row[0]),id=i,vehicle_id=row[2],profile=row[3],**json.loads(row[1]))


def enrich(d,profile):
    code=d["code"]
    if code in ("P0520","P0521","P0522","P0523","P0524"):
        advice=("CRITICAL","Цепь датчика или система смазки","Проверка манометром в сервисе",["oil","manual","low","rpm"])
    elif code in ("P0299","P0234"):
        advice=("WARNING","Управление турбинами или негерметичность","Проверить тракт и вакуум",["boost","target","load"])
    elif code.startswith("U"):
        advice=("INFORMATION","Питание или обмен между модулями","Сопоставить время события и питание модулей",["volts","alt"])
    elif code=="B1325" and profile!="obd":
        advice=("WARNING","Питание модуля","Проверить напряжение и соединения",["volts"])
    else:
        advice=("UNKNOWN","Причина не определена","Уточнить описание и подкод по документации модуля",[])
    d.update(zip(("severity","cause","action","related"),advice))


def create(payload:dict):
    kind=payload.get("source","csv")
    scenario=payload.get("scenario","all")
    selected=vehicle(payload.get("vehicle_id",1))
    profile=selected["profile"]
    available=scenarios(profile)
    km=payload.get("km",265000 if profile=="expert" else None)
    if km is not None: km=int(km)
    if scenario not in available or (km is not None and not 0<=km<=9999999): raise ValueError("Проверьте сценарий и пробег")
    provider:Provider
    if kind=="mock":
        step=float(payload.get("step",.2))
        if not .05<=step<=2: raise ValueError("Интервал от 0,05 до 2 с")
        provider=MockDataProvider(step)
    elif kind=="usb": provider=OpComUsbProvider()
    elif kind in ("csv","example","manual"):
        reader=ObdCsvProvider if profile=="obd" else OpComCsvProvider
        provider=reader(base64.b64decode(payload["data"],validate=True))
    else: raise ValueError("Неизвестный источник")
    record=provider.read()
    if kind=="mock" and profile!="expert":
        keys=OBD_KEYS if profile=="obd" else OBD_KEYS|{"gear","request","atf","slip","lock","egr","egrset","mafset"}
        record.rows=[{k:v for k,v in row.items() if k in keys} for row in record.rows]
    if payload.get("faults"):
        record.faults=OpComCsvProvider(base64.b64decode(payload["faults"],validate=True)).read().faults
        if not record.faults: raise ValueError("Файл кодов пуст")
    for d in record.faults: enrich(d,profile)
    result=analyze(record,scenario,rule_ids=RULE_IDS[profile],scenarios=available)
    summary=dict(car=selected["car"],vehicle_id=selected["id"],profile=profile,km=km,source=kind,created=datetime.now().astimezone().isoformat(timespec="seconds"),
                 date=record.date or str(payload.get("date",""))[:50], count=len(record.rows),faults=record.faults,**result)
    data=dict(rows=record.rows,ignored=record.ignored)
    with database() as db:
        i=db.execute("INSERT INTO sessions(vehicle_id,summary,data) VALUES (?,?,?)",
                     (selected["id"],json.dumps(summary,allow_nan=False),json.dumps(data,allow_nan=False))).lastrowid
    return dict(id=i,**summary,**data)


def session(i:int):
    current=get(i)
    prior=[s for s in history(current["vehicle_id"]) if s["id"]<i and s["source"]==current["source"]]
    intervals=[v for s in [current,*prior] for v in s["intervals"]]
    distance=next((r["distance"] for r in reversed(current["rows"]) if "distance" in r),None)
    current["estimate"]=round(median(intervals)-distance,1) if len(intervals)>=3 and distance is not None and distance<median(intervals) else None
    current["previous"]={}
    current["baseline"]={}
    for mode,channels in current["modes"].items():
        for key in channels:
            records=[s["modes"][mode][key] for s in prior if key in s["modes"].get(mode,{})]
            if records: current["previous"].setdefault(mode,{})[key]=records[0]
            if len(records)>=3:
                current["baseline"].setdefault(mode,{})[key]=median(r["mean"] for r in records)
    current["channels"]=META
    return current


def export_csv(s):
    out=io.StringIO()
    writer=csv.writer(out,delimiter=";")
    def write(*args):
        writer.writerow(["'"+x if isinstance(x,str) and x.lstrip().startswith(("=","+","-","@")) else x for x in args])
    write(s["car"],PROFILES[s["profile"]],s["vehicle_id"],s["km"],s["created"],s["date"],s["scenario"],s["condition"],SOURCES[s["source"]])
    write("Параметр","Единица","Среднее","Минимум","Максимум","Предыдущее среднее")
    for k,v in s["modes"].get("all",{}).items():
        write(META[k][2],META[k][1],v["mean"],v["min"],v["max"],s["previous"].get("all",{}).get(k,{}).get("mean"))
    for c in s["checks"]: write(c["name"],STATUS[c["status"]],c["mode"],c["reason"],c["cause"],c["action"])
    for f in s["faults"]: write(f["code"],f["module"],f["status"],f["description"],f["frame"],f["cause"],f["action"])
    for event in s["events"]: write(*event.keys()); write(*event.values())
    keys=["time",*s["modes"].get("all",{})]
    write(*(META[k][2] for k in keys))
    write(*(META[k][1] for k in keys))
    for row in s["rows"]: write(*(row.get(k,"") for k in keys))
    return out.getvalue().encode("utf-8-sig")


SOURCES=dict(mock="Симуляция",csv="Импорт файла",example="Учебный файл",manual="Манометр")
STATUS=dict(NORMAL="Порог не превышен",INFORMATION="Информация",WARNING="Внимание",CRITICAL="Критично",
            UNKNOWN="Неизвестно",INSUFFICIENT_DATA="Недостаточно данных")


def api(path:str, payload:dict|None=None):
    if payload is not None:
        if path=="/api/vehicles": return add_vehicle(payload)
        if path=="/api/explain":
            return dict(text=assistant_local.explain(session(int(payload["id"]))))
        if path!="/api/sessions": raise ValueError("Операция недоступна")
        return create(payload)
    if path=="/api/usb": return OpComUsbProvider.inventory()
    if path=="/api/info" or path.startswith("/api/info/"):
        selected=vehicle(1 if path=="/api/info" else int(path.split("/")[-1]))
        profile=selected["profile"]
        return dict(assistant=bool(assistant_local.MODEL),meta=META,modes={k:v[0] for k,v in MODES.items()},scenarios=scenarios(profile),vehicles=garage(),
                    profiles=PROFILES,gm_brands=GM_BRANDS,vehicle_id=selected["id"],profile=profile,
                    car=selected["car"],sources=SOURCES,status=STATUS,history=history(selected["id"]))
    parts=path.strip("/").split("/")
    if parts[:2]!=["api","sessions"] or len(parts)<3: raise ValueError("Нет маршрута")
    i=int(parts[2])
    if parts[-1]=="replay": return ReplayDataProvider(Record(get(i)["rows"])).read().rows
    s=session(i)
    if parts[-1]=="csv": return export_csv(s)
    return s
