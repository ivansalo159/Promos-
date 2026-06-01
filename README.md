# Verificador de Promociones — Alvear BMT

Aplicación web para consultar promociones activas de productos. Lee XMLs de promociones desde una ruta de red, extrae la información del archivo más reciente y permite buscar productos por código o escaneando código de barras.

---

## Arquitectura

```
┌─────────────────────────────────────────────────────────┐
│                    Navegador Web                         │
│  ┌───────────┐  ┌──────────┐  ┌────────────────────┐   │
│  │ index.html │  │ style.css│  │    script.js        │   │
│  │ (interfaz) │  │ (estilos)│  │ (lógica frontend)   │   │
│  └───────────┘  └──────────┘  └────────────────────┘   │
│                           │                              │
│                   fetch('/api/promos')                    │
└──────────────────────┬──────────────────────────────────┘
                       │ HTTP (localhost:8080)
┌──────────────────────▼──────────────────────────────────┐
│                    server.py (Python)                     │
│  ┌─────────────────────────────────────────────────────┐ │
│  │  GET /api/promos → lee XML, parsea, devuelve JSON   │ │
│  │  GET / (archivos estáticos: .html, .css, .js)       │ │
│  └─────────────────────────────────────────────────────┘ │
│                          │                                │
│                   \\26.58.46.22\sales\LAYUNTA             │
│              (elige el XML más reciente por fecha)       │
└──────────────────────────────────────────────────────────┘
```

---

## Archivos del proyecto

### Frontend

| Archivo | Descripción |
|---------|-------------|
| `index.html` | Página principal con buscador, botón de cámara, botón de auditoría y modal de resultados |
| `style.css` | Estilos con fuente Inter, modo modal, tarjetas de promos, cámara overlay y badge de info XML |
| `script.js` | Lógica JS: carga de datos, búsqueda por código, auditoría de vencimientos, render de resultados, control de cámara ZXing |

### Backend

| Archivo | Descripción |
|---------|-------------|
| `server.py` | Servidor HTTP Python. Sirve estáticos y endpoint `/api/promos` que lee el XML más reciente desde la ruta de red, lo parsea y devuelve JSON estructurado |
| `serve.py` | (Obsoleto) Servidor simple anterior, reemplazado por `server.py` |

### Datos auxiliares

| Archivo | Descripción |
|---------|-------------|
| `barcode_map.json` | Mapeo de códigos de barras → SKU de producto |
| `REPORTE_DE_CODIGOS_DE_BARRAS.csv` | Catálogo CSV con SKU → nombre de producto (columnas: `;` separado, columna 3 = código, columna 4 = nombre) |
| `xml_index.json` | (Obsoleto) Índice de XMLs locales, ya no se usa |

### Scripts de utilidad (obsoletos)

| Archivo | Descripción |
|---------|-------------|
| `generar-indice.js` | Generaba `xml_index.json` desde carpeta local (Node.js) |
| `generar-indice.py` | Versión Python de `generar-indice.js` |

### XMLs locales

`xml_promos/` — Contiene ~29 XMLs de promociones históricas (ya no se usan, ahora se lee desde red).

### NGINX

| Archivo | Descripción |
|---------|-------------|
| `nginx-bmt.conf` | Configuración de ejemplo para reverse proxy con NGINX (multi-sitio: Botly + BMT) |

---

## API del backend

### `GET /api/promos`

Respuesta JSON:

