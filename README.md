# Modelos de Optimización Avanzada — Tarea 2

## 1. Problema de Ruteo de Vehículos (CVRP) — Colchones "El Buen Dormir"

### 1.a. Algoritmo de Ahorros de Clarke & Wright (1964)

#### Descripción del Problema

La empresa **Colchones "El Buen Dormir"**, con sede en **Tunja (Boyacá)**, atiende a diversos municipios del departamento de Boyacá en sus ciclos de distribución. Actualmente, el chofer Don Clark realiza las entregas bajo un esquema **punto a punto** (un viaje de ida y vuelta por cada municipio), lo cual resulta ineficiente en términos de combustible y tiempo.

El vehículo de reparto tiene una **capacidad máxima de 15 colchones**. El objetivo es determinar el **agrupamiento óptimo de municipios en rutas** y la **secuencia de visita** dentro de cada ruta, de modo que se **minimice la distancia total recorrida** en la entrega de todos los colchones.

Para ello se emplea el **Algoritmo de Ahorros de Clarke & Wright (1964)**, uno de los métodos heurísticos más reconocidos en la literatura de Investigación de Operaciones para resolver el Problema de Ruteo de Vehículos con Capacidad Restringida (CVRP).

## Referencia Bibliográfica

> Clarke, G. & Wright, J. W. (1964). *Scheduling of Vehicles from a Central Depot to a Number of Delivery Points*. **Operations Research**, 12(4), 568–581.  
> [https://doi.org/10.1287/opre.12.4.568](https://doi.org/10.1287/opre.12.4.568)

## Fundamento Teórico del Algoritmo

### Concepto de Ahorro

Dado un depósito `0` y dos clientes `i` y `j`, el **ahorro** de combinar ambos clientes en una misma ruta se calcula como:

```
s(i, j) = d(0, i) + d(0, j) − d(i, j)
```

Donde `d(a, b)` representa la distancia geodésica entre los nodos `a` y `b`. Un ahorro positivo indica que visitar `i` y `j` en la misma ruta es más eficiente que realizar dos viajes punto a punto independientes.

### Procedimiento (Versión Secuencial)

1. **Inicialización**: Crear una ruta punto a punto individual `(0 → i → 0)` para cada cliente `i`.
2. **Cálculo de ahorros**: Computar `s(i, j)` para todos los pares de clientes `(i, j)`.
3. **Ordenamiento**: Ordenar los ahorros en orden **descendente**.
4. **Fusión iterativa**: Para cada par `(i, j)` con el mayor ahorro restante:
   - Verificar que `i` y `j` pertenezcan a **rutas distintas**.
   - Verificar que ambos sean **nodos extremos** de sus respectivas rutas.
   - Verificar que la **carga combinada no exceda la capacidad** del vehículo.
   - Si se cumplen las condiciones, **fusionar** las dos rutas.
5. **Terminación**: Repetir hasta agotar la lista de ahorros.

#### Tratamiento de Demandas Excesivas

Cuando la demanda de un municipio excede la capacidad del vehículo (por ejemplo, un municipio requiere 18 colchones y la capacidad es 15), el script **divide automáticamente** la entrega en múltiples viajes parciales al mismo destino.

---

Si al vehículo se le realiza una adaptación que incrementa su capacidad de carga de **15 a 20 colchones**, ¿qué impacto tendría en la distancia total recorrida?

Este ítem reutiliza el mismo algoritmo de Clarke & Wright (1964) y la misma matriz de distancias por carretera (OSRM) del ítem 1.a, pero con la restricción de capacidad modificada a **Q = 20**. El script ejecuta ambos escenarios de forma automática y presenta al final una **tabla comparativa** con:

- El número de rutas generadas en cada caso.
- La distancia total recorrida con C&W para cada capacidad.
- La reducción porcentual en distancia al ampliar la capacidad.

---

## Estructura Integral del Proyecto

A continuación se detalla la función de cada archivo dentro del repositorio, organizados por su rol en la solución:

### 📂 Raíz del Proyecto
- **README.md**: Documentación técnica, manual de usuario y análisis de resultados.
- **requirements.txt**: Archivo de dependencias para la recreación del entorno virtual.

### 📁 data/ (Repositorio de Datos)
- **boyaca_dataset.csv**: Información geográfica y demanda de colchones para los municipios de Boyacá.
- **dataset.txt**: Instancia de ruteo con 100 clientes y ventanas de tiempo (formato Solomon).
- **results_neos_server.txt**: Registro del servidor NEOS que certifica la solución óptima de Gurobi (828.94 km).
- **results.txt**: Salida detallada de consola del script principal (src/clarke_wright_ors.py), incluyendo métricas y tablas de ejecución.
- **ors_cache.json**: Almacenamiento local de consultas a la API de OpenRouteService para optimizar el rendimiento.

### 📁 src/ (Núcleo de Optimización)
- **clarke_wright_ors.py**: Script principal de producción. Integra ruteo vial real y genera el dashboard interactivo.
- **ampl/vrptw.mod**: Modelo matemático formal en lenguaje AMPL con eliminación de subtours.
- **ampl/vrptw.dat**: Traslación de datos del dataset a parámetros del modelo AMPL.
- **ampl/vrptw.run**: Instrucciones de ejecución para resolver el modelo mediante Gurobi.

### 📁 output/ (Resultados de Ejecución)
- **csv/rutas_cw_ors_1b.csv**: Secuencia detallada, carga y distancia de la mejor solución para Boyacá.
- **csv/matriz_distancias_ors.csv**: Distancias entre todos los puntos calculadas por el motor vial.
- **plots/rutas_ors_1b.png**: Visualización geoespacial de la solución óptima de distribución.
- **maps/mapa_ors_1b.html**: Mapa interactivo profesional con trazado real sobre carreteras.

### 📁 dashboard/ (Interfaz de Usuario)
- **index.html**: Aplicación web de una sola página para la exploración interactiva de los 4 escenarios clave.

---

## Resultados Visuales y Análisis de Desempeño

El sistema genera visualizaciones automáticas para facilitar la interpretación de las soluciones ruteadas.

### 1. Ruteo de Distribución en Boyacá (CVRP)
Se visualiza el impacto de consolidar entregas en rutas eficientes utilizando la red vial real.

| Escenario 1.a (Vehículo Estándar - 15) | Escenario 1.b (Vehículo Adaptado - 20) |
|:---:|:---:|
| ![CVRP Cap 15](output/plots/rutas_ors_1a.png) | ![CVRP Cap 20](output/plots/rutas_ors_1b.png) |
| **Análisis**: Con capacidad de 15, el sistema requiere 12 rutas para cubrir la demanda. La dispersión de los municipios de Boyacá obliga a rutas más cortas y frecuentes. | **Análisis**: Al incrementar la capacidad a 20, se logra fusionar rutas periféricas, reduciendo los envíos a 8. Esto representa una **mejora del 28%** en la eficiencia operativa. |

### 2. Resolución de Problemas Complejos (VRPTW - 100 Nodos)
Comparación entre la agilidad de la heurística y la precisión del modelo matemático exacto.

| Solución Heurística (C&W) | Solución Exacta (Gurobi/PuLP) |
|:---:|:---:|
| ![Heurística](output/plots/vrptw_cw.png) | ![Exacto](output/plots/vrptw_pulp.png) |
| **Contexto**: El algoritmo de ahorros permite obtener una solución válida (930.12 km) de forma casi instantánea, ideal para ruteo dinámico. | **Contexto**: El modelo exacto procesa la globalidad del problema, optimizando el cumplimiento estricto de horarios y logrando el óptimo global de **828.94 km**. |

---
- **pip** (gestor de paquetes de Python)
- Sistema operativo: macOS, Linux o Windows

## Instrucciones de Instalación y Ejecución

### Paso 1: Clonar o descargar el proyecto

Asegúrese de tener el directorio `Tarea2/` con la estructura indicada anteriormente.

### Paso 2: Crear el entorno virtual

Abra una terminal y navegue al directorio raíz del proyecto:

```bash
cd /ruta/a/Tarea2
```

Cree un entorno virtual de Python:

```bash
python3 -m venv venv
```

### Paso 3: Activar el entorno virtual

**macOS / Linux:**
```bash
source venv/bin/activate
```

**Windows (PowerShell):**
```powershell
.\venv\Scripts\Activate.ps1
```

**Windows (CMD):**
```cmd
venv\Scripts\activate.bat
```

Una vez activado, el prompt de la terminal mostrará el prefijo `(venv)`.

### Paso 4: Instalar las dependencias

```bash
pip install -r requirements.txt
```

Las dependencias principales son:

| Paquete      | Versión mínima | Descripción                                      |
|-------------|---------------|--------------------------------------------------|
| `pandas`    | ≥ 2.0.0       | Manipulación y análisis de datos tabulares        |
| `numpy`     | ≥ 1.24.0      | Operaciones numéricas y matriciales              |
| `geopy`     | ≥ 2.4.0       | Cálculo de distancias geodésicas                  |
| `matplotlib`| ≥ 3.7.0       | Generación de gráficos estáticos                  |
| `tabulate`  | ≥ 0.9.0       | Formateo de tablas en consola                     |
| `folium`    | ≥ 0.14.0      | Mapas interactivos basados en Leaflet.js          |

### Paso 5: Ejecutar el script

```bash
python src/clarke_wright.py
```

### Paso 6: Revisar los resultados

Los archivos de salida se generan automáticamente en el directorio `results/`:

- **Archivos CSV**: Contienen los datos numéricos de las rutas y ahorros.
- **Gráficos PNG**: Visualización estática de las rutas en coordenadas geográficas.
- **Mapa HTML**: Abrir `results/mapa_rutas_cw.html` en un navegador web para explorar las rutas sobre un mapa real de Boyacá.

### Paso 7: Desactivar el entorno virtual (opcional)

```bash
deactivate
```

## Descripción del Archivo de Datos

El archivo `data/boyaca_dataset.csv` contiene la siguiente estructura:

| Columna        | Tipo    | Descripción                                     |
|---------------|---------|--------------------------------------------------|
| `Departamento`| Texto   | Departamento (siempre "BOYACA")                  |
| `Ciudad`      | Texto   | Nombre del municipio                              |
| `Cantidad`    | Entero  | Número de colchones a entregar (demanda)         |
| `Latitud`     | Decimal | Latitud geográfica del municipio (grados)        |
| `Longitud`    | Decimal | Longitud geográfica del municipio (grados)       |

**Nota**: El municipio con `Cantidad = 0` (Tunja) es el depósito.

## Descripción de las Salidas

### Consola

El script imprime en consola:

1. **Información de carga de datos**: Número de registros, depósito identificado, demanda total.
2. **Fragmento de la matriz de distancias**: Primeras 6 filas y columnas.
3. **Top 20 ahorros calculados**: Tabla con los pares de mayor ahorro.
4. **Solución punto a punto**: Detalle de cada viaje individual con su distancia.
5. **Solución C&W**: Rutas agrupadas con secuencia, carga y distancia.
6. **Análisis comparativo**: Tabla con la reducción porcentual en distancia.

### Archivos Generados

| Archivo                        | Formato | Contenido                                    |
|-------------------------------|---------|----------------------------------------------|
| `matriz_distancias.csv`       | CSV     | Matriz simétrica de distancias (km)          |
| `ahorros_cw.csv`              | CSV     | Lista completa de ahorros s(i,j)             |
| `rutas_pendulares.csv`        | CSV     | Rutas de la solución actual (punto a punto)   |
| `rutas_clarke_wright.csv`     | CSV     | Rutas de la solución optimizada               |
| `rutas_clarke_wright.png`     | PNG     | Gráfico de rutas optimizadas                  |
| `rutas_pendulares.png`        | PNG     | Gráfico de rutas punto a punto                |
| `mapa_rutas_cw.html`          | HTML    | Mapa interactivo con OpenStreetMap            |

## Resultados de Ejecución

A continuación se presenta un resumen de la salida en consola al ejecutar la optimización de rutas:

### Ítem 1.a (C&W Capacidad 15)

```text
================================================================================
  ANÁLISIS COMPARATIVO DE SOLUCIONES
================================================================================
╒═════════════════════════════════╤═══════════════════╤═════════════════╕
│ Estrategia                      │ Distancia Total   │ Reducción (%)   │
╞═════════════════════════════════╪═══════════════════╪═════════════════╡
│ Solución punto a punto (actual) │ 3038.21 km        │ —               │
├─────────────────────────────────┼───────────────────┼─────────────────┤
│ Solución C&W (propuesta)        │ 2696.12 km        │ 11.26%          │
├─────────────────────────────────┼───────────────────┼─────────────────┤
│ AHORRO OBTENIDO                 │ 342.09 km         │ 11.26%          │
╘═════════════════════════════════╧═══════════════════╧═════════════════╛
[INFO] Número de rutas (viajes): 12
[INFO] Tiempo total procesando escenario 1.a: 10.45 s
```

### Ítem 1.b (C&W Capacidad 20)

```text
================================================================================
  ANÁLISIS COMPARATIVO DE SOLUCIONES
================================================================================
╒═════════════════════════════════╤═══════════════════╤═════════════════╕
│ Estrategia                      │ Distancia Total   │ Reducción (%)   │
╞═════════════════════════════════╪═══════════════════╪═════════════════╡
│ Solución punto a punto (actual) │ 2675.09 km        │ —               │
├─────────────────────────────────┼───────────────────┼─────────────────┤
│ Solución C&W (propuesta)        │ 1934.39 km        │ 27.69%          │
├─────────────────────────────────┼───────────────────┼─────────────────┤
│ AHORRO OBTENIDO                 │ 740.70 km         │ 27.69%          │
╘═════════════════════════════════╧═══════════════════╧═════════════════╛
[INFO] Número de rutas (viajes): 8
[INFO] Tiempo total procesando escenario 1.b: 8.12 s

████████████████████████████████████████████████████████████████████████████████
█  COMPARACIÓN FINAL — IMPACTO DE LA ADAPTACIÓN DEL VEHÍCULO (MOTOR ORS)
████████████████████████████████████████████████████████████████████████████████
╒════════════════════╤═════════════╤═══════════════════╤═════════════╤════════════════════╕
│ Escenario          │  Rutas C&W  │ Dist. Pto a Pto   │ Dist. C&W   │ Reducción vs 1.a   │
╞════════════════════╪═════════════╪═══════════════════╪═════════════╪════════════════════╡
│ Ítem 1.a (Cap. 15) │     12      │ 3038.21 km        │ 2696.12 km  │ —                  │
├────────────────────┼─────────────┼───────────────────┼─────────────┼────────────────────┤
│ Ítem 1.b (Cap. 20) │      8      │ 2675.09 km        │ 1934.39 km  │ -28.25%            │
├────────────────────┼─────────────┼───────────────────┼─────────────┼────────────────────┤
│ DIFERENCIA         │      4      │                   │ 761.73 km   │ 28.25%             │
╘════════════════════╧═════════════╧═══════════════════╧═════════════╧════════════════════╛
```

### Ítem 2: Ejecución del Solver VRPTW
```text
────────────────────────────────────────
  EJECUTANDO SOLVER VRPTW (PUNTO 2)
────────────────────────────────────────
[CW] Iniciando C&W para VRPTW...
[CW] C&W terminado. Distancia: 930.12. Rutas: 12
[PuLP] Construyendo modelo VRPTW (Total nodos: 101)...
[PuLP] Modelo construido. Iniciando resolución (Tiempo límite: 60s)...
[PuLP] Estado: Optimal
[PuLP] Solución encontrada. Distancia (Objetivo): 828.94
```

## Notas Técnicas

1. **Distancias por carretera (OSRM)**: El script utiliza como método principal la **API Table de OSRM** (Open Source Routing Machine), un servicio gratuito y de código abierto que calcula distancias reales de conducción sobre la red vial de **OpenStreetMap**. Esto proporciona distancias mucho más precisas que los métodos puramente geométricos, ya que considera la topografía, la red vial existente y las restricciones de tránsito.

2. **Respaldo geodésico**: Si la API de OSRM no está disponible (sin conexión a Internet, servidor caído, etc.), el script utiliza automáticamente la fórmula de Vincenty (implementada en `geopy`) como respaldo. Esta calcula la distancia sobre el elipsoide WGS-84, que es inferior a la distancia real por carretera.

3. **Demandas que exceden la capacidad**: El municipio de Boavita requiere 18 colchones, lo cual excede la capacidad del vehículo (15). El script divide automáticamente esta entrega en dos viajes: uno de 15 colchones y otro de 3 colchones. Ambos viajes se tratan como "clientes virtuales" independientes en el algoritmo.

4. **Complejidad algorítmica**: El cálculo de ahorros tiene complejidad O(n²) donde n es el número de clientes. La fase de fusión es O(n² log n) debido al ordenamiento previo de los ahorros.

5. **Optimalidad**: El algoritmo de Clarke & Wright es un método **heurístico** (no exacto). Si bien no garantiza la solución óptima global, es reconocido por producir soluciones de alta calidad en la práctica, típicamente dentro del 5–10% del óptimo.

6. **Conexión a Internet**: Se requiere conexión a Internet para el cálculo por carretera (OSRM). Sin conexión, el script funciona igualmente con el respaldo geodésico.

## Licencia

Este proyecto es de carácter **académico** y fue desarrollado como parte del curso de Modelos de Optimización Avanzada del programa de Maestría.
