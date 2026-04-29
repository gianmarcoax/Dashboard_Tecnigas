# 📋 DOCUMENTACIÓN TÉCNICA — Dashboard Tecnigass
> **Para cualquier persona o IA que tome este proyecto:** Este archivo explica de forma clara y completa cómo funciona todo el sistema.

---

## 🧭 ¿Qué es esto?

Es un **dashboard web local** desarrollado para Tecnigass (empresa peruana). Conecta con **Odoo 18** (su ERP/sistema de gestión) para que el personal pueda:

- Ver el catálogo de productos con fotos, precios y stock
- Recepcionar mercancía de proveedores
- Trasladar productos entre Almacén y Tienda
- Crear y editar productos en Odoo
- Ver el ranking de ventas de los cajeros del POS

Todo corre en la computadora local (no en internet), abriendo `http://localhost:8080`.

---

## 🏗️ Arquitectura del Sistema

```
┌──────────────────────────────────────────────────┐
│             NAVEGADOR (HTML/JS)                  │
│  dashboard.html → menú principal                 │
│  index.html     → catálogo de productos          │
│  recepcion.html → recepcionar mercancía          │
│  traslado.html  → trasladar entre ubicaciones    │
│  productos.html → crear/editar productos         │
│  ventas.html    → ranking de ventas POS          │
└───────────────────┬──────────────────────────────┘
                    │  fetch("/api?action=...")
                    │  (HTTP GET o POST a localhost)
┌───────────────────▼──────────────────────────────┐
│              server.py (Python)                  │
│   Servidor HTTP local en puerto 8080             │
│   - Recibe peticiones del navegador              │
│   - Traduce acciones a llamadas XML-RPC          │
│   - Devuelve JSON al navegador                   │
└───────────────────┬──────────────────────────────┘
                    │  XML-RPC (protocolo)
                    │  https://tecnigass.pe/xmlrpc/2/...
┌───────────────────▼──────────────────────────────┐
│              ODOO 18 (en la nube)                │
│   Base de datos: db_tecnigas                     │
│   Autenticación: API Key                         │
│   Modelos usados: product.template,              │
│     stock.picking, pos.order, hr.employee...     │
└──────────────────────────────────────────────────┘
```

**Resumen en palabras simples:**
1. El usuario abre el navegador en `http://localhost:8080`
2. El navegador hace peticiones al servidor Python local
3. El servidor Python llama a Odoo usando XML-RPC
4. Odoo responde con datos
5. El servidor devuelve esos datos al navegador en formato JSON
6. El navegador los muestra en pantalla

---

## 📁 Archivos del Proyecto

| Archivo | Función |
|---|---|
| `server.py` | **Cerebro del sistema.** Servidor HTTP + toda la lógica de conexión a Odoo |
| `config.json` | Credenciales de acceso a Odoo (URL, base de datos, usuario, API key) |
| `dashboard.html` | Menú principal con links a todos los módulos |
| `index.html` | Catálogo visual de productos |
| `recepcion.html` | Módulo de recepción de mercancía |
| `traslado.html` | Módulo de traslados internos entre ubicaciones |
| `productos.html` | Módulo para crear y editar productos en Odoo |
| `ventas.html` | Ranking de ventas del POS de Odoo |
| `010.xlsx` | Plantilla Excel para exportar catálogo |
| `requirements.txt` | Dependencias Python (`openpyxl`) |
| `.gitignore` | Archivos ignorados por Git |

---

## 🔑 Credenciales y Configuración (`config.json`)

```json
{
  "ODOO_URL":    "https://tecnigass.pe",
  "ODOO_DB":     "db_tecnigas",
  "ODOO_USER":   "coadmin@gmail.com",
  "ODOO_APIKEY": "49a9128afa6b2802d21a435fd7f69fdf19483e91"
}
```

- **ODOO_URL**: Dirección del servidor Odoo en la nube
- **ODOO_DB**: Nombre de la base de datos en Odoo
- **ODOO_USER**: Email del usuario con acceso
- **ODOO_APIKEY**: Clave API (NO es la contraseña del usuario, es una clave especial generada en Odoo)

