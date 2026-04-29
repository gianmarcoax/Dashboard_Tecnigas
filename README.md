# 🏪 Dashboard Tecnigass V2

Panel de control web local conectado a **Odoo 18** para gestión de inventario, recepciones, traslados y ventas POS.

> 📖 **Documentación completa:** Ver [`DOCUMENTACION.md`](./DOCUMENTACION.md) para entender en detalle cómo funciona todo el sistema.

---

## 🚀 Inicio Rápido

```bash
# Instalar dependencia (solo la primera vez)
pip install openpyxl

# Iniciar servidor
python server.py

# Abrir en el navegador
http://localhost:8080
```

---

## 📁 Módulos Disponibles

| Módulo | Archivo | Descripción |
|---|---|---|
| Panel Principal | `dashboard.html` | Menú con acceso a todos los módulos |
| Catálogo | `index.html` | Ver productos con fotos, precios y stock |
| Recepción | `recepcion.html` | Recepcionar mercancía de proveedores |
| Traslado | `traslado.html` | Mover stock entre Almacén y Tienda |
| Productos | `productos.html` | Crear y editar productos en Odoo |
| Ventas | `ventas.html` | Ranking de cajeros POS |

---

## ⚙️ Configuración (`config.json`)

```json
{
  "ODOO_URL":    "https://tecnigass.pe",
  "ODOO_DB":     "db_tecnigas",
  "ODOO_USER":   "coadmin@gmail.com",
  "ODOO_APIKEY": "TU_API_KEY_AQUI"
}
```

La API Key se genera en Odoo → Configuración → Usuarios → API Keys.

---

## 🔧 Requisitos

- Python 3.x
- `openpyxl` (`pip install openpyxl`) — solo para exportar Excel

---

## ⚠️ Problema Conocido

El módulo **Ventas** (`ventas.html`) puede mostrar error de conexión. Ver sección "PROBLEMA CONOCIDO" en [`DOCUMENTACION.md`](./DOCUMENTACION.md) para diagnóstico detallado.

---

*Para una explicación completa de la arquitectura, flujos de datos y modelos de Odoo usados, consultar [`DOCUMENTACION.md`](./DOCUMENTACION.md).*
