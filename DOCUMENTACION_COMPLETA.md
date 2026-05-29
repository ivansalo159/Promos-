# DOCUMENTACIÓN COMPLETA DEL PROYECTO
## VERIFICADOR DE PROMOCIONES — ALVEAR BMT

---

## 1. VISIÓN GENERAL

Aplicación web interna para consultar promociones activas de productos en supermercados. 
Lee archivos XML de promociones desde una ruta de red compartida, extrae los datos del 
archivo más reciente, y permite buscar productos por código de barras o SKU. 
Incluye un panel de auditoría que muestra promociones próximas a vencer y 
soporte para escaneo con cámara web.

---

## 2. ARQUITECTURA DEL SISTEMA

```
┌──────────────────────────────────────────────────────────────────┐
│                        NAVEGADOR WEB                             │
│                                                                  │
│  index.html  (interfaz HTML)                                     │
│  style.css   (hoja de estilos)                                   │
│  script.js   (lógica JS frontend)                                │
│       │                                                          │
│       │  fetch('/api/promos')                                    │
│       ▼                                                          │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │               SERVIDOR PYTHON (server.py)                │    │
│  │                                                          │    │
│  │  Puerto: 8080                                            │    │
│  │  Funciones:                                              │    │
│  │  • Sirve archivos estáticos (/, .html, .css, .js)       │    │
│  │  • Endpoint GET /api/promos                              │    │
│  │    - Lee XML de la red                                    │    │
│  │    - Encuentra el más reciente por fecha de modificación │    │
│  │    - Parsea promociones, sets, beneficios, fechas        │    │
│  │    - Calcula días restantes                              │    │
│  │    - Devuelve JSON estructurado                          │    │
│  └──────────────────────────────────────────────────────────┘    │
│       │                                                          │
│       │  Ruta de red                                             │
│       ▼                                                          │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │  \\26.58.46.22\sales\LAYUNTA                              │   │
│  │                                                          │    │
│  │  Directorio compartido con archivos XML de promociones   │    │
│  │  El servidor elige el XML con la fecha más reciente      │    │
│  │  (os.path.getmtime)                                      │    │
│  └──────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────┘

DESPLIEGUE EN PRODUCCIÓN (con NGINX):

         Internet
            │
            │  Puerto 80 / 443
            ▼
    ┌──────────────────┐
    │   OMADA ER605    │  Router con NAT (no abre puertos internos)
    │   (Router)       │
    └──────────────────┘
            │
            │  Puerto 80 / 443
            ▼
    ┌──────────────────┐
    │   NGINX          │  Reverse Proxy
    │   (127.0.0.1)    │
    │                  │
    │  botly.serve     │  → localhost:5678
    │  pics.com        │
    │                  │
    │  bmt.serve       │  → localhost:8080
    │  pics.com        │
    └──────────────────┘
            │
            │  (proxy_pass interno, no expuesto)
            ▼
    ┌──────────────────┐
    │  Python server   │  server.py corriendo en :8080
    │  (localhost)     │
    └──────────────────┘

```

---

## 3. COMPONENTES DEL PROYECTO

### 3.1 Frontend

#### 3.1.1 index.html
- **Propósito**: Interfaz de usuario principal
- **Tecnología**: HTML5 semántico
- **Elementos**:
  - Input de búsqueda con autofoco
  - Botón "Buscar"
  - Botón de cámara (📷)
  - Botón de auditoría "⏰ Promos Vencidas"
  - Contenedor de cámara con overlay de escaneo
  - Overlay de carga ("Buscando en catálogo...")
  - Modal dialog para resultados
  - Badge de información XML (esquina inferior derecha)
- **CDNs externos**:
  - `@zxing/library` (escaner de códigos de barras)
  - Google Fonts (Inter)

#### 3.1.2 style.css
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
- **Features**:
  - Diseño responsivo (max-width 550px contenedor)
  - Modal con backdrop blur
  - Tarjetas de promo con bordes de colores
  - Overlay de cámara con recuadro de escaneo
  - Badge flotante de info XML (fijo abajo-derecha)

