# Módulo de Asistencias – Plan y Decisiones de Diseño

**Fecha:** Abril 2026  
**Estado:** En desarrollo (versión simplificada activa)

---

## Versión Actual (v1 — Sin configuración en Odoo)

La versión inicial **no requiere** configurar horarios en `resource.calendar` de Odoo.  
Funciona exclusivamente con el módulo `hr.attendance` (piquetes de entrada/salida).

### Lo que muestra:
1. **Vista "En Vivo"** — todos los empleados activos:
   - 🟢 **En tienda**: tiene `check_in` sin `check_out` hoy → muestra hora de entrada + tiempo transcurrido
   - ⚫ **Fuera**: sin registro o ya salió
2. **Vista "Esta Semana"** — registro Lun–Dom de la semana actual:
   - Horas trabajadas por día (basado en piquetes)
   - Observación automática según turno inferido

### Detección de turno (automática, sin configuración Odoo):
Se infiere del horario de entrada del piquete:
- `check_in` antes de las 11:00 → **Part-Time** (esperado 08:00–13:00)
- `check_in` desde las 11:00 → **Tiempo Completo** (esperado 13:00–21:00)

### Tolerancia aplicada:
- **10 min** de tolerancia de entrada (ej: 08:10 sigue siendo puntual)
- **10 min** de tolerancia de salida (ej: 12:52 sigue siendo válido para Part-Time)
- Tiempo **fuera de turno** (más allá de `hora_fin + 10 min`) se reporta como observación, **no se suma** al cómputo válido

### Observaciones posibles:
| Situación | Observación |
|---|---|
| Dentro de tolerancia | ✅ Puntual |
| check_in > hora_inicio + 10 min | ⚠️ Tardanza X min |
| check_out < hora_fin - 10 min | 🔴 Salida anticipada X min |
| Sigue adentro después de hora_fin + 10 min | ⏰ Fuera de turno |
| Sin registro del día | — Sin registro |
| Turno no iniciado aún | ⏳ Pendiente |

---

## Versión Futura (v2 — Con horarios configurados en Odoo)

### Plan A (Recomendado): Usar `resource.calendar` de Odoo

**Requisito previo:** Configurar en Odoo → Empleados → cada empleado → Horario de trabajo

En Odoo se crean dos horarios:
```
Horario "Part-Time Tecnigass":
  Lunes-Viernes: 08:00 – 13:00

Horario "Tiempo Completo Tecnigass":
  Lunes-Viernes: 13:00 – 21:00
```

**Ventaja:** Cambiar el horario en Odoo actualiza automáticamente el dashboard sin tocar código.

**Modelos Odoo involucrados:**
- `resource.calendar` — Nombre del horario
- `resource.calendar.attendance` — Líneas de horario (día, hora_inicio, hora_fin)
- `hr.employee.resource_calendar_id` — Asignación del horario al empleado

**Empleados de almacén:** Se excluirán configurando en Odoo un horario con nombre que contenga "almacen" o asignando un departamento específico que el sistema filtrará.

### Activación de la v2:
1. Configurar horarios en Odoo (5 min por horario)
2. Asignar cada empleado a su horario
3. Cambiar en `server.py` → `handle_attendance_status` → activar lectura de `resource.calendar`
4. El frontend detectará automáticamente los horarios reales

---

## Datos Técnicos

### Modelos Odoo utilizados:
| Modelo | Campos usados | Propósito |
|---|---|---|
| `hr.employee` | `id`, `name`, `image_128`, `department_id` | Lista de empleados |
| `hr.attendance` | `employee_id`, `check_in`, `check_out`, `worked_hours` | Piquetes reales |
| `resource.calendar` *(v2)* | `id`, `name` | Horarios configurados |
| `resource.calendar.attendance` *(v2)* | `calendar_id`, `dayofweek`, `hour_from`, `hour_to` | Líneas de horario |

### Zona horaria:
- Odoo almacena en **UTC**
- Perú = **UTC-5** (sin horario de verano)
- Conversión: `lima_time = utc_time - 5h`

### Endpoints del servidor:
```
GET /api?action=attendance_live
  → Estado actual de todos los empleados (¿quién está en tienda ahora?)

GET /api?action=attendance_week&week_start=YYYY-MM-DD
  → Registro semanal con observaciones
```

---

## Decisiones Pendientes

- [ ] ¿Cuándo configurar horarios en Odoo? (necesario para v2)
- [ ] ¿Los empleados de almacén se excluyen por departamento o por horario?
- [ ] ¿Se desea exportar el registro semanal como PDF o Excel?
- [ ] ¿Agregar notificación cuando alguien lleva más de X horas "fuera de turno"?