> ⚠️ **IMPORTANTE:** Si las credenciales fallan, el servidor se cierra al iniciarse. Verificar en Odoo → Configuración → Usuarios → API Keys.

---

## 🚀 Cómo Iniciar el Sistema

```bash
# 1. Instalar dependencia (solo la primera vez)
pip install openpyxl

# 2. Iniciar el servidor
python server.py

# 3. Abrir en el navegador
http://localhost:8080
```

El servidor imprime en consola las URLs disponibles al iniciarse.

---

## ⚙️ Cómo Funciona el Servidor (`server.py`)

### Autenticación con Odoo

```python
# Primero autentica y obtiene un UID (ID de sesión numérico)
common = xmlrpc.client.ServerProxy('https://tecnigass.pe/xmlrpc/2/common')
uid = common.authenticate('db_tecnigas', 'usuario', 'api_key', {})

# Luego usa ese UID para hacer llamadas
models = xmlrpc.client.ServerProxy('https://tecnigass.pe/xmlrpc/2/object')
result = models.execute_kw('db_tecnigas', uid, 'api_key', 
                           'nombre.modelo', 'metodo', [args], {kwargs})
```

El UID se guarda en memoria (`_uid`) para no autenticar en cada petición.

### Enrutamiento de Peticiones

Todas las peticiones van a `/api`. El servidor decide qué hacer según el parámetro `action`:

**GET `/api?action=...`**

| action | Función | Módulo que lo usa |
|---|---|---|
| `search` | Buscar productos por nombre/código/categoría | Catálogo |
| `categories` | Listar categorías de productos | Catálogo, Productos |
| `products_by_ids` | Obtener productos por sus IDs | Recepción |
| `kit_components` | Obtener componentes de un kit (mrp.bom phantom) | Catálogo |
| `locations` | Listar ubicaciones de stock internas | Recepción, Traslado |
| `stock_by_location` | Stock de productos en una ubicación específica | Traslado |
| `history_receptions` | Historial de recepciones (stock.picking incoming) | Recepción |
| `history_transfers` | Historial de traslados (stock.picking internal) | Traslado |
| `picking_detail` | Detalle de líneas de un picking | Recepción, Traslado |
| `next_product_code` | Calcular siguiente código auto para un producto | Productos |
| `sales_ranking` | Ranking de cajeros por ventas POS | Ventas |
| `sales_detail` | Órdenes de un cajero en un período | Ventas |
| `sales_export_data` | Datos de productos vendidos para PDF | Ventas |

**POST `/api` con body JSON**

| action | Función | Módulo |
|---|---|---|
| `export_excel` | Generar Excel en memoria y devolver en base64 | Catálogo |
| `receive` | Crear y validar un stock.picking de recepción | Recepción |
| `transfer` | Crear y validar un stock.picking interno | Traslado |
| `revert_picking` | Cancelar o revertir un picking existente | Recepción, Traslado |
| `create_product` | Crear un product.template nuevo en Odoo | Productos |
| `update_product` | Actualizar campos de un product.template | Productos |

---

## 📦 Módulo: Catálogo (`index.html`)

**¿Qué hace?** Muestra un catálogo visual de todos los productos activos de Odoo con imagen, precio, stock, código y categoría.

**Flujo:**
1. Al cargar → llama `GET /api?action=categories` para llenar el filtro de categorías
2. Al buscar → llama `GET /api?action=search&q=TERMINO&categ=ID`
3. El servidor busca en `product.template` con filtros `active=True` y `sale_ok=True`
4. Detecta automáticamente si un producto es **kit** (tiene una lista de materiales tipo `phantom` en `mrp.bom`)
5. Para exportar → envía `POST /api` con `action=export_excel` y la lista de productos seleccionados
6. El servidor genera el Excel en memoria con `openpyxl` y lo devuelve en Base64
7. El navegador descarga el archivo sin tocarlo en disco

**Modelos Odoo usados:**
- `product.template` → datos del producto
- `mrp.bom` → para detectar kits

---

## 📥 Módulo: Recepción (`recepcion.html`)