#### 3.1.3 script.js
- **Propósito**: Lógica completa del frontend
- **Tecnología**: JavaScript vanilla (ES6+)
- **Librerías**: ZXing (BrowserMultiFormatReader)
- **Estructura**:

```
Variables globales:
  barcodeMap        → Mapeo código de barras → SKU
  productosMap      → Mapeo SKU → nombre de producto (desde CSV)
  promosData        → Array de promociones desde API
  promosCargadas    → Flag de carga completada
  stream            → Stream de cámara
  codeReader        → Instancia ZXing
  scanning          → Flag de escaneo activo
  flashEnabled      → Estado del flash
  videoTrack        → Track de video

Funciones:
  loadData()                → Carga barcode_map.json, CSV, y /api/promos
  parseCSV(csvText)         → Parsea CSV separado por ;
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

### 3.2 Backend

#### 3.2.1 server.py
- **Propósito**: Servidor HTTP que sirve el frontend y expone API de promos
- **Tecnología**: Python 3.8+ (solo librería estándar)
- **Puerto**: 8080
- **Estructura**:

```
Constantes:
  NETWORK_PATH    → Ruta UNC: \\26.58.46.22\sales\LAYUNTA
  PORT            → 8080
  DIR             → Directorio del script (archivos estáticos)

Funciones:
  find_newest_xml()       → Busca *.xml en NETWORK_PATH, 
                             devuelve el más reciente por mtime
  parse_promos(xml_path)  → Parsea XML y extrae:
                             - Promociones (nombre)
                             - Sets (nombre → códigos de producto)
                             - Condiciones (Between → fechas, store → sucursales)
                             - Beneficios (tipo, precio, porcentaje, sets aplicados)
                             - daysLeft (cálculo contra fecha actual)

Clase APIHandler (hereda de SimpleHTTPRequestHandler):
  do_GET():
    /api/promos → 
      1. find_newest_xml()
      2. parse_promos()
      3. getmtime() para modifiedAt
      4. Devuelve JSON {file, modifiedAt, promotions[], error}
    cualquier otra ruta → sirve archivo estático desde DIR
