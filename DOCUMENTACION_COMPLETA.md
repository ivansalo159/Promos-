# DOCUMENTACIÓN COMPLETA DEL PROYECTO
## VERIFICADOR DE PROMOCIONES — ALVEAR BMT

---

## 1. VISIÓN GENERAL

Aplicación web interna para consultar promociones activas de productos en supermercados.
Lee archivos XML de promociones desde una ruta de red compartida, extrae los datos del
archivo más reciente, y permite buscar productos por código de barras o SKU.
Incluye autenticación de usuarios, panel de auditoría de vencimientos,
protección de archivos sensibles y soporte para escaneo con cámara web.

---

## 2. ARQUITECTURA DEL SISTEMA

```
┌──────────────────────────────────────────────────────────────────┐
│                        NAVEGADOR WEB                             │
│                                                                  │
│  index.html  (interfaz HTML)                                     │
│  style.css   (hoja de estilos, protegida por Referer)            │
│  script.js   (lógica JS frontend, protegido por Referer)         │
│       │                                                          │
│       │  fetch('/api/promos') [requiere auth]                    │
│       ▼                                                          │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │               SERVIDOR PYTHON (server.py)                │    │
│  │                                                          │    │
│  │  Puerto: 8080                                            │    │
│  │  Seguridad:                                              │    │
│  │  • Autenticación por sesión (PBKDF2 + cookie HttpOnly)   │    │
│  │  • Rate limiting (5 intentos/15 min)                     │    │
│  │  • Archivos bloqueados (404 directo)                     │    │
│  │  • Protección por Referer en assets                      │    │
│  │  • Cabeceras CSP, HSTS, X-Frame-Options                  │    │
│  │                                                          │    │
│  │  Endpoints:                                              │    │
│  │  • POST /api/login       → Inicio de sesión              │    │
│  │  • GET  /api/session     → Verificar sesión              │    │
│  │  • POST /api/logout      → Cerrar sesión                 │    │
│  │  • GET  /api/promos      → Promociones + nombres prod.   │    │
│  └──────────────────────────────────────────────────────────┘    │
│       │                                                          │
│       │  Ruta de red                                             │
│       ▼                                                          │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │  \\26.58.46.22\sales\LAYUNTA                              │   │
│  │  Directorio compartido con archivos XML de promociones    │    │
│  │  El servidor elige el XML más reciente (getmtime)         │    │
│  └──────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────┘

DESPLIEGUE EN PRODUCCIÓN (con NGINX):

         Internet
            │
            │  Puerto 80 / 443
            ▼
    ┌──────────────────┐
    │   OMADA ER605    │  Router con NAT
    │   (Router)       │
    └──────────────────┘
            │
            │  Puerto 80 / 443
            ▼
    ┌──────────────────┐
    │   NGINX          │  Reverse Proxy
    │   (127.0.0.1)    │
    │                  │
    │  bmt.serve       │  → localhost:8080
    │  pics.com        │
    └──────────────────┘
            │
            ▼
    ┌──────────────────┐
    │  Python server   │  server.py :8080
    │  (localhost)     │
    └──────────────────┘
```

---

## 3. SEGURIDAD

### 3.1 Autenticación

- Login con usuario/contraseña hasheada (PBKDF2-SHA256 + salt, 100000 iteraciones)
- Sesión manejada con cookie `HttpOnly; SameSite=Strict`
- Duración de sesión: 1 hora
- Limpieza automática de sesiones expiradas cada 5 minutos

### 3.2 Rate Limiting

- Máximo 5 intentos de login fallidos por IP cada 15 minutos
- Superado el límite → respuesta HTTP 429

### 3.3 Protección de archivos