**¿Qué hace?** Permite registrar la entrada de mercancía de proveedores. Crea un `stock.picking` de tipo `incoming` en Odoo y lo valida automáticamente.

**Flujo completo:**
1. Usuario selecciona destino (Almacén o Tienda) → llama `GET /api?action=locations`
2. Busca productos → llama `GET /api?action=search`
3. Agrega productos a la lista con cantidad
4. Confirma → envía `POST /api { action: 'receive', location_dest_id, rows: [...] }`

**Lo que hace el servidor al recibir:**
1. Busca el `stock.picking.type` de tipo `incoming` para ese destino
2. Crea el `stock.picking` (cabecera del albarán)
3. Resuelve los IDs: el frontend envía `product.template` IDs, pero `stock.move` necesita `product.product` IDs (variantes)
4. Crea los `stock.move` (líneas del albarán)
5. Confirma el picking → `action_confirm`
6. Asigna disponibilidad → `action_assign`
7. Valida/cierra → `button_validate`

**También puede:**
- Ver historial → `GET /api?action=history_receptions`
- Ver detalle de un picking → `GET /api?action=picking_detail&id=X`
- Cancelar/revertir picking → `POST /api { action: 'revert_picking', id: X }`

**Modelos Odoo usados:**
- `stock.picking` → albaranes
- `stock.picking.type` → tipos de operación
- `stock.move` → movimientos de línea
- `product.product` → variantes de producto
- `stock.location` → ubicaciones

---

## 🔄 Módulo: Traslado (`traslado.html`)

**¿Qué hace?** Mueve productos de una ubicación a otra dentro de la misma empresa (ej: de Almacén a Tienda). Crea un `stock.picking` de tipo `internal`.

**Flujo:** Igual que Recepción pero con origen Y destino seleccionables. El servidor busca un `stock.picking.type` de tipo `internal`.

**Diferencias clave con Recepción:**
- Necesita `location_src_id` (origen) además del destino
- Valida que origen ≠ destino
- El picking type es `internal` en lugar de `incoming`

**Modelos Odoo usados:** Los mismos que Recepción + `stock.quant` para ver stock disponible.

---

## ➕ Módulo: Productos (`productos.html`)

**¿Qué hace?** Crear nuevos productos o editar existentes directamente en Odoo desde el dashboard.

**Crear producto:**
1. Usuario selecciona categoría → el sistema genera automáticamente el código
2. El código tiene formato `[CAT3][SUBCAT3][CORR3]` → ej: `003031001`
   - CAT3: primeros 3 dígitos de la categoría padre
   - SUBCAT3: primeros 3 dígitos de la subcategoría
   - CORR3: correlativo único (001, 002, 003...)
3. Verifica que el código no exista ya en Odoo
4. Verifica que el barcode (igual al código) no exista ya
5. Crea el producto con: nombre, código, barcode, categoría, precio, foto (si se sube)
6. El producto queda disponible en POS (`available_in_pos: True`)

**Editar producto:**
- Busca el producto, carga sus datos actuales
- Permite cambiar: nombre, precio, categoría, foto, código
- Sincroniza siempre `default_code` y `barcode` juntos

**Modelos Odoo usados:**
- `product.template` → plantilla de producto
- `product.category` → categorías

---

## 📊 Módulo: Ventas (`ventas.html`)

**¿Qué hace?** Muestra el ranking de cajeros del POS de Odoo por total vendido, con desglose por medio de pago (Efectivo, Yape/Plin, Tarjeta). Permite exportar el ranking como imagen PNG y generar un reporte PDF detallado.

**Funcionalidades:**
- Filtros de período: Hoy, Esta semana, Este mes, Este año, Personalizado
- 4 tarjetas KPI con iconos Lucide: Total general, Efectivo, Yape/Plin, Tarjeta
- Podio visual de top 3 cajeros con foto del empleado
- Tabla ranking con barra de participación y desglose por método de pago
- Panel lateral con órdenes individuales de cada cajero (coloreadas por método de pago)
- Exportar ranking como imagen PNG (A4 horizontal)
- Generar reporte PDF estructurado por método de pago

