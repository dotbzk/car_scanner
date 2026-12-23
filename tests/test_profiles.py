import base64
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import service
import usb_devices
from obd import ObdCsvProvider, decode_response
from run import dispatch


class TestGarage(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(service,"DB",Path(tmp)/"test.sqlite"))

    def test_existing_database(self):
        with sqlite3.connect(service.DB) as db:
            db.executescript("""CREATE TABLE sessions(id INTEGER PRIMARY KEY, summary TEXT NOT NULL, data TEXT NOT NULL);
                INSERT INTO sessions VALUES (1,'{"source":"csv"}','{"rows":[]}');
                PRAGMA user_version=1;""")
        db.close()
        self.assertEqual(service.history()[0]["vehicle_id"],1)
        self.assertEqual(service.get(1)["profile"],"expert")
        self.assertEqual(service.get(1)["rows"],[])
        self.assertEqual(len(service.garage()),1)

    def test_vehicle_isolation(self):
        first = service.create({"source":"mock"})
        second = service.api("/api/vehicles",dict(profile="gm",brand="Opel",model="Astra"))
        third = service.add_vehicle(dict(profile="gm",brand="Opel",model="Astra"))
        for vehicle in (second,third):
            result = service.create(dict(source="mock",vehicle_id=vehicle["id"]))
            self.assertIsNone(result["km"])
            self.assertEqual(result["car"],"Opel Astra")
            self.assertEqual(service.session(result["id"])["previous"],{})
            self.assertEqual(len(service.history(vehicle["id"])),1)
            self.assertFalse(any(c["group"]=="turbo" for c in result["checks"]))
        self.assertEqual([x["id"] for x in service.history()],[first["id"]])
        self.assertEqual(dispatch("/api/sessions",dict(vehicle_id=99,source="mock"))[0],422)
        self.assertEqual(dispatch("/api/sessions",dict(vehicle_id=third["id"],scenario="turbo",source="mock"))[0],422)

    def test_obd(self):
        status,_,data=dispatch("/api/vehicles",dict(profile="obd",brand="Toyota",model="Test"))
        self.assertEqual(status,200)
        car=json.loads(data)
        status,_,data=dispatch("/api/sessions",dict(vehicle_id=car["id"],source="csv",
            data=base64.b64encode(Path("examples/obd.csv").read_bytes()).decode(),
            faults=base64.b64encode(Path("examples/errors.csv").read_bytes()).decode()))
        self.assertEqual(status,200)
        item=json.loads(data)
        self.assertEqual(item["count"],3)
        self.assertEqual(item["rows"][0],dict(time=0,rpm=800,ect=80,speed=0,map=40,maf=3,volts=14))
        self.assertEqual(item["faults"][0]["code"],"P0299")
        self.assertEqual(len(service.api("/api/info/"+str(car["id"]))["history"]),1)
        self.assertFalse(service.history())
        self.assertIn("Toyota Test",service.export_csv(service.session(item["id"])).decode("utf8"))

    def test_obd_rejects_bad_frames(self):
        for frame in ("01 0C","41 0C FF","41 05 03 00","41 XX","04 41 0C 0C 80"):
            with self.assertRaises(ValueError):
                decode_response(frame)
        self.assertEqual(decode_response("4104FF"),("load",100))
        self.assertEqual(decode_response("410F20"),("iat",-8))
        r=ObdCsvProvider(b"Time,Response\n0,413364\n1,41FF00").read()
        self.assertEqual(r.rows,[dict(time=0,baro=100)])
        self.assertEqual(r.ignored,["PID FF"])
        with self.assertRaises(ValueError):
            ObdCsvProvider(b"Time,Response\n0,413364\n0,413365").read()

    def test_decoded(self):
        row=ObdCsvProvider(b"Time (s),Engine RPM,Intake Manifold Absolute Pressure [bar]\n0,900,1.1").read().rows[0]
        self.assertAlmostEqual(row["map"],110)
        self.assertEqual(row["rpm"],900)


class TestInventory(unittest.TestCase):
    def test_match(self):
        self.assertIsNone(usb_devices.identify("1234","0001","Hub"))
        item=usb_devices.identify("0403","6001","USB Serial Converter")
        self.assertEqual(item["match"],"candidate")
        self.assertEqual(usb_devices.identify("0403","6001","OP-COM USB")["match"],"name")
        exact=usb_devices.identify("0403","4f50","USB",problem=28,started=False)
        self.assertEqual(exact["match"],"id")
        with patch.object(sys,"platform","win32"),patch.object(usb_devices,"windows_devices") as probe:
            for devices,status in (([],"absent"),([item],"candidate"),([exact],"detected")):
                probe.return_value=devices
                response=usb_devices.scan()
                self.assertEqual(response["status"],status)
                self.assertFalse(response["ecu_connected"])
                self.assertIsNone(response["firmware"])
            probe.side_effect=OSError()
            self.assertEqual(usb_devices.scan()["status"],"error")

    @unittest.skipUnless(sys.platform=="win32","Windows SetupAPI")
    def test_windows_inventory(self):
        self.assertIsInstance(usb_devices.windows_devices(), list)

    def test_inventory_endpoint(self):
        with patch.object(usb_devices,"_cached",None),patch.object(usb_devices,"scan",return_value={"status":"absent"}):
            self.assertEqual(json.loads(dispatch("/api/usb")[2])["status"],"absent")
        with tempfile.TemporaryDirectory() as tmp, patch.object(service,"DB",Path(tmp)/"usb.sqlite"):
            self.assertEqual(dispatch("/api/sessions",dict(source="usb"))[0],422)
