"""Marketing: funnel por canal y campaña (lead → solicitud → aprobado → compra) y ventas mes a mes
(motos con factura —Facturación + Plan separe— por mes de factura, con su origen).

Solo lee los totales que calcula funnel/ejecutar.py cada día (bsc_dashboard.funnel_resumen).
No hay datos personales en esta página.
"""
import datetime as dt

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import data_sources as ds
import graficos
from funnel import almacen, calculo
from utils import AMBAR, CIAN, MUT, VERDE, encabezado, estilo_roddos, kpi

st.set_page_config(page_title="Marketing — RODDOS BSC", layout="wide", page_icon="📣")
estilo_roddos()
encabezado("Marketing · De dónde llegan los clientes que compran")

try:
    resumen = almacen.leer(ds.db_respaldo())
except Exception as e:  # sin conexión a la base del tablero
    st.warning(f"No se pudieron leer los datos del funnel: {e}")
    st.stop()

if not resumen:
    st.info("📭 **Todavía no hay datos del funnel.** Se calculan solos todos los días a las 6 a. m. "
            "(GitHub Actions → «Funnel de marketing»). Si es la primera vez, se puede correr a mano "
            "desde esa misma pantalla con «Run workflow».")
    st.stop()

generado = resumen["generado_en"] - dt.timedelta(hours=5)
st.caption(f"Actualizado el {generado:%d/%m/%Y a las %H:%M} (hora Colombia) · datos desde el "
           f"{resumen['desde'] - dt.timedelta(hours=5):%d/%m/%Y}. Fuentes: Inventario 2026 (Facturación y Plan separe), "
           "solicitudes de roddos.com y conversaciones de WhatsApp, Instagram y Messenger de CRM-RODDOS.")

NOMBRE_MES = {"01": "ene", "02": "feb", "03": "mar", "04": "abr", "05": "may", "06": "jun",
              "07": "jul", "08": "ago", "09": "sep", "10": "oct", "11": "nov", "12": "dic"}
COLOR_ORIGEN = {calculo.ORIGEN_MISMO_MES: VERDE, calculo.ORIGEN_MESES_ANTERIORES: CIAN,
                calculo.ORIGEN_SIN_SOLICITUD: MUT}
CON_SOLICITUD_SIN_DETALLE = "Con solicitud (sin detalle)"


def mes_txt(m):
    return f"{NOMBRE_MES[m[5:]]} {m[:4]}"


def con_origen(filas):
    """Tabla de ventas con la columna «origen». Los resúmenes de la versión 1 (antes de dic-2026) no
    la traen: se deduce lo que se puede hasta que corra el cálculo nuevo."""
    df = pd.DataFrame(filas)
    if df.empty or "origen" in df.columns:
        return df
    return df.assign(origen=[CON_SOLICITUD_SIN_DETALLE if c else calculo.ORIGEN_SIN_SOLICITUD
                             for c in df["con_solicitud"]])


coh = pd.DataFrame(resumen["cohortes"])
ventas_todas = con_origen(resumen["ventas"])
meses = sorted(set(coh["mes"] if not coh.empty else []) | set(ventas_todas["mes"] if not ventas_todas.empty else []))

f1, f2 = st.columns([3, 2])
with f1:
    elegidos = st.multiselect("Meses", meses, default=meses, format_func=mes_txt, key="mk_meses")
with f2:
    modelo_txt = st.radio("Canal que se le asigna a cada solicitud", ["Primer contacto", "Último contacto"],
                          horizontal=True, key="mk_modelo",
                          help="Primer contacto: lo que lo trajo por primera vez en los 30 días antes de "
                               "solicitar. Último contacto: lo último que tocó antes de solicitar.")
modelo = "primer" if modelo_txt == "Primer contacto" else "ultimo"
elegidos = elegidos or meses


def filtrar(filas):
    df = filas if isinstance(filas, pd.DataFrame) else pd.DataFrame(filas)
    return df[df["mes"].isin(elegidos)] if not df.empty else df


def alto(df):
    """Alto para mostrar la tabla completa, sin barra de desplazamiento."""
    return 38 + 35 * len(df)


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "—"


def num(n):
    return f"{int(n):,}".replace(",", ".")


def orden_origenes(presentes):
    """Los tres orígenes siempre en el mismo orden (y el de resúmenes viejos, si aparece)."""
    return [o for o in (*calculo.ORIGENES, CON_SOLICITUD_SIN_DETALLE) if o in set(presentes)]