**Flujo de datos:**
1. Al seleccionar período → llama `GET /api?action=sales_ranking&date_from=...&date_to=...`
2. El servidor busca en `pos.order` todas las órdenes pagadas del período
3. Agrupa por `employee_id` (cajero) o `user_id` como fallback
4. Para cada grupo, suma el total vendido
5. Obtiene los pagos de `pos.payment` y los clasifica:
   - Si contiene "yape" o "plin" → `pay_yape`
   - Si contiene "tarjeta", "visa", "master", "card" → `pay_tarjeta`
   - Resto → `pay_efectivo`
6. Obtiene fotos de `hr.employee`
7. Devuelve el ranking ordenado de mayor a menor
8. Al hacer clic en un cajero → `GET /api?action=sales_detail&employee_id=X&date_from=...&date_to=...`

**Flujo del reporte PDF (`sales_export_data`):**
1. El modal de exportación permite elegir: "Todo el equipo" o un cajero individual
2. El frontend identifica al cajero por `employee_id` (preferente) o `user_id` (fallback)
3. Llama `GET /api?action=sales_export_data&employee_id=X` o `&user_id=X` o `&user_id=all`
4. El servidor devuelve datos agrupados en `by_payment` (efectivo/yape/tarjeta), cada uno subdividido por empleado
5. El PDF generado tiene esta estructura:

```
┌─────────────────────────────────────────────┐
│  💴 EFECTIVO                                │
│    👤 Empleado A                            │
│       Producto X    qty    subtotal         │
│       Producto Y    qty    subtotal         │
│       Subtotal Empleado A   (solo si >1)    │
│    👤 Empleado B  ...                       │
│  📱 YAPE / PLIN   (misma estructura)        │
│  💳 TARJETA        (misma estructura)       │
├─────────────────────────────────────────────┤
│  💴 Efectivo              S/ XXX            │
│  📱 Yape / Plin           S/ XXX            │
│  💳 Tarjeta               S/ XXX            │
│  TOTAL GENERAL            S/ ████           │
└─────────────────────────────────────────────┘
```

> ⚠️ **IMPORTANTE:** El resumen final (Efectivo + Yape + Tarjeta + Total General) está en el `<tbody>` (NO en `<tfoot>`). Si estuviera en `<tfoot>`, el navegador lo repetiría en cada página impresa.

**Respuesta de `sales_export_data` (estructura JSON):**
```json
{
  "products": [...],           // lista global de productos (retrocompatibilidad)
  "total_orders": 42,
  "total_amount": 1500.00,
  "seller_name": "Juan Pérez",
  "by_payment": {
    "efectivo": [ { "employee_name": "Juan", "products": [...], "subtotal": 800.0 } ],
    "yape":     [ ... ],
    "tarjeta":  [ ... ]
  },
  "totals": { "efectivo": 800.0, "yape": 400.0, "tarjeta": 300.0, "grand_total": 1500.0 }
}
```

---

## ✅ Estado del Módulo de Ventas (Abril 2026)

El módulo de ventas está **completamente funcional**. Los siguientes problemas han sido resueltos:

| Problema | Solución aplicada |
|---|---|
| Conexión a Odoo fallaba | Endpoints `sales_ranking`, `sales_detail`, `sales_export_data` correctamente implementados |
| PDF se repetía en cada página | `TOTAL GENERAL` movido de `<tfoot>` al `<tbody>` |
| Exportación individual no mostraba datos | Modal ahora usa `employee_id` directamente (más confiable que `user_id` en POS) |
| Iconos poco profesionales (emojis) | Reemplazados por iconos Lucide SVG con colores del tema |

**Diagnóstico rápido** (consola del navegador F12):
```javascript
fetch('/api?action=sales_ranking&date_from=2026-01-01&date_to=2026-12-31')
  .then(r => r.json())
  .then(d => console.log(d))
  .catch(e => console.error(e))
```

Si devuelve `{ error: "..." }`, verificar:
1. Servidor corriendo: `python server.py`
2. Permisos del usuario en Odoo → Punto de Venta
3. Estado de órdenes POS: el código busca `state in ['paid', 'done', 'invoiced']`
4. Abrir siempre desde `http://localhost:8080/ventas.html` (no como `file://`)

