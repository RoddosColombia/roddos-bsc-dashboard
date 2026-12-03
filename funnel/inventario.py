"""Ventas (motos facturadas) desde Inventario 2026.xlsx: pestañas Facturación y Plan separe.

Regla de negocio (dic-2026): **moto con número de factura = moto vendida**, y se cuenta en el mes de
la fecha de factura.
  - Facturación: columna "Fac No" (p. ej. FE538) y su "Fecha Factura".
  - Plan separe: la factura va escrita en la columna "Crédito" antes de la fecha, p. ej.
    "FE882 / 30/11/26". Las filas sin factura (abonos, alquileres, negocios abiertos) no son venta.
Cada factura se cuenta una sola vez: si está en las dos pestañas, manda la fila de Facturación.
Se leen solo las columnas necesarias para el cruce; los nombres de clientes no se leen.
"""
import datetime
import io
import re
import unicodedata

import openpyxl
from openpyxl.utils.datetime import from_excel

import formatos

HOJA = "Facturación"
COL_FACTURA, COL_FECHA_FACTURA = "Fac No", "Fecha Factura"
COL_FECHA, COL_DOC, COL_CEL, COL_CANAL = "Fecha venta", "# Documento", "Celular", "Canal venta"

HOJA_PLAN = "Plan separe"
PLAN_CREDITO, PLAN_DOC, PLAN_CEL, PLAN_CANAL = "Crédito", "Documento", "Celular", "Canal de Venta"

FUENTE_FACTURACION, FUENTE_PLAN = "Facturación", "Plan separe"

# "FE882 / 30/11/26", "FE 882-30/11/2026", "fe882 /30-11-26"…
_FACTURA_PLAN = re.compile(r"\b(FE)\s*-?\s*(\d+)\s*[/\-]?\s*(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2}|\d{4})\b", re.I)


class ErrorInventario(Exception):
    pass


def solo_digitos(v):
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r"\D", "", str(v or ""))


def documento(v):
    d = solo_digitos(v).lstrip("0")
    return d if len(d) >= 5 else None


def celular(v):
    """Celular colombiano de 10 dígitos (3xxxxxxxxx), con o sin 57 / +57 adelante."""
    d = solo_digitos(v)
    if d.startswith("57") and len(d) == 12:
        d = d[2:]
    return d if re.fullmatch(r"3\d{9}", d) else None