coh_f = filtrar(resumen["cohortes"])
coh_f = coh_f[coh_f["modelo"] == modelo] if not coh_f.empty else coh_f
leads = filtrar(resumen["leads"])
calidad = filtrar(resumen["calidad"])
ventas = filtrar(ventas_todas)
campanas = filtrar(resumen["campanas"])
demoras = filtrar(resumen.get("demoras", []))
avisos = resumen.get("avisos", {})

tot_sol = int(coh_f["solicitudes"].sum()) if not coh_f.empty else 0
tot_apr = int(coh_f["aprobados"].sum()) if not coh_f.empty else 0
tot_com = int(coh_f["compras"].sum()) if not coh_f.empty else 0
tot_ventas = int(ventas["ventas"].sum()) if not ventas.empty else 0
tot_leads = int(leads["leads"].sum()) if not leads.empty else 0
sin_origen = int(calidad["sin_origen"].sum()) if not calidad.empty else 0

c1, c2, c3, c4, c5, c6 = st.columns(6)
with c1:
    kpi("Leads nuevos", num(tot_leads), sub="WhatsApp, Instagram y Messenger")
with c2:
    kpi("Solicitudes", num(tot_sol), sub="formularios en roddos.com")
with c3:
    kpi("Aprobados", num(tot_apr), sub=f"{pct(tot_apr, tot_sol)} de las solicitudes")
with c4:
    kpi("Ventas del mes", num(tot_ventas), sub="motos con factura (Facturación + Plan separe)",
        valor_color=VERDE)
with c5:
    kpi("Solicitudes que compraron", num(tot_com), sub=f"{pct(tot_com, tot_sol)} de las solicitudes del mes",
        valor_color=CIAN)
with c6:
    kpi("Solicitudes sin origen", pct(sin_origen, tot_sol),
        sub="no se sabe de dónde llegaron (meta: bajar)", valor_color=MUT)

st.caption("**Ventas del mes** = motos con número de factura y fecha de factura en el mes, de las pestañas Facturación "
           "y Plan separe del Inventario (cada factura una sola vez), "
           "aunque la solicitud se haya hecho antes. **Solicitudes que compraron** = de las solicitudes hechas en "
           "el mes, cuántas ya compraron: mide la calidad de las solicitudes y en los meses recientes todavía "
           "puede subir, porque hay gente aprobada que compra días o semanas después.")

sin_fecha = avisos.get("facturas_sin_fecha", 0)
if sin_fecha:
    st.warning(f"⚠️ {sin_fecha} factura(s) de Facturación no tienen una «Fecha Factura» válida: esas ventas **no se "
               "están contando**. Corrígelas en el Inventario (formato fecha) y se sumarán en el cálculo del día siguiente.")
sin_factura = avisos.get("ventas_sin_factura", 0)
if sin_factura:
    st.info(f"ℹ️ {sin_factura} fila(s) de Facturación tienen «Fecha venta» pero todavía no tienen número de factura: "
            "no cuentan como venta hasta que se facturen.")
repetidas = avisos.get("facturas_repetidas", 0)
if repetidas:
    st.caption(f"{repetidas} factura(s) aparecen más de una vez (en Facturación y Plan separe, o repetidas): se "
               "cuentan una sola vez.")

# ---------------------------------------------------------------- ventas por mes de venta
st.subheader("¿De dónde salen las ventas del mes?")
if ventas_todas.empty:
    st.caption("Todavía no hay ventas registradas.")
