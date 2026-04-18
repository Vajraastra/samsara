"""
simetricos.py — Atractores de Simetría de Iconos (Sprott 1993).

Generan nubes de puntos con simetría rotacional exacta de orden n (3-7).
Son visualmente muy distintos a los atractores de Clifford/De Jong:
formas cristalinas con n pétalos o brazos que emergen del caos.

Fórmula compleja de iteración:
    z(k+1) = (λ + iω)·z + α·|z|²·z + β·z̄^(n-1)

En forma cartesiana:
    r²  = x² + y²
    θ   = atan2(y, x)
    x'  = (λ + α·r²)·x − ω·y + β·r^(n-1)·cos((n-1)·θ)
    y'  = (λ + α·r²)·y + ω·x − β·r^(n-1)·sin((n-1)·θ)

λ (lambda) controla la amplitud global.
α (alpha) controla la contracción con la distancia (típicamente negativo).
β (beta) controla la amplitud de los pétalos.
ω (omega) introduce giro espiral.
n es el orden de simetría — cuántos pétalos/brazos aparecen.

Implementación: enfoque multi-trayectoria vectorizado con numpy.
  N_TRAJ trayectorias paralelas × N_PASOS pasos = n_puntos totales.
  Solo ~N_PASOS iteraciones Python (en lugar de n_puntos).
"""

import numpy as np
from dataclasses import dataclass


@dataclass
class ParamsSimetrico:
    """Parámetros de un atractor simétrico de orden n."""
    lam:    float = 1.56    # lambda — amplitud global
    alpha:  float = -1.0   # contracción con distancia (negativo = estable)
    beta:   float = -0.10  # amplitud de pétalos
    omega:  float =  0.10  # giro espiral (0 = sin giro)
    n:      int   =  3     # orden de simetría (3 = trébol, 5 = estrella, etc.)
    nombre: str   = 'simétrico'

    def copiar(self):
        return ParamsSimetrico(self.lam, self.alpha, self.beta,
                               self.omega, self.n, self.nombre)

    def como_array(self) -> np.ndarray:
        return np.array([self.lam, self.alpha, self.beta, self.omega],
                        dtype=np.float64)

    @classmethod
    def desde_array(cls, arr, n: int = 3, nombre: str = 'simétrico'):
        return cls(float(arr[0]), float(arr[1]), float(arr[2]),
                   float(arr[3]), n, nombre)


# --- Presets visualmente interesantes ---
# Cubriendo simetrías 3, 4, 5, 6 y 7.
PRESETS_SIMETRICO = [
    # λ,     α,     β,    ω,    n,   nombre
    ParamsSimetrico( 1.56, -1.00, -0.10,  0.10, 3, 'trebol'),       # 3 pétalos con espiral
    ParamsSimetrico( 1.56, -1.00,  0.10,  0.00, 3, 'triedo'),        # 3 pétalos simétrico
    ParamsSimetrico( 1.50, -1.00,  0.10,  0.00, 4, 'cuadrifolio'),   # 4 pétalos
    ParamsSimetrico( 1.50, -1.00, -0.10,  0.20, 4, 'espiral4'),      # 4 pétalos en espiral
    ParamsSimetrico( 1.455,-1.00,  0.03,  0.10, 5, 'pentaloba'),     # 5 pétalos con giro
    ParamsSimetrico( 1.455,-1.00, -0.06,  0.00, 5, 'pentaflor'),     # 5 pétalos densos
    ParamsSimetrico( 1.50, -1.20,  0.15,  0.00, 6, 'hexagonal'),     # 6 pétalos cristalino
    ParamsSimetrico( 1.90, -1.80,  0.05,  0.10, 7, 'heptagonal'),    # 7 pétalos
]


# ─── Iteración vectorizada multi-trayectoria ──────────────────────────────────

_N_TRAJ  = 1000   # trayectorias paralelas
_WARMUP  = 60     # iteraciones de calentamiento (se descartan)
_MAX_R2  = 1600.0 # |z|² máximo antes de resetear (r=40)


