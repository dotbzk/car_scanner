import json
import os
from updater import updates
import logging
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from service import api

WEB=Path(__file__).parent/"web"
LIMIT=12*1024*1024
logging.basicConfig(level=logging.INFO,format='{"level":"%(levelname)s","event":"%(message)s"}')


def dispatch(path,body=None):
    try:
        if path.startswith("/api/"):
            if path=="/api/update" and body is None:
                result=dict(updates.state,installed=updates.installed)
            elif path=="/api/update" and isinstance(body,dict) and body.get("action") in ("install","check"):
                result=updates.start(body["action"]=="install")
            else:
                result=api(path,body)
            if isinstance(result,bytes): return 200,"text/csv",result
            return 200,"application/json",json.dumps(result,ensure_ascii=False,allow_nan=False).encode()
        files={"/":("offline.html","text/html"),"/app.js":("app.js","text/javascript"),"/style.css":("style.css","text/css")}
        if path in files and body is None:
            file,mime=files[path]
            return 200,mime,(WEB/file).read_bytes()
        return 404,"text/plain",b"404"
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as e:
        msg=str(e) if str(e)[:1] and 'А'<=str(e)[0]<='я' else "Проверьте данные и формат файла"
        return 422,"text/plain",msg.encode()
    except Exception:
        logging.exception("request_failed")
        return 500,"text/plain","Ошибка обработки".encode()


class Handler(BaseHTTPRequestHandler):
    def handle_request(self):
        if self.headers.get("Host") not in (f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"):
            return self.send_error(403)
        body=None
        if self.command=="POST":
            if self.headers.get("X-Insignia")!="1": return self.send_error(403)
            length=int(self.headers.get("Content-Length",0))
            if not 0<length<=LIMIT: return self.send_error(413)
            try: body=json.loads(self.rfile.read(length))
            except ValueError: return self.send_error(400)
        status,mime,data=dispatch(urlsplit(self.path).path,body)
        self.send_response(status)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Frame-Options","DENY")
        self.end_headers()
        self.wfile.write(data)

    do_GET=do_POST=handle_request

    def log_message(self,format,*args):
        logging.info("http_%s",self.command)


if __name__=="__main__":
    updates.start(os.getenv("INSIGNIA_AUTO_UPDATE")=="1")
    print("http://127.0.0.1:8765",flush=True)
    ThreadingHTTPServer(("127.0.0.1",8765),Handler).serve_forever()