| Archivo | Protección | Motivo |
|---------|-----------|--------|
| `server.py`, `manage.py` | Bloqueado (404) | Código fuente |
| `users.json` | Bloqueado (404) | Hashes de contraseñas |
| `*.py` | Bloqueado (404) | Código fuente |
| `package.json`, `nginx-bmt.conf` | Bloqueado (404) | Configuración |
| `README.md`, `DOCUMENTACION_COMPLETA.md` | Bloqueado (404) | Documentación interna |
| `descarga.txt` | Bloqueado (404) | Archivo no identificado |
| `REPORTE_DE_CODIGOS_DE_BARRAS.csv` | Bloqueado (404) | Catálogo de productos |
| `barcode_map.json` | Bloqueado (404) | Mapeo de códigos |
| `script.js`, `style.css` | Solo con Referer | Se sirven si la app los solicita |
| `/api/*` | Requiere sesión | Datos sensibles |

### 3.4 Cabeceras de seguridad

- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Strict-Transport-Security: max-age=31536000`
- `Content-Security-Policy` restrictiva (solo CDNs autorizados)
- `Referrer-Policy: strict-origin-when-cross-origin`

### 3.5 Sanitización de entradas

- Los inputs de login se sanitizan con `html.escape()` y se limitan a 30 caracteres
- Los códigos de búsqueda se limpian con regex `[^A-Z0-9\s\-]`

---

## 4. COMPONENTES DEL PROYECTO

### 4.1 Frontend

#### 4.1.1 index.html
- **Propósito**: Interfaz de usuario principal
- **Tecnología**: HTML5 semántico
- **Elementos**:
  - Formulario de login (usuario + contraseña)
  - Input de búsqueda con autofoco
  - Botón "Buscar"
  - Botón de cámara (📷)
  - Botón de auditoría "⏰ Promos Vencidas"
  - Contenedor de cámara con overlay de escaneo
  - Overlay de carga ("Buscando en catálogo...")
  - Modal dialog para resultados
  - Badge de información XML (esquina inferior derecha)
  - Botón "Cerrar sesión" en barra superior
- **CDNs externos**:
  - `@zxing/library` (escaner de códigos de barras)
  - Google Fonts (Inter)

#### 4.1.2 style.css
- **Propósito**: Estilos visuales de toda la aplicación
- **Tecnología**: CSS3 con variables
- **Paleta de colores**:
  - Primary: `#2563eb` (azul)
  - Success: `#10b981` (verde)
  - Warning: `#f59e0b` (ámbar)
  - Danger: `#ef4444` (rojo)
  - Fondo: `#f1f5f9`
  - Texto: `#1e293b`
- **Fuente**: Inter (sans-serif)
- **Protegido por**: Referer (solo se sirve si la app lo solicita)

#### 4.1.3 script.js
- **Propósito**: Lógica completa del frontend
- **Tecnología**: JavaScript vanilla (ES6+)
- **Librerías**: ZXing (BrowserMultiFormatReader)
- **Protegido por**: Referer (solo se sirve si la app lo solicita)
- **Estructura**:

```
Variables globales:
  barcodeMap        → Mapeo código de barras → SKU (ya no se carga, archivo bloqueado)
  productosMap      → Mapeo SKU → nombre de producto (desde API /api/promos)
  promosData        → Array de promociones desde API
  promosCargadas    → Flag de carga completada
  stream            → Stream de cámara
  codeReader        → Instancia ZXing
  scanning          → Flag de escaneo activo
  flashEnabled      → Estado del flash
  videoTrack        → Track de video

Autenticación:
  checkSession()    → Verifica sesión vía /api/session
  showLogin()       → Muestra formulario de login
  showApp()         → Muestra la aplicación
  loginForm         → Submit → POST /api/login
  logoutBtn         → Click → POST /api/logout

Funciones principales:
  loadData()                → Fetch /api/promos, extrae promos y nombres
  buscar(scannedCode)       → Punto de entrada de búsqueda
  buscarPorProducto(code)   → Busca código en promosData
  mostrarPromosVencidas()   → Auditoría global de vencimientos
  renderizarHtmlProducto()  → Renderiza resultados de búsqueda
  renderizarHtmlAuditorisGlobal() → Renderiza auditoría
  crearTarjetaPromoHtml()   → Crea HTML de una tarjeta
  getPriceInfo(benefit)     → Formatea precio desde objeto benefit
  toggleCamera()            → Activa/desactiva cámara
  startCamera()             → Inicia escaneo ZXing
  stopCamera()              → Detiene cámara y libera recursos
  toggleFlash()             → Enciende/apaga flash
```

