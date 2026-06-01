"""
Verificador de Promociones — Servidor backend seguro
=====================================================
Puerto: 8080
Medidas de seguridad implementadas:
  1. Autenticación por sesión con cookies HttpOnly
  2. Contraseñas hasheadas con PBKDF2-SHA256 + salt
  3. Rate limiting contra fuerza bruta (5 intentos en 15 min)
  4. Sanitización de entradas (XSS)
  5. Cabeceras de seguridad (CSP, X-Frame-Options, HSTS, X-Content-Type-Options)
  6. Tiempo de sesión limitado (1 hora)
"""

import http.server
import json
import os
import glob
import hashlib
import secrets
import time
import html
import re
from xml.etree import ElementTree as ET
from datetime import datetime
from urllib.parse import parse_qs, urlparse, unquote

# ============================================================
# CONFIGURACIÓN
# ============================================================
NETWORK_PATH = r"\\26.58.46.22\sales\LAYUNTA"
PORT = 8080
DIR = os.path.dirname(os.path.abspath(__file__))
USERS_FILE = os.path.join(DIR, "users.json")

# Archivos sensibles que no deben servirse por HTTP (en minúsculas para comparación)
BLOCKED_FILES = {
    "server.py", "manage.py", "users.json", "package.json",
    "nginx-bmt.conf", "documentacion_completa.md", "readme.md",
    "descarga.txt", "reporte_de_codigos_de_barras.csv", "barcode_map.json"
}

# Archivos que solo se sirven si la solicitud viene desde la propia app (Referer)
REFERER_PROTECTED = {"script.js", "style.css"}
# Archivos que requieren sesión activa (se cargan via JS después del login)
AUTH_PROTECTED = {}

SESSION_DURATION = 3600        # 1 hora
RATE_LIMIT_WINDOW = 900        # 15 minutos
RATE_LIMIT_MAX = 5             # 5 intentos máximos

# ============================================================
# ALMACENAMIENTO EN MEMORIA
# ============================================================
sessions = {}      # session_id → {username, ip, created, expires}
rate_limit = {}    # ip → [timestamp, ...]


# ============================================================
# GESTIÓN DE USUARIOS
# ============================================================
def load_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, "r") as f:
            return json.load(f)
    return {}


def hash_password(password):
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
    return f"{salt}${h.hex()}"


def verify_password(password, stored):
    try:
        salt, hash_hex = stored.split("$", 1)
        h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
        return h.hex() == hash_hex
    except (ValueError, KeyError):
        return False


# ============================================================
# RATE LIMITING
# ============================================================
def check_rate_limit(ip):
    now = time.time()
    if ip not in rate_limit:
        rate_limit[ip] = []
    rate_limit[ip] = [t for t in rate_limit[ip] if now - t < RATE_LIMIT_WINDOW]
    return len(rate_limit[ip]) < RATE_LIMIT_MAX


def record_attempt(ip, success=True):
    now = time.time()
    if ip not in rate_limit:
        rate_limit[ip] = []
    if not success:
        rate_limit[ip].append(now)


# ============================================================
# SESIONES
# ============================================================
def create_session(username, ip):
    session_id = secrets.token_hex(32)
    now = time.time()
    sessions[session_id] = {
        "username": username,
        "ip": ip,
        "created": now,
        "expires": now + SESSION_DURATION
    }
    return session_id


def validate_session(session_id, ip):
    if session_id in sessions:
        s = sessions[session_id]
        if s["expires"] > time.time() and s["ip"] == ip:
            return s["username"]
        del sessions[session_id]
    return None


def get_session_id(headers):
    cookie = headers.get("Cookie", "") or headers.get("cookie", "")
    for part in cookie.split(";"):
        part = part.strip()
        if part.startswith("session="):
            return part[8:]
    return None


def cleanup_sessions():
    now = time.time()
    expired = [sid for sid, s in sessions.items() if s["expires"] <= now]
    for sid in expired:
        del sessions[sid]


# ============================================================
# SANITIZACIÓN
# ============================================================
def sanitize_input(text):
    if not text:
        return ""
    text = text.strip().upper()
    text = re.sub(r'[^A-Z0-9\s\-]', '', text)
    return text[:50]


