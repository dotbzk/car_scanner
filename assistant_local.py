"""Opt-in local chat server. No redirects, proxies, tools or raw log text."""
from http.client import HTTPConnection, HTTPException
import json
import os

MODEL=os.getenv("INSIGNIA_MODEL","").strip()


def explain(session:dict)->str:
    if not MODEL:
        raise ValueError("Локальная модель не настроена")
    summary={
        "profile":session["profile"],"source":session["source"],"scenario":session["scenario"],"valid":session["valid"],
        "missing":session["missing"],"starts":session["events"],
        "findings":[c for c in session["checks"] if c["status"] in ("WARNING","INFORMATION","CRITICAL")],
        "codes":[[f["code"],f["status"]] for f in session["faults"]],
        "statistics":session["modes"].get("all",{}),
        "previous":session["previous"].get("all",{}),
    }
    prompt=("Объясни по-русски наблюдения для выбранного профиля. Профиль expert относится к Opel A20DTR. Для остальных модель неизвестна. Отдельно укажи неопределённость, "
            "связи, гипотезы и проверки в сервисе. Не считай эвристики допусками, "
            "не назначай ремонт, пуски, поездки и управляющие воздействия. "
            "Симуляция не характеризует машину. При тревоге масла нужна проверка манометром.")
    payload=dict(model=MODEL,stream=False,messages=[
        dict(role="system",content=prompt),dict(role="user",content=json.dumps(summary,ensure_ascii=False))])
    conn=HTTPConnection("127.0.0.1",11434,timeout=60)
    try:
        conn.request("POST","/api/chat",json.dumps(payload).encode(),{"Content-Type":"application/json"})
        response=conn.getresponse()
        if response.status!=200: raise ValueError()
        return str(json.loads(response.read(512000))["message"]["content"])
    except (OSError,HTTPException,ValueError,TypeError,KeyError) as exc:
        raise ValueError("Нет ответа локальной модели") from exc
    finally:
        conn.close()