**Lógica de búsqueda por producto**:
1. Recorre promosData
2. Para cada promo, itera sus `sets`
3. Si el código buscado está en los valores de algún set → match
4. Encuentra el `benefit` cuyo `appliedSets` incluya el set matcheado
5. Extrae el precio específico para ese producto
6. Clasifica según `daysLeft`:
   - `null` o `> 3` → "Vigentes"
   - `0` a `3` → "Próximas a vencer"
   - `< 0` → "Vencidas"

**Lógica de auditoría**:
1. Filtra promos donde `daysLeft >= -1 && daysLeft <= 3`
2. `daysLeft < 0` → Vencidas (ayer/hoy)
3. `daysLeft >= 0` → Por vencer (próximos 3 días)

### 4.2 Backend

#### 4.2.1 server.py
- **Propósito**: Servidor HTTP con autenticación y API de promos
- **Tecnología**: Python 3.8+ (solo librería estándar)
- **Puerto**: 8080
- **Duración de sesión**: 1 hora
- **Rate limit**: 5 intentos / 15 minutos
- **Estructura**:

```
Constantes:
  NETWORK_PATH      → \\26.58.46.22\sales\LAYUNTA
  PORT              → 8080
  DIR               → Directorio del script
  USERS_FILE        → users.json
  SESSION_DURATION  → 3600s (1 hora)
  RATE_LIMIT_WINDOW → 900s (15 min)
  RATE_LIMIT_MAX    → 5 intentos
  BLOCKED_FILES     → Archivos bloqueados (nunca se sirven)
  REFERER_PROTECTED → Archivos que requieren Referer
  AUTH_PROTECTED    → Archivos que requieren sesión

Gestión de usuarios (manage.py):
  adduser <user>    → Agrega usuario
  deluser <user>    → Elimina usuario
  listusers         → Lista usuarios
  changepass <user> → Cambia contraseña

Funciones:
  load_users()            → Carga users.json
  hash_password(pass)     → PBKDF2-SHA256 + salt
  verify_password(p,w)    → Verifica contraseña
  create_session(u,ip)    → Crea sesión con token único
  validate_session(id,ip) → Valida sesión vigente
  cleanup_sessions()      → Limpia sesiones expiradas
  find_newest_xml()       → XML más reciente de la red
  parse_promos(xml_path)  → Parsea XML a JSON
  load_product_names()    → Lee CSV y devuelve {SKU → nombre}

Clase SecureAPIHandler:
  do_GET():
    /api/promos   → Retorna promos + nombres de productos (requiere auth)
    /api/session  → Verifica si hay sesión activa
    /api/logout   → Cierra sesión
    otros         → Sirve archivo si no está bloqueado

  do_POST():
    /api/login    → Inicia sesión (con rate limiting)
    /api/logout   → Cierra sesión

  send_head()     → Filtro adicional: bloquea archivos antes de servirlos
  translate_path()→ Filtro a nivel de resolución de ruta
```

**Manejo de errores**:
- Ruta de red no accesible → `{error: "...", promotions: []}`
- Sin XMLs → `{error: "No hay archivos XML...", promotions: []}`
- Error de parseo → `{error: "Error al parsear XML...", promotions: []}`
- No autenticado → `401` en API, `404` en archivos bloqueados

#### 4.2.2 manage.py
- **Propósito**: Gestión de usuarios desde línea de comandos
- **Uso**:
  ```
  python manage.py adduser <username>     → Crear usuario
  python manage.py deluser <username>     → Eliminar usuario
  python manage.py listusers              → Listar usuarios
  python manage.py changepass <username>  → Cambiar contraseña
  ```
- Las contraseñas se piden de forma interactiva (no por argumento)
- Mínimo 6 caracteres, confirmación requerida

### 4.3 Archivos de datos

