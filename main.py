import os
from contextlib import asynccontextmanager
from updater import updates
from typing import Literal
from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from run import dispatch,WEB

@asynccontextmanager
async def lifespan(app):
    updates.start(os.getenv("INSIGNIA_AUTO_UPDATE")=="1")
    yield


app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1"])


class Upload(BaseModel):
    vehicle_id:int=Field(default=1,ge=1)
    source:Literal["csv","mock","manual","example","usb"]
    scenario:str="all"
    date:str=""
    km:int|None=Field(default=None,ge=0)
    step:float=.2
    data:str=Field(default="",max_length=12000000)
    faults:str=""


def reply(path,body=None):
    status,mime,data=dispatch(path,body)
    return Response(data,status_code=status,media_type=mime,headers={"Cache-Control":"no-store"})


@app.get("/api/{path:path}")
def read(path:str):
    return reply("/api/"+path)


@app.post("/api/update")
def update(body:dict[str,str],x_insignia:str=Header()):
    if x_insignia!="1": raise HTTPException(403)
    return reply("/api/update",body)


class Vehicle(BaseModel):
    profile:Literal["gm","obd"]
    brand:str
    model:str


@app.post("/api/vehicles")
def register(body:Vehicle,x_insignia:str=Header()):
    if x_insignia!="1": raise HTTPException(403)
    return reply("/api/vehicles",body.model_dump())


@app.post("/api/sessions")
def save(upload:Upload,x_insignia:str=Header()):
    if x_insignia!="1": raise HTTPException(403)
    return reply("/api/sessions",upload.model_dump(exclude_unset=True))


@app.post("/api/explain")
def explain(body:dict[str,int],x_insignia:str=Header()):
    if x_insignia!="1": raise HTTPException(403)
    return reply("/api/explain",body)


app.mount("/",StaticFiles(directory=WEB/"dist",html=True))
