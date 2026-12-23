"""Generate a private, server-free viewer. No VIN or raw file is embedded."""
import base64
import json
import tempfile
from pathlib import Path
import service


def preview():
    with tempfile.TemporaryDirectory() as folder:
        old=service.DB
        service.DB=Path(folder)/"preview.sqlite"
        try:
            for pattern in ["examples/start.csv","OP*/FaultCodes/Diag*.txt","OP*/Logs/*.csv"]:
                for path in sorted(Path(".").glob(pattern)):
                    real=pattern.startswith("OP")
                    service.create(dict(source="csv" if real else "example",
                                        data=base64.b64encode(path.read_bytes()).decode(),
                                        date="03.02.2024" if real else "",
                                        km=None if real else 265000))
            service.create(dict(source="mock"))
            info=service.api("/api/info")
            data=dict(info=info,sessions={x["id"]:service.session(x["id"]) for x in info["history"]})
            html=Path("web/offline.html").read_text(encoding="utf8")
            html=html.replace('<link rel="stylesheet" href="/style.css">','<style>'+Path("web/style.css").read_text(encoding="utf8")+'</style>')
            script="window.archive="+json.dumps(data).replace("<",r"\u003c")+";\n"+Path("web/app.js").read_text(encoding="utf8")
            Path("Insignia.html").write_text(html.replace('<script type="module" src="/app.js"></script>',"<script type=module>"+script+"</script>"),encoding="utf8")
        finally:
            service.DB=old


if __name__=="__main__":
    preview()