#### 4.3.1 barcode_map.json (BLOQUEADO)
- **Formato**: JSON
- **Contenido**: Diccionario código de barras → SKU (ya no accesible por seguridad)
- Los datos se sirven internamente si es necesario en el futuro

#### 4.3.2 REPORTE_DE_CODIGOS_DE_BARRAS.csv (BLOQUEADO)
- **Formato**: CSV separado por punto y coma (;)
- **Columnas**: 6 columnas (columna 4 = código SKU, columna 5 = nombre producto)
- **Codificación**: latin-1
- **Uso**: El backend lo lee y envía los nombres en `/api/promos` como `productNames`

#### 4.3.3 users.json
- **Formato**: JSON con usuarios, hashes y estado
- **Hash**: PBKDF2-SHA256 con salt (formato: `salt$hash_hex`)
- **Campos por usuario**: `hash`, `created`, `active`
- **BLOQUEADO**: No accesible vía web

### 4.4 Archivos de configuración

#### 4.4.1 package.json
- Scripts definidos (históricos, ya no relevantes)

#### 4.4.2 nginx-bmt.conf (BLOQUEADO)
- Configuración de ejemplo para NGINX reverse proxy
- bmt.servepics.com → localhost:8080
- HTTPS con certificados de WinACME

---

## 5. API DEL BACKEND

### 5.1 POST /api/login

**Request**: `application/x-www-form-urlencoded`
```
username=admin&password=secreta
```

**Respuesta exitosa** (200):
```json
{ "ok": true, "username": "admin" }
```
Set-Cookie: session=...; HttpOnly; SameSite=Strict; Path=/; Max-Age=3600

**Respuestas de error**:
- 400: Usuario y contraseña requeridos
- 401: Usuario o contraseña incorrectos
- 403: Cuenta desactivada
- 429: Demasiados intentos. Espere 15 minutos.

### 5.2 GET /api/session

Verifica si la sesión actual es válida.

**Respuesta**:
```json
{ "authenticated": true, "username": "admin" }
// o
{ "authenticated": false }
```

### 5.3 POST /api/logout

Cierra la sesión y elimina la cookie.

**Respuesta**:
```json
{ "ok": true }
```

### 5.4 GET /api/promos (requiere autenticación)

**Respuesta exitosa** (200):
```json
{
  "file": "16692.xml",
  "modifiedAt": "01/06/2026 13:30:00",
  "promotions": [
    {
      "name": "OFERTA FIDEOS BERNABEU SUCURSALES HASTA 10/6",
      "sets": {
        "6a0dd2d0d0c43e6c69fa7b24": ["A09661", "A09660"]
      },
      "stores": ["LY01", "LY02"],
      "dateFrom": "20/05/2026",
      "dateTo": "10/06/2026",
      "daysLeft": 14,
      "benefits": [
        {
          "type": "NewPrice",
          "newprice": "499.99",
          "percent": null,
          "appliedSets": ["6a0dd2d0d0c43e6c69fa7b24"]
        }
      ]
    }
  ],
  "productNames": {
    "A09661": "FIDEOS BERNABEU X500",
    "A09660": "FIDEOS BERNABEU X1KG"
  }
}
```

**Respuesta con error** (200 con campo error):
```json
{
  "file": null,
  "modifiedAt": null,
  "error": "Ruta de red no accesible: \\\\26.58.46.22\\sales\\LAYUNTA",
  "promotions": []
}
```

---

## 6. CÁLCULO DE DÍAS RESTANTES

```
daysLeft = (fecha_fin - fecha_actual).days

Interpretación:
  daysLeft > 0   → Vigente (quedan N días)
  daysLeft = 0   → Vence HOY
  daysLeft = -1  → Venció AYER
  daysLeft < 0   → Vencida (hace |N| días)
  daysLeft = null → Sin fecha definida
```

El cálculo se hace en server.py con `datetime` y se replica en el frontend
solo para mostrar leyendas (el backend ya envía el valor calculado).

---

## 7. TECNOLOGÍAS

