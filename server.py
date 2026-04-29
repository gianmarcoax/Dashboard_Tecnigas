"""
Servidor local – Catálogo / Recepción Tecnigass
Uso: python server.py
Abre: http://localhost:8080
"""

import xmlrpc.client
import json
import urllib.parse
import os
import sys
import base64
import io
from http.server import HTTPServer, SimpleHTTPRequestHandler

# ── Odoo credentials (from env vars or config.json) ───────────────
_config_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json')
_config = {}

if os.path.exists(_config_file):
    with open(_config_file, 'r', encoding='utf-8') as f:
        _config = json.load(f)
else:
    print("Aviso: 'config.json' no encontrado. Intentando usar variables de entorno.")

ODOO_URL    = os.environ.get('ODOO_URL') or _config.get('ODOO_URL', 'https://tecnigass.pe')
ODOO_DB     = os.environ.get('ODOO_DB') or _config.get('ODOO_DB', 'db_tecnigas')
ODOO_USER   = os.environ.get('ODOO_USER') or _config.get('ODOO_USER', '')
ODOO_APIKEY = os.environ.get('ODOO_APIKEY') or _config.get('ODOO_APIKEY', '')

if not ODOO_USER or not ODOO_APIKEY:
    print("Error: Faltan credenciales ODOO_USER o ODOO_APIKEY. Revisa config.json o tus variables de entorno.")
    sys.exit(1)

# Plantilla Excel (opcional, solo se usa si existe localmente)
TEMPLATE_XLSX = os.path.join(os.path.dirname(os.path.abspath(__file__)), '010.xlsx')

_uid = None

def get_uid():
    global _uid
    if _uid:
        return _uid
    common = xmlrpc.client.ServerProxy(f'{ODOO_URL}/xmlrpc/2/common')
    _uid = common.authenticate(ODOO_DB, ODOO_USER, ODOO_APIKEY, {})
    return _uid

def odoo_call(model, method, args, kwargs):
    uid = get_uid()
    models = xmlrpc.client.ServerProxy(f'{ODOO_URL}/xmlrpc/2/object')
    return models.execute_kw(ODOO_DB, uid, ODOO_APIKEY, model, method, args, kwargs)


# ── Excel builder (en memoria) ────────────────────────────────
def build_excel_bytes(rows):
    """
    Genera el Excel en memoria y devuelve los bytes.
    No guarda nada en disco (compatible con Railway/cloud).
    """
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    # Crear workbook basado en la plantilla si existe localmente
    if os.path.exists(TEMPLATE_XLSX):
        wb = openpyxl.load_workbook(TEMPLATE_XLSX)
        ws = wb.active
        # Limpiar filas de datos (mantener cabecera en fila 1)
        for row_idx in range(ws.max_row, 1, -1):
            ws.delete_rows(row_idx)
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        # Cabecera
        headers = ['Cantidad a la mano', 'Nombre', 'Precio de venta', 'Referencia interna']
        header_fill = PatternFill(start_color='1E3A8A', end_color='1E3A8A', fill_type='solid')
        header_font = Font(color='FFFFFF', bold=True)
        for col_idx, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')

    # Escribir filas de datos
    thin = Side(style='thin', color='CBD5E1')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for row_idx, row in enumerate(rows, 2):
        # Columna 4: Referencia interna / barcode — PRIMERO, para que el border
        # no sobreescriba el quotePrefix al llamar ws.cell() de nuevo.
        code_val = str(row.get('default_code', '') or '').strip()
        c4 = ws.cell(row=row_idx, column=4, value=code_val)
        c4.data_type = 's'       # Forzar que sea string
        c4.number_format = '@'   # Formato texto visible
        c4.quotePrefix = True    # Previene que Excel elimine los ceros a la izquierda
        c4.border = border

        c1 = ws.cell(row=row_idx, column=1, value=row.get('tickets', 1))
        c1.border = border
        c2 = ws.cell(row=row_idx, column=2, value=row.get('name', ''))
        c2.border = border
        c3 = ws.cell(row=row_idx, column=3, value=row.get('list_price', 0))
        c3.border = border

    # Ajustar ancho de columnas
    col_widths = [20, 45, 18, 20]
    for col_idx, width in enumerate(col_widths, 1):
        ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ── HTTP Handler ──────────────────────────────────────────────