# ============================================================
# PARSEO DE XML
# ============================================================
def find_newest_xml():
    if not os.path.exists(NETWORK_PATH):
        return None, None, "Ruta de red no accesible: " + NETWORK_PATH
    xml_files = glob.glob(os.path.join(NETWORK_PATH, "*.xml"))
    if not xml_files:
        return None, None, "No hay archivos XML en la ruta especificada"
    newest = max(xml_files, key=os.path.getmtime)
    return newest, os.path.basename(newest), None


def parse_promos(xml_path):
    tree = ET.parse(xml_path)
    root = tree.getroot()
    promos = []

    for promo in root.findall(".//promotion"):
        name = promo.get("name", "Promo sin nombre")

        sets = {}
        for s in promo.findall(".//set"):
            if s.get("type") == "item":
                sname = s.get("name", "")
                values = [v.strip() for v in (s.get("value") or "").split(",") if v.strip()]
                if sname and values:
                    sets[sname] = values

        if not sets:
            continue

        stores = ["Todas las tiendas"]
        for cond in promo.findall(".//condition"):
            params = cond.findall("parameter")
            if any(p.get("key") == "attribute" and p.get("value") == "store" for p in params):
                for p in params:
                    if p.get("key") == "value":
                        stores = [s.strip() for s in p.get("value", "").split(",") if s.strip()]
                        break

        date_from = None
        date_to = None
        for cond in promo.findall(".//condition"):
            if cond.get("name") == "Between":
                for p in cond.findall("parameter"):
                    key = p.get("key", "")
                    val = p.get("value", "")
                    if key == "valuefrom" and val:
                        date_from = val.split(" ")[0]
                    if key == "valueto" and val:
                        date_to = val.split(" ")[0]

        days_left = None
        if date_to:
            try:
                partes = date_to.split("/")
                d, m, y = int(partes[0]), int(partes[1]), int(partes[2])
                end = datetime(y, m, d)
                today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                days_left = (end - today).days
            except Exception:
                pass

        benefits = []
        for benefit in promo.findall(".//benefit"):
            ben_type = benefit.get("instance", "")
            newprice = None
            percent = None
            applied_sets = []

            for p in benefit.findall("parameter"):
                key = p.get("key", "")
                val = p.get("value", "")
                if key == "newprice":
                    newprice = val
                if key == "percent":
                    percent = val

            for use_set in benefit.findall(".//use-set"):
                applied_sets.append(use_set.get("name", ""))

            benefits.append({
                "type": ben_type,
                "newprice": newprice,
                "percent": percent,
                "appliedSets": applied_sets
            })

        promos.append({
            "name": name,
            "sets": sets,
            "stores": stores,
            "dateFrom": date_from,
            "dateTo": date_to,
            "daysLeft": days_left,
            "benefits": benefits
        })

    return promos


# ============================================================
# CARGA DE CATÁLOGO DE PRODUCTOS (CSV)
# ============================================================
CSV_FILE = os.path.join(DIR, "REPORTE_DE_CODIGOS_DE_BARRAS.csv")

def load_product_names():
    if not os.path.exists(CSV_FILE):
        return {}
    try:
        with open(CSV_FILE, "r", encoding="latin-1", errors="replace") as f:
            lines = f.read().splitlines()
        names = {}
        for i in range(1, len(lines)):
            cols = lines[i].split(";")
            if len(cols) >= 5:
                code = cols[3].strip().upper()
                name = cols[4].strip()
                if code:
                    names[code] = name or "Producto sin nombre"
        return names
    except Exception:
        return {}


# ============================================================
# CABECERAS DE SEGURIDAD
# ============================================================
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": "default-src 'self'; script-src 'self' https://unpkg.com https://fonts.googleapis.com; style-src 'self' https://fonts.googleapis.com 'unsafe-inline'; img-src 'self' data:; font-src 'self' https://fonts.gstatic.com; media-src 'self' blob:; connect-src 'self'",
}


def set_security_headers(handler):
    for key, value in SECURITY_HEADERS.items():
        handler.send_header(key, value)