```

**Manejo de errores**:
- Si la ruta de red no existe → `{error: "...", promotions: []}`
- Si no hay XMLs → `{error: "No hay archivos XML...", promotions: []}`
- Si falla el parseo → `{error: "Error al parsear XML...", promotions: []}`

#### 3.2.2 serve.py (OBSOLETO)
- Servidor anterior simple, reemplazado por server.py

### 3.3 Archivos de datos

#### 3.3.1 barcode_map.json
- **Formato**: JSON
- **Contenido**: Diccionario código de barras → SKU
- **Ejemplo**: `{"7791234567890": "A09661"}`

#### 3.3.2 REPORTE_DE_CODIGOS_DE_BARRAS.csv
- **Formato**: CSV separado por punto y coma (;)
- **Columnas**: 5 columnas (columna 3 = código SKU, columna 4 = nombre producto)
- **Uso**: Traducir SKU a nombre legible

#### 3.3.3 xml_index.json (OBSOLETO)
- Índice de archivos XML locales, ya no se usa

### 3.4 Archivos de configuración

#### 3.4.1 package.json
- Scripts definidos (ya no relevantes, todo se maneja con server.py)

#### 3.4.2 nginx-bmt.conf
- Configuración de ejemplo para NGINX
- Multi-sitio: botly.servepics.com y bmt.servepics.com
- HTTPS con certificados de WinACME
- WebSockets habilitados (para streaming de cámara)

### 3.5 XMLs de promociones (históricos)

En `xml_promos/` se conservan ~29 XMLs históricos. Ya no se utilizan; 
el servidor lee desde la ruta de red.

---

## 4. ESTRUCTURA DEL XML DE PROMOCIONES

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

## 5. API DEL BACKEND

### GET /api/promos

**Respuesta exitosa** (HTTP 200):
```json
{
  "file": "16573.xml",
  "modifiedAt": "27/05/2026 14:31:57",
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
  ]
}
```

**Respuesta con error** (HTTP 200 con campo error):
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

## 7. HERRAMIENTAS Y TECNOLOGÍAS

| Herramienta | Versión | Propósito |
|-------------|---------|-----------|
| Python | 3.8+ | Backend servidor HTTP |
| JavaScript | ES6+ | Lógica frontend |
| HTML5 | - | Interfaz de usuario |
| CSS3 | - | Estilos visuales |
| NGINX | 1.31.0 | Reverse proxy en producción |
| WinACME (wacs.exe) | - | Generación/renovación certificados SSL |
| OMADA ER605 | - | Router con NAT |
| ZXing Library | latest | Escaneo códigos de barras (CDN) |
| Google Fonts (Inter) | - | Tipografía (CDN) |

### Dependencias Python (server.py)
Todas son **librerías estándar** (no requieren pip):
- `http.server`
- `json`
- `os`
- `glob`
- `xml.etree.ElementTree`
- `datetime`

### Dependencias Frontend
- `@zxing/library` — cargada desde CDN unpkg.com
- `Inter` (Google Fonts) — cargada desde Google Fonts CDN

---

## 8. FLUJO DE USO COMPLETO

### 8.1 Inicio del servidor
```cmd
cd C:\Users\reino\Desktop\promos
python server.py
```
Salida esperada:
```
Servidor corriendo en http://localhost:8080
Leyendo XMLs de: \\26.58.46.22\sales\LAYUNTA
XML mas reciente: 16573.xml
87 promociones cargadas
```

### 8.2 Carga del frontend
1. Usuario abre `http://localhost:8080`
2. script.js ejecuta `loadData()`:
   a. Fetch `barcode_map.json` → OK/falla
   b. Fetch `REPORTE_DE_CODIGOS_DE_BARRAS.csv` → parsea a productosMap
   c. Fetch `/api/promos` → almacena en promosData y muestra badge XML

### 8.3 Búsqueda por código
1. Usuario escribe código (ej: "A09661") y presiona Enter
2. `buscar()` normaliza a mayúsculas, chequea barcodeMap
3. `buscarPorProducto()` recorre promosData
4. Por cada promo, busca el código en los valores de los sets
5. Si encuentra match, localiza el benefit correspondiente y extrae precio
6. Clasifica en: vencidas / próximas / vigentes
7. Abre modal con tarjetas

### 8.4 Búsqueda por cámara
1. Usuario hace click en 📷
2. Se solicita permiso de cámara
3. ZXing empieza a escanear en tiempo real
4. Al detectar código, vibra el dispositivo y llama a buscar()
5. Se cierra la cámara automáticamente

### 8.5 Auditoría
1. Usuario hace click en "⏰ Promos Vencidas"
2. `mostrarPromosVencidas()` filtra promos con daysLeft entre -1 y 3
3. Muestra panel con dos secciones: vencidas y por vencer

---

## 9. CONFIGURACIÓN DE RED Y DESPLIEGUE

### 9.1 NGINX Reverse Proxy

**Instalación**: `C:\nginx-1.31.0\`
**Config**: `C:\nginx-1.31.0\conf\nginx.conf`

Estructura del nginx.conf para multi-sitio:
- Server block HTTP (80): ACME challenge + redirección a HTTPS
- Server block HTTPS: Botly (server_name + ssl_cert + proxy_pass :5678)
- Server block HTTPS: BMT (server_name + ssl_cert + proxy_pass :8080 + WebSockets)

### 9.2 Certificados SSL

Generados con WinACME (wacs.exe):
```cmd
wacs.exe --host bmt.servepics.com --webroot C:\nginx-1.31.0\html --pemfiles --pemfilespath C:\certificados
```

Archivos generados:
- `C:\certificados\bmt.servepics.com-chain.pem`
- `C:\certificados\bmt.servepics.com-key.pem`
- `C:\certificados\bmt.servepics.com-ca.pem`

### 9.3 Router OMADA ER605

- Puerto 80 (externo) → Puerto 80 (servidor NGINX)
- Puerto 443 (externo) → Puerto 443 (servidor NGINX)
- Puerto 8080 NO se abre al exterior (solo interno para server.py)

### 9.4 Comandos NGINX

```cmd
:: Verificar sintaxis
C:\nginx-1.31.0\nginx.exe -t