---

## 🔗 Modelos de Odoo Utilizados (Referencia Completa)

| Modelo Odoo | Descripción | Módulo que lo usa |
|---|---|---|
| `product.template` | Plantilla de producto | Catálogo, Productos, Recepción |
| `product.product` | Variante de producto | Recepción, Traslado, Catálogo |
| `product.category` | Categorías de productos | Catálogo, Productos |
| `mrp.bom` | Lista de materiales (kits) | Catálogo |
| `mrp.bom.line` | Líneas de lista de materiales | Catálogo |
| `stock.location` | Ubicaciones de almacén | Recepción, Traslado |
| `stock.picking` | Albaranes/transferencias | Recepción, Traslado |
| `stock.picking.type` | Tipos de operación de almacén | Recepción, Traslado |
| `stock.move` | Movimientos de stock | Recepción, Traslado |
| `stock.quant` | Cantidades en ubicaciones | Traslado |
| `stock.return.picking` | Wizard para revertir pickings | Recepción, Traslado |
| `pos.order` | Órdenes del POS | Ventas |
| `pos.payment` | Pagos de órdenes POS | Ventas |
| `pos.order.line` | Líneas de orden POS (productos) | Ventas |
| `hr.employee` | Empleados (para fotos en ventas) | Ventas |

---

## 🎨 Tecnologías del Frontend

- **HTML5 + JavaScript vanilla** — sin frameworks pesados
- **TailwindCSS (CDN)** — clases utilitarias de estilos
- **Lucide Icons (CDN)** — iconografía
- **html2canvas (CDN)** — para exportar el ranking como PNG
- **Google Fonts / Inter** — tipografía

Los estilos mezclan clases de Tailwind con CSS personalizado dentro de `<style>` en cada HTML.

---

## 📝 Notas para el Desarrollador

1. **No hay base de datos local.** Todo viene en tiempo real de Odoo. No hay caché ni almacenamiento local de productos.

2. **El servidor no es multi-hilo.** `HTTPServer` estándar de Python procesa una petición a la vez. Para carga alta, se podría migrar a FastAPI o Flask.

3. **Las imágenes vienen en Base64 de Odoo.** Los campos `image_128` e `image_1920` de Odoo son cadenas Base64. El navegador las renderiza directamente con `data:image/png;base64,...`.

4. **Los códigos de producto son únicos y sincronizados.** El campo `default_code` siempre se sincroniza con `barcode` al crear o editar un producto.

5. **El Excel usa `openpyxl`.** Si no está instalado, el export falla con un mensaje claro. Instalar con `pip install openpyxl`.

6. **El servidor sirve archivos estáticos automáticamente.** `SimpleHTTPRequestHandler` sirve cualquier archivo `.html`, `.css`, `.js` de la carpeta del proyecto.

7. **Puerto configurable.** Se puede cambiar el puerto con variable de entorno: `PORT=9000 python server.py`.

---

*Última actualización: Abril 2026 — Dashboard Tecnigass V2*

---

## 📋 Historial de Cambios

### Abril 2026 — v2.1
- **Ventas:** Iconos KPI reemplazados de emojis a Lucide SVG (`banknote`, `smartphone`, `credit-card`)
- **Ventas PDF:** Estructura del reporte rediseñada en 4 secciones (Efectivo / Yape / Tarjeta / Total General)
- **Ventas PDF:** Eliminado `<tfoot>` para evitar repetición del total en cada página impresa
- **Ventas PDF:** Cada sección de pago se subdivide por empleado (con subtotal individual si hay más de uno)
- **Ventas PDF:** Resumen final único al pie: Efectivo + Yape + Tarjeta + Total General
- **Ventas Export:** Modal ahora identifica cajeros por `employee_id` (más confiable en POS Odoo)
- **Backend:** `handle_sales_export_data` ahora acepta `employee_id` directamente como parámetro
- **Backend:** `handle_sales_export_data` devuelve `by_payment` (agrupado por método de pago y empleado) y `totals`
- **Ventas:** Panel lateral de órdenes usa iconos SVG inline en lugar de emojis para método de pago
