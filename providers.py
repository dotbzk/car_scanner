import csv
import math
import random
import re
from dataclasses import dataclass, field
from typing import Protocol

Sample = dict[str, float]


@dataclass
class Record:
    rows: list[Sample] = field(default_factory=list)
    faults: list[dict] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    date: str = ""


class Provider(Protocol):
    def read(self) -> Record: ...


class OpComUsbProvider:
    @staticmethod
    def inventory():
        from usb_devices import inventory
        return inventory()

    def read(self) -> Record:
        raise ValueError("Прямое чтение ЭБУ через OP-COM не подтверждено. Используйте импорт файлов.")


@dataclass
class ReplayDataProvider:
    record: Record

    def read(self) -> Record:
        return self.record


# group, canonical unit, Russian label, accepted aliases
CHANNELS = """
time all sec Время|Time|Time (sec)|seconds|t
rpm engine RPM Обороты|Engine Speed|Обороты двигателя
idle engine RPM Целевой ХХ|Desired Idle Speed
ect engine °C Температура ОЖ|ECT Sensor|Coolant Temperature|Engine Coolant Temperature
oiltemp engine °C Температура масла|Oil Temperature|Engine Oil Temperature
oil engine kPa Давление масла|Oil Pressure|Actual Oil Pressure|Engine Oil Pressure
manual engine kPa Манометр|Mechanical Oil Pressure
switch engine - Контакт масла (сырое состояние)|Oil Pressure Switch|Oil Pressure Switch Status
low engine - Тревога давления масла|Oil Low|Low Oil Pressure Warning
starter engine - Стартер|Starter Activation
runtime engine h Время работы|Engine Runtime
hours engine h Моточасы|Engine Operating Hours
load engine % Нагрузка|Engine Load
speed engine km/h Скорость|Vehicle Speed
rail inj kPa Давление рампы|Fuel Rail Pressure|Actual Fuel Rail Pressure
railset inj kPa Задание рампы|Desired Fuel Rail Pressure
quantity inj mg/stroke Подача топлива|Injection Quantity
timing inj ° Угол впрыска|Injection Timing
soot dpf g Сажа|Calculated Soot Mass|Soot Mass
ash dpf g Зола|Ash Accumulation|Ash Mass
sat dpf % Заполнение|DPF Saturation
dp dpf kPa Перепад DPF|DPF Differential Pressure|Differential Pressure
egt dpf °C Температура выхлопа|Exhaust Gas Temperature|Exhaust Gas Temperature 1
egt2 dpf °C Температура выхлопа 2|Exhaust Gas Temperature 2
distance dpf km После регенерации|Distance Since Last Regeneration
regen dpf - Регенерация|Regeneration Status|Active Regeneration|DPF Regeneration
failed dpf count Неудачные попытки|Failed Regeneration Attempts
duration dpf sec Длительность регенерации|Regeneration Duration
egr egr % Положение EGR|EGR Position Sensor|Actual EGR Position
egrset egr % Задание EGR|Desired EGR Position
maf egr g/s Расход воздуха|MAF Sensor|Actual MAF|Mass Air Flow
mafset egr g/s Задание расхода|Desired Air Flow|Desired MAF
map turbo kPa Давление коллектора|Intake Manifold Pressure|MAP Sensor
boost turbo kPa Наддув|Boost Pressure Sensor|Actual Boost Pressure
target turbo kPa Задание наддува|Desired Boost Pressure
baro turbo kPa Атмосферное давление|BARO (Barometric Pressure)|Atmospheric Pressure
vane turbo mm Геометрия турбины|Turbocharger Vane Position
act turbo % Привод 1|Turbocharger Actuator Position
cmd turbo % Команда 1|Turbocharger Control Command
act2 turbo % Привод 2|Turbocharger Actuator Position 2
cmd2 turbo % Команда 2|Turbocharger Control Command 2
transition turbo - Переход ступеней|Turbo Transition
iat turbo °C Воздух на впуске|IAT Sensor 1|Intake Air Temperature
iat2 turbo °C Воздух на впуске 2|IAT Sensor 2
pedal turbo % Педаль|Accelerator Pedal Position
atf at °C Температура АКПП|Transmission Fluid Temperature
gear at count Передача|Current Gear
request at count Запрошенная передача|Requested Gear
input at RPM Входной вал|Input Shaft Speed
output at RPM Выходной вал|Output Shaft Speed
slip at RPM Проскальзывание|Torque Converter Slip
lock at - Блокировка|Lock-up Clutch Status
shift at sec Время переключения|Shift Duration
adapt at ms Адаптация|Adaptation Value
volts electric V Напряжение сети|System Voltage|Battery Voltage
alt electric V Генератор|Alternator Voltage
eload electric % Электрическая нагрузка|Electrical Load
fuel fuel l/h Расход топлива|Fuel Consumption|Instantaneous Fuel Consumption
""".strip().splitlines()
CHANNELS += [f"c{i} inj mg/stroke Коррекция {i}|Injector Correction Cylinder {i}|Injector {i} Correction" for i in range(1,5)]
META, ALIAS = {}, {}
for line in CHANNELS:
    key, group, unit, names = line.split(" ", 3)
    META[key] = [group, unit, names.split("|")[0]]
    for name in [key, *names.split("|")]:
        ALIAS[name.casefold()] = key


