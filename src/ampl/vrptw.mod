# Modelo VRPTW en AMPL
# Propósito: Resolver Problema de Ruteo de Vehículos con Ventanas de Tiempo (VRP-TM)
# Formulación basada en MTZ para eliminación de subtours y ventanas de tiempo.

param n; # Número de clientes (excluyendo depósito)
set NODES := 0..n;
set CUSTOMERS := 1..n;

param coordX {NODES};
param coordY {NODES};
param demand {NODES};
param ready {NODES};
param due {NODES};
param service {NODES};
param capacity;
param num_vehicles;

# Distancia Euclídea (Criterio de optimización)
param d {i in NODES, j in NODES} := sqrt((coordX[i]-coordX[j])^2 + (coordY[i]-coordY[j])^2);

# Variables de Decisión
var x {NODES, NODES} binary; # 1 si el vehículo viaja del nodo i al j
var t {NODES} >= 0;          # Tiempo de llegada al nodo i
var u {NODES} >= 0;          # Carga acumulada al llegar al nodo i

# --- Función Objetivo: Minimizar Distancia Total Recorrida ---
minimize TotalDistance:
    sum {i in NODES, j in NODES: i <> j} d[i,j] * x[i,j];

# --- Restricciones de Visita (Assignment Constraints) ---
# Cada cliente debe tener exactamente un arco de entrada y uno de salida
subject to Degree_In {i in CUSTOMERS}:
    sum {j in NODES: i <> j} x[j,i] = 1;

subject to Degree_Out {i in CUSTOMERS}:
    sum {j in NODES: i <> j} x[i,j] = 1;

# --- Restricciones del Depósito (Depot Operations) ---
# Límite de flota: El número de rutas salientes no debe superar los camiones disponibles
subject to Fleet_Capacity:
    sum {j in CUSTOMERS} x[0,j] <= num_vehicles;

# Balance de flujo en el depósito (Conservación de rutas)
subject to Depot_Flow_Balance:
    sum {j in CUSTOMERS} x[0,j] = sum {i in CUSTOMERS} x[i,0];

# --- Restricciones de Tiempo (Time Windows & MTZ Subtour Elimination) ---
# Big-M para tiempo basado en el horizonte máximo del depósito
param M_time := max {i in NODES} due[i] + max {i in NODES, j in NODES} (service[i] + d[i,j]);

# Continuidad temporal y eliminación de subtours mediante formulación MTZ
subject to Arrival_Time_Continuity {i in NODES, j in CUSTOMERS: i <> j}:
    t[j] >= t[i] + service[i] + d[i,j] - M_time * (1 - x[i,j]);

# Cumplimiento de Ventanas de Tiempo (Ready time y Due date)
subject to Window_Ready {i in NODES}:
    t[i] >= ready[i];

subject to Window_Due {i in NODES}:
    t[i] <= due[i];

# --- Restricciones de Capacidad (Load Constraints & MTZ) ---
# Acumulación de carga y eliminación de subtours basada en demanda
subject to Load_Continuity {i in NODES, j in CUSTOMERS: i <> j}:
    u[j] >= u[i] + demand[j] - capacity * (1 - x[i,j]);

# Límite de capacidad del vehículo en cada nodo
subject to Vehicle_Capacity_Limit {i in NODES}:
    u[i] <= capacity;

# Garantía de satisfacción de demanda mínima por cliente
subject to Minimum_Customer_Load {i in CUSTOMERS}:
    u[i] >= demand[i];

# Condiciones Iniciales en el Depósito (Base Case)
subject to Depot_Initial_Load:
    u[0] = 0;

subject to Depot_Initial_Time:
    t[0] = 0;
