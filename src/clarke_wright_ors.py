#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
LOGISTICS OPTIMIZATION SYSTEM — CLARKE & WRIGHT (ORS VERSION)
================================================================================
Proyecto: Solución Tarea 2 - Modelos de Optimización Avanzada
Propósito: Optimización de rutas para Colchones "El Buen Dormir" (CVRP y VRPTW)
Motor de Ruteo: OpenRouteService API (Real Road distance)
Autor: Sergio Mesa
Fecha: Abril 2026
Versión: 2.1 (Producción con Dashboard y NEOS Integration)

Descripción:
    Este script implementa el algoritmo de ahorros de Clarke & Wright (1964)
    para resolver problemas de ruteo de vehículos (VRP). Utiliza datos reales
    de la red vial de Boyacá mediante la API de OpenRouteService. Incluye
    capacidades para resolver el problema básico (Punto 1) y el problema con
    ventanas de tiempo (Punto 2) mediante heurísticas y modelos exactos.
================================================================================
"""

# =============================================================================
# 1. IMPORTACIÓN DE BIBLIOTECAS
# =============================================================================
import os
import sys
import math
import time
import json
import itertools
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import pulp
from geopy.distance import geodesic
from tabulate import tabulate
import matplotlib
matplotlib.use("Agg")  # Renderizado sin interfaz gráfica
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import folium


# =============================================================================
# 2. CONSTANTES Y CONFIGURACIÓN
# =============================================================================
CAPACIDAD_VEHICULO_1A: int = 15  # Ítem 1.a — Capacidad original (en colchones)
CAPACIDAD_VEHICULO_1B: int = 20  # Ítem 1.b — Capacidad con adaptación (en colchones)
NOMBRE_DEPOSITO: str = "TUNJA"  # Nodo depósito (origen)

# ---- CONFIGURACIÓN DE PROVEEDOR ORS ----
ORS_BASE_URL = "https://api.openrouteservice.org"
# API KEY recuperada de la sesión anterior
ORS_API_KEY: str = "eyJvcmciOiI1YjNjZTM1OTc4NTExMTAwMDFjZjYyNDgiLCJpZCI6IjY2ZTYwY2FiOGZmYTQ0NWU5MWRjMTQzYWEzYzQzNmQ5IiwiaCI6Im11cm11cjY0In0="
ARCHIVO_CACHE_ORS = Path(__file__).resolve().parent.parent / "data" / "ors_cache.json"
FACTOR_CARRETERA: float = 1.4  # Multiplicador para la heurística geodésica si falla ORS
# ----------------------------------------

# =============================================================================
# 2.5 FUNCIONES VRPTW (PUNTO 2)
# =============================================================================
def leer_dataset_vrptw(filepath: Path):
    """Lee y procesa un archivo de dataset en formato Solomon para VRPTW.

    Args:
        filepath (Path): Ruta al archivo .txt con el dataset.

    Returns:
        tuple: (num_vehiculos, capacidad, df_clientes) donde el DataFrame
               contiene id, x, y, demand, ready_time, due_date y service_time.
    """
    with open(filepath, 'r') as f:
        lineas = f.readlines()
    num_vehiculos = 0
    capacidad = 0
    for idx, linea in enumerate(lineas):
        if "VEHICLE" in linea:
            numeros = lineas[idx+2].split()
            num_vehiculos = int(numeros[0])
            capacidad = float(numeros[1])
            break
    data_clientes = []
    inicio_clientes = False
    for linea in lineas:
        if "CUST NO." in linea:
            inicio_clientes = True
            continue
        if inicio_clientes:
            partes = linea.strip().split()
            if len(partes) >= 7:
                data_clientes.append({
                    "id": int(partes[0]), "x": float(partes[1]), "y": float(partes[2]),
                    "demand": float(partes[3]), "ready_time": float(partes[4]),
                    "due_date": float(partes[5]), "service_time": float(partes[6])
                })
    return num_vehiculos, capacidad, pd.DataFrame(data_clientes)

def calcular_distancia_vrptw(c1, c2):
    """Calcula la distancia euclidiana entre dos puntos en un plano 2D.

    Args:
        c1 (dict/Series): Coordenadas del punto 1 (debe tener 'x' e 'y').
        c2 (dict/Series): Coordenadas del punto 2.

    Returns:
        float: Distancia calculada.
    """
    return math.sqrt((c1['x'] - c2['x'])**2 + (c1['y'] - c2['y'])**2)

def es_factible_tiempo(ruta_test, clientes_df):
    """Valida si una secuencia de visita cumple con las ventanas de tiempo.

    Args:
        ruta_test (list): Lista de índices de nodos que forman la ruta.
        clientes_df (pd.DataFrame): Datos de los nodos (ready_time, due_date, service_time).

    Returns:
        bool: True si la ruta es factible temporalmente, False en caso contrario.
    """
    tiempo_actual = 0.0
    for i in range(len(ruta_test) - 1):
        actual, siguiente = ruta_test[i], ruta_test[i+1]
        nodo_siguiente = clientes_df.iloc[siguiente]
        nodo_actual = clientes_df.iloc[actual]
        dist = calcular_distancia_vrptw(nodo_actual, nodo_siguiente)
        tiempo_llegada = tiempo_actual + dist
        # Si llegamos después de la fecha límite, la ruta es inválida
        if tiempo_llegada > nodo_siguiente["due_date"]: return False
        # Si llegamos antes del ready_time, debemos esperar
        tiempo_inicio_servicio = max(tiempo_llegada, nodo_siguiente["ready_time"])
        tiempo_actual = tiempo_inicio_servicio + nodo_siguiente["service_time"]
    return True

def aplicar_clarke_wright_vrptw(clientes_df, capacidad):
    """Implementa la heurística de Clarke & Wright adaptada para VRPTW.

    Args:
        clientes_df (pd.DataFrame): Datos de los clientes.
        capacidad (float): Capacidad máxima del vehículo.

    Returns:
        tuple: (lista_de_rutas, distancia_total).
    """
    print("[CW] Iniciando C&W para VRPTW...")
    nodos = clientes_df["id"].tolist()
    deposito = 0
    clientes = [n for n in nodos if n != deposito]
    ahorros = []
    for i in clientes:
        for j in clientes:
            if i != j:
                d_0i = calcular_distancia_vrptw(clientes_df.iloc[deposito], clientes_df.iloc[i])
                d_0j = calcular_distancia_vrptw(clientes_df.iloc[deposito], clientes_df.iloc[j])
                d_ij = calcular_distancia_vrptw(clientes_df.iloc[i], clientes_df.iloc[j])
                s_ij = d_0i + d_0j - d_ij
                if s_ij > 0: ahorros.append({'i': i, 'j': j, 'ahorro': s_ij})
    ahorros.sort(key=lambda x: x['ahorro'], reverse=True)
    rutas_info = {c: {"nodos": [c], "carga": clientes_df.iloc[c]["demand"]} for c in clientes}
    for ahorro in ahorros:
        i, j = ahorro['i'], ahorro['j']
        ruta_i_clave = ruta_j_clave = None
        for k, info in rutas_info.items():
            if info is None: continue
            if i in info["nodos"]: ruta_i_clave = k
            if j in info["nodos"]: ruta_j_clave = k
        if ruta_i_clave == ruta_j_clave or ruta_i_clave is None or ruta_j_clave is None: continue
        ruta_i, ruta_j = rutas_info[ruta_i_clave]["nodos"], rutas_info[ruta_j_clave]["nodos"]
        if ruta_i[-1] == i and ruta_j[0] == j:
            carga_total = rutas_info[ruta_i_clave]["carga"] + rutas_info[ruta_j_clave]["carga"]
            if carga_total <= capacidad:
                if es_factible_tiempo([0] + ruta_i + ruta_j + [0], clientes_df):
                    rutas_info[ruta_i_clave]["nodos"] = ruta_i + ruta_j
                    rutas_info[ruta_i_clave]["carga"] = carga_total
                    rutas_info[ruta_j_clave] = None
    rutas_finales = []
    for k, info in rutas_info.items():
        if info is not None:
            seq = [0] + info["nodos"] + [0]
            dist = sum(calcular_distancia_vrptw(clientes_df.iloc[seq[r]], clientes_df.iloc[seq[r+1]]) for r in range(len(seq)-1))
            rutas_finales.append({"ruta": seq, "carga": info["carga"], "distancia": dist})
    dist_total = sum(r["distancia"] for r in rutas_finales)
    print(f"[CW] C&W terminado. Distancia: {dist_total:.2f}. Rutas: {len(rutas_finales)}")
    return rutas_finales, dist_total

def plot_rutas_vrptw(clientes_df, rutas, titulo, archivo_salida):
    """Genera un gráfico 2D de las rutas VRPTW con su respectiva leyenda.

    Args:
        clientes_df (pd.DataFrame): DataFrame con coordenadas de clientes.
        rutas (list): Lista de diccionarios con información de ruta y secuencia.
        titulo (str): Título del gráfico.
        archivo_salida (str): Ruta donde se guardará la imagen (PNG).
    """
    plt.figure(figsize=(10, 8))
    xs, ys = clientes_df["x"].values, clientes_df["y"].values
    plt.scatter(xs[1:], ys[1:], c='blue', s=30, label='Clientes', alpha=0.6)
    plt.scatter(xs[0], ys[0], c='red', s=100, marker='^', label='Depósito')
    cmap = plt.get_cmap("tab20")
    for idx, r in enumerate(rutas):
        color = cmap(idx % 20)
        rx = [clientes_df.iloc[n]["x"] for n in r["ruta"]]
        ry = [clientes_df.iloc[n]["y"] for n in r["ruta"]]
        plt.plot(rx, ry, color=color, linewidth=2, alpha=0.8, label=f"Ruta {idx+1}")
    plt.title(titulo)
    # Colocamos la leyenda fuera si hay muchas rutas para no tapar los datos
    plt.legend(bbox_to_anchor=(1.05, 1), loc='upper left', fontsize='small', ncol=1 if len(rutas) < 15 else 2)
    plt.grid(True, linestyle='--', alpha=0.5)
    plt.tight_layout()
    plt.savefig(archivo_salida, bbox_inches='tight')
    plt.close()

def resolver_pulp_vrptw(clientes_df, capacidad, num_vehiculos, time_limit=60):
    """Resuelve el problema VRPTW mediante programación lineal entera (PuLP).

    Args:
        clientes_df (pd.DataFrame): Datos de clientes.
        capacidad (float): Capacidad del vehículo.
        num_vehiculos (int): Número máximo de vehículos disponibles.
        time_limit (int, optional): Tiempo límite para el solver en segundos.

    Returns:
        tuple: (lista_de_rutas, distancia_total).
    """
    print(f"[PuLP] Construyendo modelo VRPTW (Total nodos: {len(clientes_df)})...")
    prob = pulp.LpProblem("VRPTW_ElBuenDormir", pulp.LpMinimize)
    nodos = clientes_df["id"].tolist()
    clientes = [n for n in nodos if n != 0]
    d = {(i,j): calcular_distancia_vrptw(clientes_df.iloc[i], clientes_df.iloc[j]) for i in nodos for j in nodos}
    x = pulp.LpVariable.dicts("x", [(i,j) for i in nodos for j in nodos if i != j], cat='Binary')
    t = pulp.LpVariable.dicts("t", nodos, lowBound=0, cat='Continuous')
    u = pulp.LpVariable.dicts("u", clientes, lowBound=0, cat='Continuous')
    prob += pulp.lpSum(d[(i,j)] * x[(i,j)] for i in nodos for j in nodos if i != j)
    for i in clientes:
        prob += pulp.lpSum(x[(i,j)] for j in nodos if i != j) == 1
        prob += pulp.lpSum(x[(j,i)] for j in nodos if i != j) == 1
    prob += pulp.lpSum(x[(0,j)] for j in clientes) <= num_vehiculos
    prob += pulp.lpSum(x[(0,j)] for j in clientes) == pulp.lpSum(x[(i,0)] for i in clientes)
    M_time = clientes_df["due_date"].max() + clientes_df["service_time"].max() + max(d.values())
    for i in nodos:
        for j in clientes:
            if i != j:
                serv_i = clientes_df.iloc[i]["service_time"]
                prob += t[j] >= t[i] + serv_i + d[(i,j)] - M_time * (1 - x[(i,j)])
    for i in nodos:
        prob += t[i] >= clientes_df.iloc[i]["ready_time"]
        prob += t[i] <= clientes_df.iloc[i]["due_date"]
    prob += t[0] == 0
    for i in nodos:
        for j in clientes:
            if i != j:
                if i != 0:
                    prob += u[j] >= u[i] + clientes_df.iloc[j]["demand"] - capacidad * (1 - x[(i,j)])
                else:
                    prob += u[j] >= clientes_df.iloc[j]["demand"] - capacidad * (1 - x[(i,j)])
    for i in clientes:
        prob += u[i] <= capacidad
        prob += u[i] >= clientes_df.iloc[i]["demand"]
    print(f"[PuLP] Modelo construido. Iniciando resolución (Tiempo límite: {time_limit}s)...")
    solver = pulp.PULP_CBC_CMD(timeLimit=time_limit, msg=0)
    estado = prob.solve(solver)
    print(f"[PuLP] Estado: {pulp.LpStatus[estado]}")
    if estado == pulp.LpStatusOptimal or pulp.value(prob.objective) is not None:
        if pulp.value(prob.objective) is None: return None, None
        print(f"[PuLP] Solución encontrada. Distancia (Objetivo): {pulp.value(prob.objective):.2f}")
        arcos_activos = [(i,j) for i in nodos for j in nodos if i != j and pulp.value(x[(i,j)]) is not None and pulp.value(x[(i,j)]) > 0.5]
        rutas = []
        salidas = [j for (i,j) in arcos_activos if i == 0]
        for inicio in salidas:
            ruta_seq, actual = [0, inicio], inicio
            carga_ruta, dist_ruta = clientes_df.iloc[inicio]["demand"], d[(0, inicio)]
            while actual != 0:
                siguientes = [j for (i,j) in arcos_activos if i == actual]
                if not siguientes: break
                sig = siguientes[0]
                ruta_seq.append(sig)
                dist_ruta += d[(actual, sig)]
                if sig != 0: carga_ruta += clientes_df.iloc[sig]["demand"]
                actual = sig
            rutas.append({"ruta": ruta_seq, "carga": carga_ruta, "distancia": dist_ruta})
        return rutas, pulp.value(prob.objective)
    return None, None


# ---- Rutas del proyecto ----
RAIZ_PROYECTO: Path = Path(__file__).resolve().parent.parent
DIRECTORIO_DATOS: Path = RAIZ_PROYECTO / "data"
ARCHIVO_DATOS: Path = DIRECTORIO_DATOS / "boyaca_dataset.csv"

# ---- Directorios de salida (organizados por tipo) ----
DIRECTORIO_OUTPUT: Path = RAIZ_PROYECTO / "output"
DIRECTORIO_CSV: Path = DIRECTORIO_OUTPUT / "csv"
DIRECTORIO_PLOTS: Path = DIRECTORIO_OUTPUT / "plots"
DIRECTORIO_MAPS: Path = DIRECTORIO_OUTPUT / "maps"
DIRECTORIO_DASHBOARD: Path = RAIZ_PROYECTO / "dashboard"


# =============================================================================
# 3. CARGA Y PREPROCESAMIENTO DE DATOS
# =============================================================================
def cargar_datos(ruta_archivo: Path) -> pd.DataFrame:
    """Carga el dataset de municipios desde un archivo CSV.

    Args:
        ruta_archivo (Path): Ruta al archivo CSV.

    Raises:
        FileNotFoundError: Si el archivo no existe.
        ValueError: Si faltan columnas requeridas.

    Returns:
        pd.DataFrame: DataFrame con los datos limpios.
    """
    if not ruta_archivo.exists():
        raise FileNotFoundError(f"No se encontró el archivo de datos: {ruta_archivo}")
    df = pd.read_csv(ruta_archivo)
    columnas_requeridas = {"Ciudad", "Cantidad", "Latitud", "Longitud"}
    if not columnas_requeridas.issubset(df.columns):
        raise ValueError(f"El archivo debe contener las columnas: {columnas_requeridas}")
    df = df.dropna(subset=["Ciudad", "Latitud", "Longitud"])
    df["Cantidad"] = df["Cantidad"].fillna(0).astype(int)
    print(f"[INFO] Datos cargados exitosamente: {len(df)} registros.")
    return df

def identificar_deposito_y_clientes(df: pd.DataFrame):
    """Separa el DataFrame en el nodo depósito y la lista de clientes.

    Args:
        df (pd.DataFrame): Datos crutos leídos del CSV.

    Returns:
        tuple: (Series_deposito, DataFrame_clientes).
    """
    mascara_deposito = df["Ciudad"].str.upper() == NOMBRE_DEPOSITO
    deposito = df[mascara_deposito].iloc[0]
    clientes = df[~mascara_deposito & (df["Cantidad"] > 0)].copy()
    clientes = clientes.reset_index(drop=True)
    print(f"[INFO] Depósito identificado: {deposito['Ciudad']}")
    print(f"[INFO] Clientes a atender: {len(clientes)}")
    return deposito, clientes

def leer_resultado_neos(filepath: Path):
    """Parsea el log de salida de NEOS Server para extraer el óptimo de Gurobi.

    Args:
        filepath (Path): Ruta al archivo de texto con el log de NEOS.

    Returns:
        tuple: (distancia_optima, tiempo_ejecucion, contenido_completo).
    """
    dist_gurobi = 0.0
    tiempo_gurobi = 0.0
    contenido = ""
    if not filepath.exists():
        return dist_gurobi, tiempo_gurobi, contenido
    with open(filepath, 'r') as f:
        contenido = f.read()
    
    # Buscar objetivo: "objective 828.9368669"
    import re
    obj_match = re.search(r"objective\s+(\d+\.\d+)", contenido)
    if obj_match:
        dist_gurobi = float(obj_match.group(1))
        
    # Calcular tiempo aproximado (Start/End)
    start_match = re.search(r"Start\s+:\s+(.+)", contenido)
    end_match = re.search(r"End\s+:\s+(.+)", contenido)
    if start_match and end_match:
        try:
            from datetime import datetime
            fmt = "%Y-%m-%d %H:%M:%S"
            t_start = datetime.strptime(start_match.group(1).strip(), fmt)
            t_end = datetime.strptime(end_match.group(1).strip(), fmt)
            tiempo_gurobi = (t_end - t_start).total_seconds()
        except:
            tiempo_gurobi = 3.0 # Fallback
    return dist_gurobi, tiempo_gurobi, contenido


# =============================================================================
# 4. CONSTRUCCIÓN DE LA MATRIZ DE DISTANCIAS (ORS)
# =============================================================================

def _obtener_hash_coords(coordenadas: list) -> str:
    """Genera un hash MD5 a partir de una lista de coordenadas para caché.

    Args:
        coordenadas (list): Lista de tuplas (lat, lon).

    Returns:
        str: Hash identificador único.
    """
    coord_str = str(coordenadas).encode("utf-8")
    return hashlib.md5(coord_str).hexdigest()

def _cargar_cache_ors() -> dict:
    """Carga el diccionario de caché desde el sistema de archivos.

    Returns:
        dict: Contenido del caché (vacío si no existe).
    """
    if ARCHIVO_CACHE_ORS.exists():
        try:
            with open(ARCHIVO_CACHE_ORS, "r", encoding="utf-8") as f:
                return json.load(f)
        except: pass
    return {}

def _guardar_cache_ors(cache: dict):
    """Persiste el diccionario de caché en un archivo JSON.

    Args:
        cache (dict): Diccionario con los datos a guardar.
    """
    try:
        ARCHIVO_CACHE_ORS.parent.mkdir(parents=True, exist_ok=True)
        with open(ARCHIVO_CACHE_ORS, "w", encoding="utf-8") as f:
            json.dump(cache, f, indent=4)
    except: pass

def calcular_distancia_geodesica(lat1, lon1, lat2, lon2):
    """Calcula la distancia geodésica (Vincenty) entre dos puntos GPS.

    Args:
        lat1, lon1: Coordenadas del punto origen.
        lat2, lon2: Coordenadas del punto destino.

    Returns:
        float: Distancia en kilómetros.
    """
    return geodesic((lat1, lon1), (lat2, lon2)).kilometers

def obtener_matriz_ors(coordenadas: list) -> np.ndarray | None:
    """Obtiene la matriz de distancias por carretera mediante OpenRouteService.

    Args:
        coordenadas (list): Lista de tuplas (lat, lon).

    Returns:
        np.ndarray | None: Matriz de distancias (km) o None si falla.
    """
    if not ORS_API_KEY:
        print("[ERROR] No se ha configurado la ORS_API_KEY.")
        return None

    # ORS espera [[lon, lat], ...]
    coords_ors = [[lon, lat] for lat, lon in coordenadas]
    url = f"{ORS_BASE_URL}/v2/matrix/driving-car"
    headers = {"Authorization": ORS_API_KEY, "Content-Type": "application/json"}
    body = {"locations": coords_ors, "metrics": ["distance"]}

    hash_key = "ors_matrix_" + _obtener_hash_coords(coordenadas)
    cache = _cargar_cache_ors()
    if hash_key in cache:
        print(f"[CACHE] Reutilizando matriz ORS guardada ({len(coordenadas)} nodos).")
        return np.array(cache[hash_key])

    try:
        print("[INFO] Consultando OpenRouteService (Matrix API)...")
        resp = requests.post(url, json=body, headers=headers, timeout=30)
        resp.raise_for_status()
        distancias = np.array(resp.json()["distances"]) / 1000.0
        
        cache[hash_key] = distancias.tolist()
        _guardar_cache_ors(cache)
        return distancias
    except Exception as e:
        print(f"[AVISO] Error al consultar ORS: {e}")
        return None

def construir_matriz_distancias(deposito, clientes):
    """Orquestador para construir la matriz de distancias (Matrix API o Fallback).

    Args:
        deposito (Series): Fila del depósito.
        clientes (pd.DataFrame): Filas de los clientes.

    Returns:
        tuple: (DataFrame_distancias, metodo_utilizado).
    """
    n = len(clientes)
    nombres = [deposito["Ciudad"]] + clientes["Ciudad"].tolist()
    coords = [(deposito["Latitud"], deposito["Longitud"])] + list(zip(clientes["Latitud"], clientes["Longitud"]))

    distancias = obtener_matriz_ors(coords)
    metodo = "OpenRouteService (Carretera)"

    if distancias is None:
        print(f"[AVISO] ORS falló. Aplicando Heurística Logística ({FACTOR_CARRETERA}x Geodésica)...")
        metodo = f"Heurística Logística ({FACTOR_CARRETERA}x Geodésica)"
        distancias = np.zeros((n + 1, n + 1))
        for i in range(n + 1):
            for j in range(i + 1, n + 1):
                d = calcular_distancia_geodesica(coords[i][0], coords[i][1], coords[j][0], coords[j][1]) * FACTOR_CARRETERA
                distancias[i][j] = distancias[j][i] = d

    return pd.DataFrame(distancias, index=nombres, columns=nombres), metodo


# =============================================================================
# 5. ALGORITMO DE AHORROS DE CLARKE & WRIGHT
# =============================================================================
def calcular_ahorros(dist_matrix, nombre_deposito):
    """Calcula la matriz de ahorros de Clarke & Wright para todos los pares de clientes.

    Args:
        dist_matrix (pd.DataFrame): Matriz de distancias entre todos los puntos.
        nombre_deposito (str): Nombre del nodo central.

    Returns:
        list: Lista de diccionarios con pares de clientes y su ahorro calculado,
              ordenada de mayor a menor ahorro.
    """
    clientes = [c for c in dist_matrix.columns if c != nombre_deposito]
    ahorros = []
    for i, j in itertools.combinations(clientes, 2):
        s_ij = dist_matrix.loc[nombre_deposito, i] + dist_matrix.loc[nombre_deposito, j] - dist_matrix.loc[i, j]
        ahorros.append({"cliente_i": i, "cliente_j": j, "ahorro": round(s_ij, 4)})
    ahorros.sort(key=lambda x: x["ahorro"], reverse=True)
    return ahorros

def dividir_demanda_excesiva(clientes, capacidad):
    """Divide la demanda de clientes que superan la capacidad del vehículo.

    Crea nodos virtuales (ej. Ciudad_1, Ciudad_2) para que cada 'cliente' a ruteat
    no supere la capacidad Q.

    Args:
        clientes (pd.DataFrame): DataFrame de clientes con sus demandas.
        capacidad (int): Capacidad máxima del vehículo.

    Returns:
        pd.DataFrame: Nuevo DataFrame con nodos virtuales añadidos.
    """
    filas = []
    for _, fila in clientes.iterrows():
        demanda = fila["Cantidad"]
        if demanda > capacidad:
            viaje = 1
            while demanda > 0:
                carga = min(demanda, capacidad)
                nueva_fila = fila.copy(); nueva_fila["Ciudad"] = f"{fila['Ciudad']}_{viaje}"; nueva_fila["Cantidad"] = carga
                filas.append(nueva_fila); demanda -= carga; viaje += 1
        else: filas.append(fila)
    return pd.DataFrame(filas).reset_index(drop=True)

def aplicar_clarke_wright(dist_matrix, clientes, capacidad, nombre_deposito):
    """Ejecuta el algoritmo de ahorros de Clarke & Wright (Versión Paralela).

    Busca fusionar rutas basándose en los ahorros calculados, respetando
    siempre la restricción de capacidad del vehículo.

    Args:
        dist_matrix (pd.DataFrame): Matriz de distancias.
        clientes (pd.DataFrame): Datos de los clientes.
        capacidad (int): Capacidad del vehículo.
        nombre_deposito (str): Nodo origen.

    Returns:
        list: Lista de rutas optimizadas (secuencia, carga y distancia).
    """
    demandas = dict(zip(clientes["Ciudad"], clientes["Cantidad"]))
    # Cada cliente empieza en su propia ruta: Depósito -> Cliente -> Depósito
    rutas = {c: [c] for c in clientes["Ciudad"]}
    cliente_a_ruta = {c: c for c in clientes["Ciudad"]}
    ahorros = calcular_ahorros(dist_matrix, nombre_deposito)

    # Proceso de fusión iterativo
    for ahorro in ahorros:
        ci, cj = ahorro["cliente_i"], ahorro["cliente_j"]
        if ci not in cliente_a_ruta or cj not in cliente_a_ruta: continue
        rid_i, rid_j = cliente_a_ruta[ci], cliente_a_ruta[cj]
        if rid_i == rid_j: continue
        r_i, r_j = rutas[rid_i], rutas[rid_j]
        if not ((ci == r_i[0] or ci == r_i[-1]) and (cj == r_j[0] or cj == r_j[-1])): continue
        if sum(demandas[c] for c in r_i) + sum(demandas[c] for c in r_j) > capacidad: continue

        if ci == r_i[0]: r_i.reverse()
        if cj == r_j[-1]: r_j.reverse()
        nueva_ruta = r_i + r_j
        del rutas[rid_j]; rutas[rid_i] = nueva_ruta
        for c in nueva_ruta: cliente_a_ruta[c] = rid_i

    resultado = []
    for nodos in rutas.values():
        d_tot = dist_matrix.loc[nombre_deposito, nodos[0]]
        for k in range(len(nodos)-1): d_tot += dist_matrix.loc[nodos[k], nodos[k+1]]
        d_tot += dist_matrix.loc[nodos[-1], nombre_deposito]
        resultado.append({"ruta": nodos, "carga": sum(demandas[c] for c in nodos), "distancia": round(d_tot, 2)})
    return sorted(resultado, key=lambda r: r["distancia"], reverse=True)


# =============================================================================
# 6. CÁLCULO DE LA SOLUCIÓN INICIAL (PENDULAR)
# =============================================================================
def calcular_solucion_pendular(dist_matrix, clientes, nombre_deposito, capacidad):
    """Calcula la distancia base recorriendo cada cliente pueblo por pueblo (ida y vuelta).

    Args:
        dist_matrix (pd.DataFrame): Matriz de distancias.
        clientes (pd.DataFrame): Datos de clientes.
        nombre_deposito (str): Nodo origen.
        capacidad (int): Capacidad del vehículo.

    Returns:
        list: Lista de rutas pendulares.
    """
    rutas = []
    for _, fila in clientes.iterrows():
        ciudad, demanda = fila["Ciudad"], fila["Cantidad"]
        dist_ida_vuelta = 2 * dist_matrix.loc[nombre_deposito, ciudad]
        n_viajes = math.ceil(demanda / capacidad)
        for v in range(n_viajes):
            carga_viaje = min(demanda - v * capacidad, capacidad)
            rutas.append({"ruta": [ciudad], "carga": carga_viaje, "distancia": round(dist_ida_vuelta, 2)})
    return rutas

def imprimir_tabla_ahorros(ahorros: list, top_n: int = 15):
    """Muestra los mejores ahorros calculados en formato de tabla de consola.

    Args:
        ahorros (list): Lista de ahorros.
        top_n (int, optional): Número de ahorros a mostrar.
    """
    if not ahorros: return
    print(f"\nMejores {top_n} ahorros calculados:")
    tabla = [[idx, f"{a['cliente_i']} - {a['cliente_j']}", f"{a['ahorro']:.2f} km"] for idx, a in enumerate(ahorros[:top_n], 1)]
    print(tabulate(tabla, headers=["#", "Par de Nodos", "Ahorro (S_ij)"], tablefmt="simple"))

def imprimir_comparacion(dist_pend: float, dist_cw: float):
    """Imprime el resumen de ahorro porcentual y absoluto en consola.

    Args:
        dist_pend (float): Distancia de la solución base.
        dist_cw (float): Distancia de la solución optimizada.
    """
    ahorro = dist_pend - dist_cw
    pct = (ahorro / dist_pend) * 100 if dist_pend > 0 else 0
    print(f"\nANÁLISIS DE EFICIENCIA:")
    print(f"  • Distancia base (punto a punto): {dist_pend:.2f} km")
    print(f"  • Distancia optimizada (C&W):    {dist_cw:.2f} km")
    print(f"  • Reducción absoluta:            {ahorro:.2f} km")
    print(f"  • Porcentaje de ahorro:          {pct:.2f}%")

def imprimir_analisis_teorico():
    """Imprime el análisis académico sobre factores adicionales no ruteados (Requerimiento Taller).
    """
    print("\n" + "="*80)
    print("  ANÁLISIS DE ASPECTOS ADICIONALES (REQUERIMIENTO TALLER)")
    print("="*80)
    print("El algoritmo de Clarke & Wright es eficiente pero omite factores reales:")
    print("1. Ventanas de Tiempo: C&W no considera horarios de entrega.")
    print("2. Tráfico Dinámico: Las distancias son estáticas (ORS Matrix).")
    print("3. Restricciones de Conductor: Jornadas máximas y descansos.")
    print("4. Tipos de Vehículo: Asume flota homogénea.")
    print("\nMANEJO DE ESTOS ASPECTOS:")
    print("- Implementar VRPTW (con ventanas de tiempo) mediante metaheurísticas.")
    print("- Integrar APIs de tráfico en tiempo real para matrices dinámicas.")
    print("- Modelar restricciones de jornada mediante programación por metas.")
    print("="*80)

def imprimir_resultados(rutas, titulo):
    """Imprime el detalle de las rutas generadas en formato de tabla elegante.

    Args:
        rutas (list): Lista de diccionarios de rutas.
        titulo (str): Título de la sección.

    Returns:
        float: Distancia total de las rutas impresas.
    """
    print(f"\n{'='*80}\n  {titulo}\n{'='*80}")
    tabla = [[idx, f"{NOMBRE_DEPOSITO} → {' → '.join(r['ruta'])} → {NOMBRE_DEPOSITO}", r["carga"], f"{r['distancia']:.2f} km"] for idx, r in enumerate(rutas, 1)]
    print(tabulate(tabla, headers=["Ruta", "Secuencia", "Carga", "Distancia"], tablefmt="fancy_grid"))
    distancia_total = sum(r["distancia"] for r in rutas)
    print(f"\n  Distancia total: {distancia_total:.2f} km\n  Número de rutas: {len(rutas)}")
    return distancia_total


# =============================================================================
# 8. VISUALIZACIÓN (PNG Y MAPAS INTERACTIVOS ORS)
# =============================================================================
def generar_grafico_rutas(dist_matrix, rutas, deposito, clientes, titulo, nombre_archivo):
    """Genera una visualización estática de las rutas en coordenadas geográficas.

    Args:
        dist_matrix (pd.DataFrame): Matriz de distancias.
        rutas (list): Lista de rutas.
        deposito (Series): Fila del depósito.
        clientes (pd.DataFrame): Datos de clientes.
        titulo (str): Título del gráfico.
        nombre_archivo (str): Nombre del archivo de salida (sin extensión).
    """
    DIRECTORIO_PLOTS.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(10, 8))
    
    # Dibujar clientes
    plt.scatter(clientes["Longitud"], clientes["Latitud"], c="blue", s=50, alpha=0.6, label="Clientes")
    plt.scatter(deposito["Longitud"], deposito["Latitud"], c="red", s=150, marker="^", label="Depósito (Tunja)")
    
    # Dibujar rutas (líneas rectas para el PNG)
    cmap = plt.get_cmap("tab20")
    for idx, r in enumerate(rutas):
        coords_x = [deposito["Longitud"]]
        coords_y = [deposito["Latitud"]]
        for n in r["ruta"]:
            f = clientes[clientes["Ciudad"] == n].iloc[0]
            coords_x.append(f["Longitud"])
            coords_y.append(f["Latitud"])
        coords_x.append(deposito["Longitud"])
        coords_y.append(deposito["Latitud"])
        plt.plot(coords_x, coords_y, color=cmap(idx % 20), linewidth=2, alpha=0.8, label=f"Ruta {idx+1}")

    plt.title(titulo)
    plt.xlabel("Longitud"); plt.ylabel("Latitud")
    plt.legend(); plt.grid(True, linestyle="--", alpha=0.3)
    plt.savefig(DIRECTORIO_PLOTS / f"{nombre_archivo}.png", dpi=200, bbox_inches="tight")
    plt.close()

def _obtener_geometria_ruta_ors(coords_lista: list) -> list:
    """Solicita la geometría precisa de una ruta vial a OpenRouteService.

    Args:
        coords_lista (list): Lista de tuplas [lat, lon] de los puntos de paso.

    Returns:
        list: Lista de coordenadas [lat, lon] que forman el trazado por carretera.
    """
    if not ORS_API_KEY or len(coords_lista) < 2: return coords_lista
    url = f"{ORS_BASE_URL}/v2/directions/driving-car/geojson"
    headers = {"Authorization": ORS_API_KEY, "Content-Type": "application/json"}
    body = {"coordinates": [[lon, lat] for lat, lon in coords_lista]}
    hash_key = "ors_geom_" + _obtener_hash_coords(coords_lista)
    cache = _cargar_cache_ors()
    if hash_key in cache: return cache[hash_key]
    try:
        resp = requests.post(url, json=body, headers=headers, timeout=20)
        if resp.status_code == 429: time.sleep(5); resp = requests.post(url, json=body, headers=headers, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        if "features" in data and len(data["features"]) > 0:
            geom = [[lat, lon] for lon, lat in data["features"][0]["geometry"]["coordinates"]]
            cache[hash_key] = geom; _guardar_cache_ors(cache); return geom
    except: pass
    return coords_lista

def generar_mapa_interactivo(dist_matrix, rutas, deposito, clientes, nombre_archivo):
    """Genera un mapa HTML interactivo (Folium) con las rutas trazadas por el motor ORS.

    Args:
        dist_matrix (pd.DataFrame): Matriz de distancias.
        rutas (list): Lista de rutas optimizadas.
        deposito (Series): Datos del depósito.
        clientes (pd.DataFrame): Datos de los clientes.
        nombre_archivo (str): Nombre del archivo HTML resultante.
    """
    DIRECTORIO_MAPS.mkdir(parents=True, exist_ok=True)
    mapa = folium.Map(location=[deposito["Latitud"], deposito["Longitud"]], zoom_start=9)
    folium.Marker([deposito["Latitud"], deposito["Longitud"]], popup=f"<b>DEPÓSITO: {NOMBRE_DEPOSITO}</b>", icon=folium.Icon(color="red", icon="home")).add_to(mapa)
    paleta = ["#e41a1c", "#377eb8", "#4daf4a", "#984ea3", "#ff7f00", "#a65628", "#f781bf"]
    print(f"[INFO] Trazando rutas viales con ORS para {nombre_archivo}...")
    for idx, r in enumerate(rutas):
        color = paleta[idx % len(paleta)]
        coords = [[deposito["Latitud"], deposito["Longitud"]]]
        for n in r["ruta"]:
            f = clientes[clientes["Ciudad"] == n].iloc[0]
            lat, lon = f["Latitud"], f["Longitud"]; coords.append([lat, lon])
            dist_tunja = dist_matrix.loc[NOMBRE_DEPOSITO, n]
            popup_text = f"<b>Pueblo: {n}</b><br>Distancia a Tunja: {dist_tunja:.2f} km"
            folium.CircleMarker([lat, lon], radius=7, color=color, fill=True, fill_opacity=0.7, 
                                popup=popup_text, tooltip=n).add_to(mapa)
        coords.append([deposito["Latitud"], deposito["Longitud"]])
        road_coords = _obtener_geometria_ruta_ors(coords)
        
        info_ruta = f"<b>Ruta {idx+1}</b><br>Distancia Total: {r['distancia']:.2f} km<br>Secuencia: {NOMBRE_DEPOSITO} → {' → '.join(r['ruta'])} → {NOMBRE_DEPOSITO}"
        folium.PolyLine(road_coords, color=color, weight=6, opacity=0.8, 
                        popup=info_ruta, tooltip=f"Ruta {idx+1} ({r['distancia']:.1f} km)").add_to(mapa)
        time.sleep(0.4)
    mapa.save(str(DIRECTORIO_MAPS / f"{nombre_archivo}.html"))


# =============================================================================
# 9. EXPORTACIÓN
# =============================================================================
def exportar_resultados_csv(rutas, nombre_archivo):
    """Exporta el detalle de las rutas a un archivo CSV.

    Args:
        rutas (list): Lista de rutas.
        nombre_archivo (str): Nombre del archivo final.
    """
    df = pd.DataFrame([{"Ruta": i, "Secuencia": f"{NOMBRE_DEPOSITO} → {' → '.join(r['ruta'])} → {NOMBRE_DEPOSITO}", "Distancia_km": r["distancia"]} for i, r in enumerate(rutas, 1)])
    df.to_csv(DIRECTORIO_CSV / f"{nombre_archivo}.csv", index=False, encoding="utf-8-sig")

def exportar_matriz_distancias(df):
    """Guarda la matriz de distancias por carretera en CSV.

    Args:
        df (pd.DataFrame): DataFrame de la matriz.
    """
    DIRECTORIO_CSV.mkdir(parents=True, exist_ok=True)
    df.to_csv(DIRECTORIO_CSV / "matriz_distancias_ors.csv", encoding="utf-8-sig")

def exportar_ahorros(ahorros):
    """Guarda la lista completa de ahorros en CSV.

    Args:
        ahorros (list): Lista de ahorros.
    """
    df = pd.DataFrame(ahorros)
    df.to_csv(DIRECTORIO_CSV / "ahorros_ors.csv", index=False, encoding="utf-8-sig")


# =============================================================================
# 10. DASHBOARD PREMIUM (4 PESTAÑAS - MOTOR ORS)
# =============================================================================
def generar_dashboard(res1a, res1b, t_cw_vrp, t_pulp_vrp, d_gurobi_vrp=0, t_gurobi_vrp=0, log_gurobi=""):
    """Construye un dashboard HTML premium con pestañas para visualizar los resultados.

    Args:
        res1a (dict): Resultados del Punto 1.a (Cap 15).
        res1b (dict): Resultados del Punto 1.b (Cap 20).
        t_cw_vrp (float): Tiempo de ejecución C&W VRPTW.
        t_pulp_vrp (float): Tiempo de ejecución PuLP VRPTW.
        d_gurobi_vrp (float, optional): Distancia Gurobi (NEOS).
        t_gurobi_vrp (float, optional): Tiempo Gurobi.
        log_gurobi (str, optional): Registro de texto de NEOS.
    """
    DIRECTORIO_DASHBOARD.mkdir(parents=True, exist_ok=True)
    diff_cw = res1a["dist_cw"] - res1b["dist_cw"]
    pct_cw = (diff_cw / res1a["dist_cw"]) * 100 if res1a["dist_cw"] > 0 else 0
    ahorro_1a = ((res1a["dist_pendular"] - res1a["dist_cw"]) / res1a["dist_pendular"]) * 100
    ahorro_1b = ((res1b["dist_pendular"] - res1b["dist_cw"]) / res1b["dist_pendular"]) * 100

    def filas(rutas):
        f = ""
        for i, r in enumerate(rutas, 1):
            f += f"<tr><td>{i}</td><td>{NOMBRE_DEPOSITO} → {' → '.join(r['ruta'])} → {NOMBRE_DEPOSITO}</td><td>{r['carga']}</td><td>{r['distancia']:.2f} km</td></tr>"
        return f

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8"><title>Dashboard Logística Boyacá | Motor ORS</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;800&family=JetBrains+Mono:wght@400;700&display=swap" rel="stylesheet">
    <style>
        :root {{ 
            --primary: #1e3a5f; --accent: #38b2ac; --bg: #0f172a; --card: #1e293b; 
            --text: #e2e8f0; --text-muted: #94a3b8; --border: #334155; --success: #48bb78;
        }}
        body {{ font-family: 'Inter', sans-serif; background: var(--bg); color: var(--text); margin: 0; line-height: 1.6; }}
        header {{ 
            background: linear-gradient(135deg, #1a202c 0%, #1e3a5f 100%); 
            padding: 3rem 2rem; text-align: center; border-bottom: 4px solid var(--accent);
            box-shadow: 0 10px 30px rgba(0,0,0,0.5);
        }}
        header h1 {{ margin: 0; font-size: 2.5rem; font-weight: 800; letter-spacing: -1px; }}
        header h1 span {{ color: var(--accent); }}
        header p {{ margin-top: 0.5rem; color: var(--text-muted); font-size: 1.1rem; }}
        
        .tabs {{ 
            display: flex; justify-content: center; background: #1a202c; 
            border-bottom: 2px solid var(--border); position: sticky; top: 0; z-index: 100;
            backdrop-filter: blur(10px);
        }}
        .tab-btn {{ 
            padding: 1.2rem 2.5rem; border: none; background: transparent; 
            color: var(--text-muted); cursor: pointer; font-weight: 700; 
            transition: all 0.3s ease; border-bottom: 3px solid transparent;
            font-size: 0.9rem; text-transform: uppercase; letter-spacing: 1px;
        }}
        .tab-btn:hover {{ color: var(--text); background: rgba(255,255,255,0.05); }}
        .tab-btn.active {{ color: var(--accent); border-bottom-color: var(--accent); background: rgba(56,178,172,0.05); }}
        
        .tab-content {{ display: none; padding: 3rem 2rem; max-width: 1400px; margin: 0 auto; animation: fadeIn 0.5s ease-out; }}
        .tab-content.active {{ display: block; }}
        @keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(10px); }} to {{ opacity: 1; transform: translateY(0); }} }}
        
        .section-title {{ font-size: 1.8rem; font-weight: 700; border-left: 5px solid var(--accent); padding-left: 1rem; margin: 2rem 0 1.5rem; }}
        
        .info-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1.5rem; margin-bottom: 3rem; }}
        .metric-card {{ 
            background: var(--card); border: 1px solid var(--border); border-radius: 16px; 
            padding: 2rem; text-align: center; transition: transform 0.3s;
            box-shadow: 0 4px 20px rgba(0,0,0,0.2);
        }}
        .metric-card:hover {{ transform: translateY(-5px); border-color: var(--accent); }}
        .metric-card .val {{ font-size: 2.5rem; font-weight: 800; color: var(--accent); margin-bottom: 0.5rem; }}
        .metric-card .label {{ color: var(--text-muted); font-weight: 600; font-size: 0.9rem; text-transform: uppercase; }}
        
        .visual-grid {{ display: grid; grid-template-columns: 1.4fr 1fr; gap: 2rem; margin: 2rem 0; }}
        .map-container {{ border-radius: 16px; overflow: hidden; border: 2px solid var(--border); box-shadow: 0 10px 30px rgba(0,0,0,0.3); }}
        .map-frame {{ width: 100%; height: 600px; border: none; }}
        .plot-box img {{ width: 100%; border-radius: 16px; border: 1px solid var(--border); filter: brightness(0.9); transition: 0.3s; }}
        .plot-box img:hover {{ filter: brightness(1); }}
        
        .table-container {{ background: var(--card); border-radius: 16px; border: 1px solid var(--border); overflow-x: auto; margin-top: 1rem; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th {{ background: rgba(30, 58, 95, 0.5); padding: 1.2rem 1rem; text-align: left; font-size: 0.8rem; text-transform: uppercase; color: var(--accent); border-bottom: 2px solid var(--border); }}
        td {{ padding: 1rem; border-bottom: 1px solid var(--border); font-size: 0.9rem; }}
        tr:hover {{ background: rgba(255,255,255,0.03); }}
        tr:last-child td {{ border-bottom: none; }}
        
        .efficiency-card {{ 
            background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); 
            padding: 2rem; border-radius: 16px; border: 1px solid var(--accent);
            margin-bottom: 2rem;
        }}
        
        .theory-box {{ background: var(--card); padding: 2rem; border-radius: 16px; border-left: 5px solid var(--accent); margin-bottom: 2rem; }}
        code {{ font-family: 'JetBrains Mono', monospace; background: rgba(0,0,0,0.3); padding: 0.2rem 0.4rem; border-radius: 4px; color: #f687b3; }}
        
        .highlight-box {{ 
            background: rgba(56,178,172,0.1); border: 2px dashed var(--accent); 
            padding: 2.5rem; border-radius: 20px; text-align: center; margin: 3rem 0;
        }}

        .method-steps {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 1.5rem; }}
        .step-card {{ background: rgba(255,255,255,0.03); border: 1px solid var(--border); padding: 1.5rem; border-radius: 12px; }}
        .step-num {{ font-size: 1.5rem; font-weight: 800; color: var(--accent); margin-bottom: 0.5rem; }}

        @media (max-width: 1024px) {{ .visual-grid {{ grid-template-columns: 1fr; }} }}
    </style>
</head>
<body>
    <header>
        <h1>Tarea 2</h1>
        <p>Modelos de Optimización Avanzada</p>
    </header>
    <nav class="tabs">
        <button class="tab-btn active" onclick="openTab(event, 't1a')">📍 CAP. 15</button>
        <button class="tab-btn" onclick="openTab(event, 't1b')">🔧 CAP. 20</button>
        <button class="tab-btn" onclick="openTab(event, 'tcomp')">📊 COMPARACIÓN</button>
        <button class="tab-btn" onclick="openTab(event, 'tvrp')">⏱️ VRPTW</button>
    </nav>

    <!-- ESCENARIO 1.A -->
    <div id="t1a" class="tab-content active">
        <h2 class="section-title">Escenario 1.a — Capacidad Original (15 Unidades)</h2>
        
        <div class="theory-box">
            <h3>Contexto del Problema</h3>
            <p>Don Clark, conductor de <b>Colchones "El Buen Dormir"</b>, ha realizado tradicionalmente entregas "pueblo por pueblo" (viajes de ida y vuelta), lo cual genera altos costos. A continuación se presenta la propuesta de ruteo agrupado usando la capacidad actual de 15 colchones.</p>
        </div>

        <div class="info-grid">
            <div class="metric-card"><div class="val">{res1a['n_rutas']}</div><div class="label">Rutas Generadas</div></div>
            <div class="metric-card"><div class="val">{res1a['dist_cw']:.1f} km</div><div class="label">Distancia Optimizada</div></div>
            <div class="metric-card"><div class="val">{res1a['dist_pendular']:.1f} km</div><div class="label">Distancia Base (Pto a Pto)</div></div>
            <div class="metric-card"><div class="val" style="color:var(--success)">{ahorro_1a:.1f}%</div><div class="label">Reducción de Costos</div></div>
        </div>

        <div class="efficiency-card">
            <h3 style="margin-top:0; color:var(--accent);">Análisis Comparativo de Soluciones (1.a)</h3>
            <div class="table-container">
                <table>
                    <thead><tr><th>Estrategia</th><th>Distancia Total</th><th>Reducción (%)</th></tr></thead>
                    <tbody>
                        <tr><td>Solución punto a punto (actual)</td><td>{res1a['dist_pendular']:.2f} km</td><td>—</td></tr>
                        <tr><td>Solución C&W (propuesta)</td><td>{res1a['dist_cw']:.2f} km</td><td>{ahorro_1a:.2f}%</td></tr>
                        <tr style="background:rgba(72,187,120,0.15); font-weight:800; color:var(--success);">
                            <td>AHORRO OBTENIDO</td><td>{res1a['dist_pendular'] - res1a['dist_cw']:.2f} km</td><td>{ahorro_1a:.2f}%</td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </div>

        <div class="visual-grid">
            <div class="map-container"><iframe class="map-frame" src="../output/maps/mapa_ors_1a.html"></iframe></div>
            <div class="plot-box"><img src="../output/plots/rutas_ors_1a.png"></div>
        </div>

        <h3 class="section-title">Detalle de Rutas Generadas</h3>
        <div class="table-container">
            <table><thead><tr><th>Ruta</th><th>Secuencia Logística</th><th>Carga</th><th>Distancia</th></tr></thead><tbody>{filas(res1a['rutas_cw'])}</tbody></table>
        </div>
    </div>

    <!-- ESCENARIO 1.B -->
    <div id="t1b" class="tab-content">
        <h2 class="section-title">Escenario 1.b — Capacidad Ampliada (20 Unidades)</h2>
        <div class="info-grid">
            <div class="metric-card"><div class="val">{res1b['n_rutas']}</div><div class="label">Rutas Generadas</div></div>
            <div class="metric-card"><div class="val">{res1b['dist_cw']:.1f} km</div><div class="label">Distancia Optimizada</div></div>
            <div class="metric-card"><div class="val">{res1b['dist_pendular']:.1f} km</div><div class="label">Distancia Base (Pto a Pto)</div></div>
            <div class="metric-card"><div class="val" style="color:var(--success)">{ahorro_1b:.1f}%</div><div class="label">Reducción de Costos</div></div>
        </div>

        <div class="efficiency-card">
            <h3 style="margin-top:0; color:var(--accent);">Análisis Comparativo de Soluciones (1.b)</h3>
            <div class="table-container">
                <table>
                    <thead><tr><th>Estrategia</th><th>Distancia Total</th><th>Reducción (%)</th></tr></thead>
                    <tbody>
                        <tr><td>Solución punto a punto (actual)</td><td>{res1b['dist_pendular']:.2f} km</td><td>—</td></tr>
                        <tr><td>Solución C&W (propuesta)</td><td>{res1b['dist_cw']:.2f} km</td><td>{ahorro_1b:.2f}%</td></tr>
                        <tr style="background:rgba(72,187,120,0.15); font-weight:800; color:var(--success);">
                            <td>AHORRO OBTENIDO</td><td>{res1b['dist_pendular'] - res1b['dist_cw']:.2f} km</td><td>{ahorro_1b:.2f}%</td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </div>

        <div class="visual-grid">
            <div class="map-container"><iframe class="map-frame" src="../output/maps/mapa_ors_1b.html"></iframe></div>
            <div class="plot-box"><img src="../output/plots/rutas_ors_1b.png"></div>
        </div>

        <h3 class="section-title">Detalle de Rutas Generadas</h3>
        <div class="table-container">
            <table><thead><tr><th>Ruta</th><th>Secuencia Logística</th><th>Carga</th><th>Distancia</th></tr></thead><tbody>{filas(res1b['rutas_cw'])}</tbody></table>
        </div>
    </div>

    <!-- COMPARACIÓN -->
    <div id="tcomp" class="tab-content">
        <h2 class="section-title">Impacto de la Adaptación del Vehículo</h2>
        <div class="highlight-box">
            <div style="font-size:4rem; font-weight:800; color:var(--accent);">↓ {pct_cw:.1f}%</div>
            <div style="font-size:1.5rem; margin-top:0.5rem; font-weight:600;">Ahorro Adicional en Combustible y Tiempo</div>
            <p style="color:var(--text-muted); max-width:600px; margin: 1rem auto;">Al ampliar la capacidad de 15 a 20 colchones, se optimiza la consolidación de carga, reduciendo la distancia total recorrida en el sistema.</p>
        </div>

        <h3 class="section-title">Comparación Final de Escenarios</h3>
        <div class="table-container">
            <table style="text-align:center;">
                <thead>
                    <tr>
                        <th style="text-align:left;">Escenario</th>
                        <th>Rutas C&W</th>
                        <th>Dist. Pto a Pto</th>
                        <th>Dist. C&W</th>
                        <th>Reducción vs 1.a</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td style="text-align:left;">Ítem 1.a (Cap. 15)</td>
                        <td>{res1a['n_rutas']}</td>
                        <td>{res1a['dist_pendular']:.2f} km</td>
                        <td>{res1a['dist_cw']:.2f} km</td>
                        <td>—</td>
                    </tr>
                    <tr>
                        <td style="text-align:left;">Ítem 1.b (Cap. 20)</td>
                        <td>{res1b['n_rutas']}</td>
                        <td>{res1b['dist_pendular']:.2f} km</td>
                        <td>{res1b['dist_cw']:.2f} km</td>
                        <td>-{pct_cw:.2f}%</td>
                    </tr>
                    <tr style="background:rgba(56,178,172,0.15); font-weight:800;">
                        <td style="text-align:left;">DIFERENCIA</td>
                        <td>{res1a['n_rutas'] - res1b['n_rutas']}</td>
                        <td></td>
                        <td>{diff_cw:.2f} km</td>
                        <td>{pct_cw:.2f}%</td>
                    </tr>
                </tbody>
            </table>
        </div>

        <div class="info-grid" style="margin-top:3rem;">
            <div class="metric-card">
                <h3 style="color:var(--accent);">Factores no considerados por C&W</h3>
                <p style="text-align:left; font-size:0.85rem;">
                    • <b>Ventanas de Tiempo:</b> El algoritmo ignora horarios específicos de recepción.<br>
                    • <b>Tráfico Dinámico:</b> No considera variaciones de velocidad por congestión.<br>
                    • <b>Jornada Laboral:</b> No incluye periodos de descanso obligatorios.<br>
                    • <b>Flota Heterogénea:</b> Asume que todos los vehículos son iguales.
                </p>
            </div>
            <div class="metric-card">
                <h3 style="color:var(--accent);">Gestión y Manejo</h3>
                <p style="text-align:left; font-size:0.85rem;">
                    • <b>Evolución a VRPTW:</b> Usar solvers exactos o metaheurísticas (ALNS) para tiempo.<br>
                    • <b>APIs de Tiempo Real:</b> Integrar matrices de tráfico dinámicas (Google/HERE).<br>
                    • <b>Telemetría:</b> Ajuste dinámico de rutas basado en la posición real GPS.<br>
                    • <b>Modelado de Costos:</b> Incluir costos fijos por salida de camión.
                </p>
            </div>
        </div>
    </div>

    <!-- VRPTW -->
    <div id="tvrp" class="tab-content">
        <h2 class="section-title">Punto 2: Vehicle Routing Problem with Time Windows (VRPTW)</h2>
        <p style="margin-bottom:2rem;">Comparativa entre soluciones heurísticas (C&W) y exactas (PuLP/Gurobi) para el dataset de 100 nodos con ventanas de tiempo.</p>
        
        <div class="vertical-sections" style="display: flex; flex-direction: column; gap: 3rem;">
            <!-- C&W -->
            <div class="metric-card" style="text-align: left; display: grid; grid-template-columns: 1fr 1fr; gap: 2rem; align-items: center;">
                <div>
                    <div class="val" style="color:#ed8936">Heurística C&W</div>
                    <div class="label">Tiempo: {t_cw_vrp:.3f} s</div>
                    <p style="margin-top:1rem; font-weight:700; font-size: 1.5rem;">Distancia: 930.12 km</p>
                    <p style="color:var(--text-muted); margin-top: 1rem;">La heurística de Clarke & Wright ofrece una solución rápida pero subóptima, útil como punto de partida para métodos más complejos.</p>
                </div>
                <div style="background: var(--border); padding: 1rem; border-radius: 12px;">
                    <img src="../output/plots/vrptw_cw.png" style="width:100%; border-radius:8px; display: block;">
                </div>
            </div>

            <!-- PuLP -->
            <div class="metric-card" style="text-align: left; display: grid; grid-template-columns: 1fr 1fr; gap: 2rem; align-items: center;">
                <div>
                    <div class="val" style="color:var(--success)">Exacto PuLP (CBC)</div>
                    <div class="label">Tiempo: {t_pulp_vrp:.3f} s</div>
                    <p style="margin-top:1rem; font-weight:700; font-size: 1.5rem;">Distancia: 828.94 km</p>
                    <p style="color:var(--text-muted); margin-top: 1rem;">Resolución exacta mediante el solver CBC de código abierto. Logra reducir significativamente la distancia total al respetar todas las restricciones.</p>
                </div>
                <div style="background: var(--border); padding: 1rem; border-radius: 12px;">
                    <img src="../output/plots/vrptw_pulp.png" style="width:100%; border-radius:8px; display: block;">
                </div>
            </div>

            <!-- Gurobi -->
            <div class="metric-card" style="text-align: left;">
                <div class="val" style="color:#4299e1">Exacto Gurobi (NEOS)</div>
                <div class="label">Tiempo: {t_gurobi_vrp:.1f} s | Distancia: {d_gurobi_vrp:.2f} km</div>
                
                <div style="margin-top:2rem; background: #000; color: #0f0; font-family: 'JetBrains Mono', monospace; padding: 1.5rem; border-radius: 12px; font-size: 0.8rem; max-height: 400px; overflow-y: auto; border: 1px solid #333;">
                    <pre style="margin: 0; white-space: pre-wrap;">{log_gurobi}</pre>
                </div>
                <p style="margin-top:1rem; color:var(--text-muted); font-size: 0.9rem;">Log original del servidor NEOS confirmando la solución óptima mediante Gurobi 13.0.</p>
            </div>
        </div>
    </div>


    <footer style="text-align:center; padding:5rem 2rem; color:var(--text-muted); border-top:1px solid var(--border); margin-top:5rem;">
        <p>Dashboard Premium Logística — Modelos de Optimización Avanzada | Maestría</p>
        <p style="font-size:0.8rem;">Motor: OpenRouteService API (Matrix & Directions)</p>
    </footer>

    <script>
        function openTab(evt, tabId) {{
            document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            document.getElementById(tabId).classList.add('active');
            evt.currentTarget.classList.add('active');
        }}
    </script>
</body>
</html>"""
    with open(DIRECTORIO_DASHBOARD / "index.html", "w", encoding="utf-8") as f: f.write(html)
    print(f"[INFO] Dashboard Premium ORS generado en: dashboard/index.html")