ALIAS.update({"engine rpm":"rpm", "control module voltage":"volts",
              "intake manifold absolute pressure":"map", "calculated engine load":"load",
              "mass air flow rate":"maf", "mass air flow sensor air flow rate":"maf",
              "absolute barometric pressure":"baro", "time (s)":"time", "time [s]":"time"})


def number(raw: str, key: str, unit: str) -> float | None:
    raw = raw.strip().casefold().replace(",", ".")
    u = unit.strip().lower()
    target = META[key][1].lower()
    if target == "-":
        if u not in ("","-"): return None
        if raw in ("on","active","yes","вкл","да","locked","1","1.0"): return 1
        if raw in ("off","inactive","no","выкл","нет","unlocked","0","0.0"): return 0
        return None
    if key == "runtime" and re.fullmatch(r'\d+:\d\d:\d\d', raw):
        h,m,s = map(int,raw.split(":"))
        return h+m/60+s/3600
    try:
        x = float(raw)
    except ValueError:
        return None
    if not math.isfinite(x) or abs(x)>1e10: return None
    if not u or u == target: return x
    if target=="°c" and u in ("°f","f"): return (x-32)/1.8
    scale = {"kpa":{"bar":100,"бар":100,"кпа":1,"mpa":1000,"mbar":.1,"hpa":.1,"pa":.001,"psi":6.89476},
             "°c":{"c":1,"°с":1},"sec":{"s":1,"с":1,"ms":.001,"min":60},
             "rpm":{"об/мин":1},"v":{"в":1,"mv":.001},"g/s":{"kg/h":1/3.6},
             "km/h":{"км/ч":1},"mg/stroke":{"mg/str":1,"мг/такт":1},"l/h":{"л/ч":1}}
    factor = scale.get(target,{}).get(u)
    return x*factor if factor else None


def fault(code, module, status, description, frame=""):
    state = status.strip().casefold()
    state = ("Историческая" if state in ("not present","history","historical","историческая","не присутствует")
             else "Текущая" if state in ("present","active","current","текущая","присутствует") else "Неизвестно")
    return dict(code=code,module=module,status=state,description=description,frame=frame)


