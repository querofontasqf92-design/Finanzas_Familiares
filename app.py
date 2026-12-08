import json
from datetime import datetime
import pandas as pd
import plotly.express as px
import streamlit as st

from github_sync import (
    obtener_credenciales_github,
    cargar_json,
    guardar_json,
    cargar_movimientos,
    guardar_movimientos,
    cargar_cajas,
    guardar_cajas,
)

# =============================================================================
# CONFIGURACIÓN GENERAL STREAMLIT (Optimizada para móvil)
# =============================================================================
st.set_page_config(
    page_title="Finanzas Familiares",
    page_icon="🏠",
    layout="centered",
    initial_sidebar_state="collapsed"
)

MESES_ES = {
    1: "Enero",
    2: "Febrero",
    3: "Marzo",
    4: "Abril",
    5: "Mayo",
    6: "Junio",
    7: "Julio",
    8: "Agosto",
    9: "Septiembre",
    10: "Octubre",
    11: "Noviembre",
    12: "Diciembre",
}


def nombre_mes_num(mes_num) -> str:
    try:
        n = int(mes_num)
        if n == 0:
            return "Sin fecha fija (Bolsa)"
        return MESES_ES.get(n, f"Mes {mes_num}")
    except Exception:
        return str(mes_num)


def formatear_mes(mes_str: str) -> str:
    try:
        partes = str(mes_str).strip().split("-")
        if len(partes) == 2:
            anio = partes[0]
            mes_n = int(partes[1])
            return f"{MESES_ES.get(mes_n, partes[1])} {anio}"
    except Exception:
        pass
    return str(mes_str)


def generar_meses_disponibles(cantidad: int = 15) -> list:
    hoy_f = datetime.now()
    meses = []
    y, m = hoy_f.year, hoy_f.month
    for _ in range(cantidad):
        meses.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    return meses


def obtener_claves_acceso():
    clave_hogar = ""
    clave_privada = ""
    try:
        clave_hogar = st.secrets.get("CLAVE_HOGAR", "")
        clave_privada = st.secrets.get("CLAVE_PRIVADA", "")
    except Exception:
        pass
    return clave_hogar, clave_privada


def pantalla_login():
    st.title("🏠 Finanzas Familiares")
    st.caption("Introduce tu contraseña para acceder al panel.")

    clave_hogar, clave_privada = obtener_claves_acceso()
    if not clave_hogar and not clave_privada:
        st.warning("⚠️ No se han detectado `CLAVE_HOGAR` ni `CLAVE_PRIVADA` en `secrets.toml`.")

    with st.form("form_login"):
        pwd_input = st.text_input("Contraseña:", type="password")
        entrar = st.form_submit_button("Entrar", type="primary", use_container_width=True)

        if entrar:
            if clave_privada and pwd_input == clave_privada:
                st.session_state["autenticado"] = True
                st.session_state["perfil"] = "privado"
                st.rerun()
            elif clave_hogar and pwd_input == clave_hogar:
                st.session_state["autenticado"] = True
                st.session_state["perfil"] = "hogar"
                st.rerun()
            else:
                st.error("❌ Contraseña incorrecta.")