class Handler(SimpleHTTPRequestHandler):

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == '/':
            self.send_response(301)
            self.send_header('Location', '/dashboard.html')
            self.end_headers()
            return

        if parsed.path == '/api':
            params = dict(urllib.parse.parse_qsl(parsed.query))
            action = params.get('action', 'search')
            try:
                if action == 'search':
                    result = self.handle_search(params)
                elif action == 'categories':
                    result = self.handle_categories()
                elif action == 'products_by_ids':
                    result = self.handle_products_by_ids(params)
                elif action == 'kit_components':
                    result = self.handle_kit_components(params)
                elif action == 'locations':
                    result = self.handle_locations()
                elif action == 'stock_by_location':
                    result = self.handle_stock_by_location(params)
                elif action == 'history_receptions':
                    result = self.handle_history_receptions(params)
                elif action == 'history_transfers':
                    result = self.handle_history_transfers(params)
                elif action == 'picking_detail':
                    result = self.handle_picking_detail(params)
                elif action == 'next_product_code':
                    result = self.handle_next_product_code(params)
                elif action == 'sales_ranking':
                    result = self.handle_sales_ranking(params)
                elif action == 'sales_detail':
                    result = self.handle_sales_detail(params)
                elif action == 'sales_export_data':
                    result = self.handle_sales_export_data(params)
                elif action == 'attendance_status':
                    result = self.handle_attendance_status(params)
                elif action == 'attendance_live':
                    result = self.handle_attendance_live(params)
                elif action == 'attendance_week':
                    result = self.handle_attendance_week(params)
                elif action == 'stock_search':
                    result = self.handle_stock_search(params)
                else:
                    result = {'error': 'Acción no reconocida'}
            except Exception as e:
                result = {'error': str(e)}

            self._json_response(result)
            return

        # Servir archivos estáticos
        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == '/api':
            length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(length)
            try:
                data = json.loads(body.decode('utf-8'))
                action = data.get('action', '')
                if action == 'export_excel':
                    result = self.handle_export_excel(data)
                elif action == 'receive':
                    result = self.handle_receive(data)
                elif action == 'transfer':
                    result = self.handle_transfer(data)
                elif action == 'revert_picking':
                    result = self.handle_revert_picking(data)
                elif action == 'create_product':
                    result = self.handle_create_product(data)
                elif action == 'update_product':
                    result = self.handle_update_product(data)
                else:
                    result = {'error': 'Acción POST no reconocida'}
            except Exception as e:
                result = {'error': str(e)}

            self._json_response(result)
            return

        self.send_response(405)
        self.end_headers()

    def _json_response(self, result):
        # Añadir cabeceras CORS por si acaso
        body = json.dumps(result, ensure_ascii=False).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(body)

    # ── Search products ──────────────────────────────────────
    def handle_search(self, params):
        q     = params.get('q', '').strip()
        categ = int(params.get('categ', 0) or 0)

        domain = [['active', '=', True], ['sale_ok', '=', True]]
        if q:
            domain += ['|', ['name', 'ilike', q], ['default_code', 'ilike', q]]
        if categ:
            domain.append(['categ_id', 'child_of', categ])

        products = odoo_call('product.template', 'search_read', [domain], {
            'fields': ['id', 'name', 'default_code', 'barcode', 'categ_id',
                       'list_price', 'standard_price', 'qty_available',
                       'uom_id', 'image_128'],
            'limit': 120,
            'order': 'default_code asc',
        })

        # Marcar cuáles son kits (tienen mrp.bom tipo phantom)
        if products:
            tmpl_ids = [p['id'] for p in products]
            try:
                boms = odoo_call('mrp.bom', 'search_read',
                    [[['product_tmpl_id', 'in', tmpl_ids], ['type', '=', 'phantom']]],
                    {'fields': ['product_tmpl_id']})
                kit_ids = {b['product_tmpl_id'][0] for b in boms}
            except Exception:
                kit_ids = set()

            for p in products:
                p['is_kit'] = p['id'] in kit_ids

        return {'products': products or []}

    # ── Categories ────────────────────────────────────────────
    def handle_categories(self):
        cats = odoo_call('product.category', 'search_read', [[]], {
            'fields': ['id', 'name', 'complete_name'],
            'order': 'complete_name asc',
        })
        return {'categories': cats or []}

    # ── Full product data by IDs ───────────────────────────────
    def handle_products_by_ids(self, params):
        raw_ids = params.get('ids', '')
        try:
            ids = [int(i) for i in raw_ids.split(',') if i.strip()]
        except ValueError:
            return {'error': 'IDs inválidos'}

        if not ids:
            return {'products': []}

        products = odoo_call('product.template', 'search_read',
            [[['id', 'in', ids]]],
            {
                'fields': ['id', 'name', 'default_code', 'barcode',
                           'list_price', 'standard_price', 'categ_id',
                           'uom_id', 'image_1920'],
                'order': 'categ_id asc, default_code asc',
            })
        return {'products': products or []}

    # ── Kit components ────────────────────────────────────────
    def handle_kit_components(self, params):
        """
        Devuelve los componentes de un kit (mrp.bom tipo phantom)
        para un product.template dado.
        """
        tmpl_id = int(params.get('id', 0) or 0)
        if not tmpl_id:
            return {'error': 'Falta el parámetro id'}

        # Buscar la BoM de tipo phantom para este template
        boms = odoo_call('mrp.bom', 'search_read',
            [[['product_tmpl_id', '=', tmpl_id], ['type', '=', 'phantom']]],
            {'fields': ['id', 'product_tmpl_id', 'bom_line_ids'], 'limit': 1})

        if not boms:
            return {'components': [], 'is_kit': False}

        bom = boms[0]
        line_ids = bom.get('bom_line_ids', [])

        if not line_ids:
            return {'components': [], 'is_kit': True}

        # Obtener detalle de cada línea
        lines = odoo_call('mrp.bom.line', 'search_read',
            [[['id', 'in', line_ids]]],
            {'fields': ['product_id', 'product_qty', 'product_uom_id']})

        # Enriquecer con imagen y datos del producto
        product_ids = [l['product_id'][0] for l in lines if l.get('product_id')]
        products_map = {}
        if product_ids:
            prods = odoo_call('product.product', 'search_read',
                [[['id', 'in', product_ids]]],
                {'fields': ['id', 'name', 'default_code', 'list_price',
                            'standard_price', 'image_128']})
            products_map = {p['id']: p for p in prods}

        components = []
        for line in lines:
            if not line.get('product_id'):
                continue
            pid = line['product_id'][0]
            prod = products_map.get(pid, {})
            components.append({
                'product_id': pid,
                'name': prod.get('name', line['product_id'][1]),
                'default_code': prod.get('default_code', ''),
                'list_price': prod.get('list_price', 0),
                'standard_price': prod.get('standard_price', 0),
                'image_128': prod.get('image_128', False),
                'qty_bom': line.get('product_qty', 1),
                'uom': line.get('product_uom_id', [None, ''])[1] if line.get('product_uom_id') else '',
            })

        return {'components': components, 'is_kit': True, 'bom_id': bom['id']}

    # ── Locations ─────────────────────────────────────────────
    def handle_locations(self):
        """
        Devuelve ubicaciones de stock relevantes para la recepción.
        Prioriza PUN/ALMACEN y PUN/TIENDA.
        """
        locs = odoo_call('stock.location', 'search_read',
            [[['usage', '=', 'internal'], ['active', '=', True]]],
            {
                'fields': ['id', 'name', 'complete_name'],
            })

        # Poner primero las ubicaciones de PUNO si existen
        priority = ['ALMACEN', 'TIENDA']
        def sort_key(loc):
            cn = loc.get('complete_name', '').upper()
            for i, kw in enumerate(priority):
                if kw in cn:
                    return (0, i, cn)
            return (1, 0, cn)

        locs_sorted = sorted(locs or [], key=sort_key)
        return {'locations': locs_sorted}

    # ── Export Excel ──────────────────────────────────────────
    def handle_export_excel(self, data):
        """
        Recibe: { action, rows: [{name, default_code, list_price, tickets}, ...] }
        Genera el Excel en memoria y lo devuelve como base64 para que
        el navegador lo descargue directamente (sin guardar en disco).
        """
        rows = data.get('rows', [])
        if not rows:
            return {'error': 'No hay productos para exportar'}

        try:
            xlsx_bytes = build_excel_bytes(rows)
            b64 = base64.b64encode(xlsx_bytes).decode('utf-8')
            return {
                'ok': True,
                'filename': '010.xlsx',
                'data': b64,
                'count': len(rows),
            }
        except ImportError:
            return {'error': 'Falta openpyxl. Instala con: pip install openpyxl'}
        except Exception as e:
            return {'error': str(e)}

    # ── History: recepciones desde Odoo ──────────────────────────
    def handle_history_receptions(self, params):
        """
        Devuelve los stock.picking de tipo incoming (recepciones).
        GET /api?action=history_receptions&limit=50&state=done
        """
        limit  = int(params.get('limit', 60) or 60)
        state  = params.get('state', '')   # '', 'done', 'confirmed', 'draft'

        domain = [['picking_type_code', '=', 'incoming']]
        if state:
            domain.append(['state', '=', state])

        pickings = odoo_call('stock.picking', 'search_read', [domain], {
            'fields': ['id', 'name', 'date_done', 'date', 'state',
                       'origin', 'partner_id', 'move_ids_without_package'],
            'order':  'date desc',
            'limit':  limit,
        })

        # Contar líneas de cada picking
        for p in (pickings or []):
            p['line_count'] = len(p.get('move_ids_without_package', []))

        return {'pickings': pickings or []}

    # ── History: traslados desde Odoo ────────────────────────────
    def handle_history_transfers(self, params):
        """
        Devuelve los stock.picking de tipo internal (traslados internos).
        GET /api?action=history_transfers&limit=50&state=done
        """
        limit  = int(params.get('limit', 60) or 60)
        state  = params.get('state', '')

        domain = [['picking_type_code', '=', 'internal']]
        if state:
            domain.append(['state', '=', state])

        pickings = odoo_call('stock.picking', 'search_read', [domain], {
            'fields': ['id', 'name', 'date_done', 'date', 'state',
                       'origin', 'partner_id', 'move_ids_without_package',
                       'location_id', 'location_dest_id'],
            'order':  'date desc',
            'limit':  limit,
        })

        for p in (pickings or []):
            p['line_count'] = len(p.get('move_ids_without_package', []))

        return {'pickings': pickings or []}

    # ── Revert picking: cancelar o devolver ──────────────────────
    def handle_revert_picking(self, data):
        """
        Cancela o revierte un picking.
        - draft/confirmed/assigned → button_cancel
        - done → crea un retorno via stock.return.picking
        POST /api  { action: revert_picking, id: <int> }
        """
        picking_id = int(data.get('id', 0) or 0)
        if not picking_id:
            return {'error': 'Falta el id del picking'}

        picks = odoo_call('stock.picking', 'read', [[picking_id]], {
            'fields': ['id', 'state', 'name']
        })
        if not picks:
            return {'error': 'Picking no encontrado'}

        state = picks[0].get('state', '')
        name  = picks[0].get('name', '')

        if state == 'done':
            # Crear retorno: wizard stock.return.picking
            try:
                ctx = odoo_call('stock.picking', 'action_open_return',
                                [[picking_id]], {})
                # Odoo 18: action_open_return devuelve una acción,
                # usamos el wizard id del context si existe.
                # Fallback: crear el wizard directamente.
            except Exception:
                ctx = None

            try:
                wiz_id = odoo_call('stock.return.picking', 'create',
                                   [{'picking_id': picking_id}], {})
                result = odoo_call('stock.return.picking', 'create_returns',
                                   [[wiz_id]], {})
                new_picking_id = None
                if isinstance(result, dict) and result.get('res_id'):
                    new_picking_id = result['res_id']
                return {
                    'ok': True,
                    'action': 'returned',
                    'name': name,
                    'new_picking_id': new_picking_id,
                }
            except Exception as e:
                return {'error': f'No se pudo crear el retorno: {e}'}
        else:
            # Cancelar (sólo si no está hecho)
            try:
                odoo_call('stock.picking', 'action_cancel', [[picking_id]], {})
                return {'ok': True, 'action': 'cancelled', 'name': name}
            except Exception as e:
                return {'error': f'No se pudo cancelar: {e}'}

    # ── Next product code: auto-código único global ───────────────
    def handle_next_product_code(self, params):
        """
        Calcula el siguiente código de producto para una categoría.
        Formato: [CAT3][SUBCAT3][CORR3]  ej: 003031001
        Verifica unicidad global en product.template.
        GET /api?action=next_product_code&categ_id=<int>&complete_name=<str>
        """
        categ_id      = int(params.get('categ_id', 0) or 0)
        complete_name = params.get('complete_name', '')

        if not categ_id or not complete_name:
            return {'error': 'Faltan parámetros categ_id y complete_name'}

        # Extraer partes del nombre "003 UTENSILIOS / 031 TAPERS"
        # o "003 UTENSILIOS" si es categoría raíz
        import re
        parts = [p.strip() for p in complete_name.split('/')]
        def extract_num(s):
            m = re.match(r'^(\d+)', s.strip())
            return m.group(1).zfill(3) if m else '000'

        if len(parts) >= 2:
            cat_num    = extract_num(parts[-2])
            subcat_num = extract_num(parts[-1])
        else:
            cat_num    = extract_num(parts[0])
            subcat_num = '000'

        prefix = cat_num + subcat_num  # ej: "003031"

        # Buscar todos los códigos que empiecen con ese prefijo en Odoo
        existing = odoo_call('product.template', 'search_read',
            [[['default_code', 'like', prefix + '%']]],
            {'fields': ['default_code']})

        max_corr = 0
        pat = re.compile(r'^' + re.escape(prefix) + r'(\d{3})$')
        for prod in (existing or []):
            code = prod.get('default_code') or ''
            m = pat.match(code)
            if m:
                n = int(m.group(1))
                if n > max_corr:
                    max_corr = n

        # Buscar el siguiente que no exista globalmente
        candidate = max_corr + 1
        all_codes = {(p.get('default_code') or '').strip()
                     for p in (existing or [])}
        while candidate <= 999:
            proposed = prefix + str(candidate).zfill(3)
            if proposed not in all_codes:
                break
            candidate += 1

        if candidate > 999:
            return {'error': 'No hay más códigos disponibles para esta categoría'}

        return {
            'code': prefix + str(candidate).zfill(3),
            'prefix': prefix,
            'next_corr': candidate,
        }

    # ── Create product ────────────────────────────────────────────
    def handle_create_product(self, data):
        """
        Crea un product.template en Odoo con los valores recibidos.
        POST { action, name, default_code, categ_id, list_price, image_base64? }
        """
        name         = (data.get('name') or '').strip()
        default_code = (data.get('default_code') or '').strip()
        categ_id     = int(data.get('categ_id', 0) or 0)
        list_price   = float(data.get('list_price', 0) or 0)
        image_b64    = data.get('image_base64') or None

        if not name:
            return {'error': 'El nombre del producto es requerido'}
        if not default_code:
            return {'error': 'La referencia/código es requerida'}
        if not categ_id:
            return {'error': 'La categoría es requerida'}

        # Verificar unicidad global del código
        dupes = odoo_call('product.template', 'search_read',
            [[['default_code', '=', default_code]]],
            {'fields': ['id', 'name'], 'limit': 1})
        if dupes:
            return {'error': f"El código '{default_code}' ya existe: {dupes[0].get('name','')}"}

        # Verificar unicidad del barcode
        dupes_bc = odoo_call('product.template', 'search_read',
            [[['barcode', '=', default_code]]],
            {'fields': ['id', 'name'], 'limit': 1})
        if dupes_bc:
            return {'error': f"El código de barras '{default_code}' ya existe: {dupes_bc[0].get('name','')}"}

        vals = {
            'name':          name,
            'default_code':  default_code,
            'barcode':       default_code,
            'categ_id':      categ_id,
            'list_price':    list_price,
            'type':          'product',   # Bienes (storable)
            'tracking':      'none',
            'sale_ok':       True,
            'purchase_ok':   True,
            'available_in_pos': True,
        }
        if image_b64:
            vals['image_1920'] = image_b64

        try:
            new_id = odoo_call('product.template', 'create', [vals], {})
            return {'ok': True, 'id': new_id, 'name': name, 'code': default_code}
        except Exception as e:
            return {'error': str(e)}

    # ── Update product ────────────────────────────────────────────
    def handle_update_product(self, data):
        """
        Actualiza campos de un product.template existente.
        POST { action, id, name?, list_price?, categ_id?, image_base64? }
        Referencia y barcode siempre se sincronizan entre sí.
        """
        tmpl_id = int(data.get('id', 0) or 0)
        if not tmpl_id:
            return {'error': 'Falta el id del producto'}

        vals = {}
        if 'name'        in data: vals['name']        = data['name']
        if 'list_price'  in data: vals['list_price']  = float(data['list_price'])
        if 'categ_id'    in data: vals['categ_id']    = int(data['categ_id'])
        if 'image_base64' in data and data['image_base64']:
            vals['image_1920'] = data['image_base64']

        if 'default_code' in data:
            new_code = (data['default_code'] or '').strip()
            if new_code:
                # Verificar unicidad excluyendo el propio producto
                dupes = odoo_call('product.template', 'search_read',
                    [[['default_code', '=', new_code],
                      ['id', '!=', tmpl_id]]],
                    {'fields': ['id'], 'limit': 1})
                if dupes:
                    return {'error': f"El código '{new_code}' ya está en uso por otro producto"}
                vals['default_code'] = new_code
                vals['barcode']      = new_code  # siempre sincronizados

        if not vals:
            return {'ok': True, 'message': 'Sin cambios'}

        try:
            odoo_call('product.template', 'write', [[tmpl_id], vals], {})
            return {'ok': True, 'id': tmpl_id}
        except Exception as e:
            return {'error': str(e)}

    # ── Picking detail: líneas de movimiento ──────────────────────
    def handle_picking_detail(self, params):
        """
        Devuelve el detalle completo de un stock.picking: cabecera + líneas.
        GET /api?action=picking_detail&id=<picking_id>
        """
        picking_id = int(params.get('id', 0) or 0)
        if not picking_id:
            return {'error': 'Falta el parámetro id'}

        # Cabecera del picking
        picks = odoo_call('stock.picking', 'read', [[picking_id]], {
            'fields': ['id', 'name', 'date_done', 'date', 'state',
                       'origin', 'partner_id', 'location_dest_id',
                       'move_ids_without_package']
        })
        if not picks:
            return {'error': 'Recepción no encontrada'}
        pick = picks[0]

        move_ids = pick.get('move_ids_without_package', [])
        lines = []
        if move_ids:
            moves = odoo_call('stock.move', 'read', [move_ids], {
                'fields': ['id', 'name', 'product_id', 'product_uom_qty',
                           'quantity', 'product_uom', 'state']
            })
            # Enriquecer con default_code y list_price del template
            tmpl_ids = []
            prod_tmpl_map = {}  # product.product id → template id
            for m in moves:
                if m.get('product_id'):
                    pp_id = m['product_id'][0]
                    tmpl_ids.append(pp_id)

            if tmpl_ids:
                variants = odoo_call('product.product', 'search_read',
                    [[['id', 'in', tmpl_ids]]],
                    {'fields': ['id', 'product_tmpl_id', 'default_code', 'list_price']})
                prod_tmpl_map = {v['id']: v for v in variants}

            for m in moves:
                pp_id = m['product_id'][0] if m.get('product_id') else None
                vdata = prod_tmpl_map.get(pp_id, {})
                lines.append({
                    'move_id':      m['id'],
                    'product_id':   pp_id,
                    'name':         m.get('name', ''),
                    'default_code': vdata.get('default_code', ''),
                    'list_price':   vdata.get('list_price', 0),
                    'qty_done':     m.get('quantity', 0),
                    'qty_ordered':  m.get('product_uom_qty', 0),
                    'uom':          m['product_uom'][1] if m.get('product_uom') else '',
                    'tickets':      int(m.get('quantity', 1)) or 1,
                })

        return {'picking': pick, 'lines': lines}

    # ── Sales Ranking: ranking de cajeros por ventas POS ────────────
    def handle_sales_ranking(self, params):
        """
        Devuelve el ranking de cajeros (employee_id) por ventas POS.
        GET /api?action=sales_ranking&date_from=YYYY-MM-DD&date_to=YYYY-MM-DD
        """
        date_from = params.get('date_from', '')
        date_to   = params.get('date_to',   '')

        # Dominio base: solo órdenes pagadas
        domain = [['state', 'in', ['paid', 'done', 'invoiced']]]
        if date_from:
            domain.append(['date_order', '>=', date_from + ' 00:00:00'])
        if date_to:
            domain.append(['date_order', '<=', date_to   + ' 23:59:59'])

        orders = odoo_call('pos.order', 'search_read', [domain], {
            'fields': ['id', 'name', 'amount_total', 'date_order',
                       'employee_id', 'user_id'],
            'order':  'date_order desc',
            'limit':  5000,
        })

        if not orders:
            return {
                'ranking': [],
                'total_global': 0,
                'order_count': 0,
                'seller_count': 0,
            }

        # Agrupar por employee_id (cajero). Si no tiene, usar user_id como fallback.
        # key -> {name, user_id, employee_id, total, orders, last_sale, photo, order_ids}
        groups = {}
        order_id_to_key = {}
        for o in orders:
            emp   = o.get('employee_id')  # [id, name] o False
            usr   = o.get('user_id')       # [id, name]
            if emp and emp[0]:
                key   = ('emp', emp[0])
                name  = emp[1]
                uid   = usr[0] if usr else None
                eid   = emp[0]
            elif usr and usr[0]:
                key   = ('usr', usr[0])
                name  = usr[1]
                uid   = usr[0]
                eid   = None
            else:
                key   = ('none', 0)
                name  = 'Sin asignar'
                uid   = None
                eid   = None

            if key not in groups:
                groups[key] = {
                    'name': name, 'user_id': uid, 'employee_id': eid,
                    'total': 0.0, 'orders': 0, 'last_sale': None, 'photo': None,
                    'pay_efectivo': 0.0, 'pay_yape': 0.0, 'pay_tarjeta': 0.0,
                    'order_ids': [],
                }
            g = groups[key]
            g['total']  += float(o.get('amount_total', 0) or 0)
            g['orders'] += 1
            g['order_ids'].append(o['id'])
            order_id_to_key[o['id']] = key
            ds = o.get('date_order')
            if ds and (not g['last_sale'] or ds > g['last_sale']):
                g['last_sale'] = ds

        # Obtener medios de pago desde pos.payment
        all_order_ids = [o['id'] for o in orders]
        try:
            payments = odoo_call('pos.payment', 'search_read',
                [[['pos_order_id', 'in', all_order_ids]]],
                {'fields': ['pos_order_id', 'amount', 'payment_method_id'], 'limit': 50000})
            for pmt in (payments or []):
                oid = pmt.get('pos_order_id')
                oid = oid[0] if isinstance(oid, (list, tuple)) else oid
                key = order_id_to_key.get(oid)
                if not key:
                    continue
                g = groups[key]
                method_name = ''
                if pmt.get('payment_method_id'):
                    pm = pmt['payment_method_id']
                    method_name = (pm[1] if isinstance(pm, (list, tuple)) else str(pm)).lower()
                amt = float(pmt.get('amount', 0) or 0)
                if 'yape' in method_name or 'plin' in method_name:
                    g['pay_yape'] += amt
                elif 'tarjeta' in method_name or 'visa' in method_name or 'master' in method_name or 'card' in method_name:
                    g['pay_tarjeta'] += amt
                else:
                    g['pay_efectivo'] += amt
        except Exception as ex:
            print(f'  [RANKING] Warning al obtener pagos: {ex}')

        # Obtener fotos de hr.employee
        emp_ids = [g['employee_id'] for g in groups.values() if g['employee_id']]
        if emp_ids:
            try:
                emps = odoo_call('hr.employee', 'search_read',
                    [[['id', 'in', emp_ids]]],
                    {'fields': ['id', 'image_128']})
                emp_photos = {e['id']: e.get('image_128') or None for e in emps}
                for g in groups.values():
                    if g['employee_id']:
                        g['photo'] = emp_photos.get(g['employee_id'])
            except Exception:
                pass

        # Construir ranking ordenado por total desc
        ranking = sorted(groups.values(), key=lambda x: x['total'], reverse=True)
        total_global = sum(g['total'] for g in ranking)

        result = []
        for i, g in enumerate(ranking):
            pct = round(g['total'] / total_global * 100, 1) if total_global else 0
            result.append({
                'rank':         i + 1,
                'name':         g['name'],
                'user_id':      g['user_id'],
                'employee_id':  g['employee_id'],
                'total':        round(g['total'], 2),
                'orders':       g['orders'],
                'average':      round(g['total'] / g['orders'], 2) if g['orders'] else 0,
                'last_sale':    g['last_sale'],
                'pct':          pct,
                'photo':        g['photo'],
                'pay_efectivo': round(g['pay_efectivo'], 2),
                'pay_yape':     round(g['pay_yape'], 2),
                'pay_tarjeta':  round(g['pay_tarjeta'], 2),
            })

        return {
            'ranking':      result,
            'total_global': round(total_global, 2),
            'order_count':  len(orders),
            'seller_count': len(result),
        }

    # ── Sales Detail: órdenes de un cajero ───────────────────────
    def handle_sales_detail(self, params):
        """
        Devuelve las órdenes POS de un cajero en el período.
        Prioridad de búsqueda:
          1. employee_id directo (enviado desde ventas.html cuando se conoce)
          2. user_id  → busca el hr.employee vinculado → filtra por employee_id
          3. __none__ → órdenes sin cajero asignado

        GET /api?action=sales_detail&employee_id=<int>&date_from=...&date_to=...
        GET /api?action=sales_detail&user_id=<id|__none__>&date_from=...&date_to=...
        """
        raw_eid   = params.get('employee_id', '')
        raw_uid   = params.get('user_id', '__none__')
        date_from = params.get('date_from', '')
        date_to   = params.get('date_to',   '')

        domain = [['state', 'in', ['paid', 'done', 'invoiced']]]
        if date_from:
            domain.append(['date_order', '>=', date_from + ' 00:00:00'])
        if date_to:
            domain.append(['date_order', '<=', date_to   + ' 23:59:59'])

        # Ruta 1: employee_id directo (la más confiable)
        if raw_eid:
            domain.append(['employee_id', '=', int(raw_eid)])

        # Ruta 2: user_id → buscar empleado vinculado
        elif raw_uid == '__none__':
            domain.append(['employee_id', '=', False])
            domain.append(['user_id',     '=', False])
        else:
            uid = int(raw_uid)
            try:
                emps = odoo_call('hr.employee', 'search_read',
                    [[['user_id', '=', uid]]],
                    {'fields': ['id'], 'limit': 1})
                if emps:
                    domain.append(['employee_id', '=', emps[0]['id']])
                else:
                    domain.append(['user_id', '=', uid])
            except Exception:
                domain.append(['user_id', '=', uid])

        orders = odoo_call('pos.order', 'search_read', [domain], {
            'fields': ['id', 'name', 'amount_total', 'date_order'],
            'order':  'date_order desc',
            'limit':  300,
        })

        if not orders:
            return {'orders': []}

        # Enriquecer con el método de pago de cada orden
        order_ids = [o['id'] for o in orders]
        payment_map = {}  # order_id -> method name
        try:
            payments = odoo_call('pos.payment', 'search_read',
                [[['pos_order_id', 'in', order_ids]]],
                {'fields': ['pos_order_id', 'payment_method_id'], 'limit': 10000})
            for pmt in (payments or []):
                oid = pmt.get('pos_order_id')
                oid = oid[0] if isinstance(oid, (list, tuple)) else oid
                if oid not in payment_map and pmt.get('payment_method_id'):
                    pm = pmt['payment_method_id']
                    payment_map[oid] = pm[1] if isinstance(pm, (list, tuple)) else str(pm)
        except Exception as ex:
            print(f'  [DETAIL] Warning al obtener pagos: {ex}')

        for o in orders:
            o['payment_method_name'] = payment_map.get(o['id'], 'Efectivo')

        return {'orders': orders}


    # ── Sales Export Data: productos vendidos para PDF ─────────────
    def handle_sales_export_data(self, params):
        """
        Devuelve el detalle de productos vendidos (pos.order.line) para el PDF,
        agrupados por medio de pago y por empleado.
        GET /api?action=sales_export_data&employee_id=<id>&date_from=...&date_to=...
        GET /api?action=sales_export_data&user_id=<id|all>&date_from=...&date_to=...
        """
        raw_uid    = params.get('user_id', 'all')
        raw_emp_id = params.get('employee_id', '')
        date_from  = params.get('date_from', '')
        date_to    = params.get('date_to',   '')

        # 1. Buscar ordenes del periodo (y del cajero si se especifico)
        domain = [['state', 'in', ['paid', 'done', 'invoiced']]]
        if date_from:
            domain.append(['date_order', '>=', date_from + ' 00:00:00'])
        if date_to:
            domain.append(['date_order', '<=', date_to   + ' 23:59:59'])

        single_seller = bool(raw_emp_id) or (raw_uid != 'all')
        seller_name   = 'Todo el equipo'

        if raw_emp_id:
            # Ruta directa: employee_id (mas confiable en POS Odoo)
            emp_id = int(raw_emp_id)
            domain.append(['employee_id', '=', emp_id])
            try:
                emps = odoo_call('hr.employee', 'read', [[emp_id]], {'fields': ['name']})
                seller_name = emps[0]['name'] if emps else 'Empleado'
            except Exception:
                seller_name = 'Empleado'
        elif raw_uid != 'all':
            uid = int(raw_uid)
            try:
                emps = odoo_call('hr.employee', 'search_read',
                    [[['user_id', '=', uid]]],
                    {'fields': ['id', 'name'], 'limit': 1})
                if emps:
                    seller_name = emps[0]['name']
                    domain.append(['employee_id', '=', emps[0]['id']])
                else:
                    domain.append(['user_id', '=', uid])
            except Exception:
                domain.append(['user_id', '=', uid])

        orders = odoo_call('pos.order', 'search_read', [domain], {
            'fields': ['id', 'amount_total', 'employee_id', 'user_id', 'lines'],
            'limit':  5000,
        })

        if not orders:
            return {
                'products': [], 'total_orders': 0, 'total_amount': 0,
                'by_payment': {'efectivo': [], 'yape': [], 'tarjeta': []},
                'totals': {'efectivo': 0, 'yape': 0, 'tarjeta': 0, 'grand_total': 0},
                'seller_name': seller_name,
            }

        order_ids    = [o['id'] for o in orders]
        total_amount = sum(float(o.get('amount_total', 0) or 0) for o in orders)

        # 2. Obtener medios de pago por orden
        pay_method_map = {}  # order_id -> 'efectivo'|'yape'|'tarjeta'
        try:
            payments = odoo_call('pos.payment', 'search_read',
                [[['pos_order_id', 'in', order_ids]]],
                {'fields': ['pos_order_id', 'payment_method_id'], 'limit': 50000})
            for pmt in (payments or []):
                oid = pmt.get('pos_order_id')
                oid = oid[0] if isinstance(oid, (list, tuple)) else oid
                if oid in pay_method_map:
                    continue
                method_name = ''
                if pmt.get('payment_method_id'):
                    pm = pmt['payment_method_id']
                    method_name = (pm[1] if isinstance(pm, (list, tuple)) else str(pm)).lower()
                if 'yape' in method_name or 'plin' in method_name:
                    pay_method_map[oid] = 'yape'
                elif 'tarjeta' in method_name or 'visa' in method_name or 'master' in method_name or 'card' in method_name:
                    pay_method_map[oid] = 'tarjeta'
                else:
                    pay_method_map[oid] = 'efectivo'
        except Exception as ex:
            print(f'  [EXPORT] Warning pagos: {ex}')
            for oid in order_ids:
                pay_method_map[oid] = 'efectivo'

        # 3. Obtener empleado por orden (para el caso consolidado)
        order_emp_map = {}
        for o in orders:
            emp = o.get('employee_id')
            usr = o.get('user_id')
            if emp and emp[0]:
                order_emp_map[o['id']] = emp[1]
            elif usr and usr[0]:
                order_emp_map[o['id']] = usr[1]
            else:
                order_emp_map[o['id']] = 'Sin asignar'

        if single_seller:
            for oid in order_ids:
                order_emp_map[oid] = seller_name

        # 4. Obtener lineas de esas ordenes
        lines = odoo_call('pos.order.line', 'search_read',
            [[['order_id', 'in', order_ids]]],
            {
                'fields': ['order_id', 'product_id', 'qty', 'price_subtotal_incl'],
                'limit':  50000,
            })

        # 5. Estructuras de agrupacion
        PAY_METHODS = ['efectivo', 'yape', 'tarjeta']
        by_payment = {pm: {} for pm in PAY_METHODS}  # {pm: {emp_name: {pid: {name,qty,total}}}}
        global_prod_agg = {}

        for ln in (lines or []):
            pid_data = ln.get('product_id')
            if not pid_data:
                continue
            pid, pname = pid_data[0], pid_data[1]

            oid = ln.get('order_id')
            oid = oid[0] if isinstance(oid, (list, tuple)) else oid

            pay_method = pay_method_map.get(oid, 'efectivo')
            emp_name   = order_emp_map.get(oid, 'Sin asignar')

            qty   = float(ln.get('qty', 0) or 0)
            total = float(ln.get('price_subtotal_incl', 0) or 0)

            emp_group = by_payment[pay_method]
            if emp_name not in emp_group:
                emp_group[emp_name] = {}
            prod_group = emp_group[emp_name]
            if pid not in prod_group:
                prod_group[pid] = {'name': pname, 'qty': 0.0, 'total': 0.0}
            prod_group[pid]['qty']   += qty
            prod_group[pid]['total'] += total

            if pid not in global_prod_agg:
                global_prod_agg[pid] = {'name': pname, 'qty': 0.0, 'total': 0.0}
            global_prod_agg[pid]['qty']   += qty
            global_prod_agg[pid]['total'] += total

        # 6. Convertir al formato de salida
        def build_seller_list(emp_group):
            result = []
            for emp_name, prod_dict in sorted(emp_group.items()):
                products = sorted(
                    [{'name': v['name'], 'qty': round(v['qty'], 2), 'total': round(v['total'], 2)}
                     for v in prod_dict.values()],
                    key=lambda x: x['total'], reverse=True
                )
                subtotal = round(sum(p['total'] for p in products), 2)
                result.append({'employee_name': emp_name, 'products': products, 'subtotal': subtotal})
            return result

        by_payment_out = {pm: build_seller_list(by_payment[pm]) for pm in PAY_METHODS}
        totals = {pm: round(sum(s['subtotal'] for s in by_payment_out[pm]), 2) for pm in PAY_METHODS}
        totals['grand_total'] = round(sum(totals[pm] for pm in PAY_METHODS), 2)

        global_products = sorted(
            [{'name': v['name'], 'qty': round(v['qty'], 2), 'total': round(v['total'], 2)}
             for v in global_prod_agg.values()],
            key=lambda x: x['total'], reverse=True
        )

        return {
            'products':     global_products,
            'total_orders': len(orders),
            'total_amount': round(total_amount, 2),
            'by_payment':   by_payment_out,
            'totals':       totals,
            'seller_name':  seller_name,
        }

    def handle_stock_by_location(self, params):
        """
        Devuelve stock (qty_available) de una lista de product.template IDs
        en una ubicación dada.
        GET /api?action=stock_by_location&loc_id=8&tmpl_ids=1,2,3
        """
        loc_id = int(params.get('loc_id', 0) or 0)
        raw_ids = params.get('tmpl_ids', '')
        try:
            tmpl_ids = [int(i) for i in raw_ids.split(',') if i.strip()]
        except ValueError:
            return {'error': 'IDs inválidos'}

        if not loc_id or not tmpl_ids:
            return {'stock': {}}

        # Buscar product.product IDs de esos templates
        prods = odoo_call('product.product', 'search_read',
            [[['product_tmpl_id', 'in', tmpl_ids]]],
            {'fields': ['id', 'product_tmpl_id']})
        prod_to_tmpl = {p['id']: p['product_tmpl_id'][0] for p in prods}
        prod_ids = list(prod_to_tmpl.keys())

        if not prod_ids:
            return {'stock': {}}

        quants = odoo_call('stock.quant', 'search_read',
            [[['location_id', 'child_of', loc_id],
              ['product_id', 'in', prod_ids]]],
            {'fields': ['product_id', 'quantity', 'reserved_quantity']})

        stock = {}  # tmpl_id -> qty disponible
        for q in quants:
            prod_id = q['product_id'][0]
            tmpl_id = prod_to_tmpl.get(prod_id)
            if tmpl_id:
                available = q.get('quantity', 0) - q.get('reserved_quantity', 0)
                stock[tmpl_id] = stock.get(tmpl_id, 0) + available

        return {'stock': stock}

    # ── Stock Search: búsqueda con similitud ─────────────────────
    def handle_stock_search(self, params):
        """
        Busca productos con algoritmo de similitud y devuelve su stock
        en Tienda y Almacen (usando child_of para sub-ubicaciones).
        GET /api?action=stock_search&q=TEXTO&categ=ID&limit=40
        Técnicas de búsqueda aplicadas:
          1. Coincidencia exacta de código (default_code)
          2. Prefijo de código
          3. Búsqueda por tokens (todas las palabras deben aparecer)
          4. Similitud por n-gramas de 2 caracteres (bigrams)
        """
        import unicodedata, re

        q      = params.get('q', '').strip()
        categ  = params.get('categ', '').strip()
        limit  = min(int(params.get('limit', 40) or 40), 100)

        def normalize(s):
            s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
            return re.sub(r'[^a-z0-9 ]', ' ', s)

        def bigrams(s):
            s = normalize(s)
            s = re.sub(r'\s+', ' ', s).strip()
            return set(s[i:i+2] for i in range(len(s)-1))

        def similarity(a, b):
            bg_a, bg_b = bigrams(a), bigrams(b)
            if not bg_a or not bg_b:
                return 0.0
            return len(bg_a & bg_b) / max(len(bg_a | bg_b), 1)

        # 1. Construir dominio Odoo (filtro básico por categoría si aplica)
        domain = [['sale_ok', '=', True]]
        if categ:
            try:
                domain.append(['categ_id', 'child_of', int(categ)])
            except ValueError:
                pass

        # Búsqueda en Odoo: traer candidatos (max 2000 para luego rankear)
        if q:
            q_norm = normalize(q)
            tokens = q_norm.split()
            # Domain OR: código o nombre contiene algún token
            if len(tokens) == 1:
                domain_q = [
                    '|',
                    ['default_code', 'ilike', q],
                    ['name', 'ilike', q]
                ]
            else:
                # Para multi-token, buscamos todos en nombre
                domain_q = ['|', ['default_code', 'ilike', q], ['name', 'ilike', tokens[0]]]
                for t in tokens[1:]:
                    domain_q = ['|'] + domain_q + [['name', 'ilike', t]]
            full_domain = domain + domain_q
        else:
            full_domain = domain

        try:
            raw = odoo_call('product.template', 'search_read',
                [full_domain],
                {'fields': ['id', 'name', 'default_code', 'categ_id',
                            'list_price', 'image_128', 'type'],
                 'limit': 2000})
        except Exception as e:
            return {'error': str(e)}

        if not raw:
            return {'products': [], 'stock_alm': {}, 'stock_tie': {}}

        # 2. Rankear con similitud si hay query
        if q:
            q_norm = normalize(q)
            tokens = q_norm.split()

            def score(p):
                code = normalize(p.get('default_code') or '')
                name = normalize(p.get('name') or '')
                combined = code + ' ' + name

                # Exacto código → top priority
                if code == q_norm: return 1.0
                # Prefijo código
                if code.startswith(q_norm): return 0.95
                # Todos los tokens en nombre/código
                if all(t in combined for t in tokens): return 0.85
                # Similitud bigrams
                sim_code = similarity(q, p.get('default_code') or '')
                sim_name = similarity(q, p.get('name') or '')
                return max(sim_code, sim_name) * 0.8

            scored = [(score(p), p) for p in raw]
            scored.sort(key=lambda x: -x[0])
            # Filtrar score mínimo solo si hay muchos resultados
            if len(scored) > limit:
                scored = [(s, p) for s, p in scored if s > 0.1]
            products = [p for _, p in scored[:limit]]
        else:
            products = raw[:limit]

        if not products:
            return {'products': [], 'stock_alm': {}, 'stock_tie': {}}

        # 3. Obtener stock real (child_of) en Tienda y Almacén
        tmpl_ids = [p['id'] for p in products]
        prod_rows = odoo_call('product.product', 'search_read',
            [[['product_tmpl_id', 'in', tmpl_ids]]],
            {'fields': ['id', 'product_tmpl_id']})
        prod_to_tmpl = {r['id']: r['product_tmpl_id'][0] for r in prod_rows}
        prod_ids = list(prod_to_tmpl.keys())

        # Obtener IDs de ubicaciones Tienda y Almacen
        loc_names = odoo_call('stock.location', 'search_read',
            [[['usage', '=', 'internal'], ['active', '=', True]]],
            {'fields': ['id', 'complete_name'], 'limit': 100})
        loc_alm_id = loc_tie_id = None
        for ln in loc_names:
            cn = (ln.get('complete_name') or '').upper()
            if 'ALMAC' in cn and loc_alm_id is None:
                loc_alm_id = ln['id']
            if 'TIENDA' in cn and loc_tie_id is None:
                loc_tie_id = ln['id']

        def get_stock(loc_id):
            if not loc_id or not prod_ids:
                return {}
            try:
                qs = odoo_call('stock.quant', 'search_read',
                    [[['location_id', 'child_of', loc_id],
                      ['product_id', 'in', prod_ids]]],
                    {'fields': ['product_id', 'quantity', 'reserved_quantity']})
            except Exception:
                return {}
            result = {}
            for q in (qs or []):
                pid = q['product_id'][0]
                tid = prod_to_tmpl.get(pid)
                if tid:
                    avail = (q.get('quantity') or 0) - (q.get('reserved_quantity') or 0)
                    result[tid] = result.get(tid, 0) + avail
            return result

        stock_alm = get_stock(loc_alm_id)
        stock_tie = get_stock(loc_tie_id)

        return {
            'products':  products,
            'stock_alm': stock_alm,
            'stock_tie': stock_tie,
        }


    def handle_receive(self, data):
        """
        Crea un stock.picking de tipo incoming en Odoo y lo valida.
        data: {
          action: 'receive',
          location_dest_id: <int>,   # PUN/ALMACEN o PUN/TIENDA
          rows: [{product_id: int, name: str, qty: float}, ...]
        }
        """
        rows = data.get('rows', [])
        loc_dest_id = int(data.get('location_dest_id', 0) or 0)

        if not rows:
            return {'error': 'No hay productos para recepcionar'}
        if not loc_dest_id:
            return {'error': 'Debes seleccionar un destino (almacén o tienda)'}

        # 1. Encontrar el picking type incoming que tenga ese destino (o el primero incoming del almacén)
        pts = odoo_call('stock.picking.type', 'search_read',
            [[['code', '=', 'incoming'],
              ['default_location_dest_id', '=', loc_dest_id]]],
            {'fields': ['id', 'name', 'default_location_src_id'], 'limit': 1})

        if not pts:
            # Fallback: cualquier picking type incoming
            pts = odoo_call('stock.picking.type', 'search_read',
                [[['code', '=', 'incoming']]],
                {'fields': ['id', 'name', 'default_location_src_id'], 'limit': 1})

        if not pts:
            return {'error': 'No se encontró un tipo de operación de recepción en Odoo'}

        pt = pts[0]
        picking_type_id  = pt['id']
        loc_src_id = pt['default_location_src_id'][0] if pt.get('default_location_src_id') else None

        # Ubicación origen por defecto: proveedor genérico
        if not loc_src_id:
            sup = odoo_call('stock.location', 'search',
                [[['usage', '=', 'supplier']]], {'limit': 1})
            loc_src_id = sup[0] if sup else None

        if not loc_src_id:
            return {'error': 'No se pudo determinar la ubicación de origen (proveedor)'}

        # 2. Crear el picking
        picking_vals = {
            'picking_type_id': picking_type_id,
            'location_id':     loc_src_id,
            'location_dest_id': loc_dest_id,
            'origin': 'Recepción Web',
        }
        picking_id = odoo_call('stock.picking', 'create', [picking_vals], {})

        # 3. Resolver IDs: el frontend envía product.template IDs,
        #    pero stock.move necesita product.product IDs (variante).
        tmpl_ids = list({int(r.get('product_id', 0)) for r in rows if r.get('product_id')})
        tmpl_to_variant = {}
        if tmpl_ids:
            variants = odoo_call('product.product', 'search_read',
                [[['product_tmpl_id', 'in', tmpl_ids], ['active', '=', True]]],
                {'fields': ['id', 'product_tmpl_id', 'uom_id'], 'limit': len(tmpl_ids) * 5})
            for v in variants:
                tid = v['product_tmpl_id'][0]
                if tid not in tmpl_to_variant:
                    tmpl_to_variant[tid] = (v['id'], v['uom_id'][0] if v.get('uom_id') else 1)

        # 4. Crear los movimientos de stock
        for row in rows:
            qty = float(row.get('qty', 1))
            if qty <= 0:
                continue
            tmpl_id = int(row.get('product_id', 0))
            if not tmpl_id:
                continue
            variant_info = tmpl_to_variant.get(tmpl_id)
            if not variant_info:
                print(f'  [RECV] Warning: no variante para template {tmpl_id}')
                continue
            pp_id, uom_id = variant_info
            odoo_call('stock.move', 'create', [{
                'name':             row.get('name', 'Producto'),
                'picking_id':       picking_id,
                'product_id':       pp_id,
                'product_uom_qty':  qty,
                'product_uom':      uom_id,
                'location_id':      loc_src_id,
                'location_dest_id': loc_dest_id,
            }], {})

        # 4. Confirmar y validar la recepción
        odoo_call('stock.picking', 'action_confirm', [[picking_id]], {})
        # Asignar cantidades disponibles
        odoo_call('stock.picking', 'action_assign', [[picking_id]], {})
        # Validar (marcar como Hecho)
        try:
            odoo_call('stock.picking', 'button_validate', [[picking_id]], {})
            state = 'done'
        except Exception as e:
            state = 'confirmed'
            print(f'  [RECV] Validación automática no completada: {e}')

        # Obtener el nombre del picking creado
        pick_data = odoo_call('stock.picking', 'read', [[picking_id]], {'fields': ['name', 'state']})
        pick_name = pick_data[0]['name'] if pick_data else str(picking_id)

        return {
            'ok': True,
            'picking_id': picking_id,
            'picking_name': pick_name,
            'state': state,
            'count': len(rows),
        }

    # ── Transfer: movimiento interno en Odoo ────────────────────
    def handle_transfer(self, data):
        """
        Crea un stock.picking de tipo 'internal' en Odoo (traslado entre ubicaciones).
        data: {
          action: 'transfer',
          location_src_id: <int>,    # PUN/ALMACEN o PUN/TIENDA (origen)
          location_dest_id: <int>,   # PUN/TIENDA o PUN/ALMACEN (destino)
          rows: [{product_id: int, name: str, qty: float}, ...]
        }
        """
        rows         = data.get('rows', [])
        loc_src_id   = int(data.get('location_src_id',  0) or 0)
        loc_dest_id  = int(data.get('location_dest_id', 0) or 0)

        if not rows:        return {'error': 'No hay productos para trasladar'}
        if not loc_src_id:  return {'error': 'Selecciona la ubicación de origen'}
        if not loc_dest_id: return {'error': 'Selecciona la ubicación de destino'}
        if loc_src_id == loc_dest_id:
            return {'error': 'Origen y destino deben ser diferentes'}

        # 1. Buscar picking type internal
        pts = odoo_call('stock.picking.type', 'search_read',
            [[['code', '=', 'internal'],
              ['default_location_src_id', '=', loc_src_id]]],
            {'fields': ['id', 'name'], 'limit': 1})
        if not pts:
            pts = odoo_call('stock.picking.type', 'search_read',
                [[['code', '=', 'internal']]],
                {'fields': ['id', 'name'], 'limit': 1})
        if not pts:
            return {'error': 'No se encontró tipo de operación de traslado interno en Odoo'}

        picking_type_id = pts[0]['id']

        # 2. Crear el picking
        picking_id = odoo_call('stock.picking', 'create', [{
            'picking_type_id':  picking_type_id,
            'location_id':      loc_src_id,
            'location_dest_id': loc_dest_id,
            'origin':           'Traslado Web',
        }], {})

        # 3. Resolver template IDs → product.product IDs
        tmpl_ids = list({int(r.get('product_id', 0)) for r in rows if r.get('product_id')})
        tmpl_to_variant = {}
        if tmpl_ids:
            variants = odoo_call('product.product', 'search_read',
                [[['product_tmpl_id', 'in', tmpl_ids], ['active', '=', True]]],
                {'fields': ['id', 'product_tmpl_id', 'uom_id'], 'limit': len(tmpl_ids) * 5})
            for v in variants:
                tid = v['product_tmpl_id'][0]
                if tid not in tmpl_to_variant:
                    tmpl_to_variant[tid] = (v['id'], v['uom_id'][0] if v.get('uom_id') else 1)

        # 4. Crear movimientos de stock
        for row in rows:
            qty = float(row.get('qty', 1))
            if qty <= 0: continue
            tmpl_id = int(row.get('product_id', 0))
            if not tmpl_id: continue
            variant_info = tmpl_to_variant.get(tmpl_id)
            if not variant_info:
                print(f'  [TRNF] Warning: no variante para template {tmpl_id}')
                continue
            pp_id, uom_id = variant_info
            odoo_call('stock.move', 'create', [{
                'name':             row.get('name', 'Producto'),
                'picking_id':       picking_id,
                'product_id':       pp_id,
                'product_uom_qty':  qty,
                'product_uom':      uom_id,
                'location_id':      loc_src_id,
                'location_dest_id': loc_dest_id,
            }], {})

        # 5. Confirmar, asignar y validar
        odoo_call('stock.picking', 'action_confirm', [[picking_id]], {})
        odoo_call('stock.picking', 'action_assign',  [[picking_id]], {})
        try:
            odoo_call('stock.picking', 'button_validate', [[picking_id]], {})
            state = 'done'
        except Exception as e:
            state = 'confirmed'
            print(f'  [TRNF] Validación parcial: {e}')

        pick_data = odoo_call('stock.picking', 'read', [[picking_id]], {'fields': ['name', 'state']})
        pick_name = pick_data[0]['name'] if pick_data else str(picking_id)

        return {'ok': True, 'picking_id': picking_id, 'picking_name': pick_name,
                'state': state, 'count': len(rows)}

    # ── Attendance Status ─────────────────────────────────────────
    def handle_attendance_status(self, params):
        """
        Devuelve el estado de asistencia de cada empleado para una fecha dada.
        GET /api?action=attendance_status&date=YYYY-MM-DD
        - Horario leido de resource.calendar en Odoo
        - Tolerancia: 10 min entrada y 10 min salida
        - Part-Time:      8:00-13:00 | Tiempo Completo: 13:00-21:00
        - Almacen (hora_inicio != 8 ni 13): excluido
        - Timezone: Peru UTC-5 (sin DST)
        """
        import datetime
        TOLERANCE_MIN = 10
        LIMA_OFFSET_H = 5  # Peru = UTC-5

        utc_now  = datetime.datetime.utcnow()
        lima_now = utc_now - datetime.timedelta(hours=LIMA_OFFSET_H)

        date_str = params.get('date', '')
        if not date_str:
            date_str = lima_now.strftime('%Y-%m-%d')

        try:
            target_date = datetime.date.fromisoformat(date_str)
        except ValueError:
            return {'error': 'Fecha invalida. Usar formato YYYY-MM-DD'}

        day_of_week   = target_date.weekday()   # 0=Lun … 6=Dom
        next_date_str = (target_date + datetime.timedelta(days=1)).isoformat()
        # Rango UTC equivalente al dia Lima
        utc_start = f"{date_str}    05:00:00"
        utc_end   = f"{next_date_str} 04:59:59"
        # Normalizar espacios
        utc_start = f"{date_str} 05:00:00"
        utc_end   = f"{next_date_str} 04:59:59"

        # 1. Empleados activos
        try:
            employees = odoo_call('hr.employee', 'search_read',
                [[['active', '=', True]]],
                {'fields': ['id', 'name', 'image_128', 'resource_calendar_id', 'department_id'],
                 'limit': 300})
        except Exception as e:
            return {'error': f'Error empleados: {e}'}

        if not employees:
            return {'date': date_str, 'employees': [],
                    'summary': {'total':0,'presentes':0,'tardanzas':0,'ausentes':0,'completos':0}}

        # 2. Horarios del dia
        cal_ids = list({e['resource_calendar_id'][0]
                        for e in employees if e.get('resource_calendar_id')})
        cal_lines = []
        if cal_ids:
            try:
                cal_lines = odoo_call('resource.calendar.attendance', 'search_read',
                    [[['calendar_id', 'in', cal_ids], ['dayofweek', '=', str(day_of_week)]]],
                    {'fields': ['calendar_id', 'hour_from', 'hour_to']})
            except Exception:
                cal_lines = []

        # cal_map: calendar_id -> {hour_from, hour_to} usando min/max por si hay lineas partidas
        cal_map = {}
        for ln in cal_lines:
            cid = ln['calendar_id'][0]
            if cid not in cal_map:
                cal_map[cid] = {'hour_from': ln['hour_from'], 'hour_to': ln['hour_to']}
            else:
                cal_map[cid]['hour_from'] = min(cal_map[cid]['hour_from'], ln['hour_from'])
                cal_map[cid]['hour_to']   = max(cal_map[cid]['hour_to'],   ln['hour_to'])

        # 3. Asistencias del dia
        try:
            att_records = odoo_call('hr.attendance', 'search_read',
                [[['check_in', '>=', utc_start], ['check_in', '<=', utc_end]]],
                {'fields': ['employee_id', 'check_in', 'check_out', 'worked_hours'],
                 'limit': 1000})
        except Exception as e:
            return {'error': f'Error asistencias: {e}. Verifica que el modulo hr.attendance este activo en Odoo.'}

        # att_map: employee_id -> record (ultimo check_in del dia)
        att_map = {}
        for att in (att_records or []):
            eid = att['employee_id'][0]
            if eid not in att_map or att['check_in'] > att_map[eid]['check_in']:
                att_map[eid] = att

        # 4. Helper: UTC string -> Lima datetime
        def to_lima(dt_str):
            if not dt_str:
                return None
            try:
                dt = datetime.datetime.strptime(str(dt_str)[:19], '%Y-%m-%d %H:%M:%S')
                return dt - datetime.timedelta(hours=LIMA_OFFSET_H)
            except Exception:
                return None

        def min_to_hhmm(m):
            m = int(round(m))
            return f"{m // 60:02d}:{m % 60:02d}"

        now_minutes = lima_now.hour * 60 + lima_now.minute
        is_today    = (date_str == lima_now.strftime('%Y-%m-%d'))

        # 5. Procesar cada empleado
        result_list = []
        for emp in employees:
            cal_data = emp.get('resource_calendar_id')
            if not cal_data:
                continue
            cid = cal_data[0]
            schedule = cal_map.get(cid)
            if not schedule:
                continue  # sin turno hoy (dia libre o almacen)

            h_from = schedule['hour_from']
            h_to   = schedule['hour_to']

            # Filtrar almacen: solo mostramos 8am y 1pm como hora de inicio
            if not (abs(h_from - 8.0) < 1.0 or abs(h_from - 13.0) < 1.0):
                continue

            min_from = int(round(h_from * 60))   # minutos desde medianoche
            min_to   = int(round(h_to   * 60))
            shift_label = 'Part-Time' if abs(h_from - 8.0) < 1.0 else 'Tiempo Completo'

            att = att_map.get(emp['id'])
            ci_dt = to_lima(att['check_in'])  if att else None
            co_dt = to_lima(att.get('check_out')) if att else None

            ci_min = (ci_dt.hour * 60 + ci_dt.minute) if ci_dt else None
            co_min = (co_dt.hour * 60 + co_dt.minute) if co_dt else None

            # Tolerancia efectiva
            tol_in  = min_from + TOLERANCE_MIN
            tol_out = min_to   - TOLERANCE_MIN

            # Calcular tardanza y salida temprana
            late_min     = max(0, ci_min - tol_in)  if ci_min is not None else 0
            early_out_min= max(0, tol_out - co_min) if co_min is not None else 0

            # Status
            if ci_dt is None:
                if is_today and now_minutes < tol_in:
                    status = 'pendiente'
                else:
                    status = 'ausente'
            elif co_dt is None:
                # Aun dentro
                extra = max(0, now_minutes - (min_to + TOLERANCE_MIN)) if is_today else 0
                if extra > 0:
                    status = 'fuera_turno'
                elif late_min > 0:
                    status = 'tardanza_en_curso'
                else:
                    status = 'en_curso'
            else:
                if late_min > 0 and early_out_min > 0:
                    status = 'incompleto'
                elif late_min > 0:
                    status = 'tardanza'
                elif early_out_min > 0:
                    status = 'salida_temprana'
                else:
                    status = 'completo'

            # Tiempo valido (excluye extras fuera de turno + tolerancia)
            if ci_min is not None:
                current_co = co_min if co_min is not None else (now_minutes if is_today else min_to)
                valid_out   = min(current_co, min_to + TOLERANCE_MIN)
                valid_min   = max(0, valid_out - ci_min)
                actual_min  = current_co - ci_min
                extra_min   = max(0, actual_min - valid_min)
            else:
                valid_min = actual_min = extra_min = 0

            result_list.append({
                'id':            emp['id'],
                'name':          emp['name'],
                'photo':         emp.get('image_128') or None,
                'department':    emp['department_id'][1] if emp.get('department_id') else '',
                'shift_name':    shift_label,
                'shift_hours':   f"{min_to_hhmm(min_from)} - {min_to_hhmm(min_to)}",
                'expected_in':   min_to_hhmm(min_from),
                'expected_out':  min_to_hhmm(min_to),
                'expected_min':  min_to - min_from,
                'check_in':      ci_dt.strftime('%H:%M') if ci_dt else None,
                'check_out':     co_dt.strftime('%H:%M') if co_dt else None,
                'valid_min':     int(valid_min),
                'extra_min':     int(extra_min),
                'late_min':      late_min,
                'early_out_min': early_out_min,
                'status':        status,
            })

        # Ordenar: primero por turno (Part-Time antes), luego por nombre
        result_list.sort(key=lambda x: (0 if 'Part' in x['shift_name'] else 1, x['name']))

        statuses = [e['status'] for e in result_list]
        summary = {
            'total':     len(result_list),
            'presentes': sum(1 for s in statuses if s not in ('ausente', 'pendiente')),
            'tardanzas': sum(1 for s in statuses if 'tardanza' in s or s == 'incompleto'),
            'ausentes':  sum(1 for s in statuses if s == 'ausente'),
            'completos': sum(1 for s in statuses if s == 'completo'),
        }

        return {'date': date_str, 'employees': result_list, 'summary': summary}

    # ── Attendance Live & Week (sin resource.calendar) ─────────────
    # Turno inferido del horario de entrada:
    #   check_in < 11:00 → Part-Time    (esperado 08:00-13:00)
    #   check_in >= 11:00 → Completo    (esperado 13:00-21:00)
    _LIMA_H   = 5        # UTC-5
    _TOL_MIN  = 10       # tolerancia en minutos
    _SHIFTS   = {
        'part_time': {'start': 8*60,  'end': 13*60, 'label': 'Part-Time',       'hours': '08:00–13:00'},
        'completo':  {'start': 13*60, 'end': 21*60, 'label': 'Tiempo Completo', 'hours': '13:00–21:00'},
    }

    def _detect_shift(self, ci_min):
        """Infiere turno desde minutos de check_in."""
        if ci_min is None:
            return None
        return self._SHIFTS['part_time'] if ci_min < 11*60 else self._SHIFTS['completo']

    def _utc_to_lima(self, dt_str):
        import datetime
        if not dt_str:
            return None
        try:
            dt = datetime.datetime.strptime(str(dt_str)[:19], '%Y-%m-%d %H:%M:%S')
            return dt - datetime.timedelta(hours=self._LIMA_H)
        except Exception:
            return None

    def _observation(self, ci_min, co_min, shift, is_open, now_min):
        """Genera texto de observacion para un piquete."""
        if shift is None:
            return 'Sin turno detectado'
        s, e, tol = shift['start'], shift['end'], self._TOL_MIN
        obs = []
        if ci_min is not None and ci_min > s + tol:
            obs.append(f'Tardanza {ci_min - (s+tol)} min')
        if is_open:
            extra = now_min - (e + tol)
            if extra > 0:
                obs.append(f'Fuera de turno {extra} min')
        elif co_min is not None:
            if co_min < e - tol:
                obs.append(f'Salida anticipada {(e-tol) - co_min} min')
        return ' · '.join(obs) if obs else 'Puntual ✓'

    def handle_attendance_live(self, params):
        """
        Retorna todos los empleados activos con su estado en tiempo real.
        GET /api?action=attendance_live
        Respuesta por empleado:
          status: 'en_tienda' | 'fuera'
          check_in: HH:MM  (hora Lima)
          minutes_working: int
          shift_label, shift_hours
        """
        import datetime
        utc_now  = datetime.datetime.utcnow()
        lima_now = utc_now - datetime.timedelta(hours=self._LIMA_H)
        today    = lima_now.strftime('%Y-%m-%d')
        now_min  = lima_now.hour * 60 + lima_now.minute

        utc_start = f"{today} 05:00:00"
        next_day  = (lima_now.date() + datetime.timedelta(days=1)).isoformat()
        utc_end   = f"{next_day} 04:59:59"

        # Empleados activos
        try:
            emps = odoo_call('hr.employee', 'search_read',
                [[['active', '=', True]]],
                {'fields': ['id', 'name', 'image_128', 'department_id'], 'limit': 300})
        except Exception as e:
            return {'error': f'Error empleados: {e}'}

        # Piquetes de hoy
        try:
            atts = odoo_call('hr.attendance', 'search_read',
                [[['check_in', '>=', utc_start], ['check_in', '<=', utc_end]]],
                {'fields': ['employee_id', 'check_in', 'check_out'], 'limit': 1000})
        except Exception as e:
            return {'error': f'Error asistencias: {e}'}

        att_map = {}
        for a in (atts or []):
            eid = a['employee_id'][0]
            if eid not in att_map or a['check_in'] > att_map[eid]['check_in']:
                att_map[eid] = a

        result = []
        for emp in emps:
            a   = att_map.get(emp['id'])
            ci  = self._utc_to_lima(a['check_in'])   if a else None
            co  = self._utc_to_lima(a.get('check_out')) if a else None
            ci_min = (ci.hour*60 + ci.minute) if ci else None
            co_min = (co.hour*60 + co.minute) if co else None
            shift  = self._detect_shift(ci_min)
            in_store = ci is not None and co is None

            mins_working = (now_min - ci_min) if (in_store and ci_min is not None) else 0
            obs = self._observation(ci_min, co_min, shift, in_store, now_min) if ci else ''

            result.append({
                'id':           emp['id'],
                'name':         emp['name'],
                'photo':        emp.get('image_128') or None,
                'department':   emp['department_id'][1] if emp.get('department_id') else '',
                'status':       'en_tienda' if in_store else 'fuera',
                'check_in':     ci.strftime('%H:%M') if ci else None,
                'check_out':    co.strftime('%H:%M') if co else None,
                'minutes_working': max(0, mins_working),
                'shift_label':  shift['label'] if shift else '',
                'shift_hours':  shift['hours'] if shift else '',
                'observation':  obs,
            })

        result.sort(key=lambda x: (0 if x['status']=='en_tienda' else 1, x['name']))
        in_store_count = sum(1 for r in result if r['status'] == 'en_tienda')
        return {'employees': result, 'in_store': in_store_count,
                'total': len(result), 'now': lima_now.strftime('%H:%M')}

    def handle_attendance_week(self, params):
        """
        Registro semanal de asistencia.
        GET /api?action=attendance_week&week_start=YYYY-MM-DD
        Si no se pasa week_start, usa el lunes de la semana actual.
        """
        import datetime
        utc_now  = datetime.datetime.utcnow()
        lima_now = utc_now - datetime.timedelta(hours=self._LIMA_H)
        now_min  = lima_now.hour * 60 + lima_now.minute

        week_start_str = params.get('week_start', '')
        if week_start_str:
            try:
                week_start = datetime.date.fromisoformat(week_start_str)
            except ValueError:
                return {'error': 'Formato de fecha invalido'}
        else:
            today = lima_now.date()
            week_start = today - datetime.timedelta(days=today.weekday())  # lunes

        # Dias de la semana (Lun-Dom)
        days = [week_start + datetime.timedelta(days=i) for i in range(7)]
        day_labels = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']

        utc_start = f"{days[0].isoformat()} 05:00:00"
        last_day  = days[-1] + datetime.timedelta(days=1)
        utc_end   = f"{last_day.isoformat()} 04:59:59"

        # Empleados
        try:
            emps = odoo_call('hr.employee', 'search_read',
                [[['active', '=', True]]],
                {'fields': ['id', 'name', 'image_128', 'department_id'], 'limit': 300})
        except Exception as e:
            return {'error': f'Error empleados: {e}'}

        # Asistencias de la semana
        try:
            atts = odoo_call('hr.attendance', 'search_read',
                [[['check_in', '>=', utc_start], ['check_in', '<=', utc_end]]],
                {'fields': ['employee_id', 'check_in', 'check_out', 'worked_hours'], 'limit': 5000})
        except Exception as e:
            return {'error': f'Error asistencias: {e}'}

        # att_by_emp_day: {emp_id: {date_str: [records]}}
        att_by = {}
        for a in (atts or []):
            eid = a['employee_id'][0]
            ci_lima = self._utc_to_lima(a['check_in'])
            if not ci_lima:
                continue
            d = ci_lima.strftime('%Y-%m-%d')
            att_by.setdefault(eid, {}).setdefault(d, []).append(a)

        result_emps = []
        for emp in emps:
            eid      = emp['id']
            emp_atts = att_by.get(eid, {})
            week_days = []
            total_valid_min = 0

            for i, day in enumerate(days):
                ds   = day.isoformat()
                recs = emp_atts.get(ds, [])
                is_today = (ds == lima_now.strftime('%Y-%m-%d'))

                if not recs:
                    week_days.append({'date': ds, 'label': day_labels[i],
                                      'status': 'sin_registro', 'obs': '—',
                                      'check_in': None, 'check_out': None,
                                      'worked_min': 0})
                    continue

                # Tomar el primer piquete del día
                rec = sorted(recs, key=lambda r: r['check_in'])[0]
                ci  = self._utc_to_lima(rec['check_in'])
                co  = self._utc_to_lima(rec.get('check_out'))
                ci_min = (ci.hour*60 + ci.minute) if ci else None
                co_min = (co.hour*60 + co.minute) if co else None
                shift  = self._detect_shift(ci_min)
                is_open = co is None

                # Calcular minutos validos
                if ci_min is not None:
                    effective_co = co_min if co_min else (now_min if is_today else (shift['end'] if shift else ci_min))
                    valid_end    = min(effective_co, (shift['end'] + self._TOL_MIN) if shift else effective_co)
                    worked_min   = max(0, valid_end - ci_min)
                else:
                    worked_min = 0

                total_valid_min += worked_min
                obs = self._observation(ci_min, co_min, shift, is_open, now_min if is_today else 0)

                week_days.append({
                    'date':       ds,
                    'label':      day_labels[i],
                    'status':     'abierto' if is_open else 'cerrado',
                    'check_in':   ci.strftime('%H:%M') if ci else None,
                    'check_out':  co.strftime('%H:%M') if co else None,
                    'shift_label': shift['label'] if shift else '',
                    'worked_min': int(worked_min),
                    'obs':        obs,
                })

            # Solo incluir si tiene al menos un registro en la semana
            if any(d['status'] != 'sin_registro' for d in week_days):
                result_emps.append({
                    'id':         eid,
                    'name':       emp['name'],
                    'photo':      emp.get('image_128') or None,
                    'department': emp['department_id'][1] if emp.get('department_id') else '',
                    'days':       week_days,
                    'total_min':  int(total_valid_min),
                })

        result_emps.sort(key=lambda x: x['name'])
        return {
            'week_start': days[0].isoformat(),
            'week_end':   days[-1].isoformat(),
            'day_labels': day_labels,
            'day_dates':  [d.isoformat() for d in days],
            'employees':  result_emps,
        }

    def log_message(self, fmt, *args):
        print(f'  [{self.address_string()}] {fmt % args}')


# ── Main ──────────────────────────────────────────────────────
if __name__ == '__main__':
    # Siempre servir archivos desde la carpeta del proyecto
    import os
    _base_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(_base_dir)

    port = int(os.environ.get("PORT", 8080))
    print(f'\n🔥 Tecnigass – Recepción/Catálogo corriendo en puerto {port}')
    print(f'   Dashboard:   http://localhost:{port}/dashboard.html')
    print(f'   Catálogo:    http://localhost:{port}/index.html')
    print(f'   Recepción:   http://localhost:{port}/recepcion.html')
    print(f'   Traslado:    http://localhost:{port}/traslado.html')
    print('   Presiona Ctrl+C para detener\n')
    HTTPServer(('', port), Handler).serve_forever()