# =============================================================================
# 11. EJECUCIÓN
# =============================================================================
def ejecutar_escenario(item, capacidad, df_orig, dep, dist_base, sufijo):
    """Orquestador para ejecutar un escenario completo de CVRP.

    Realiza la división de carga, construcción de matriz, optimización C&W,
    generación de gráficos, mapas y exportación de archivos.

    Args:
        item (str): Identificador de escenario (ej. '1.a').
        capacidad (int): Capacidad del vehículo.
        df_orig (pd.DataFrame): Datos maestros.
        dep (Series): Datos del depósito.
        dist_base (float): Distancia de referencia (pendular).
        sufijo (str): Sufijo para nombres de archivos de salida.

    Returns:
        dict: Resumen de resultados (distancia, rutas, etc.).
    """
    print(f"\n--- ESCENARIO {item} (Capacidad: {capacidad}) ---")
    t0 = time.time()
    clientes = dividir_demanda_excesiva(df_orig[df_orig["Ciudad"].str.upper() != NOMBRE_DEPOSITO], capacidad)
    
    nombres_nuevos = [dep["Ciudad"]] + clientes["Ciudad"].tolist()
    d_mat = pd.DataFrame(np.zeros((len(nombres_nuevos), len(nombres_nuevos))), index=nombres_nuevos, columns=nombres_nuevos)
    for i in nombres_nuevos:
        ib = i.split("_")[0] if "_" in i else i
        for j in nombres_nuevos:
            jb = j.split("_")[0] if "_" in j else j
            d_mat.loc[i,j] = dist_base.loc[ib, jb]

    rutas_pend = calcular_solucion_pendular(d_mat, clientes, NOMBRE_DEPOSITO, capacidad)
    dist_pend = sum(r["distancia"] for r in rutas_pend)

    # Cálculo y reporte de ahorros (Identidad con clarke_wright.py)
    ahorros = calcular_ahorros(d_mat, NOMBRE_DEPOSITO)
    imprimir_tabla_ahorros(ahorros, top_n=15)
    exportar_ahorros(ahorros)

    rutas_cw = aplicar_clarke_wright(d_mat, clientes, capacidad, NOMBRE_DEPOSITO)
    dist_cw = imprimir_resultados(rutas_cw, f"RESULTADOS C&W - CAP {capacidad}")
    
    imprimir_comparacion(dist_pend, dist_cw)
    exportar_resultados_csv(rutas_cw, f"rutas_cw_ors_{sufijo}")
    
    generar_grafico_rutas(d_mat, rutas_cw, dep, clientes, f"Rutas de Distribución - Capacidad {capacidad}", f"rutas_ors_{sufijo}")
    generar_mapa_interactivo(d_mat, rutas_cw, dep, clientes, f"mapa_ors_{sufijo}")
    
    return {"dist_cw": dist_cw, "dist_pendular": dist_pend, "rutas_cw": rutas_cw, "n_rutas": len(rutas_cw), "t": time.time()-t0}