# ============================================================
# MANEJADOR HTTP
# ============================================================
class SecureAPIHandler(http.server.SimpleHTTPRequestHandler):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIR, **kwargs)

    # ----- AYUDA PARA RESPUESTAS -----
    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        set_security_headers(self)
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, message, status=401):
        self._send_json({"error": message}, status)

    def _get_client_ip(self):
        # Corrección: Verificar de forma segura si las cabeceras existen
        if hasattr(self, 'headers') and self.headers is not None:
            forwarded = self.headers.get("X-Forwarded-For", "")
            if forwarded:
                return forwarded.split(",")[0].strip()
        
        if hasattr(self, 'client_address') and self.client_address:
            return self.client_address[0]
        return "127.0.0.1"

    # ----- AUTENTICACIÓN -----
    def _authenticate(self):
        if not hasattr(self, 'headers') or self.headers is None:
            return None
        ip = self._get_client_ip()
        sid = get_session_id(self.headers)
        if sid and validate_session(sid, ip):
            return validate_session(sid, ip)
        return None

    # ----- RUTAS PÚBLICAS -----
    def _handle_login(self):
        ip = self._get_client_ip()

        if not check_rate_limit(ip):
            self._send_error_json("Demasiados intentos. Espere 15 minutos.", 429)
            return

        content_length = int(self.headers.get("Content-Length", 0))
        if content_length == 0:
            self._send_error_json("Cuerpo de solicitud vacío.", 400)
            return

        body = self.rfile.read(content_length).decode("utf-8")
        params = parse_qs(body)
        username = params.get("username", [""])[0].strip().lower()
        password = params.get("password", [""])[0]

        if not username or not password:
            record_attempt(ip, False)
            self._send_error_json("Usuario y contraseña requeridos.", 400)
            return

        username = html.escape(username)[:30]

        users = load_users()
        if username in users and verify_password(password, users[username]["hash"]):
            if not users[username].get("active", True):
                record_attempt(ip, False)
                self._send_error_json("Cuenta desactivada.", 403)
                return
            record_attempt(ip, True)
            session_id = create_session(username, ip)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Set-Cookie",
                f"session={session_id}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_DURATION}")
            set_security_headers(self)
            self.end_headers()
            self.wfile.write(json.dumps({
                "ok": True,
                "username": username
            }, ensure_ascii=False).encode("utf-8"))
        else:
            record_attempt(ip, False)
            self._send_error_json("Usuario o contraseña incorrectos.", 401)

    def _handle_session_check(self):
        username = self._authenticate()
        if username:
            self._send_json({"authenticated": True, "username": username})
        else:
            self._send_json({"authenticated": False})

    def _handle_logout(self):
        if hasattr(self, 'headers') and self.headers is not None:
            sid = get_session_id(self.headers)
            if sid and sid in sessions:
                del sessions[sid]
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Set-Cookie",
            "session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0")
        set_security_headers(self)
        self.end_headers()
        self.wfile.write(json.dumps({"ok": True}).encode("utf-8"))

    # ----- RUTA PROTEGIDA: /api/promos -----
    def _handle_promos(self):
        if not self._authenticate():
            self._send_error_json("No autenticado. Inicie sesión.", 401)
            return

        xml_path, filename, error = find_newest_xml()
        if error:
            self._send_json({"error": error, "file": None, "modifiedAt": None, "promotions": []})
            return

        try:
            promos = parse_promos(xml_path)
            product_names = load_product_names()
            mtime = os.path.getmtime(xml_path)
            modified_at = datetime.fromtimestamp(mtime).strftime("%d/%m/%Y %H:%M:%S")
            self._send_json({
                "file": filename, "modifiedAt": modified_at,
                "promotions": promos, "productNames": product_names
            })
        except Exception as e:
            self._send_json({
                "error": f"Error al parsear XML: {str(e)}",
                "file": filename,
                "modifiedAt": None,
                "promotions": []
            })

    # ----- NORMALIZAR NOMBRE DE ARCHIVO (case-insensitive + URL decode) -----
    def _normalize_path(self, path):
        raw = path.lstrip("/")
        decoded = unquote(raw)
        return decoded.lower()

    # ----- SEGURIDAD A NIVEL DE RESOLUCIÓN DE ARCHIVO -----
    def translate_path(self, path):
        normalized = self._normalize_path(path)
        if self._es_bloqueado(normalized):
            return os.path.join(DIR, "__blocked__")
        return super().translate_path(path)

    # ----- DOBLE SEGURIDAD: interceptar antes de servir cualquier archivo -----
    def send_head(self):
        parsed = urlparse(self.path)
        path = parsed.path
        normalized = self._normalize_path(path)
        if self._es_bloqueado(normalized):
            self.send_error(404)
            return None
        if not self._check_file_ok(normalized, path):
            self.send_error(404)
            return None
        return super().send_head()

    # ----- DISPATCH -----
    def _es_bloqueado(self, normalized):
        if not normalized or normalized.endswith("/"):
            return False
        if normalized in BLOCKED_FILES:
            return True
        if normalized.endswith(".py"):
            return True
        return False

    def _check_file_ok(self, normalized, original_path):
        if normalized in AUTH_PROTECTED:
            return bool(self._authenticate())
        if normalized in REFERER_PROTECTED:
            return self._allow_referer(original_path)
        return True

    def _allow_referer(self, path):
        filename = path.lstrip("/")
        if filename not in REFERER_PROTECTED:
            return True
        referer = self.headers.get("Referer", "")
        if referer:
            return True
        return False

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        normalized = self._normalize_path(path)

        if path == "/api/promos":
            self._handle_promos()
        elif path == "/api/session":
            self._handle_session_check()
        elif path == "/api/logout":
            self._handle_logout()
        elif self._es_bloqueado(normalized):
            self.send_error(404)
        elif not self._check_file_ok(normalized, path):
            self.send_error(404)
        else:
            super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/login":
            self._handle_login()
        elif path == "/api/logout":
            self._handle_logout()
        else:
            self._send_error_json("Ruta no encontrada.", 404)

    def log_message(self, fmt, *args):
        user = self._authenticate() or "anon"
        # Corrección: Formatear de forma segura en caso de que falten argumentos HTTP internos
        log_content = fmt % args if args else "Petición HTTP Malformada"
        print(f"[{self.log_date_time_string()}] [{user}] {log_content}")