else:
    # Tendencia: todos los meses (no depende del filtro), apilada por origen
    tendencia = ventas_todas.pivot_table(index="mes", columns="origen", values="ventas", aggfunc="sum",
                                         fill_value=0).sort_index()
    origenes = orden_origenes(tendencia.columns)
    totales = tendencia.sum(axis=1)
    etiquetas = [mes_txt(m) for m in tendencia.index]
    fig = go.Figure()
    for o in origenes:
        fig.add_trace(go.Bar(x=etiquetas, y=tendencia[o].tolist(), name=o,
                             marker_color=COLOR_ORIGEN.get(o, AMBAR)))
    fig.update_layout(barmode="stack", height=360, legend=dict(orientation="h", y=1.12, traceorder="normal"),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#EEF2F4",
                      margin=dict(l=10, r=20, t=40, b=10), yaxis_title="Ventas")
    graficos.pulir(fig, "numero")
    fig.add_trace(go.Scatter(x=etiquetas, y=totales.tolist(), mode="text", showlegend=False, hoverinfo="skip",
                             text=[f"<b>{num(t)}</b>" for t in totales], textposition="top center",
                             textfont=dict(size=13, color="#EEF2F4")))
    fig.update_yaxes(range=[0, max(totales.max(), 1) * 1.2])
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    plan = int(sum(f.get("ventas_plan_separe", 0) for f in resumen["calidad"] if f["mes"] in elegidos))
    st.caption("Motos con factura por **mes de factura**, todos los meses (no depende del filtro). Cuadra con «Motos "
               "facturadas» del Dashboard del Inventario más las facturas que solo están en Plan separe"
               + (f" ({plan} en los meses elegidos)." if plan else "."))

    if ventas.empty:
        st.caption("Sin ventas en los meses elegidos.")
    else:
        d1, d2 = st.columns([2, 3])
        with d1:
            por_origen = ventas.groupby("origen")["ventas"].sum()
            tabla = pd.DataFrame({"Origen de la venta": orden_origenes(por_origen.index)})
            tabla["Ventas"] = [int(por_origen[o]) for o in tabla["Origen de la venta"]]
            tabla["% del total"] = [pct(v, tot_ventas) for v in tabla["Ventas"]]
            tabla.loc[len(tabla)] = ["Total", tot_ventas, "100%"]
            st.markdown("**En los meses elegidos**")
            st.dataframe(tabla, hide_index=True, use_container_width=True, height=alto(tabla))
        with d2:
            st.markdown("**¿Cuánto tardan en comprar después de solicitar?**")
            if demoras.empty:
                st.caption("Se mide desde el cálculo de dic-2026: aparece aquí después de la próxima ejecución.")
            else:
                filas = []
                for m, g in demoras.groupby("mes"):
                    dias = g["dias"].repeat(g["ventas"])
                    n = len(dias)
                    filas.append({"Mes de venta": mes_txt(m), "Ventas con solicitud": n,
                                  "Mediana (días)": int(dias.median()),
                                  "Compran en 7 días o menos": pct(int((dias <= 7).sum()), n),
                                  "Más de 30 días": pct(int((dias > 30).sum()), n)})
                dem = pd.DataFrame(filas)
                st.dataframe(dem, hide_index=True, use_container_width=True, height=alto(dem))
                st.caption("Días entre la solicitud en roddos.com y la fecha de factura. Sirve para saber cuándo "
                           "un mes ya está «cerrado» en la vista por solicitud.")

# ---------------------------------------------------------------- conversión por canal
st.subheader("¿Qué canal convierte en venta?")
vista = st.radio("Ver por", ["Mes de la venta (todas las ventas)", "Mes de la solicitud (conversión)"],
                 horizontal=True, key="mk_vista",
                 help="Mes de la venta: las motos facturadas repartidas por el canal que las trajo. "
                      "Mes de la solicitud: de las solicitudes de cada canal, cuántas se aprueban y compran.")