def fecha(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        try:
            return from_excel(v).date()
        except (ValueError, OverflowError):
            return None
    f = formatos.parse_fecha_texto(v)
    return f.date() if f else None


def numero_factura(v):
    """'FE 538', 'fe-538', 538.0 → 'FE538'. None si la celda está vacía o no es una factura."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    txt = re.sub(r"[\s\-]", "", str(v or "")).upper()
    if not txt or txt in {"N/A", "NA", "-", "–", "PENDIENTE", "0"}:
        return None
    return txt if re.search(r"\d", txt) else None


def factura_plan_separe(v):
    """Columna Crédito de Plan separe → (número, fecha) o None. 'FE882 / 30/11/26' → ('FE882', 2026-11-30)."""
    m = _FACTURA_PLAN.search(str(v or ""))
    if not m:
        return None
    _, num, dia, mes, anio = m.groups()
    anio = int(anio) + (2000 if len(anio) == 2 else 0)
    try:
        return f"FE{int(num)}", datetime.date(anio, int(mes), int(dia))
    except ValueError:
        return None


def _normalizar_encabezado(v):
    txt = unicodedata.normalize("NFKD", str(v or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", txt).strip().lower()


def _indices(encabezado, columnas, hoja):
    idx = {_normalizar_encabezado(v): i for i, v in enumerate(encabezado) if v is not None}
    faltan = [c for c in columnas if _normalizar_encabezado(c) not in idx]
    if faltan:
        raise ErrorInventario(f"En la pestaña '{hoja}' faltan las columnas {faltan}.")
    return [idx[_normalizar_encabezado(c)] for c in columnas]


def _celda(fila, i):
    return fila[i] if i < len(fila) else None


def _leer_facturacion(ws, avisos):
    filas = ws.iter_rows(values_only=True)
    encabezado = next(filas, None) or ()
    i_n, i_ff, i_f, i_d, i_c, i_k = _indices(
        encabezado, (COL_FACTURA, COL_FECHA_FACTURA, COL_FECHA, COL_DOC, COL_CEL, COL_CANAL), HOJA)
    ventas = []
    for fila in filas:
        num = numero_factura(_celda(fila, i_n))
        if not num:
            # Fecha de venta sin factura: todavía no es venta (se informa, no se cuenta)
            avisos["ventas_sin_factura"] += fecha(_celda(fila, i_f)) is not None
            continue
        f = fecha(_celda(fila, i_ff)) or fecha(_celda(fila, i_f))
        if not f:
            avisos["facturas_sin_fecha"] += 1
            continue
        ventas.append(dict(fecha=f, factura=num, fuente=FUENTE_FACTURACION, doc=documento(_celda(fila, i_d)),
                           cel=celular(_celda(fila, i_c)), canal_texto=str(_celda(fila, i_k) or "").strip()))
    return ventas


def _leer_plan_separe(ws):
    """El encabezado no está en la fila 1 (hay un título arriba): se busca en las primeras filas."""
    filas = ws.iter_rows(values_only=True)
    clave = _normalizar_encabezado(PLAN_CREDITO)
    encabezado = None
    for n, f in enumerate(filas):
        if any(_normalizar_encabezado(v) == clave for v in f):
            encabezado = f
            break
        if n >= 15:
            break
    if encabezado is None:
        raise ErrorInventario(f"En la pestaña '{HOJA_PLAN}' no se encontró la columna '{PLAN_CREDITO}'.")
    i_k, i_d, i_c, i_v = _indices(encabezado, (PLAN_CREDITO, PLAN_DOC, PLAN_CEL, PLAN_CANAL), HOJA_PLAN)
    ventas = []
    for fila in filas:
        fac = factura_plan_separe(_celda(fila, i_k))
        if not fac:
            continue
        ventas.append(dict(fecha=fac[1], factura=fac[0], fuente=FUENTE_PLAN, doc=documento(_celda(fila, i_d)),
                           cel=celular(_celda(fila, i_c)), canal_texto=str(_celda(fila, i_v) or "").strip()))
    return ventas


def leer_ventas(contenido, avisos=None):
    """contenido: bytes del .xlsx. Devuelve [{fecha, factura, fuente, doc, cel, canal_texto}] (sin
    nombres): una fila por factura, con la fecha de factura.

    avisos (dict opcional) se llena con:
      facturas_sin_fecha   facturas de Facturación sin fecha de factura ni de venta (NO se cuentan)
      ventas_sin_factura   filas de Facturación con fecha de venta pero sin número de factura
      ventas_plan_separe   facturas que solo están en Plan separe (sí se cuentan)
      facturas_repetidas   facturas que aparecen dos veces (se cuentan una sola vez)"""
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    except Exception as e:  # archivo dañado o que no es Excel
        raise ErrorInventario(f"No se pudo abrir el Inventario: {e}") from e
    if HOJA not in wb.sheetnames:
        raise ErrorInventario(f"Al Inventario le falta la pestaña '{HOJA}'.")
    av = dict(facturas_sin_fecha=0, ventas_sin_factura=0, ventas_plan_separe=0, facturas_repetidas=0)
    candidatas = _leer_facturacion(wb[HOJA], av)
    if HOJA_PLAN in wb.sheetnames:
        candidatas += _leer_plan_separe(wb[HOJA_PLAN])
    wb.close()

    ventas, vistas = [], set()
    for v in candidatas:  # Facturación va primero: si la factura está en las dos, manda Facturación
        if v["factura"] in vistas:
            av["facturas_repetidas"] += 1
            continue
        vistas.add(v["factura"])
        av["ventas_plan_separe"] += v["fuente"] == FUENTE_PLAN
        ventas.append(v)
    if avisos is not None:
        avisos.update(av)
    return ventas


def hoy_colombia():
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date()