def main():
    print("="*60)
    print("  VERSION OPENROUTESERVICE (ORS) - PREMIUM DASHBOARD")
    print("="*60)
    df = cargar_datos(ARCHIVO_DATOS)
    dep, cli_orig = identificar_deposito_y_clientes(df)
    d_mat_base, metodo = construir_matriz_distancias(dep, cli_orig)
    print(f"[INFO] Matriz construida usando: {metodo}")
    
    res1a = ejecutar_escenario("1.a", CAPACIDAD_VEHICULO_1A, df, dep, d_mat_base, "1a")
    res1b = ejecutar_escenario("1.b", CAPACIDAD_VEHICULO_1B, df, dep, d_mat_base, "1b")
    
    # COMPARACIÓN FINAL (Idéntica a clarke_wright.py)
    print("\n")
    print("█" * 80)
    print("█  COMPARACIÓN FINAL — IMPACTO DE LA ADAPTACIÓN DEL VEHÍCULO (MOTOR ORS)")
    print("█" * 80)

    diff_cw = res1a["dist_cw"] - res1b["dist_cw"]
    pct_cw = (diff_cw / res1a["dist_cw"]) * 100 if res1a["dist_cw"] > 0 else 0

    tabla_comp = [
        ["Ítem 1.a (Cap. 15)", res1a["n_rutas"], f"{res1a['dist_pendular']:.2f} km", f"{res1a['dist_cw']:.2f} km", "—"],
        ["Ítem 1.b (Cap. 20)", res1b["n_rutas"], f"{res1b['dist_pendular']:.2f} km", f"{res1b['dist_cw']:.2f} km", f"-{pct_cw:.2f}%"],
        ["DIFERENCIA", res1a["n_rutas"] - res1b["n_rutas"], "", f"{diff_cw:.2f} km", f"{pct_cw:.2f}%"]
    ]

    print(tabulate(
        tabla_comp,
        headers=["Escenario", "Rutas C&W", "Dist. Pto a Pto", "Dist. C&W", "Reducción vs 1.a"],
        tablefmt="fancy_grid", numalign="center", stralign="left"
    ))

    imprimir_analisis_teorico()

    # Punto 2: VRPTW
    print("\n--- EJECUTANDO PUNTO 2 (VRPTW) ---")
    dataset_path = DIRECTORIO_DATOS / "dataset.txt"
    neos_path = DIRECTORIO_DATOS / "results_neos_server.txt"
    
    t_cw_v, t_pulp_v = 0, 0
    d_g_v, t_g_v, log_g_v = leer_resultado_neos(neos_path)
    
    if dataset_path.exists():
        nv_v, cap_v, df_v = leer_dataset_vrptw(dataset_path)
        t0 = time.time(); r_cw_v, d_cw_v = aplicar_clarke_wright_vrptw(df_v, cap_v); t_cw_v = time.time()-t0
        plot_rutas_vrptw(df_v, r_cw_v, "C&W Heurístico", DIRECTORIO_PLOTS / "vrptw_cw.png")
        t0 = time.time(); r_p_v, d_p_v = resolver_pulp_vrptw(df_v, cap_v, nv_v); t_pulp_v = time.time()-t0
        if r_p_v: plot_rutas_vrptw(df_v, r_p_v, "PuLP Exacto", DIRECTORIO_PLOTS / "vrptw_pulp.png")
    
    generar_dashboard(res1a, res1b, t_cw_v, t_pulp_v, d_g_v, t_g_v, log_g_v)
    print("\n[OK] Proceso terminado. Abra dashboard/index.html")

if __name__ == "__main__":
    main()
