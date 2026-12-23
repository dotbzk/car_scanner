import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import service
from analysis import analyze
from providers import OpComCsvProvider, Record, MockDataProvider, number
from run import dispatch


class TestImport(unittest.TestCase):
    def test_examples(self):
        r=OpComCsvProvider(Path("examples/start.csv").read_bytes()).read()
        self.assertEqual(r.rows[-2]["manual"],210)
        self.assertNotIn("oil",r.rows[-1])
        result=analyze(r,"cold")
        self.assertTrue(result["valid"])
        self.assertEqual(result["events"][0]["Задержка снятия тревоги, с"],1)
        self.assertEqual(result["checks"][0]["status"],"CRITICAL")

    def test_switch(self):
        r=OpComCsvProvider(b"Time,Engine Speed,Oil Pressure Switch\nsec,RPM,\n0,0,On\n1,800,Off").read()
        self.assertEqual(r.rows[-1],dict(time=1,rpm=800,switch=0))
        self.assertEqual(analyze(r,"cold")["checks"][0]["status"],"INSUFFICIENT_DATA")

    def test_duplicate(self):
        r=OpComCsvProvider(b"Time,Boost Pressure Sensor,Boost Pressure Sensor\nsec,kPa,V\n0,104,1.1\n0,105,1.2").read()
        self.assertEqual([x["boost"] for x in r.rows],[104,105])
        self.assertEqual(len(r.ignored),1)

    def test_units(self):
        self.assertEqual(number("3","oil","bar"),300)
        self.assertIsNone(number("1","oil","V"))
        self.assertIsNone(number("NaN","oil","kPa"))
        self.assertIsNone(number("Present","switch",""))

    def test_order(self):
        with self.assertRaises(ValueError):
            OpComCsvProvider(b"Time,RPM\n1,1200\n0,200").read()

    def test_real(self):
        paths=list(Path(".").glob("OP*/Logs/*.csv"))
        if not paths:self.skipTest("Личные логи не установлены")
        for p in paths:
            r=OpComCsvProvider(p.read_bytes()).read()
            self.assertEqual(len(r.rows),105 if p.name.startswith("Live") else 1)
            self.assertEqual(r.rows[0]["boost"],102)
            self.assertNotIn("oil",r.rows[0])
            self.assertFalse(analyze(r,"cold")["valid"])
        for p in Path(".").glob("OP*/FaultCodes/*txt"):
            faults=OpComCsvProvider(p.read_bytes()).read().faults
            self.assertTrue(faults)
            if p.name.startswith("Diag"):
                self.assertEqual(len(faults),8)
                self.assertTrue(all(x["status"]=="Историческая" for x in faults))


class TestService(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=patch.object(service,"DB",Path(tmp.name)/"test.sqlite")
        db.start()
        self.addCleanup(db.stop)

    def test_roundtrip(self):
        for name in service.SCENARIOS:
            status,_,data=dispatch("/api/sessions",dict(source="mock",scenario=name,step=.5))
            self.assertEqual(status,200)
            result=json.loads(data)
            route="/api/sessions/"+str(result["id"])
            self.assertEqual(json.loads(dispatch(route+"/replay")[2]),result["rows"])
            self.assertIn("Обороты",dispatch(route+"/csv")[2].decode("utf8"))
            self.assertEqual(json.loads(dispatch(route)[2])["source"],"mock")
        self.assertEqual(len(service.history()),9)

    def test_blocked(self):
        for payload in [dict(source="usb"),dict(source="mock",step=0),dict(source="csv",data="")]:
            self.assertEqual(dispatch("/api/sessions",payload)[0],422)
        self.assertFalse(service.history())

    def test_dtc_and_isolation(self):
        service.create(dict(source="mock"))
        result=service.create(dict(source="csv",data=base64.b64encode(Path("examples/errors.csv").read_bytes())))
        self.assertEqual(result["faults"][0]["frame"],"2100 об/мин")
        self.assertFalse(service.session(result["id"])["previous"])

    def test_regeneration(self):
        raw=b"Time,distance,regen\n0,310,0\n1,311,1\n2,0,0\n3,305,0\n4,306,1\n5,0,0\n6,300,0\n7,301,1\n8,0,0\n9,30,0"
        result=service.create(dict(data=base64.b64encode(raw)))
        self.assertEqual(service.session(result["id"])["estimate"],275)

    def test_http_assets(self):
        self.assertEqual(dispatch("/")[0],200)
        self.assertEqual(dispatch("/../service.py")[0],404)
        self.assertEqual(dispatch("/api/info")[0],200)

    def test_baseline(self):
        for rpm in (800,850,900,1200):
            s=service.create(dict(data=base64.b64encode(f"Time,RPM\n0,{rpm}".encode())))
        self.assertEqual(service.session(s["id"])["baseline"]["all"]["rpm"],850)

    def test_http_request(self):
        from io import BytesIO
        from types import SimpleNamespace
        from run import Handler
        stream=BytesIO()
        body=b'{"source":"mock","step":2}'
        request=b"POST /api/sessions HTTP/1.0\r\nHost: 127.0.0.1:8765\r\nX-Insignia: 1\r\nContent-Length: %d\r\n\r\n"%len(body)+body
        socket=SimpleNamespace(makefile=lambda *_: BytesIO(request),sendall=stream.write)
        Handler(socket,("127.0.0.1",1),SimpleNamespace(server_port=8765))
        headers,response=stream.getvalue().split(b"\r\n\r\n",1)
        self.assertIn(b"200 OK",headers)
        self.assertEqual(json.loads(response)["count"],46)