:: Recargar sin downtime
C:\nginx-1.31.0\nginx.exe -s reload

:: Detener
C:\nginx-1.31.0\nginx.exe -s stop

:: Iniciar
C:\nginx-1.31.0\nginx.exe
```

---

## 10. ESTRUCTURA DE CARPETAS

```
C:\Users\reino\Desktop\promos\
│
├── index.html                     ← Página principal
├── style.css                      ← Estilos CSS
├── script.js                      ← Lógica frontend
├── server.py                      ← Servidor backend Python
├── serve.py                       ← (Obsoleto) Servidor anterior
├── README.md                      ← Documentación
├── DOCUMENTACION_COMPLETA.md      ← Esta documentación
│
├── package.json                   ← Scripts npm
├── nginx-bmt.conf                 ← Config NGINX de ejemplo
│
├── barcode_map.json               ← Códigos de barra → SKU
├── REPORTE_DE_CODIGOS_DE_BARRAS.csv  ← SKU → nombre producto
├── xml_index.json                 ← (Obsoleto) Índice XML
│
├── generar-indice.js              ← (Obsoleto) Script Node.js
├── generar-indice.py              ← (Obsoleto) Script Python
│
└── xml_promos\                    ← (Obsoletos) XMLs históricos
    ├── 16573.xml
    ├── 16453.xml
    ├── 16448.xml
    ├── 16439.xml
    ├── 16425.xml
    ├── 16424.xml
    ├── 16418.xml
    ├── 16408.xml
    ├── 16402.xml
    ├── 16401.xml
    ├── 16389.xml
    ├── 16375.xml
    ├── 16372.xml
    ├── 16368.xml
    ├── 16357.xml
    ├── 16349.xml
    ├── 16348.xml
    ├── 16347.xml
    ├── 16341.xml
    ├── 16337.xml
    ├── 16334.xml
    ├── 16316.xml
    ├── 16309.xml
    ├── 16297.xml
    ├── 16293.xml
    ├── 16284.xml
    ├── 16255.xml
    ├── 13236.xml
    ├── 13219.xml
    └── 13215.xml
```

---

## 11. HISTORIAL DE CAMBIOS

| Fecha | Cambio |
|-------|--------|
| 27/05/2026 | Migración de XMLs locales a ruta de red (\\26.58.46.22\sales\LAYUNTA) |
| 27/05/2026 | Creación de server.py con API JSON |
| 27/05/2026 | Refactor frontend: eliminada carga de XMLs locales, ahora usa API |
| 27/05/2026 | Agregado badge de información XML (archivo + fecha modificación) |
| 27/05/2026 | Configuración NGINX multi-sitio (Botly + BMT) |
| 27/05/2026 | Nueva lógica de búsqueda: muestra todas las promos (vigentes, próximas, vencidas) |
| 27/05/2026 | Precio por producto: match benefit → use-set → set donde está el código |
| 27/05/2026 | Auditoría: rango cambiado a -1..3 días |

---

## 12. POSIBLES MEJORAS FUTURAS

- [ ] Cachear el XML en memoria para evitar leer la red en cada request
- [ ] Polling automático cada N minutos para detectar XMLs nuevos
- [ ] Histórico de promos vencidas con búsqueda por fecha
- [ ] Exportar resultados a PDF/Excel
- [ ] Múltiples usuarios con login
- [ ] Notificaciones push cuando una promo está por vencer
- [ ] Soporte para imágenes de productos
- [ ] API versionada (/api/v1/promos)