@dataclass
class OpComCsvProvider:
    data: bytes

    def lines(self) -> list[str]:
        try:
            src = self.data.decode("utf-16" if self.data.startswith((b'\xff\xfe',b'\xfe\xff')) else "utf-8-sig")
        except UnicodeError:
            src = self.data.decode("cp1251",errors="replace")
        return src.replace("\0","").splitlines()

    def read(self) -> Record:
        lines = self.lines()
        src = "\n".join(lines)
        rec = Record()
        if "Source Address:" in src or "Communication Window>" in src:
            module = "?"
            for i,line in enumerate(lines):
                if "Source Address:" in line: module=line.split(":")[-1].strip()
                if "Communication Window>" in line: module=line.split(">")[-1].strip()
                match=re.match(r"^\s*([PCBU][0-9A-F]{4})\s*-\s*(.*)",line)
                if match:
                    state=lines[i+1].split("-")[-1] if i+1<len(lines) else ""
                    rec.faults.append(fault(match[1],module,state,match[2]))
        elif "Measuring blocks information:" in src:
            rec.date=next((x.split(",")[-1] for x in lines if "Date and time>" in x),"")
            row={"time":0}
            for line in src.split("Measuring blocks information:",1)[1].splitlines():
                if "," not in line: continue
                label,val=line.split(",",1)
                raw,_,unit=val.strip().partition(" ")
                self.put(rec,row,label,raw,unit)
            if len(row)>1: rec.rows.append(row)
        else:
            for i,line in enumerate(lines):
                if line.startswith("[TIMESTAMP]"): rec.date=line.partition(",")[2]
                sep=max(",;\t",key=line.count)
                headers=[x.strip().strip('"') for x in line.split(sep)]
                if "Code" in headers:
                    for d in csv.DictReader(lines[i:],delimiter=sep):
                        if re.fullmatch('[PCBU][0-9A-F]{4}',d.get('Code') or ''):
                            rec.faults.append(fault(d["Code"],*(d.get(k) or "" for k in ("Module","Status","Description","Freeze Frame"))))
                    break
                if ALIAS.get(headers[0].lower())!="time": continue
                rows=list(csv.reader(lines[i+1:],delimiter=sep))
                units=[""]*len(headers)
                if rows and rows[0] and rows[0][0].strip().lower() in ("sec","ms","s","с",""):
                    units=rows.pop(0)
                for cells in rows:
                    if not cells: continue
                    sample={}
                    for j,(name,val) in enumerate(zip(headers,cells)):
                        self.put(rec,sample,name,val,units[j] if j<len(units) else "")
                    if "time" not in sample or (rec.rows and sample["time"]<rec.rows[-1]["time"]):
                        raise ValueError("Проверьте время и порядок отсчётов")
                    if len(sample)>1: rec.rows.append(sample)
                break
        if not rec.rows and not rec.faults: raise ValueError("Нет распознанных измерений или кодов DTC")
        return rec

    @staticmethod
    def put(rec, row, name, raw, unit):
        if not name or not raw.strip(): return
        if name.casefold() not in ALIAS and name.endswith(("]",")")):
            name,unit=re.split(r"\s*[\[(]",name[:-1],maxsplit=1)
        key=ALIAS.get(name.strip().casefold())
        value=number(raw,key,unit) if key else None
        if value is not None and key not in row:
            row[key]=value
        else:
            label=f"{name} [{unit}]"
            if label not in rec.ignored: rec.ignored.append(label)


@dataclass
class MockDataProvider:
    interval: float = .2

    def read(self) -> Record:
        rng=random.Random(15)
        rows=[]
        for i in range(int(90/self.interval)+1):
            t=round(i*self.interval,3)
            drive=t>=20
            speed=min(115,max(0,(t-20)*3))
            rpm=0 if t<1 else 235 if t<2 else (1700+speed*8 if drive else 860)+rng.gauss(0,6)
            target=200 if drive else 101
            gear=min(6,1+int(speed/20))
            rows.append(dict(time=t,rpm=round(rpm),ect=round(14+t*.32,1),oiltemp=round(14+t*.18,1),
                starter=int(1<=t<2),low=int(t<3.4),volts=12.5 if t<1 else 10.6 if t<2 else 14.1,
                speed=round(speed,2),load=70 if drive else 21,rail=0 if not rpm else 95000 if drive else 31000,
                railset=0 if not rpm else 96000 if drive else 32000,c1=.3,c2=-.4,c3=.2,c4=-.1,
                sat=58,soot=17,dp=6 if drive else 1,regen=0,distance=233+round(max(0,t-20)**2/2400,2),
                egr=8 if drive else 29,egrset=9 if drive else 30,maf=70 if drive else 13,mafset=72 if drive else 14,
                target=target,boost=155 if 33<t<46 else target-2,baro=100,iat=23,transition=int(32<t<36),
                cmd=65,act=62,cmd2=50,act2=48,atf=round(15+t*.2),gear=gear,request=gear,lock=int(speed>80),
                slip=12 if speed>80 else 155,fuel=0 if not rpm else 8.3 if drive else .9))
        return Record(rows)