| Herramienta | Versión | Propósito |
|-------------|---------|-----------|
| Python | 3.8+ | Backend servidor HTTP |
| JavaScript | ES6+ | Lógica frontend |
| HTML5 | - | Interfaz de usuario |
| CSS3 | - | Estilos visuales |
| NGINX | 1.31.0 | Reverse proxy en producción |
| WinACME (wacs.exe) | - | Certificados SSL |
| ZXing Library | latest | Escaneo códigos de barras (CDN) |
| Google Fonts (Inter) | - | Tipografía (CDN) |

### Dependencias Python (server.py)
Todas son **librerías estándar**:
- `http.server`, `json`, `os`, `glob`, `hashlib`, `secrets`, `time`, `html`, `re`
- `xml.etree.ElementTree`, `datetime`, `threading`
- `urllib.parse` (parse_qs, urlparse, unquote)

### Dependencias Frontend
- `@zxing/library` — CDN unpkg.com
- `Inter` (Google Fonts) — CDN Google Fonts

---

## 8. FLUJO DE USO COMPLETO

### 8.1 Inicio del servidor
```cmd
cd C:\Users\Lenovo\Desktop\promos
python server.py
```
Salida esperada:
```
  VERIFICADOR DE PROMOCIONES — Servidor Seguro
  Puerto: 8080
  Ruta XML: \\26.58.46.22\sales\LAYUNTA
  Usuarios registrados: 1
  ✅ XML: 16692.xml
  ✅ 86 promociones cargadas
  🌐 Servidor: http://localhost:8080
```

### 8.2 Login
1. Usuario abre `http://localhost:8080`
2. Aparece formulario de login
3. Ingresa credenciales y presiona "Ingresar"
4. `POST /api/login` → si es correcto, se crea sesión y se muestra la app
5. Si falla, se muestra error y se registra el intento (rate limiting)

### 8.3 Carga de datos
1. `loadData()` ejecuta `fetch('/api/promos')` con credenciales
2. El backend:
   a. Verifica la sesión
   b. Lee el XML más reciente de la red
   c. Lee el CSV y construye el mapa de nombres de producto
   d. Devuelve promos + nombres
3. El frontend almacena promos y nombres, muestra badge XML

### 8.4 Búsqueda por código
1. Usuario escribe código (ej: "A09661") y presiona Enter
2. `buscar()` normaliza a mayúsculas
3. `buscarPorProducto()` recorre promosData
4. Por cada promo, busca el código en los valores de los sets
5. Si encuentra match, localiza el benefit correspondiente y extrae precio
6. Clasifica en: vencidas / próximas / vigentes
7. Muestra el nombre del producto desde `productNames` (enviado por API)
8. Abre modal con tarjetas

### 8.5 Búsqueda por cámara
1. Usuario hace click en 📷
2. Se solicita permiso de cámara
3. ZXing empieza a escanear en tiempo real
4. Al detectar código, vibra el dispositivo y llama a buscar()
5. Se cierra la cámara automáticamente
6. Soporta flash/linterna si el dispositivo lo permite

### 8.6 Auditoría
1. Usuario hace click en "⏰ Promos Vencidas"
2. `mostrarPromosVencidas()` filtra promos con daysLeft entre -1 y 3
3. Muestra panel dividido: vencidas ayer/hoy y por vencer en 3 días

### 8.7 Cierre de sesión
1. Usuario hace click en "Cerrar sesión"
2. POST /api/logout → elimina la sesión del servidor
3. Se redirige al formulario de login

---

## 9. ESTRUCTURA DEL XML DE PROMOCIONES