def _iterar_simetrico(lam: float, alpha: float, beta: float,
                      omega: float, n: int, n_puntos: int):
    """
    Genera n_puntos usando N_TRAJ trayectorias simultáneas.
    Cada paso opera sobre un array de N_TRAJ puntos con numpy — solo
    n_puntos // N_TRAJ iteraciones Python en total.
    """
    # Puntos iniciales distribuidos en un disco pequeño
    rng  = np.random.default_rng(42)
    x    = rng.uniform(-0.1, 0.1, _N_TRAJ)
    y    = rng.uniform(-0.1, 0.1, _N_TRAJ)
    n1   = n - 1   # precalculado para el loop

    # Calentamiento: deja que las trayectorias converjan al atractor
    for _ in range(_WARMUP):
        r2    = x * x + y * y
        r     = np.sqrt(r2 + 1e-14)
        theta = np.arctan2(y, x)
        rn1   = r ** n1
        c_n1  = np.cos(n1 * theta)
        s_n1  = np.sin(n1 * theta)

        factor = lam + alpha * r2
        xn = factor * x - omega * y + beta * rn1 * c_n1
        yn = factor * y + omega * x - beta * rn1 * s_n1

        # Resetear trayectorias divergentes
        diverge = (xn * xn + yn * yn) > _MAX_R2
        xn = np.where(diverge, rng.uniform(-0.1, 0.1, _N_TRAJ), xn)
        yn = np.where(diverge, rng.uniform(-0.1, 0.1, _N_TRAJ), yn)
        x, y = xn, yn

    # Generación real
    n_pasos = (n_puntos + _N_TRAJ - 1) // _N_TRAJ
    all_xs  = np.empty(n_pasos * _N_TRAJ)
    all_ys  = np.empty(n_pasos * _N_TRAJ)

    for paso in range(n_pasos):
        r2    = x * x + y * y
        r     = np.sqrt(r2 + 1e-14)
        theta = np.arctan2(y, x)
        rn1   = r ** n1
        c_n1  = np.cos(n1 * theta)
        s_n1  = np.sin(n1 * theta)

        factor = lam + alpha * r2
        xn = factor * x - omega * y + beta * rn1 * c_n1
        yn = factor * y + omega * x - beta * rn1 * s_n1

        diverge = (xn * xn + yn * yn) > _MAX_R2
        xn = np.where(diverge, rng.uniform(-0.1, 0.1, _N_TRAJ), xn)
        yn = np.where(diverge, rng.uniform(-0.1, 0.1, _N_TRAJ), yn)
        x, y = xn, yn

        inicio = paso * _N_TRAJ
        all_xs[inicio:inicio + _N_TRAJ] = x
        all_ys[inicio:inicio + _N_TRAJ] = y

    return all_xs[:n_puntos], all_ys[:n_puntos]


def _normalizar(arr: np.ndarray) -> np.ndarray:
    """Normaliza a [-1, 1] con percentiles para robustez ante outliers."""
    p1, p99 = np.percentile(arr, [1, 99])
    rango = p99 - p1
    if rango < 1e-9:
        return np.zeros_like(arr)
    return np.clip((arr - p1) / rango * 2.0 - 1.0, -1.0, 1.0)


def generar_simetrico(params: ParamsSimetrico, n_puntos: int = 200_000):
    """
    Genera la nube de puntos del atractor simétrico.
    Retorna xs, ys: arrays float64 normalizados en [-1, 1].
    """
    xs, ys = _iterar_simetrico(
        params.lam, params.alpha, params.beta,
        params.omega, params.n, n_puntos
    )
    return _normalizar(xs), _normalizar(ys)


def interpolar_simetrico(p1: ParamsSimetrico, p2: ParamsSimetrico,
                         t: float) -> ParamsSimetrico:
    """
    Interpola linealmente entre dos conjuntos de parámetros.
    t=0 → p1, t=1 → p2.
    n (orden de simetría) y nombre cambian en t=0.5.
    """
    t_c  = float(np.clip(t, 0.0, 1.0))
    arr  = p1.como_array() * (1.0 - t_c) + p2.como_array() * t_c
    n    = p1.n      if t_c < 0.5 else p2.n
    nom  = p1.nombre if t_c < 0.5 else p2.nombre
    return ParamsSimetrico.desde_array(arr, n, nom)
