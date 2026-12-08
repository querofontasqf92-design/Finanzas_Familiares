import os
import io
import json
import base64
import urllib.request
import urllib.error
from datetime import datetime
import pandas as pd
import streamlit as st

RUTA_BASE = os.path.dirname(os.path.abspath(__file__))
DIR_DATA = os.path.join(RUTA_BASE, "data")

COLUMNAS_MOVIMIENTOS = [
    "id", "mes", "tipo", "categoria", "concepto",
    "importe", "origen", "medio_pago", "nota", "fecha_registro"
]


# =============================================================================
# CONEXIÓN SEGURA CON GITHUB PRIVADO
# =============================================================================
def obtener_credenciales_github():
    token = None
    repo = None
    try:
        if hasattr(st, "secrets"):
            token = st.secrets.get("GITHUB_TOKEN", None)
            repo = st.secrets.get("GITHUB_REPO", None)
    except Exception:
        pass
    return token, repo


def github_api_request(url: str, token: str, data: dict = None, method: str = "GET"):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "Streamlit-Finanzas-App"
    }
    req_data = json.dumps(data).encode("utf-8") if data else None
    req = urllib.request.Request(url, data=req_data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError:
        return None
    except Exception:
        return None


def github_obtener_archivo(path_rel: str) -> tuple:
    token, repo = obtener_credenciales_github()
    if not token or not repo:
        return None, None
    path_clean = path_rel.replace("\\", "/").lstrip("/")
    url = f"https://api.github.com/repos/{repo}/contents/{path_clean}"
    res = github_api_request(url, token, method="GET")
    if res and "content" in res and "sha" in res:
        try:
            content_bytes = base64.b64decode(res["content"])
            return content_bytes.decode("utf-8"), res["sha"]
        except Exception:
            return None, None
    return None, None


def github_guardar_archivo(path_rel: str, contenido_str: str, mensaje: str = "Actualización desde App") -> bool:
    token, repo = obtener_credenciales_github()
    if not token or not repo:
        return False
    path_clean = path_rel.replace("\\", "/").lstrip("/")
    url = f"https://api.github.com/repos/{repo}/contents/{path_clean}"
    _, sha_existente = github_obtener_archivo(path_clean)

    b64_content = base64.b64encode(contenido_str.encode("utf-8")).decode("utf-8")
    payload = {
        "message": f"[AutoSync] {mensaje} ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
        "content": b64_content
    }
    if sha_existente:
        payload["sha"] = sha_existente

    res = github_api_request(url, token, data=payload, method="PUT")
    return bool(res and "content" in res)


# =============================================================================
# LECTURA Y ESCRITURA DE ARCHIVOS JSON (GitHub + caché local en data/)
# =============================================================================
def cargar_json(nombre_archivo: str, defecto):
    path_rel = f"data/{nombre_archivo}"
    ruta_local = os.path.join(DIR_DATA, nombre_archivo)

    # 1. Intentar descargar de GitHub primero
    contenido_gh, _ = github_obtener_archivo(path_rel)
    if contenido_gh:
        try:
            datos = json.loads(contenido_gh)
            os.makedirs(DIR_DATA, exist_ok=True)
            with open(ruta_local, "w", encoding="utf-8") as f:
                f.write(contenido_gh)
            return datos
        except Exception:
            pass

    # 2. Respaldo en disco local
    if os.path.exists(ruta_local):
        try:
            with open(ruta_local, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass

    return defecto


def guardar_json(nombre_archivo: str, datos, mensaje: str = "Actualización JSON") -> bool:
    path_rel = f"data/{nombre_archivo}"
    ruta_local = os.path.join(DIR_DATA, nombre_archivo)
    contenido_str = json.dumps(datos, ensure_ascii=False, indent=4)

    # Guardar siempre en local
    os.makedirs(DIR_DATA, exist_ok=True)
    with open(ruta_local, "w", encoding="utf-8") as f:
        f.write(contenido_str)

    # Sincronizar con GitHub
    return github_guardar_archivo(path_rel, contenido_str, mensaje)


# =============================================================================
# LECTURA Y ESCRITURA DE MOVIMIENTOS (CSV)
# =============================================================================
def cargar_movimientos() -> pd.DataFrame:
    path_rel = "data/movimientos.csv"
    ruta_local = os.path.join(DIR_DATA, "movimientos.csv")

    # 1. Intentar descargar de GitHub primero
    contenido_gh, _ = github_obtener_archivo(path_rel)
    if contenido_gh:
        try:
            df = pd.read_csv(io.StringIO(contenido_gh), dtype={"id": str, "mes": str})
            os.makedirs(DIR_DATA, exist_ok=True)
            with open(ruta_local, "w", encoding="utf-8") as f:
                f.write(contenido_gh)
            for col in COLUMNAS_MOVIMIENTOS:
                if col not in df.columns:
                    df[col] = ""
            return df[COLUMNAS_MOVIMIENTOS]
        except Exception:
            pass

    # 2. Respaldo en disco local
    if os.path.exists(ruta_local):
        try:
            df = pd.read_csv(ruta_local, dtype={"id": str, "mes": str})
            for col in COLUMNAS_MOVIMIENTOS:
                if col not in df.columns:
                    df[col] = ""
            return df[COLUMNAS_MOVIMIENTOS]
        except Exception:
            pass

    return pd.DataFrame(columns=COLUMNAS_MOVIMIENTOS)


def guardar_movimientos(df: pd.DataFrame, mensaje: str = "Actualización movimientos") -> bool:
    path_rel = "data/movimientos.csv"
    ruta_local = os.path.join(DIR_DATA, "movimientos.csv")

    df_limpio = df.copy()
    for col in COLUMNAS_MOVIMIENTOS:
        if col not in df_limpio.columns:
            df_limpio[col] = ""
    df_limpio = df_limpio[COLUMNAS_MOVIMIENTOS]

    contenido_str = df_limpio.to_csv(index=False)

    os.makedirs(DIR_DATA, exist_ok=True)
    with open(ruta_local, "w", encoding="utf-8") as f:
        f.write(contenido_str)

    return github_guardar_archivo(path_rel, contenido_str, mensaje)


# =============================================================================
# ATAJOS DIRECTOS PARA app.py
# =============================================================================
def cargar_cajas() -> dict:
    defecto = {
        "dia_a_dia": 0.0,
        "provision": 0.0,
        "emergencia": 0.0,
        "tarjeta_regalo": 0.0,
        "inversiones": 0.0,
        "cuota_provision_mensual": 286.38,
        "coste_basico_mensual": 1350.0,
        "cajones": []
    }
    return cargar_json("cajas.json", defecto)


def guardar_cajas(cajas: dict, mensaje: str = "Actualización de cajas") -> bool:
    return guardar_json("cajas.json", cajas, mensaje)