# ============================================================
# SERVER CONFIG
# ============================================================
if __name__ == "__main__":
    print("=" * 60)
    print("  VERIFICADOR DE PROMOCIONES — Servidor Seguro")
    print("=" * 60)
    print(f"  Puerto: {PORT}")
    print(f"  Ruta XML: {NETWORK_PATH}")
    print(f"  Usuarios: {USERS_FILE}")
    print(f"  Sesión: {SESSION_DURATION // 60} min")
    print(f"  Rate limit: {RATE_LIMIT_MAX} intentos / {RATE_LIMIT_WINDOW // 60} min")
    print("-" * 60)

    # Verificar que existan usuarios
    if not os.path.exists(USERS_FILE):
        print("  ⚠️  No hay usuarios registrados.")
        print("  Ejecutá: python manage.py adduser <usuario>")
        print("=" * 60)
    else:
        users = load_users()
        print(f"  Usuarios registrados: {len(users)}")
        print("=" * 60)

    # Test conexión red
    xml_path, filename, error = find_newest_xml()
    if error:
        print(f"  ⚠️  {error}")
    else:
        print(f"  ✅ XML: {filename}")
        try:
            promos = parse_promos(xml_path)
            print(f"  ✅ {len(promos)} promociones cargadas")
        except Exception as e:
            print(f"  ❌ Error al parsear XML: {e}")
    print("=" * 60)

    # Iniciar limpieza periódica de sesiones
    import threading
    def cleaner():
        while True:
            time.sleep(300)
            cleanup_sessions()

    t = threading.Thread(target=cleaner, daemon=True)
    t.start()

    # Iniciar servidor
    httpd = http.server.HTTPServer(("", PORT), SecureAPIHandler)
    print(f"\n  🌐 Servidor: http://localhost:{PORT}")
    print("  Presioná Ctrl+C para detener")
    print("=" * 60)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")