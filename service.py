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
from providers import MockDataProvider, OpComCsvProvider, OpComUsbProvider, Provider, Record, ReplayDataProvider

DB=Path(os.environ.get("INSIGNIA_DB","insignia.sqlite"))
CAR="Opel Insignia A Facelift · 2015 · A20DTR · 2.0 CDTI BiTurbo · 195 л.с. · 400 Н·м · АКПП"
try:
    from sqlalchemy import create_engine
except ImportError:
    create_engine=None


@contextmanager
def database():
    engine=create_engine("sqlite:///"+DB.resolve().as_posix()) if create_engine else None
    db=engine.raw_connection() if engine else sqlite3.connect(DB)
    try:
        if db.execute("PRAGMA user_version").fetchone()[0]==0:
            db.executescript("""CREATE TABLE IF NOT EXISTS sessions(
                id INTEGER PRIMARY KEY, summary TEXT NOT NULL, data TEXT NOT NULL);
                PRAGMA user_version=1;""")
        yield db
        db.commit()
    finally:
        db.close()
        if engine: engine.dispose()


def history():
    with database() as db:
        return [dict(id=i,**json.loads(raw)) for i,raw in db.execute("SELECT id,summary FROM sessions ORDER BY id DESC")]


def get(i:int):
    with database() as db:
        row=db.execute("SELECT summary,data FROM sessions WHERE id=?",(i,)).fetchone()
    if not row: raise ValueError("Сессия не найдена")
    return dict(id=i,**json.loads(row[0]),**json.loads(row[1]))


def enrich(d):
    code=d["code"]
    if code.startswith("P052"):
        advice=("CRITICAL","Цепь датчика или система смазки","Проверка манометром в сервисе",["oil","manual","low","rpm"])
    elif code in ("P0299","P0234"):
        advice=("WARNING","Управление турбинами или негерметичность","Проверить тракт и вакуум",["boost","target","load"])
    elif code.startswith("U"):
        advice=("INFORMATION","Питание или обмен между модулями","Сопоставить время события и питание модулей",["volts","alt"])
    elif code=="B1325":
        advice=("WARNING","Питание модуля","Проверить напряжение и соединения",["volts"])
    else:
        advice=("UNKNOWN","Причина не определена","Уточнить описание и подкод по документации модуля",[])
    d.update(zip(("severity","cause","action","related"),advice))


def create(payload:dict):
    kind=payload.get("source","csv")
    scenario=payload.get("scenario","all")
    km=payload.get("km",265000)
    if km is not None: km=int(km)
    if scenario not in SCENARIOS or (km is not None and not 0<=km<=9999999): raise ValueError("Проверьте сценарий и пробег")
    provider:Provider
    if kind=="mock":
        step=float(payload.get("step",.2))
        if not .05<=step<=2: raise ValueError("Интервал от 0,05 до 2 с")
        provider=MockDataProvider(step)
    elif kind=="usb": provider=OpComUsbProvider()
    elif kind in ("csv","example","manual"):
        provider=OpComCsvProvider(base64.b64decode(payload["data"],validate=True))
    else: raise ValueError("Неизвестный источник")
    record=provider.read()
    if payload.get("faults"):
        record.faults=OpComCsvProvider(base64.b64decode(payload["faults"],validate=True)).read().faults
        if not record.faults: raise ValueError("Файл кодов пуст")
    for d in record.faults: enrich(d)
    result=analyze(record,scenario)
    summary=dict(car=CAR,km=km,source=kind,created=datetime.now().astimezone().isoformat(timespec="seconds"),
                 date=record.date or str(payload.get("date",""))[:50], count=len(record.rows),faults=record.faults,**result)
    data=dict(rows=record.rows,ignored=record.ignored)
    with database() as db:
        i=db.execute("INSERT INTO sessions(summary,data) VALUES (?,?)",
                     (json.dumps(summary,allow_nan=False),json.dumps(data,allow_nan=False))).lastrowid
    return dict(id=i,**summary,**data)


def session(i:int):
    current=get(i)
    prior=[s for s in history() if s["id"]<i and s["source"]==current["source"]]
    intervals=[v for s in [current,*prior] for v in s["intervals"]]
    distance=next((r["distance"] for r in reversed(current["rows"]) if "distance" in r),None)
    current["estimate"]=round(median(intervals)-distance,1) if len(intervals)>=3 and distance is not None and distance<median(intervals) else None
    current["previous"]={}
    current["baseline"]={}
    for mode,channels in current["modes"].items():
        previous=current["previous"].setdefault(mode,{})
        baseline=current["baseline"].setdefault(mode,{})
        for key in channels:
            records=[s["modes"][mode][key] for s in prior if key in s["modes"].get(mode,{})]
            if records: previous[key]=records[0]
            if len(records)>=3:
                baseline[key]=median(r["mean"] for r in records)
    current["channels"]=META
    return current


def export_csv(s):
    out=io.StringIO()
    writer=csv.writer(out,delimiter=";")
    def write(*args):
        writer.writerow(["'"+x if isinstance(x,str) and x.lstrip().startswith(("=","+","-","@")) else x for x in args])
    write(s["car"],s["km"],s["created"],s["date"],s["scenario"],s["condition"],SOURCES[s["source"]])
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


SOURCES=dict(mock="Симуляция",csv="Импорт OP-COM",example="Учебный файл",manual="Манометр")
STATUS=dict(NORMAL="Порог не превышен",INFORMATION="Информация",WARNING="Внимание",CRITICAL="Критично",
            UNKNOWN="Неизвестно",INSUFFICIENT_DATA="Недостаточно данных")


def api(path:str, payload:dict|None=None):
    if payload is not None:
        if path=="/api/explain":
            return dict(text=assistant_local.explain(session(int(payload["id"]))))
        if path!="/api/sessions": raise ValueError("Операция недоступна")
        return create(payload)
    if path=="/api/info":
        return dict(assistant=bool(assistant_local.MODEL),meta=META,modes={k:v[0] for k,v in MODES.items()},scenarios=SCENARIOS,
                    car=CAR,sources=SOURCES,status=STATUS,history=history())
    parts=path.strip("/").split("/")
    if parts[:2]!=["api","sessions"] or len(parts)<3: raise ValueError("Нет маршрута")
    i=int(parts[2])
    if parts[-1]=="replay": return ReplayDataProvider(Record(get(i)["rows"])).read().rows
    s=session(i)
    if parts[-1]=="csv": return export_csv(s)
    return s
