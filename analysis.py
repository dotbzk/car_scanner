import json
from pathlib import Path
from statistics import fmean, pstdev, median
from providers import META, Record, Sample

try:
    import numpy as np
    import pandas as pd
    from scipy.stats import linregress
except ImportError:
    pd = None

MODES = {
    "all":("Все отсчёты",set(),lambda r:True),
    "running":("Двигатель работает",{"rpm"},lambda r:r["rpm"]>=600),
    "idle":("Холостой ход",{"rpm","speed"},lambda r:600<=r["rpm"]<=1050 and r["speed"]==0),
    "cold":("Холодный",{"ect"},lambda r:r["ect"]<35),
    "warm":("Прогретый",{"ect"},lambda r:r["ect"]>=80),
    "city":("Город",{"speed"},lambda r:0<r["speed"]<=60),
    "highway":("Трасса",{"speed"},lambda r:r["speed"]>=90),
    "load":("Под нагрузкой",{"load","rpm"},lambda r:r["load"]>=55 and r["rpm"]>=1400),
    "regen":("Регенерация",{"regen"},lambda r:r["regen"]==1),
    "crank":("Стартер",{"starter"},lambda r:r["starter"]==1),
    "stage":("Переход BiTurbo",{"transition"},lambda r:r["transition"]==1),
    "locked":("Блокировка",{"lock"},lambda r:r["lock"]==1),
    "moving":("В движении",{"speed"},lambda r:r["speed"]>0),
    "coldidle":("Холодный ХХ",{"speed","rpm","ect"},lambda r:matches(r,"idle") and matches(r,"cold")),
    "warmidle":("Прогретый ХХ",{"speed","rpm","ect"},lambda r:matches(r,"idle") and matches(r,"warm")),
    "steady":("Прогретый ХХ без регенерации",{"speed","rpm","ect","regen"},lambda r:matches(r,"idle") and matches(r,"warm") and not r["regen"]),
    "accel":("Ускорение",{"accel"},lambda r:r["accel"]>1),
}
SCENARIOS={
 "all":("Полная проверка","Любая существующая запись", "all",""),
 "cold":("Холодный пуск","Только имеющийся лог до и после запуска, ОЖ ниже 35 °C","cold","rpm starter low volts ect oiltemp"),
 "engine":("Прогретый ХХ","ОЖ от 80 °C, машина стоит, регенерация выключена","steady","rpm ect speed regen"),
 "inj":("Баланс цилиндров","Холостой ход, автомобиль стоит","idle","rpm speed c1 c2 c3 c4"),
 "dpf":("Состояние DPF","Холостой ход с записью перепада","idle","rpm speed dp sat"),
 "egr":("Работа EGR","Работающий двигатель с заданием и обратной связью","running","rpm egr egrset maf mafset"),
 "turbo":("BiTurbo","Архив обычной поездки под нагрузкой","load","rpm load boost target"),
 "at":("АКПП","Архив движения с данными блока коробки","moving","speed gear request slip lock atf"),
 "electric":("Электрика","Имеющаяся запись со стартером","crank","starter volts")
}
try:
    from yaml import safe_load as load_rules
except ImportError:
    load_rules=json.loads
RULES=load_rules(Path(__file__).with_name("rules.yaml").read_text(encoding="utf8"))
if len({rule["id"] for rule in RULES}) != len(RULES):
    raise ValueError("Повтор идентификатора правила")
for k,g,u,n in [('accel','engine','km/h/s','Изменение скорости'),('l100','fuel','l/100 km','Мгновенный расход'),('delta','egr','%','Ошибка EGR'),('boostgap','turbo','kPa','Ошибка наддува')]:
    META[k]=[g,u,n]


def matches(r,mode):
    _,keys,test=MODES[mode]
    return keys<=r.keys() and test(r)


def stats(points):
    t,x=zip(*points)
    mean,sd=fmean(x),pstdev(x)
    slope=None
    if len(set(t))>1:
        if pd is not None:
            series=pd.Series(x)
            mean,sd=float(series.mean()),float(np.std(series))
            slope=float(linregress(t,x).slope)
        else:
            center=fmean(t)
            slope=sum((a-center)*(b-mean) for a,b in points)/sum((a-center)**2 for a in t)
    return dict(n=len(x),min=min(x),max=max(x),mean=round(mean,4),std=round(sd,4),
                moving=round(fmean(x[-10:]),4),outliers=sum(abs(v-mean)>3*sd for v in x),
                slope=round(slope,6) if slope is not None else None)


