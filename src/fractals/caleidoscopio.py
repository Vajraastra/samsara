"""
caleidoscopio.py — Simetría caleidoscópica sobre nubes de puntos.

Aplica simetría diedral D_n sobre cualquier nube (xs, ys) ya generada.
No es un fractal en sí mismo, sino un post-proceso que multiplica la
riqueza visual de cualquier atractor, IFS o conjunto de Julia.

Simetría D_n (grupo diedral de orden 2n):
  - n rotaciones de 2π/n
  - n reflexiones (respecto a los ejes que dividen el círculo)

Algoritmo:
  1. Doblar todos los puntos al sector fundamental [0, π/n]
     usando coordenadas polares (reflejo si θ > π/n)
  2. Replicar ese sector con n rotaciones + n reflexiones
  3. Sub-muestrear para mantener n_puntos constante

El resultado es una nube con exacta simetría de orden n, con la
textura caótica del fractal original preservada en cada sector.
"""

import numpy as np


# Órdenes de simetría disponibles
ORDENES_DISPONIBLES = [3, 4, 5, 6, 7, 8]

# Etiquetas para logging
_NOMBRES = {3: 'trioide', 4: 'cuadroide', 5: 'pentoide',
            6: 'hexoide', 7: 'septoide', 8: 'octoide'}


def aplicar_simetria(xs: np.ndarray, ys: np.ndarray,
                     n_fold: int = 6) -> tuple:
    """
    Aplica simetría diedral D_n a la nube de puntos (xs, ys).

    Parámetros:
        xs, ys  : coordenadas de la nube, rango [-1, 1]
        n_fold  : orden de simetría (3–8)

    Retorna:
        xs_sim, ys_sim : nueva nube con simetría D_n, misma longitud,
                         normalizada a [-1, 1]
    """
    n = max(3, min(8, int(n_fold)))
    sector = np.pi / n          # ángulo del sector fundamental

    # 1. Convertir a polares
    r   = np.sqrt(xs * xs + ys * ys)
    theta = np.arctan2(ys, xs)  # [-π, π]

    # 2. Normalizar θ a [0, 2π)
    theta = theta % (2 * np.pi)

    # 3. Doblar al sector fundamental [0, π/n]
    #    Reducir a [0, 2π/n] usando módulo, luego reflejar si > π/n
    sector2 = 2 * sector
    theta_fold = theta % sector2
    # Reflexión: si el punto cae en la segunda mitad del sector2, reflejar
    mask_reflect = theta_fold > sector
    theta_fold[mask_reflect] = sector2 - theta_fold[mask_reflect]
    # theta_fold ∈ [0, π/n]

    # 4. Replicar: n rotaciones × 2 (con y sin reflexión) = 2n copias
    partes_x = []
    partes_y = []

    for k in range(n):
        ang = k * sector2       # ángulo de la k-ésima réplica

        # Copia directa (rotación)
        theta_k = theta_fold + ang
        partes_x.append(r * np.cos(theta_k))
        partes_y.append(r * np.sin(theta_k))

        # Copia reflejada (respecto al eje central del sector k)
        theta_kr = sector2 - theta_fold + ang   # reflejar y rotar
        partes_x.append(r * np.cos(theta_kr))
        partes_y.append(r * np.sin(theta_kr))

    xs_sim = np.concatenate(partes_x)
    ys_sim = np.concatenate(partes_y)

    # 5. Sub-muestrear para mantener el mismo n_puntos
    n_orig = len(xs)
    if len(xs_sim) > n_orig:
        idx = np.random.choice(len(xs_sim), n_orig, replace=False)
        xs_sim = xs_sim[idx]
        ys_sim = ys_sim[idx]

    # 6. Renormalizar a [-1, 1]
    xs_sim = _normalizar(xs_sim)
    ys_sim = _normalizar(ys_sim)

    return xs_sim, ys_sim


def nombre_simetria(n_fold: int) -> str:
    return _NOMBRES.get(n_fold, f'sim{n_fold}')


def _normalizar(arr):
    p1, p99 = np.percentile(arr, [1, 99])
    rango = p99 - p1
    if rango < 1e-9:
        return np.zeros_like(arr)
    return np.clip((arr - p1) / rango * 2 - 1, -1, 1)
