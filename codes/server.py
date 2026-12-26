"""Serve the local application using only the Python standard library."""
import argparse
import csv
import io
import json
import os
import traceback
import importlib.util
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

if __name__ == "__main__" and importlib.util.find_spec("rasterio") is None:
    import sys
    gis_python = Path(__file__).resolve().parents[4] / ".imazon-linux/envs/imazon/bin/python"
    if gis_python.exists():
        os.execv(str(gis_python), [str(gis_python), *sys.argv])

from engine import CSV_FIELDS, DRAINAGE, FERTILITY, evaluate, evaluate_csv

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "vendor" if (ROOT / "vendor").is_dir() else ROOT.parents[2]
WEB = ROOT / "codes/web"
CATALOG = json.loads((ROOT / "config/species.json").read_text())
EVIDENCE = json.loads((ROOT / "config/evidence.json").read_text())
IDENTITY_PATH = WORKSPACE / "shared/visual_identity/identity_tokens.json"
TOKENS = json.loads(IDENTITY_PATH.read_text())
DESIGN = json.loads((ROOT / "config/design.json").read_text())
FONT_DIR = Path(TOKENS["figure"]["font_dir"]).expanduser()
LEAFLET = WORKSPACE / "shared/web_components/leaflet"
PHOTOS = WORKSPACE / "shared/forage_reference_photos"


def photo_catalog():
    path = PHOTOS / "catalog.json"
    rows=json.loads(path.read_text()) if path.exists() else []
    for row in rows:
        row['note']='Reference photo; it does not establish cultivar identity.' if row['id']!='humidicola' else 'Herbarium specimen RBR46249, Herbário RBR / UFRRJ; not a field or cultivar-identification photo.'
    return rows


def pasture_colors():
    palette_path = WORKSPACE / TOKENS["scientific_palettes"]["mapbiomas_collection11"]
    with palette_path.open() as source:
        palette = {int(row["class_id"]): row["hex_code"] for row in csv.DictReader(source)}
    return {"cultivated": palette[15], "natural": palette[12]}