def evaluate(rows, rule):
    mode,op,keys=rule["mode"],rule["operation"],rule["channels"]
    limit=rule["threshold"]
    if op not in {"delay","spread","gap","diff","abs","min","std","mean","max"}:
        raise ValueError("Неизвестный оператор")
    required=set(keys)|MODES[mode][1]
    result=dict(id=rule["id"],group=rule["group"],name=rule["name"],description=rule["description"],mode=MODES[mode][0],required=sorted(required),
                limit=limit,source=rule["source"],confidence=rule["confidence"],status="INSUFFICIENT_DATA",
                reason="Недостаточно совместных отсчётов в режиме",cause="",action="")
    values=[]
    since=None
    for r in rows:
        if not required<=r.keys() or not matches(r,mode):
            since=None
            continue
        x=[r[k] for k in keys]
        if op=="delay":
            if x[0]==x[1]: since=None
            elif since is None: since=r["time"]
            v=r["time"]-since if since is not None else 0
        elif op=="spread": v=max(x)-min(x)
        elif op=="gap": v=abs(x[0]-x[1])
        elif op=="diff": v=x[0]-x[1]
        elif op=="abs": v=abs(x[0])
        else: v=x[0]
        values.append(v)
    if len(values)<(3 if op in ("std","mean","delay") else 1): return result
    value={"min":min,"std":pstdev,"mean":fmean}.get(op,max)(values)
    hit=value<limit if op=="min" else value>limit
    label={"min":"Минимум","mean":"Среднее","std":"СКО","delay":"Ожидание, с","spread":"Макс. разброс","gap":"Макс. модуль разности","diff":"Макс. разность","abs":"Макс. модуль"}.get(op,"Максимум")
    result.update(status=rule["severity"] if hit else "NORMAL",reason=f"{label} {value:.3f}, критерий {'<' if op=='min' else '>'} {limit}, отсчётов {len(values)}")
    if hit:
        result.update(cause=rule["cause"],action=rule["action"])
        if op=="spread":
            bad=max((abs(r[k]-median(r[j] for j in keys)),k) for r in rows if required<=r.keys() and matches(r,mode) for k in keys)
            result["reason"]+=f". Наибольшее отклонение от медианы у цилиндра {bad[1][-1]}"
    return result


def starts(rows):
    events=[]
    before=None
    for i,r in enumerate(rows):
        if "rpm" not in r: continue
        if before is not None and before<600<=r["rpm"]:
            event={"Пуск, с":r["time"],"ОЖ, °C":r.get("ect"),"Масло, °C":r.get("oiltemp"),
                   "Задержка снятия тревоги, с":None}
            crank=[x for x in rows[:i+1] if x.get("starter")==1 and r["time"]-x["time"]<=10]
            if crank:
                event["Стартер, с"]=crank[0]["time"]
                event["Минимум, В"]=min((x["volts"] for x in crank if "volts" in x),default=None)
            if "switch" in r:
                event["Контакт при пуске"]=r["switch"]
            for x in rows[i:]:
                if x.get("rpm",0)<600 or x["time"]-r["time"]>15: break
                if "switch" in r and "switch" in x and x["switch"]!=r["switch"]:
                    event.setdefault("Изменение контакта после пуска, с",round(x["time"]-r["time"],4))
                if r.get("low")==1 and x.get("low")==0 and x["time"]>r["time"]:
                    if event["Задержка снятия тревоги, с"] is None:
                        event["Задержка снятия тревоги, с"]=round(x["time"]-r["time"],4)
            events.append(event)
        before=r["rpm"]
    return events


def analyze(record:Record, scenario:str, *, rule_ids=None, scenarios=SCENARIOS):
    rows=record.rows
    for a,b in zip(rows,rows[1:]):
        dt=b["time"]-a["time"]
        if dt>0 and "speed" in a and "speed" in b: b["accel"]=round((b["speed"]-a["speed"])/dt,3)
    for r in rows:
        if r.get("speed",0)>0 and "fuel" in r: r["l100"]=round(100*r["fuel"]/r["speed"],3)
        for k,a,b in [("delta","egr","egrset"),("boostgap","boost","target")]:
            if a in r and b in r: r[k]=round(r[a]-r[b],3)
    modes={}
    for mode in MODES:
        cols={}
        for r in rows:
            if matches(r,mode):
                for k,v in r.items():
                    if k!="time": cols.setdefault(k,[]).append((r["time"],v))
        if cols: modes[mode]={k:stats(p) for k,p in cols.items()}
    name,condition,mode,needed=scenarios[scenario]
    events=starts(rows)
    missing=[META[k][2] for k in needed.split() if k not in modes.get(mode,{})]
    valid=any(matches(r,mode) and set(needed.split())<=r.keys() for r in rows)
    if scenario=="cold":
        valid=valid and any(e["ОЖ, °C"] is not None and e["ОЖ, °C"]<35 and "Стартер, с" in e for e in events)
    checks=[evaluate(rows,r) for r in RULES if rule_ids is None or r["id"] in rule_ids]
    intervals=[]
    durations=[]
    begin=None
    for a,b in zip(rows,rows[1:]):
        if a.get("regen")==0 and b.get("regen")==1:
            begin=b["time"]
            if a.get("distance",0)>0: intervals.append(a["distance"])
        if begin is not None and b.get("regen")==0:
            durations.append(round(b["time"]-begin,2))
            begin=None
    warmup=None
    cold=next((x for x in rows if matches(x,"cold") and matches(x,"running")),None)
    if cold:
        warmup=next((round(x["time"]-cold["time"],2) for x in rows
                     if x["time"]>cold["time"] and matches(x,"warm") and matches(x,"running")),None)
    return dict(warmup=warmup,modes=modes,checks=checks,events=events,intervals=intervals,durations=durations,
                scenario=name,condition=condition,missing=missing,valid=valid)