```xml
<?xml version="1.0" encoding="utf-8"?>
<PromoList>
  <promotion name="NOMBRE DE LA PROMOCIÓN">
    
    <!-- SETS: definen grupos de productos -->
    <set name="id_unico_del_set" 
         type="item" 
         attribute="code" 
         comparator="Into" 
         value="CODIGO1,CODIGO2,CODIGO3" />
    
    <!-- FECHA DE VIGENCIA -->
    <condition name="Between">
      <parameter key="valuefrom" value="DD/MM/YYYY HH:MM" />
      <parameter key="valueto"   value="DD/MM/YYYY HH:MM" />
    </condition>
    
    <!-- SUCURSALES APLICABLES -->
    <condition>
      <parameter key="attribute" value="store" />
      <parameter key="value"     value="LY01,LY02,LY03" />
    </condition>
    
    <!-- BENEFICIO: Precio nuevo -->
    <benefit instance="NewPrice">
      <parameter key="newprice" value="499.99" />
      <use-set name="id_unico_del_set" />
      <use-set name="otro_set" />
    </benefit>
    
    <!-- BENEFICIO: Porcentaje descuento -->
    <benefit instance="Percent">
      <parameter key="percent" value="20" />
      <use-set name="id_unico_del_set" />
    </benefit>
    
  </promotion>
</PromoList>
```

**Reglas de parseo**:
- Cada `<promotion>` es una promoción independiente
- Los `<set type="item">` contienen los códigos de producto
- El `<condition name="Between">` define la vigencia
- El `<condition>` con `attribute=store` define sucursales
- Cada `<benefit>` tiene uno o más `<use-set>` que vinculan a sets
- El precio correcto de un producto es el del benefit cuyo use-set apunta al set donde está ese producto

---

## 10. ESTRUCTURA DE CARPETAS

```
C:\Users\Lenovo\Desktop\promos\
│
├── index.html                         ← Página principal (login + buscador)
├── style.css                          ← Estilos CSS (protegido por Referer)
├── script.js                          ← Lógica frontend (protegido por Referer)
├── server.py                          ← Servidor backend con autenticación (BLOQUEADO)
├── manage.py                          ← Gestor de usuarios CLI (BLOQUEADO)
├── README.md                          ← Documentación básica (BLOQUEADO)
├── DOCUMENTACION_COMPLETA.md          ← Esta documentación (BLOQUEADO)
│
├── package.json                       ← Scripts npm (BLOQUEADO)
├── nginx-bmt.conf                     ← Config NGINX (BLOQUEADO)
│
├── users.json                         ← Usuarios con hash de contraseñas (BLOQUEADO)
├── barcode_map.json                   ← Códigos de barra → SKU (BLOQUEADO)
├── REPORTE_DE_CODIGOS_DE_BARRAS.csv   ← Catálogo de productos (BLOQUEADO, leído por server.py)
├── descarga.txt                       ← Archivo no identificado (BLOQUEADO)
│
└── xml_promos\                        ← XMLs históricos (ya no se usan)
```

---

## 11. HISTORIAL DE CAMBIOS

| Fecha | Cambio |
|-------|--------|
| 27/05/2026 | Migración de XMLs locales a ruta de red |
| 27/05/2026 | Creación de server.py con API JSON |
| 27/05/2026 | Refactor frontend: ahora usa API en vez de XMLs locales |
| 27/05/2026 | Badge de información XML + lógica de pricing por benefit |
| 27/05/2026 | Configuración NGINX multi-sitio |
| 27/05/2026 | Precio por producto: benefit → use-set → set |
| 01/06/2026 | **Autenticación**: login con sesión, PBKDF2, cookies HttpOnly |
| 01/06/2026 | **Rate limiting**: 5 intentos / 15 min contra fuerza bruta |
| 01/06/2026 | **Protección de archivos**: BLOCKED_FILES, REFERER_PROTECTED, AUTH_PROTECTED |
| 01/06/2026 | **Nombres de producto via API**: CSV se sirve dentro de /api/promos |
| 01/06/2026 | **Documentación completa actualizada** |

---

## 12. POSIBLES MEJORAS FUTURAS

- [ ] Cachear el XML en memoria (evitar leer red en cada request)
- [ ] Polling automático para detectar XMLs nuevos
- [ ] Histórico de promos vencidas con búsqueda por fecha
- [ ] Exportar resultados a PDF/Excel
- [ ] Notificaciones push cuando una promo está por vencer
- [ ] Soporte para imágenes de productos
- [ ] Recuperación de contraseña
- [ ] Roles de usuario (admin, consulta, etc.)
- [ ] API versionada (/api/v1/promos)