def identity_css():
    values = ";".join(f"--{key.replace('_', '-')}: {value}" for key, value in TOKENS["color"].items())
    family = DESIGN["font_family"]
    size = DESIGN["font_size_pt"]
    return (f"@font-face{{font-family:'{family}';src:local('{family}'),url('/font-regular.ttf')}}"
            f"@font-face{{font-family:'{family}';src:local('Arial Bold'),url('/font-semibold.ttf');font-weight:700}}"
            f":root{{{values};--font:'{family}',sans-serif;--text-size:{size}pt;"
            f"--unit:{TOKENS['grid']['unit_px_screen']}px;--ratio:{TOKENS['grid']['golden']}}}"
            f"html,body,body *{{font-family:'{family}',sans-serif!important;font-size:{size}pt!important}}"
            ).encode()


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, mime="application/json; charset=utf-8"):
        data = json.dumps(body, ensure_ascii=False, allow_nan=False).encode() if not isinstance(body, bytes) else body
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; font-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def valid_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}

    def do_GET(self):
        if not self.valid_host():
            self.reply(403, {"error": "Access is allowed only through the local address."})
            return
        path = urlsplit(self.path).path
        if path == "/api/catalog":
            self.reply(200, {**CATALOG, "drainage_options": DRAINAGE, "fertility_options": FERTILITY, "photos": photo_catalog(), "colors":TOKENS["figure"]["categorical"], "map_colors":TOKENS["color"], "pasture_colors":pasture_colors(), "evidence":EVIDENCE, "profile_colors":DESIGN["profile_colors"]})
        elif path == '/api/admin1':
            from spatial import admin1_catalog
            self.reply(200, {'units':admin1_catalog(parse_qs(urlsplit(self.path).query).get('country',[''])[0])})
        elif path == '/api/assistant/status':
            self.reply(200,{'local_model':os.environ.get('FORAGESCOPE_LOCAL_MODEL',''),'mode':'local_llm' if os.environ.get('FORAGESCOPE_LOCAL_MODEL') else 'guided_rules'})
        elif path == "/api/spatial/init":
            try:
                from spatial import metadata
                self.reply(200, metadata())
            except (ImportError, FileNotFoundError) as error:
                self.reply(503, {"error": "Spatial inputs or GIS environment unavailable: " + str(error)})
        elif path.startswith("/photo/"):
            ident = path.rsplit("/",1)[-1]
            photo = next((x for x in photo_catalog() if x["id"] == ident), None)
            if photo:
                self.reply(200, (PHOTOS / photo["file"]).read_bytes(), "image/jpeg")
            else:
                self.reply(404, {"error":"Photo not found."})
        elif path in {"/vendor/leaflet.js", "/vendor/leaflet.css"}:
            filename=path.rsplit("/",1)[-1]
            self.reply(200,(LEAFLET/filename).read_bytes(),"text/javascript" if filename.endswith(".js") else "text/css")
        elif path == '/api/method':
            self.reply(200,json.loads((ROOT/'config/method.json').read_text()))
        elif path.startswith('/method-panel/'):
            ident=path.rsplit('/',1)[-1].removesuffix('.png')
            if ident in 'abcdef' and len(ident)==1:
                self.reply(200,(ROOT/'outputs/method_panels'/f'{ident}.png').read_bytes(),'image/png')
            else:self.reply(404,{'error':'Method panel not found.'})
        elif path in ['/method.png','/sprout.png']:
            file=ROOT/'outputs'/('foragescope_method.png' if path=='/method.png' else 'foragescope_sprout.png')
            self.reply(200,file.read_bytes(),'image/png')
        elif path == "/identity.css":
            self.reply(200, identity_css(), "text/css; charset=utf-8")
        elif path == "/template.csv":
            output = io.StringIO(newline="")
            writer = csv.writer(output)
            writer.writerow(CSV_FIELDS)
            writer.writerow(["Simulated wet example", 1500, 1800, 5, 6, 3, "well", "medium", "Simulated values; replace before use", "No observed period"])
            writer.writerow(["Simulated dry example", 400, 600, 7, 8, 7, "well", "high", "Simulated values; replace before use", "No observed period"])
            self.reply(200, ("\ufeff" + output.getvalue()).encode(), "text/csv; charset=utf-8")
        elif path in {"/font-regular.ttf", "/font-semibold.ttf"}:
            filename = "Arial.TTF" if path == "/font-regular.ttf" else "Arialbd.TTF"
            font = FONT_DIR / filename
            if font.is_file():
                self.reply(200, font.read_bytes(), "font/ttf")
            else:
                self.reply(404, {"error": "Local font unavailable."})
        elif path in {"/", "/map.js", "/map.css"}:
            name = "index.html" if path == "/" else path[1:]
            mime = "text/html; charset=utf-8" if path == "/" else "text/javascript; charset=utf-8" if path.endswith(".js") else "text/css; charset=utf-8"
            self.reply(200, (WEB / name).read_bytes(), mime)
        elif path == "/favicon.ico":
            self.reply(204, b"", "image/x-icon")
        else:
            self.reply(404, {"error": "Page not found."})

    def do_POST(self):
        if not self.valid_host():
            self.reply(403, {"error": "Invalid host."})
            return
        origin = self.headers.get("Origin")
        allowed = {f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}"}
        if origin and origin not in allowed:
            self.reply(403, {"error": "Origin not allowed."})
            return
        try:
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("Submit JSON.")
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2_000_000:
                raise ValueError("Empty request or request exceeds 2 MB.")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("Submit a JSON object.")
            path = urlsplit(self.path).path
            if path == "/api/evaluate":
                self.reply(200, evaluate(body, CATALOG))
            elif path == "/api/regions":
                self.reply(200, {"rows": evaluate_csv(body.get("csv"), CATALOG)})
            elif path == '/api/assistant':
                from assistant import respond
                self.reply(200,respond(body,CATALOG))
            elif path == '/api/report':
                from reports import build_report
                self.reply(200,build_report(body,CATALOG),'application/pdf')
            elif path == "/api/spatial/evaluate":
                from spatial import analyze
                self.reply(200, analyze(body, CATALOG))
            else:
                self.reply(404, {"error": "Route not found."})
        except (ValueError, csv.Error) as error:
            self.reply(400, {"error": str(error)})
        except (TypeError, KeyError, AttributeError):
            traceback.print_exc()
            self.reply(400, {"error": "The request has an unexpected format."})
        except FileNotFoundError:
            traceback.print_exc()
            self.reply(503, {"error": "A required local file is missing. Check the installation."})
        except Exception:
            traceback.print_exc()
            self.reply(500, {"error": "The calculation failed. Reset the scenario and try again."})


def main():
    parser = argparse.ArgumentParser(description="Local forage scenario explorer")
    parser.add_argument("--port", default=8765, type=int)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Open http://127.0.0.1:{server.server_port} • Ctrl+C stops the server", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