def main():
    # 1. Control de Acceso
    if not st.session_state.get("autenticado", False):
        pantalla_login()
        return

    perfil = st.session_state.get("perfil", "hogar")

    # 2. Barra Lateral (Estado de conexión y cierre de sesión)
    st.sidebar.title("🏠 Finanzas Familiares")
    if perfil == "privado":
        st.sidebar.success("🔒 Perfil activo: **Privado (Sergio)**")
    else:
        st.sidebar.info("👤 Perfil activo: **Hogar (Día a Día)**")

    token_gh, repo_gh = obtener_credenciales_github()
    if token_gh and repo_gh:
        st.sidebar.success(f"☁️ GitHub Sync: Conectado\n`{repo_gh}`")
    else:
        st.sidebar.warning("⚠️ Modo Local (configura `GITHUB_TOKEN` y `GITHUB_REPO` en Secrets)")

    if st.sidebar.button("🚪 Cerrar Sesión", use_container_width=True):
        st.session_state["autenticado"] = False
        st.session_state["perfil"] = None
        st.rerun()

    # 3. Carga de Datos desde GitHub / Local
    cajas = cargar_cajas()
    fijos = cargar_json("config_fijos.json", [])
    presupuesto = cargar_json("presupuesto.json", {})
    vencimientos = cargar_json("vencimientos.json", [])
    df_movs = cargar_movimientos()

    # 4. Cabecera: Saldos Principales y Zona de Avisos
    st.title("🏠 Finanzas Familiares")

    # A) Radar de vencimientos próximos (mes actual o mes siguiente)
    hoy = datetime.now()
    mes_actual = hoy.month
    mes_siguiente = 1 if mes_actual == 12 else mes_actual + 1
    anio_str = str(hoy.year)

    avisos_venc = []
    for v in vencimientos:
        try:
            mes_v = int(v.get("mes_previsto", 0))
        except Exception:
            mes_v = 0
        ultimo = str(v.get("ultimo_pago", ""))
        ya_pagado_este_anio = ultimo.startswith(anio_str)
        if mes_v > 0 and not ya_pagado_este_anio and mes_v in (mes_actual, mes_siguiente):
            etiqueta = "ESTE MES" if mes_v == mes_actual else "PRÓXIMO MES"
            avisos_venc.append(
                f"**{v['nombre']}** (~{float(v['importe_estimado']):.2f} €) — *{nombre_mes_num(mes_v)} ({etiqueta})*"
            )

    if avisos_venc:
        st.warning("🔔 **Próximos vencimientos de Provisión:**\n\n" + "\n".join(f"- {a}" for a in avisos_venc))

    # B) Control rápido de Primera Quincena (días 1 al 10)
    if hoy.day <= 10 and fijos:
        total_fijos_activos = sum(float(f.get("importe", 0.0)) for f in fijos if f.get("activo", True))
        saldo_dia = float(cajas.get("dia_a_dia", 0.0))
        diferencia = saldo_dia - total_fijos_activos
        if diferencia >= 0:
            st.success(f"✅ **Fijos del mes cubiertos:** Saldo Día a Día ({saldo_dia:,.2f} €) supera los {total_fijos_activos:,.2f} € de fijos activos (margen: +{diferencia:,.2f} €).")
        else:
            st.info(f"ℹ️ **Inicio de mes:** Faltan **{abs(diferencia):,.2f} €** en Día a Día para cubrir todos los fijos activos ({total_fijos_activos:,.2f} €) antes de los ingresos.")

    # C) Indicador Principal y Bolsas
    st.metric("💧 Saldo Día a Día (Operativo)", f"{float(cajas.get('dia_a_dia', 0.0)):,.2f} €")

    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("🔄 Provisión", f"{float(cajas.get('provision', 0.0)):,.2f} €")
    with c2:
        st.metric("🛡️ Emergencia", f"{float(cajas.get('emergencia', 0.0)):,.2f} €")
    with c3:
        st.metric("🎁 T. Regalo", f"{float(cajas.get('tarjeta_regalo', 0.0)):,.2f} €")

    cajones = cajas.get("cajones", [])
    if cajones:
        total_cajones = sum(float(c.get("saldo", 0.0)) for c in cajones)
        st.caption(f"🎯 **Total apartado en Cajones de Ahorro ({len(cajones)}):** {total_cajones:,.2f} €")

    st.divider()

    # 5. Pestañas de Navegación
    nombres_tabs = [
        "⚡ Apuntar",
        "📊 Mes en Curso",
        "⚙️ Fijos, Cajones y Alertas",
        "📈 Auditoría y Respaldo",
    ]
    if perfil == "privado":
        nombres_tabs.append("🔒 Panel Privado")

    tabs = st.tabs(nombres_tabs)
    meses_disponibles = generar_meses_disponibles(15)
    cats_ciclicas = {str(v.get("categoria", "")).strip() for v in vencimientos if v.get("categoria")}

    # =========================================================================
    # PESTAÑA 1: ⚡ APUNTAR (Móvil rápido por mes + detección de cíclicos)
    # =========================================================================
    with tabs[0]:
        st.subheader("⚡ Nuevo Apunte Rápido")

        tipo_mov = st.radio(
            "Tipo de movimiento:",
            ["💸 Gasto", "💰 Ingreso", "↩️ Devolución / Abono"],
            horizontal=True
        )

        cats_gasto = list(presupuesto.get("gastos_variables", {}).keys()) + presupuesto.get("gastos_fijos", [])
        cats_ingreso = presupuesto.get("ingresos", ["Nómina", "IMV", "Renta Agraria / Paro", "Ingresos Extras"])

        nombres_cajones = [f"Cajón: {c['nombre']}" for c in cajas.get("cajones", [])]
        opciones_bolsa = ["Día a Día", "Tarjeta Regalo", "Provisión de Fondos", "Fondo de Emergencia"] + nombres_cajones

        with st.form("form_apunte_rapido", clear_on_submit=True):
            col1, col2 = st.columns(2)
            with col1:
                importe = st.number_input("Importe (€):", min_value=0.01, value=None, step=1.0, format="%.2f", placeholder="0.00")
            with col2:
                mes_sel = st.selectbox("Mes de imputación:", meses_disponibles, index=0, format_func=formatear_mes)

            auto_provision = True
            if tipo_mov == "💸 Gasto":
                categoria = st.selectbox("Categoría:", cats_gasto)
                concepto = st.text_input("Concepto / Comercio (opcional):", placeholder="Ej: Mercadona, Gasolinera, Sellos...")
                medio_pago = st.selectbox("Pagado con:", ["Cuenta / Tarjeta", "Efectivo / Bizum", "Tarjeta Regalo"])
                if cats_ciclicas:
                    auto_provision = st.checkbox(
                        "🔄 Descontar automáticamente de Provisión si es gasto cíclico (Sellos, Seguros, Agua, IBI, UGT...)",
                        value=True
                    )
                with st.expander("⚙️ Origen del dinero (por defecto: Día a Día o Provisión si es cíclico)"):
                    origen = st.selectbox("Sacar de:", opciones_bolsa, index=0)
                    if medio_pago == "Tarjeta Regalo" and origen == "Día a Día":
                        origen = "Tarjeta Regalo"

            elif tipo_mov == "💰 Ingreso":
                categoria = st.selectbox("Tipo de ingreso:", cats_ingreso)
                concepto = st.text_input("Concepto (opcional):", placeholder="Ej: Nómina diciembre, Devolución IRPF...")
                medio_pago = "Ingreso en Cuenta"
                destino_opts = ["Día a Día", "Fondo de Emergencia", "Provisión de Fondos", "Inversiones"] + nombres_cajones
                origen = st.selectbox("¿Dónde entra el dinero?:", destino_opts, index=0)

            else:
                categoria = st.selectbox("Categoría original del gasto:", cats_gasto)
                concepto = st.text_input("Motivo devolución (opcional):", placeholder="Ej: Devolución Zara, Abono seguro...")
                medio_pago = "Abono en Cuenta"
                origen = st.selectbox("¿A qué bolsa vuelve el dinero?:", opciones_bolsa, index=0)

            nota = st.text_input("Nota adicional (opcional):", placeholder="Cualquier detalle útil...")
            guardar_btn = st.form_submit_button("💾 Guardar Apunte", type="primary", use_container_width=True)

            if guardar_btn:
                if not importe or importe <= 0:
                    st.error("⚠️ Introduce un importe mayor que 0.")
                else:
                    nuevo_id = datetime.now().strftime("%Y%m%d%H%M%S%f")[:18]
                    concepto_final = concepto.strip() if concepto.strip() else categoria
                    tipo_limpio = "Gasto" if "Gasto" in tipo_mov else ("Ingreso" if "Ingreso" in tipo_mov else "Devolución")

                    # Detección automática de gasto cíclico -> Provisión de Fondos
                    vencimiento_liquidado = None
                    if (
                        tipo_limpio == "Gasto"
                        and auto_provision
                        and medio_pago != "Tarjeta Regalo"
                        and origen == "Día a Día"
                        and categoria in cats_ciclicas
                    ):
                        origen = "Provisión de Fondos"
                        if medio_pago == "Cuenta / Tarjeta":
                            medio_pago = "Cargo Provisión"

                        # Marcar como pagado el vencimiento pendiente correspondiente
                        try:
                            anio_sel, mes_sel_num = mes_sel.split("-")
                            mes_sel_int = int(mes_sel_num)
                        except Exception:
                            anio_sel = str(datetime.now().year)
                            mes_sel_int = datetime.now().month

                        candidatos = [
                            (i, v) for i, v in enumerate(vencimientos)
                            if v.get("categoria") == categoria
                            and int(v.get("mes_previsto", 0)) > 0
                            and not str(v.get("ultimo_pago", "")).startswith(anio_sel)
                        ]
                        if candidatos:
                            # Priorizar el que coincide con el mes imputado; si no, el más cercano
                            candidatos.sort(key=lambda iv: abs(int(iv[1].get("mes_previsto", mes_sel_int)) - mes_sel_int))
                            idx_v, v_match = candidatos[0]
                            vencimientos[idx_v]["ultimo_pago"] = datetime.now().strftime("%Y-%m-%d")
                            vencimiento_liquidado = v_match.get("nombre")
                            guardar_json("vencimientos.json", vencimientos, f"Auto-liquidado desde Apuntar: {vencimiento_liquidado}")

                    delta = float(importe) if tipo_limpio in ("Ingreso", "Devolución") else -float(importe)

                    if origen == "Día a Día":
                        cajas["dia_a_dia"] = round(cajas.get("dia_a_dia", 0.0) + delta, 2)
                    elif origen == "Tarjeta Regalo":
                        cajas["tarjeta_regalo"] = round(cajas.get("tarjeta_regalo", 0.0) + delta, 2)
                    elif origen == "Provisión de Fondos":
                        cajas["provision"] = round(cajas.get("provision", 0.0) + delta, 2)
                    elif origen == "Fondo de Emergencia":
                        cajas["emergencia"] = round(cajas.get("emergencia", 0.0) + delta, 2)
                    elif origen == "Inversiones":
                        cajas["inversiones"] = round(cajas.get("inversiones", 0.0) + delta, 2)
                    elif origen.startswith("Cajón: "):
                        nom_cajon = origen.replace("Cajón: ", "", 1)
                        for c in cajas.get("cajones", []):
                            if c["nombre"] == nom_cajon:
                                c["saldo"] = round(c.get("saldo", 0.0) + delta, 2)
                                break

                    nueva_fila = pd.DataFrame([{
                        "id": nuevo_id,
                        "mes": mes_sel,
                        "tipo": tipo_limpio,
                        "categoria": categoria,
                        "concepto": concepto_final,
                        "importe": round(float(importe), 2),
                        "origen": origen,
                        "medio_pago": medio_pago,
                        "nota": nota.strip(),
                        "fecha_registro": datetime.now().strftime("%Y-%m-%d %H:%M")
                    }])
                    df_movs = pd.concat([df_movs, nueva_fila], ignore_index=True)

                    guardar_cajas(cajas, f"Apunte {tipo_limpio}: {concepto_final} ({importe:.2f} €)")
                    guardar_movimientos(df_movs, f"Nuevo apunte {mes_sel}: {concepto_final}")

                    msg_ok = f"✅ {tipo_limpio} de **{importe:.2f} €** guardado en **{formatear_mes(mes_sel)}** ({origen})."
                    if vencimiento_liquidado:
                        msg_ok += f" Alerta **{vencimiento_liquidado}** marcada como pagada."
                    st.success(msg_ok)
                    st.rerun()

    # =========================================================================
    # PESTAÑA 2: 📊 MES EN CURSO (Gráfico, Semáforo y Buscador)
    # =========================================================================
    with tabs[1]:
        st.subheader("📊 Resumen y Control del Mes")

        mes_actual_str = datetime.now().strftime("%Y-%m")
        meses_en_datos = sorted(df_movs["mes"].dropna().unique().tolist(), reverse=True) if not df_movs.empty else []
        if mes_actual_str not in meses_en_datos:
            meses_en_datos.insert(0, mes_actual_str)

        mes_consulta = st.selectbox("Selecciona el mes a consultar:", meses_en_datos, index=0, format_func=formatear_mes)

        df_mes = df_movs[df_movs["mes"] == mes_consulta].copy() if not df_movs.empty else pd.DataFrame()

        if df_mes.empty:
            st.info(f"📭 No hay apuntes registrados todavía en **{formatear_mes(mes_consulta)}**.")
        else:
            df_mes["importe"] = pd.to_numeric(df_mes["importe"], errors="coerce").fillna(0.0)

            ingresos_mes = df_mes[df_mes["tipo"] == "Ingreso"]["importe"].sum()
            gastos_brutos = df_mes[df_mes["tipo"] == "Gasto"]["importe"].sum()
            devoluciones_mes = df_mes[df_mes["tipo"] == "Devolución"]["importe"].sum()
            gastos_netos = round(gastos_brutos - devoluciones_mes, 2)
            neto_mes = round(ingresos_mes - gastos_netos, 2)

            m1, m2, m3 = st.columns(3)
            with m1:
                st.metric("💰 Ingresos", f"{ingresos_mes:,.2f} €")
            with m2:
                st.metric("💸 Gastos Netos", f"{gastos_netos:,.2f} €")
            with m3:
                st.metric("⚖️ Balance Mes", f"{neto_mes:,.2f} €")

            if neto_mes < 0:
                st.caption("ℹ️ *Mes con saldo neto negativo: si los ingresos entran a mitad/final de mes o hubo un gasto puntual, el saldo vivo en banco/huchas lo absorbe con normalidad.*")

            df_gastos_cat = df_mes[df_mes["tipo"].isin(["Gasto", "Devolución"])].copy()
            if not df_gastos_cat.empty:
                df_gastos_cat["importe_signed"] = df_gastos_cat.apply(
                    lambda r: r["importe"] if r["tipo"] == "Gasto" else -r["importe"], axis=1
                )
                gasto_por_cat = df_gastos_cat.groupby("categoria")["importe_signed"].sum().reset_index()
                gasto_por_cat = gasto_por_cat[gasto_por_cat["importe_signed"] > 0].sort_values("importe_signed", ascending=False)
            else:
                gasto_por_cat = pd.DataFrame(columns=["categoria", "importe_signed"])

            # A) Gráfico Donut de Gastos del Mes
            if not gasto_por_cat.empty:
                fig_donut = px.pie(
                    gasto_por_cat,
                    values="importe_signed",
                    names="categoria",
                    hole=0.45,
                    title=f"Distribución de Gastos ({formatear_mes(mes_consulta)})"
                )
                fig_donut.update_traces(textposition="inside", textinfo="percent+label")
                fig_donut.update_layout(showlegend=False, margin=dict(t=40, b=10, l=10, r=10))
                st.plotly_chart(fig_donut, use_container_width=True)

            # B) Semáforo frente al Presupuesto Variable
            st.markdown("### 🚦 Semáforo de Presupuesto")
            topes_var = presupuesto.get("gastos_variables", {})
            mapa_gasto = dict(zip(gasto_por_cat["categoria"], gasto_por_cat["importe_signed"])) if not gasto_por_cat.empty else {}

            hay_semaforos = False
            for cat_v, tope in topes_var.items():
                tope_f = float(tope)
                gastado = float(mapa_gasto.get(cat_v, 0.0))
                if tope_f > 0 or gastado > 0:
                    hay_semaforos = True
                    if tope_f > 0:
                        ratio = gastado / tope_f
                        if ratio < 0.80:
                            icono = "🟢"
                        elif ratio <= 1.00:
                            icono = "🟡"
                        else:
                            icono = "🔴"
                        st.write(f"{icono} **{cat_v}:** {gastado:,.2f} € / {tope_f:,.2f} € ({ratio * 100:.0f}%)")
                        st.progress(min(ratio, 1.0))
                    else:
                        st.write(f"⚪ **{cat_v}:** {gastado:,.2f} € *(sin tope asignado en presupuesto)*")

            if not hay_semaforos:
                st.caption("Sin gastos variables registrados este mes.")

            st.divider()

            # C) Buscador Instantáneo y Lista de Apuntes
            st.markdown("### 🔎 Buscador y Movimientos del Mes")
            busqueda = st.text_input("Buscar por comercio, categoría o nota:", placeholder="Ej: Mercadona, Taller, Luz...")

            df_vista = df_mes.copy()
            if busqueda.strip():
                q = busqueda.strip().lower()
                mask = (
                    df_vista["concepto"].astype(str).str.lower().str.contains(q, na=False)
                    | df_vista["categoria"].astype(str).str.lower().str.contains(q, na=False)
                    | df_vista["nota"].astype(str).str.lower().str.contains(q, na=False)
                )
                df_vista = df_vista[mask]
                total_filtrado = df_vista["importe"].sum()
                st.info(f"🔍 **{len(df_vista)} resultados** para «{busqueda}» — Suma total: **{total_filtrado:,.2f} €**")

            cols_mostrar = ["tipo", "categoria", "concepto", "importe", "origen", "medio_pago", "nota"]
            st.dataframe(
                df_vista[cols_mostrar].iloc[::-1],
                use_container_width=True,
                hide_index=True
            )

            # D) Corrección rápida (mover de mes o eliminar apunte erróneo)
            with st.expander("🛠️ Corregir o eliminar un apunte de este mes"):
                opciones_corr = {
                    f"{row['tipo']} | {row['concepto']} ({row['importe']:.2f} €) [{row['id'][-4:]}]": row["id"]
                    for _, row in df_mes.iterrows()
                }
                if opciones_corr:
                    sel_label = st.selectbox("Elige el apunte:", list(opciones_corr.keys()))
                    id_sel = opciones_corr[sel_label]
                    c_corr1, c_corr2 = st.columns(2)
                    with c_corr1:
                        meses_mover = sorted(list(set(meses_disponibles + meses_en_datos)), reverse=True)
                        idx_def = meses_mover.index(mes_consulta) if mes_consulta in meses_mover else 0
                        nuevo_mes = st.selectbox("Cambiar al mes:", meses_mover, index=idx_def, format_func=formatear_mes)
                        if st.button("📅 Mover de mes"):
                            df_movs.loc[df_movs["id"] == id_sel, "mes"] = nuevo_mes
                            guardar_movimientos(df_movs, f"Mover apunte {id_sel} a {nuevo_mes}")
                            st.success(f"✅ Apunte movido a {formatear_mes(nuevo_mes)}.")
                            st.rerun()
                    with c_corr2:
                        st.write("")
                        st.write("")
                        if st.button("🗑️ Eliminar apunte y revertir saldo", type="secondary"):
                            fila_b = df_movs[df_movs["id"] == id_sel].iloc[0]
                            imp_b = float(fila_b["importe"])
                            rev = -imp_b if fila_b["tipo"] in ("Ingreso", "Devolución") else imp_b
                            orig_b = str(fila_b["origen"])

                            if orig_b == "Día a Día":
                                cajas["dia_a_dia"] = round(cajas.get("dia_a_dia", 0.0) + rev, 2)
                            elif orig_b == "Tarjeta Regalo":
                                cajas["tarjeta_regalo"] = round(cajas.get("tarjeta_regalo", 0.0) + rev, 2)
                            elif orig_b == "Provisión de Fondos":
                                cajas["provision"] = round(cajas.get("provision", 0.0) + rev, 2)
                            elif orig_b == "Fondo de Emergencia":
                                cajas["emergencia"] = round(cajas.get("emergencia", 0.0) + rev, 2)
                            elif orig_b == "Inversiones":
                                cajas["inversiones"] = round(cajas.get("inversiones", 0.0) + rev, 2)
                            elif orig_b.startswith("Cajón: "):
                                nom_c = orig_b.replace("Cajón: ", "", 1)
                                for c in cajas.get("cajones", []):
                                    if c["nombre"] == nom_c:
                                        c["saldo"] = round(c.get("saldo", 0.0) + rev, 2)
                                        break

                            df_movs = df_movs[df_movs["id"] != id_sel].reset_index(drop=True)
                            guardar_cajas(cajas, f"Reversión por borrado de apunte {id_sel}")
                            guardar_movimientos(df_movs, f"Borrado apunte {id_sel}")
                            st.success("🗑️ Apunte eliminado y saldo revertido.")
                            st.rerun()

    # =========================================================================
    # PESTAÑA 3: ⚙️ FIJOS, CAJONES Y ALERTAS
    # =========================================================================
    with tabs[2]:
        st.subheader("⚙️ Fijos, Cajones y Configuración")

        # 1. RECIBOS FIJOS MENSUALES
        st.markdown("### 📅 Gastos Fijos Mensuales")
        mes_fijos_sel = st.selectbox("Mes al que imputar los fijos:", meses_disponibles, index=0, format_func=formatear_mes, key="mes_fijos_input")
        fijos_activos = [f for f in fijos if f.get("activo", True)]
        total_fijos_est = sum(float(f.get("importe", 0.0)) for f in fijos_activos)

        if st.button(f"⚡ Generar {len(fijos_activos)} Fijos de {formatear_mes(mes_fijos_sel)} ({total_fijos_est:,.2f} €)", type="primary", use_container_width=True):
            ya_existen = False
            if not df_movs.empty:
                ya_existen = not df_movs[(df_movs["mes"] == mes_fijos_sel) & (df_movs["medio_pago"] == "Recibo Fijo")].empty

            if ya_existen:
                st.warning(f"⚠️ Ya se generaron recibos fijos en **{formatear_mes(mes_fijos_sel)}**. Si quieres añadir uno suelto, hazlo desde '⚡ Apuntar'.")
            elif not fijos_activos:
                st.info("No hay recibos fijos activos configurados.")
            else:
                nuevas_filas = []
                base_ts = datetime.now()
                for idx, f_item in enumerate(fijos_activos):
                    imp_f = round(float(f_item["importe"]), 2)
                    nuevas_filas.append({
                        "id": f"{base_ts.strftime('%Y%m%d%H%M%S')}{idx:04d}",
                        "mes": mes_fijos_sel,
                        "tipo": "Gasto",
                        "categoria": f_item["categoria"],
                        "concepto": f_item["concepto"],
                        "importe": imp_f,
                        "origen": "Día a Día",
                        "medio_pago": "Recibo Fijo",
                        "nota": "Generación automática mensual",
                        "fecha_registro": base_ts.strftime("%Y-%m-%d %H:%M")
                    })
                df_movs = pd.concat([df_movs, pd.DataFrame(nuevas_filas)], ignore_index=True)
                cajas["dia_a_dia"] = round(float(cajas.get("dia_a_dia", 0.0)) - total_fijos_est, 2)

                guardar_cajas(cajas, f"Fijos generados {mes_fijos_sel} (-{total_fijos_est:.2f} €)")
                guardar_movimientos(df_movs, f"Carga fijos {mes_fijos_sel}")
                st.success(f"✅ {len(fijos_activos)} recibos fijos cargados en **{formatear_mes(mes_fijos_sel)}** y descontados de Día a Día.")
                st.rerun()

        with st.expander("✏️ Editar o añadir recibos fijos"):
            if fijos:
                df_fijos_edit = st.data_editor(
                    pd.DataFrame(fijos),
                    num_rows="dynamic",
                    use_container_width=True,
                    key="editor_fijos"
                )
                if st.button("💾 Guardar cambios en Fijos"):
                    df_fijos_clean = df_fijos_edit.dropna(subset=["concepto"]).copy()
                    df_fijos_clean["categoria"] = df_fijos_clean["categoria"].fillna(df_fijos_clean["concepto"])
                    df_fijos_clean["importe"] = pd.to_numeric(df_fijos_clean["importe"], errors="coerce").fillna(0.0)
                    df_fijos_clean["activo"] = df_fijos_clean["activo"].fillna(True).astype(bool)
                    nueva_lista_fijos = df_fijos_clean.to_dict(orient="records")
                    guardar_json("config_fijos.json", nueva_lista_fijos, "Actualización de recibos fijos")
                    st.success("✅ Lista de fijos actualizada.")
                    st.rerun()

        st.divider()

        # 2. CAJONES DE AHORRO (METAS ESPECÍFICAS)
        st.markdown("### 🎯 Cajones de Ahorro (Metas)")
        cajones_act = cajas.get("cajones", [])

        if not cajones_act:
            st.caption("No tienes cajones creados todavía (ej: Vacaciones, Navidad, Electrodomésticos).")
        else:
            for caj in cajones_act:
                sal_c = float(caj.get("saldo", 0.0))
                obj_c = float(caj.get("objetivo", 1.0))
                prog = min(sal_c / obj_c, 1.0) if obj_c > 0 else 0.0
                st.write(f"**{caj['nombre']}:** {sal_c:,.2f} € / {obj_c:,.2f} € ({prog * 100:.0f}%)")
                st.progress(prog)

        col_cj1, col_cj2 = st.columns(2)
        with col_cj1:
            with st.expander("➕ Crear nuevo cajón"):
                with st.form("form_nuevo_cajon", clear_on_submit=True):
                    nom_cj = st.text_input("Nombre del cajón:", placeholder="Ej: Vacaciones")
                    obj_cj = st.number_input("Objetivo (€):", min_value=10.0, value=500.0, step=50.0)
                    if st.form_submit_button("Crear Cajón"):
                        if nom_cj.strip():
                            cajones_act.append({
                                "nombre": nom_cj.strip(),
                                "objetivo": float(obj_cj),
                                "saldo": 0.0
                            })
                            cajas["cajones"] = cajones_act
                            guardar_cajas(cajas, f"Nuevo cajón: {nom_cj.strip()}")
                            st.success(f"✅ Cajón '{nom_cj.strip()}' creado.")
                            st.rerun()

        with col_cj2:
            if cajones_act:
                with st.expander("💸 Mover dinero con un cajón"):
                    nombres_cj = [c["nombre"] for c in cajones_act]
                    cj_sel = st.selectbox("Elige cajón:", nombres_cj, key="sel_mov_cajon")
                    accion_cj = st.radio("Acción:", ["Apartar desde Día a Día", "Devolver a Día a Día", "Cerrar y devolver saldo"], key="rad_cj")
                    imp_cj = st.number_input("Importe (€):", min_value=0.0, value=50.0, step=10.0, key="imp_cj")
                    if st.button("Aplicar movimiento en Cajón"):
                        for idx_c, c in enumerate(cajones_act):
                            if c["nombre"] == cj_sel:
                                if accion_cj == "Apartar desde Día a Día" and imp_cj > 0:
                                    c["saldo"] = round(c["saldo"] + imp_cj, 2)
                                    cajas["dia_a_dia"] = round(cajas.get("dia_a_dia", 0.0) - imp_cj, 2)
                                elif accion_cj == "Devolver a Día a Día" and imp_cj > 0:
                                    monto = min(imp_cj, float(c["saldo"]))
                                    c["saldo"] = round(c["saldo"] - monto, 2)
                                    cajas["dia_a_dia"] = round(cajas.get("dia_a_dia", 0.0) + monto, 2)
                                elif accion_cj == "Cerrar y devolver saldo":
                                    cajas["dia_a_dia"] = round(cajas.get("dia_a_dia", 0.0) + float(c["saldo"]), 2)
                                    cajones_act.pop(idx_c)
                                break
                        cajas["cajones"] = cajones_act
                        guardar_cajas(cajas, f"Movimiento en cajón {cj_sel}")
                        st.success("✅ Cajón actualizado.")
                        st.rerun()

        st.divider()

        # 3. VENCIMIENTOS CÍCLICOS (PROVISIÓN DE FONDOS)
        st.markdown("### 🔔 Alertas Cíclicas y Bolsas Anuales (Provisión)")
        bolsas_flex = [v for v in vencimientos if int(v.get("mes_previsto", 0)) == 0]
        if bolsas_flex:
            st.caption("📦 **Bolsas anuales sin fecha fija** *(se descuentan de Provisión automáticamente sin lanzar alertas de fecha)*:")
            anio_curso = str(datetime.now().year)
            for bf in bolsas_flex:
                cat_bf = str(bf.get("categoria", "")).strip()
                est_bf = float(bf.get("importe_estimado", 0.0))
                gastado_bf = 0.0
                if not df_movs.empty:
                    df_bf = df_movs[
                        df_movs["mes"].astype(str).str.startswith(anio_curso)
                        & (df_movs["categoria"] == cat_bf)
                        & (df_movs["tipo"].isin(["Gasto", "Devolución"]))
                    ].copy()
                    if not df_bf.empty:
                        df_bf["importe"] = pd.to_numeric(df_bf["importe"], errors="coerce").fillna(0.0)
                        g_b = df_bf[df_bf["tipo"] == "Gasto"]["importe"].sum()
                        d_b = df_bf[df_bf["tipo"] == "Devolución"]["importe"].sum()
                        gastado_bf = round(g_b - d_b, 2)
                ratio_bf = (gastado_bf / est_bf) if est_bf > 0 else 0.0
                icono_bf = "🟢" if ratio_bf <= 0.85 else ("🟡" if ratio_bf <= 1.0 else "🔴")
                st.write(f"{icono_bf} **{bf['nombre']} ({anio_curso}):** {gastado_bf:,.2f} € / {est_bf:,.2f} € ({ratio_bf * 100:.0f}%)")
                if est_bf > 0:
                    st.progress(min(max(ratio_bf, 0.0), 1.0))

        if vencimientos:
            nombres_venc = [
                f"{v['nombre']} ({nombre_mes_num(v['mes_previsto'])} — ~{float(v['importe_estimado']):.2f} €)"
                for v in vencimientos
            ]
            v_sel_txt = st.selectbox("Selecciona un recibo cíclico para liquidar:", nombres_venc)
            v_idx = nombres_venc.index(v_sel_txt)
            v_obj = vencimientos[v_idx]

            col_v1, col_v2 = st.columns(2)
            with col_v1:
                imp_real_v = st.number_input("Importe real pagado (€):", min_value=0.01, value=float(v_obj["importe_estimado"]), step=1.0, key="imp_venc")
            with col_v2:
                mes_v_pago = st.selectbox("Mes de imputación:", meses_disponibles, index=0, format_func=formatear_mes, key="mes_venc")

            if st.button("✅ Marcar como Pagado desde Provisión", use_container_width=True):
                cajas["provision"] = round(float(cajas.get("provision", 0.0)) - float(imp_real_v), 2)
                vencimientos[v_idx]["ultimo_pago"] = datetime.now().strftime("%Y-%m-%d")

                nueva_fila_v = pd.DataFrame([{
                    "id": datetime.now().strftime("%Y%m%d%H%M%S%f")[:18],
                    "mes": mes_v_pago,
                    "tipo": "Gasto",
                    "categoria": v_obj["categoria"],
                    "concepto": v_obj["nombre"],
                    "importe": round(float(imp_real_v), 2),
                    "origen": "Provisión de Fondos",
                    "medio_pago": "Cargo Provisión",
                    "nota": "Vencimiento cíclico liquidado",
                    "fecha_registro": datetime.now().strftime("%Y-%m-%d %H:%M")
                }])
                df_movs = pd.concat([df_movs, nueva_fila_v], ignore_index=True)

                guardar_cajas(cajas, f"Pago provisión: {v_obj['nombre']} (-{imp_real_v:.2f} €)")
                guardar_json("vencimientos.json", vencimientos, f"Vencimiento pagado: {v_obj['nombre']}")
                guardar_movimientos(df_movs, f"Pago vencimiento {v_obj['nombre']}")
                st.success(f"✅ {v_obj['nombre']} marcado como pagado desde Provisión en {formatear_mes(mes_v_pago)}.")
                st.rerun()

        with st.expander("✏️ Editar calendario de vencimientos (y recalcular Provisión)"):
            st.caption("💡 Pon **0** en `mes_previsto` para gastos sin fecha fija (ej. Sellos, Agua): sumarán en la cuota mensual de Provisión y se descontarán de ella automáticamente, sin alertas de fecha en la cabecera.")
            if vencimientos:
                df_venc_edit = st.data_editor(
                    pd.DataFrame(vencimientos),
                    num_rows="dynamic",
                    use_container_width=True,
                    key="editor_vencimientos"
                )
                if st.button("💾 Guardar Vencimientos y Recalcular Cuota"):
                    df_v_clean = df_venc_edit.dropna(subset=["nombre"]).copy()
                    df_v_clean["categoria"] = df_v_clean["categoria"].fillna("Varios / Gestiones")
                    df_v_clean["mes_previsto"] = pd.to_numeric(df_v_clean["mes_previsto"], errors="coerce").fillna(0).astype(int).clip(0, 12)
                    df_v_clean["importe_estimado"] = pd.to_numeric(df_v_clean["importe_estimado"], errors="coerce").fillna(0.0)
                    df_v_clean["ultimo_pago"] = df_v_clean["ultimo_pago"].fillna("").astype(str)
                    nueva_lista_v = df_v_clean.to_dict(orient="records")
                    total_anual_v = sum(float(x.get("importe_estimado", 0.0)) for x in nueva_lista_v)
                    nueva_cuota = round(total_anual_v / 12.0, 2)
                    cajas["cuota_provision_mensual"] = nueva_cuota
                    guardar_json("vencimientos.json", nueva_lista_v, "Actualización calendario vencimientos")
                    guardar_cajas(cajas, f"Recálculo cuota provisión: {nueva_cuota:.2f} €/mes")
                    st.success(f"✅ Vencimientos guardados. Nueva cuota mensual sugerida de Provisión: **{nueva_cuota:,.2f} €/mes**.")
                    st.rerun()

        st.divider()

        # 4. PRESUPUESTO VIVO Y CATEGORÍAS EDITABLES
        st.markdown("### 🚦 Presupuesto Mensual y Categorías")
        with st.expander("✏️ Ajustar topes del semáforo o añadir nuevas categorías"):
            topes_actuales = presupuesto.get("gastos_variables", {})
            df_pres_edit = st.data_editor(
                pd.DataFrame([{"Categoría": k, "Tope Mensual (€)": float(v)} for k, v in topes_actuales.items()]),
                num_rows="dynamic",
                use_container_width=True,
                key="editor_presupuesto"
            )
            if st.button("💾 Guardar Presupuesto y Categorías"):
                nuevo_dict_var = {}
                df_p_clean = df_pres_edit.dropna(subset=["Categoría"]).copy()
                df_p_clean["Tope Mensual (€)"] = pd.to_numeric(df_p_clean["Tope Mensual (€)"], errors="coerce").fillna(0.0)
                for _, row_p in df_p_clean.iterrows():
                    cat_nom = str(row_p["Categoría"]).strip()
                    if cat_nom:
                        nuevo_dict_var[cat_nom] = round(float(row_p["Tope Mensual (€)"]), 2)
                presupuesto["gastos_variables"] = nuevo_dict_var
                guardar_json("presupuesto.json", presupuesto, "Actualización de presupuesto y categorías")
                st.success("✅ Presupuesto actualizado correctamente.")
                st.rerun()

    # =========================================================================
    # PESTAÑA 4: 📈 AUDITORÍA Y RESPALDO
    # =========================================================================
    with tabs[3]:
        st.subheader("📈 Auditoría, Cuadre y Respaldo")

        st.markdown("### 📊 Evolución Mensual")
        if df_movs.empty:
            st.info("Aún no hay suficientes movimientos para mostrar la comparativa mensual.")
        else:
            df_comp = df_movs.copy()
            df_comp["importe"] = pd.to_numeric(df_comp["importe"], errors="coerce").fillna(0.0)

            resumen_meses = []
            for mes_k, grupo in df_comp.groupby("mes"):
                ing = grupo[grupo["tipo"] == "Ingreso"]["importe"].sum()
                gas = grupo[grupo["tipo"] == "Gasto"]["importe"].sum()
                dev = grupo[grupo["tipo"] == "Devolución"]["importe"].sum()
                gas_neto = round(gas - dev, 2)
                resumen_meses.append({
                    "mes_orden": mes_k,
                    "Mes": formatear_mes(mes_k),
                    "Ingresos": round(ing, 2),
                    "Gastos Netos": gas_neto,
                    "Balance": round(ing - gas_neto, 2)
                })

            df_res = pd.DataFrame(resumen_meses).sort_values("mes_orden")
            fig_bar = px.bar(
                df_res,
                x="Mes",
                y=["Ingresos", "Gastos Netos"],
                barmode="group",
                title="Ingresos vs. Gastos Netos por Mes"
            )
            fig_bar.update_layout(margin=dict(t=40, b=10, l=10, r=10))
            st.plotly_chart(fig_bar, use_container_width=True)
            st.dataframe(df_res[["Mes", "Ingresos", "Gastos Netos", "Balance"]].iloc[::-1], use_container_width=True, hide_index=True)

        st.divider()

        st.markdown("### 🏦 Cuadrar Saldo con el Banco")
        st.caption("Si hay un pequeño descuadre por cafés o redondeos, pon aquí el saldo real que ves hoy en tu banco.")

        bolsa_cuadre = st.selectbox("Bolsa a ajustar:", ["Día a Día", "Tarjeta Regalo"], key="bolsa_cuadre")
        saldo_actual_b = float(cajas.get("dia_a_dia" if bolsa_cuadre == "Día a Día" else "tarjeta_regalo", 0.0))

        with st.form("form_cuadre_banco"):
            saldo_real_banco = st.number_input(
                f"Saldo real actual en {bolsa_cuadre} (€):",
                value=saldo_actual_b,
                step=1.0,
                format="%.2f"
            )
            registrar_ajuste = st.checkbox("Registrar diferencia como apunte en el mes actual", value=True)
            if st.form_submit_button("⚖️ Aplicar Cuadre", use_container_width=True):
                diff = round(float(saldo_real_banco) - saldo_actual_b, 2)
                if diff == 0:
                    st.info("El saldo ya coincide exactamente.")
                else:
                    if bolsa_cuadre == "Día a Día":
                        cajas["dia_a_dia"] = round(float(saldo_real_banco), 2)
                    else:
                        cajas["tarjeta_regalo"] = round(float(saldo_real_banco), 2)

                    if registrar_ajuste:
                        fila_aj = pd.DataFrame([{
                            "id": datetime.now().strftime("%Y%m%d%H%M%S%f")[:18],
                            "mes": datetime.now().strftime("%Y-%m"),
                            "tipo": "Ingreso" if diff > 0 else "Gasto",
                            "categoria": "Varios / Gestiones",
                            "concepto": f"Cuadre de saldo ({bolsa_cuadre})",
                            "importe": abs(diff),
                            "origen": bolsa_cuadre,
                            "medio_pago": "Ajuste Manual",
                            "nota": f"Ajuste de {saldo_actual_b:.2f} € a {saldo_real_banco:.2f} €",
                            "fecha_registro": datetime.now().strftime("%Y-%m-%d %H:%M")
                        }])
                        df_movs = pd.concat([df_movs, fila_aj], ignore_index=True)
                        guardar_movimientos(df_movs, f"Cuadre saldo {bolsa_cuadre}: {diff:+.2f} €")

                    guardar_cajas(cajas, f"Cuadre {bolsa_cuadre} a {saldo_real_banco:.2f} €")
                    st.success(f"✅ Saldo de **{bolsa_cuadre}** actualizado a **{saldo_real_banco:,.2f} €** (ajuste: {diff:+.2f} €).")
                    st.rerun()

        st.divider()

        st.markdown("### 📥 Copia de Seguridad")
        col_d1, col_d2 = st.columns(2)
        with col_d1:
            csv_bytes = df_movs.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                "⬇️ Descargar Movimientos (.csv)",
                data=csv_bytes,
                file_name=f"movimientos_finanzas_{datetime.now().strftime('%Y%m%d')}.csv",
                mime="text/csv",
                use_container_width=True
            )
        with col_d2:
            respaldo_json = json.dumps({
                "cajas": cajas,
                "fijos": fijos,
                "presupuesto": presupuesto,
                "vencimientos": vencimientos
            }, ensure_ascii=False, indent=2).encode("utf-8")
            st.download_button(
                "⬇️ Descargar Configuración (.json)",
                data=respaldo_json,
                file_name=f"config_finanzas_{datetime.now().strftime('%Y%m%d')}.json",
                mime="application/json",
                use_container_width=True
            )

    # =========================================================================
    # PESTAÑA 5: 🔒 PANEL PRIVADO (Solo visible con CLAVE_PRIVADA)
    # =========================================================================
    if perfil == "privado":
        with tabs[4]:
            st.subheader("🔒 Panel Privado: Reservas e Inversiones")

            emerg_val = float(cajas.get("emergencia", 0.0))
            coste_basico = float(cajas.get("coste_basico_mensual", 1350.0))
            meses_colchon = emerg_val / coste_basico if coste_basico > 0 else 0.0
            cuota_prov = float(cajas.get("cuota_provision_mensual", 286.38))

            p1, p2, p3 = st.columns(3)
            with p1:
                st.metric("🛡️ Colchón Emergencia", f"{meses_colchon:.1f} meses")
            with p2:
                st.metric("🔄 Cuota Provisión/mes", f"{cuota_prov:,.2f} €")
            with p3:
                st.metric("📈 Inversiones (XTB / Otros)", f"{float(cajas.get('inversiones', 0.0)):,.2f} €")

            st.divider()

            st.markdown("### 🔄 Aportar Cuota a Provisión de Fondos")
            if st.button(f"➡️ Traspasar cuota mensual ({cuota_prov:,.2f} €) de Día a Día a Provisión", type="primary", use_container_width=True):
                cajas["dia_a_dia"] = round(float(cajas.get("dia_a_dia", 0.0)) - cuota_prov, 2)
                cajas["provision"] = round(float(cajas.get("provision", 0.0)) + cuota_prov, 2)
                guardar_cajas(cajas, f"Traspaso cuota provisión ({cuota_prov:.2f} €)")
                st.success(f"✅ Traspasados **{cuota_prov:,.2f} €** de Día a Día a Provisión.")
                st.rerun()

            st.markdown("### 🔁 Traspasos entre Bolsas")
            bolsas_priv = {
                "Día a Día": "dia_a_dia",
                "Provisión de Fondos": "provision",
                "Fondo de Emergencia": "emergencia",
                "Inversiones": "inversiones",
                "Tarjeta Regalo": "tarjeta_regalo",
            }
            with st.form("form_traspaso_privado"):
                t1, t2, t3 = st.columns(3)
                with t1:
                    origen_t = st.selectbox("Desde:", list(bolsas_priv.keys()), index=0)
                with t2:
                    destino_t = st.selectbox("Hacia:", list(bolsas_priv.keys()), index=2)
                with t3:
                    imp_t = st.number_input("Importe (€):", min_value=0.01, value=100.0, step=10.0)

                if st.form_submit_button("Ejecutar Traspaso", use_container_width=True):
                    if origen_t == destino_t:
                        st.warning("El origen y el destino no pueden ser iguales.")
                    else:
                        k_orig = bolsas_priv[origen_t]
                        k_dest = bolsas_priv[destino_t]
                        cajas[k_orig] = round(float(cajas.get(k_orig, 0.0)) - float(imp_t), 2)
                        cajas[k_dest] = round(float(cajas.get(k_dest, 0.0)) + float(imp_t), 2)
                        guardar_cajas(cajas, f"Traspaso {origen_t} -> {destino_t}: {imp_t:.2f} €")
                        st.success(f"✅ Traspasados **{imp_t:,.2f} €** de {origen_t} a {destino_t}.")
                        st.rerun()

            with st.expander("⚙️ Editar saldos iniciales y parámetros (Emergencia, Provisión, Inversiones)"):
                with st.form("form_ajuste_privado"):
                    n_prov = st.number_input("Saldo Provisión (€):", value=float(cajas.get("provision", 0.0)), step=10.0)
                    n_emerg = st.number_input("Saldo Fondo de Emergencia (€):", value=float(cajas.get("emergencia", 0.0)), step=50.0)
                    n_inv = st.number_input("Valor actual Inversiones (€):", value=float(cajas.get("inversiones", 0.0)), step=50.0)
                    n_cuota = st.number_input("Cuota mensual Provisión (€):", value=cuota_prov, step=5.0)
                    n_coste = st.number_input("Coste básico mensual para calcular meses de colchón (€):", value=coste_basico, step=50.0)

                    if st.form_submit_button("💾 Guardar Ajustes Privados", use_container_width=True):
                        cajas["provision"] = round(float(n_prov), 2)
                        cajas["emergencia"] = round(float(n_emerg), 2)
                        cajas["inversiones"] = round(float(n_inv), 2)
                        cajas["cuota_provision_mensual"] = round(float(n_cuota), 2)
                        cajas["coste_basico_mensual"] = round(float(n_coste), 2)
                        guardar_cajas(cajas, "Ajuste manual desde Panel Privado")
                        st.success("✅ Saldos y parámetros privados guardados.")
                        st.rerun()


if __name__ == "__main__":
    main()