if vista.startswith("Mes de la venta"):
    if ventas.empty:
        st.caption("Sin ventas en los meses elegidos.")
    else:
        por_canal_v = ventas.pivot_table(index="canal_medido", columns="origen", values="ventas",
                                         aggfunc="sum", fill_value=0)
        origenes = orden_origenes(por_canal_v.columns)
        por_canal_v = por_canal_v[origenes]
        por_canal_v["Total"] = por_canal_v.sum(axis=1)
        por_canal_v = por_canal_v.sort_values("Total")
        fig = go.Figure()
        for o in origenes:
            fig.add_trace(go.Bar(y=por_canal_v.index.tolist(), x=por_canal_v[o].tolist(), orientation="h",
                                 name=o, marker_color=COLOR_ORIGEN.get(o, AMBAR)))
        fig.update_layout(barmode="stack", height=max(320, 34 * len(por_canal_v)),
                          legend=dict(orientation="h", y=1.08, traceorder="normal"), paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", font_color="#EEF2F4", margin=dict(l=10, r=20, t=30, b=10))
        graficos.pulir(fig, "numero")
        fig.update_xaxes(range=[0, max(por_canal_v["Total"].max(), 1) * 1.15])
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        tabla = por_canal_v.sort_values("Total", ascending=False).reset_index()
        tabla["% de las ventas"] = [pct(t, tot_ventas) for t in tabla["Total"]]
        st.dataframe(tabla.rename(columns={"canal_medido": "Canal"}), hide_index=True,
                     use_container_width=True, height=alto(tabla))
        st.caption("Canal medido por primer contacto (el selector de primer/último contacto aplica a la vista por "
                   "solicitud). Las ventas sin solicitud se miden por su celular en WhatsApp en los 60 días previos.")
else:
    if coh_f.empty:
        st.caption("Sin solicitudes en los meses elegidos.")
    else:
        por_canal = (coh_f.groupby("canal")[["solicitudes", "aprobados", "compras"]].sum()
                     .sort_values("solicitudes", ascending=False).reset_index())
        por_canal["% aprobados"] = [pct(a, s) for a, s in zip(por_canal["aprobados"], por_canal["solicitudes"])]
        por_canal["% compra (de solicitudes)"] = [pct(c, s) for c, s in zip(por_canal["compras"], por_canal["solicitudes"])]
        por_canal["% compra (de aprobados)"] = [pct(c, a) for c, a in zip(por_canal["compras"], por_canal["aprobados"])]

        g1, g2 = st.columns([3, 2])
        with g1:
            orden = por_canal.sort_values("compras")
            fig = go.Figure()
            fig.add_trace(go.Bar(y=orden["canal"], x=orden["solicitudes"], orientation="h", name="Solicitudes",
                                 marker_color="rgba(56,217,240,0.35)"))
            fig.add_trace(go.Bar(y=orden["canal"], x=orden["compras"], orientation="h", name="Compras",
                                 marker_color=VERDE))
            fig.update_layout(barmode="overlay", height=max(320, 34 * len(orden)), legend=dict(orientation="h", y=1.08),
                              paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#EEF2F4",
                              margin=dict(l=10, r=20, t=30, b=10))
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        with g2:
            canales = ["Todos los canales"] + por_canal["canal"].tolist()
            canal = st.selectbox("Embudo de", canales, key="mk_canal")
            fila = por_canal[por_canal["canal"] == canal] if canal != canales[0] else por_canal
            st.plotly_chart(graficos.embudo([("Solicitudes", int(fila["solicitudes"].sum())),
                                             ("Aprobados", int(fila["aprobados"].sum())),
                                             ("Compraron", int(fila["compras"].sum()))]),
                            use_container_width=True, config={"displayModeBar": False})
        st.dataframe(por_canal.rename(columns={"canal": "Canal", "solicitudes": "Solicitudes",
                                               "aprobados": "Aprobados", "compras": "Compras"}),
                     hide_index=True, use_container_width=True, height=alto(por_canal))
        st.caption("Compras contadas en el mes de la **solicitud** (cohorte).")

with st.expander("¿Qué significa cada canal?"):
    st.markdown(
        f"- **{calculo.META_ANUNCIO_WA}**: escribió por WhatsApp desde un anuncio de Facebook o Instagram.\n"
        f"- **{calculo.META_LANDING}**: llegó a roddos.com desde un anuncio de Facebook o Instagram.\n"
        f"- **{calculo.GOOGLE_ADS}**: llegó desde un anuncio de Google.\n"
        f"- **{calculo.LANDING_WA}**: tocó el botón de WhatsApp de la página de campaña (código LP).\n"
        "- **WhatsApp · bot Alexandra / flujo / asesor / plantilla**: abrió el enlace del formulario "
        "que le mandamos por WhatsApp (se mide desde nov-2026).\n"
        f"- **{calculo.WA_SIN_MARCA}**: nos escribió por WhatsApp antes de solicitar, sin anuncio ni código "
        "(orgánico, referido, alguien le pasó el número…).\n"
        f"- **{calculo.CONTACTO_RODDOS}**: un asesor le escribió primero, antes de que solicitara.\n"
        f"- **{calculo.SITIO}**: entró directo a roddos.com o desde Google sin anuncio (se mide desde nov-2026).\n"
        f"- **{calculo.SIN_ORIGEN}**: no hay rastro de cómo llegó (casi todo es anterior a nov-2026).")

# ---------------------------------------------------------------- leads
st.subheader("Leads: ¿cuántos llegan a solicitar?")
if leads.empty:
    st.caption("Sin leads en los meses elegidos.")
else:
    por_fuente = (leads.groupby("fuente")[["leads", "con_telefono", "con_solicitud"]].sum()
                  .sort_values("leads", ascending=False).reset_index())
    por_fuente["% que solicita"] = [pct(c, n) for c, n in zip(por_fuente["con_solicitud"], por_fuente["leads"])]
    st.dataframe(por_fuente.rename(columns={"fuente": "Fuente", "leads": "Leads", "con_telefono": "Con teléfono",
                                            "con_solicitud": "Con solicitud"}),
                 hide_index=True, use_container_width=True, height=alto(por_fuente))
    st.caption("Lead = persona que nos escribió por primera vez. Instagram, Messenger y quienes usan nombre de "
               "usuario en WhatsApp no comparten su teléfono, así que todavía no se pueden unir con su solicitud.")

# ---------------------------------------------------------------- campañas
st.subheader("Campañas y anuncios")
with st.container():
    st.markdown("**Solicitudes por campaña** (primer contacto) · las 25 con más compras")
    if campanas.empty:
        st.caption("Sin campañas en los meses elegidos.")
    else:
        tabla = (campanas.groupby(["canal", "campana"])[["solicitudes", "aprobados", "compras"]].sum()
                 .sort_values(["compras", "solicitudes"], ascending=False).reset_index().head(25))
        st.dataframe(tabla.rename(columns={"canal": "Canal", "campana": "Campaña / anuncio",
                                           "solicitudes": "Solicitudes", "aprobados": "Aprobados",
                                           "compras": "Compras"}),
                     hide_index=True, use_container_width=True, height=alto(tabla))
with st.container():
    st.markdown("**Leads por anuncio y código de landing** · los 25 con más leads")
    con_campana = leads[leads["campana"] != ""] if not leads.empty else leads
    if con_campana.empty:
        st.caption("Sin leads de anuncios o landing en los meses elegidos.")
    else:
        tabla = (con_campana.groupby(["fuente", "campana"])[["leads", "con_solicitud"]].sum()
                 .sort_values("leads", ascending=False).reset_index().head(25))
        st.dataframe(tabla.rename(columns={"fuente": "Fuente", "campana": "Anuncio / código",
                                           "leads": "Leads", "con_solicitud": "Con solicitud"}),
                     hide_index=True, use_container_width=True, height=alto(tabla))

# ---------------------------------------------------------------- declarado vs medido
st.subheader("Ventas: lo que dice el cliente vs. lo que medimos")
if ventas.empty:
    st.caption("Sin ventas en los meses elegidos.")
else:
    matriz = ventas.pivot_table(index="canal_declarado", columns="canal_medido", values="ventas",
                                aggfunc="sum", fill_value=0)
    matriz["Total"] = matriz.sum(axis=1)
    matriz = matriz.sort_values("Total", ascending=False)
    matriz.index.name = "Dijo el cliente ↓ · Medido →"
    matriz.columns.name = None
    st.dataframe(matriz, use_container_width=True, height=alto(matriz))
    unidas = int(ventas[ventas["con_solicitud"]]["ventas"].sum())
    total_v = int(ventas["ventas"].sum())
    st.caption(f"Filas: «Canal venta» que anota el asesor en Facturación. Columnas: canal medido. "
               f"{unidas} de {total_v} ventas ({pct(unidas, total_v)}) se unieron con su solicitud por documento "
               "o celular; las demás se miden por su celular en WhatsApp.")
    dudosos = resumen.get("avisos", {}).get("canal_venta_dudosos", 0)
    if dudosos:
        st.caption(f"{dudosos} venta(s) con un «Canal venta» que no está en la lista se clasificaron como mejor "
                   "se pudo (p. ej. «INSTAGRAM» a secas puede ser pauta u orgánico).")

# ---------------------------------------------------------------- calidad
st.subheader("Calidad del dato")
if not calidad.empty:
    cal = calidad.sort_values("mes")
    fig = go.Figure()
    fig.add_trace(go.Bar(x=[mes_txt(m) for m in cal["mes"]],
                         y=[100 * s / t if t else 0 for s, t in zip(cal["sin_origen"], cal["solicitudes"])],
                         name="% solicitudes sin origen", marker_color=MUT))
    fig.add_trace(go.Bar(x=[mes_txt(m) for m in cal["mes"]],
                         y=[100 * u / v if v else 0 for u, v in zip(cal["ventas_con_solicitud"], cal["ventas"])],
                         name="% ventas unidas con su solicitud", marker_color=CIAN))
    fig.update_layout(barmode="group", height=320, yaxis_title="%", legend=dict(orientation="h", y=1.1),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#EEF2F4")
    graficos.pulir(fig, "numero")
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    st.caption("«Sin origen» debe bajar desde nov-2026: roddos.com ya guarda el origen en todas sus páginas y los "
               "enlaces que mandamos por WhatsApp llevan su marca (utm).")