```json
{
  "file": "16573.xml",
  "modifiedAt": "27/05/2026 14:31:57",
  "error": null,
  "promotions": [
    {
      "name": "OFERTA FIDEOS BERNABEU SUCURSALES HASTA 10/6",
      "sets": {
        "6a0dd2d0d0c43e6c69fa7b24": ["A09661", "A09660"],
        "b8c9b1f7e2d34a5c8f6e7d2a1b3c4d5e": ["A12345"]
      },
      "stores": ["LY01", "LY02", "LY03"],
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

Campos:

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `file` | string | Nombre del archivo XML analizado |
| `modifiedAt` | string | Fecha y hora de modificación del XML (`dd/mm/YYYY HH:MM:SS`) |
| `error` | string/null | Mensaje de error si algo falló |
| `promotions[]` | array | Lista de promociones parseadas |
| `promotions[].name` | string | Nombre de la promoción |
| `promotions[].sets` | object | Mapa de nombre de set → array de códigos de producto |
| `promotions[].stores` | array | Sucursales donde aplica |
| `promotions[].dateFrom` | string/null | Fecha de inicio (`dd/mm/YYYY`) |
| `promotions[].dateTo` | string/null | Fecha de fin (`dd/mm/YYYY`) |
| `promotions[].daysLeft` | int/null | Días restantes hasta vencimiento (negativo = vencida) |
| `promotions[].benefits[]` | array | Beneficios de la promoción |
| `benefits[].type` | string | Tipo de beneficio (`NewPrice`, `Percent`, etc.) |
| `benefits[].newprice` | string/null | Precio nuevo |
| `benefits[].percent` | string/null | Porcentaje de descuento |
| `benefits[].appliedSets` | array | Nombres de sets a los que aplica este beneficio |

---

## Funcionamiento del frontend

### Flujo de carga

1. `loadData()` se ejecuta al cargar la página
2. Carga `barcode_map.json` (códigos de barra → SKU)
3. Carga `REPORTE_DE_CODIGOS_DE_BARRAS.csv` (SKU → nombre de producto)
4. Fetch a `/api/promos` → recibe todas las promos del XML más reciente
5. Muestra en la esquina inferior derecha el nombre del XML y su fecha de modificación

### Búsqueda por código (`buscar()`)

1. Toma el código ingresado (o escaneado por cámara)
2. Si está en `barcodeMap`, lo traduce al SKU correspondiente
3. Llama a `buscarPorProducto(code)`

### `buscarPorProducto(code)`

1. Recorre todas las promos en `promosData`
2. Busca el código en los valores de cada `set`
3. Si encuentra match, localiza el `benefit` que aplica al set y extrae el precio
4. Clasifica la promo según `daysLeft`:
   - `null` o `> 3` → **Vigentes**
   - `0` a `3` → **Próximas a vencer**
   - `< 0` → **Vencidas**
5. Renderiza las tarjetas ordenadas por categoría

### `mostrarPromosVencidas()` (Auditoría)

1. Filtra promos donde `daysLeft` está entre `-1` y `3`
2. `daysLeft < 0` → Vencidas ayer/hoy
3. `daysLeft >= 0` → Por vencer en 3 días
4. Renderiza panel de auditoría

### Cámara (ZXing)

- Usa `@zxing/library` para escanear códigos de barras
- Al detectar un código, llama a `buscar()` automáticamente
- Soporta flash (linterna) si el dispositivo lo permite

---

## Cómo usar

### Iniciar el servidor

```cmd
cd C:\Users\reino\Desktop\promos
python server.py
```

El servidor inicia en `http://localhost:8080`.

Al arrancar muestra:
```
Servidor corriendo en http://localhost:8080
Leyendo XMLs de: \\26.58.46.22\sales\LAYUNTA
XML mas reciente: 16573.xml
87 promociones cargadas
```

### Abrir en el navegador

```
http://localhost:8080
```

### Buscar un producto

1. Escribí el código (ej: `A09661`) y presioná Enter o click en **Buscar**
2. También podés escanear un código de barras con la **cámara**
3. Los resultados aparecen agrupados en: ❌ Vencidas, ⏰ Próximas a vencer, ✅ Vigentes

### Auditoría

Click en **⏰ Promos Vencidas** para ver todas las promos que vencieron ayer o vencen en los próximos 3 días.

---

## Despliegue con NGINX

Se provee `nginx-bmt.conf` como referencia para servir la app detrás de NGINX con HTTPS.

Configuración multi-sitio:
- `botly.servepics.com` → `localhost:5678`
- `bmt.servepics.com` → `localhost:8080`

Pasos:

```cmd
:: 1. Generar certificado SSL
wacs.exe --host bmt.servepics.com --webroot C:\nginx-1.31.0\html --pemfiles --pemfilespath C:\certificados

:: 2. Verificar sintaxis
C:\nginx-1.31.0\nginx.exe -t

:: 3. Recargar
C:\nginx-1.31.0\nginx.exe -s reload
```

---

## Dependencias

### Python (backend)
- Solo librería estándar (`http.server`, `json`, `os`, `glob`, `xml.etree.ElementTree`, `datetime`)
- No requiere `pip install`

### Frontend
- [ZXing library](https://unpkg.com/@zxing/library@latest) — escaneo de códigos de barras (cargado desde CDN)
- Fuente [Inter](https://fonts.google.com/specimen/Inter) — tipografía (cargada desde Google Fonts)

---

## Estructura de datos del XML

El servidor parsea promociones con esta estructura:

```xml
<promotion name="OFERTA EJEMPLO">
  <set name="set_id" type="item" attribute="code" comparator="Into" value="A09661,A09660" />
  <condition name="Between">
    <parameter key="valuefrom" value="20/05/2026 00:00" />
    <parameter key="valueto" value="10/06/2026 23:59" />
  </condition>
  <condition>
    <parameter key="attribute" value="store" />
    <parameter key="value" value="LY01,LY02" />
  </condition>
  <benefit instance="NewPrice">
    <parameter key="newprice" value="499.99" />
    <use-set name="set_id" />
  </benefit>
</promotion>
```
