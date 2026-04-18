"""
julia.py — Conjuntos de Julia por iteración inversa.

Técnica: backward IFS / inverse iteration.
  z → ±√(z - c)   [dos ramas en cada paso]

Se lanzan N_TRAJ trayectorias en paralelo. En cada paso cada punto
toma aleatoriamente la rama + o − de la raíz cuadrada.
Después de WARMUP pasos los puntos convergen al conjunto de Julia y
se acumulan como nube de puntos.

El conjunto de Julia J(c) es la frontera del dominio de atracción de ∞.
Para c dentro del conjunto de Mandelbrot, J(c) es conexo y visualmente
rico; fuera es un polvo de Cantor. Los presets usan c dentro o cerca del
borde del Mandelbrot para obtener formas interesantes.

Fórmula de la raíz cuadrada compleja:
  sea r = |z - c|
  raíz+ = ( sqrt((r + Re(z-c))/2),  sign(Im(z-c)) * sqrt((r - Re(z-c))/2) )
  raíz− = −raíz+
"""

import numpy as np
from dataclasses import dataclass


@dataclass
class ParamsJulia:
    """Parámetros que definen un conjunto de Julia."""
    c_real: float
    c_imag: float
    nombre: str = 'julia'

    def copiar(self):
        return ParamsJulia(self.c_real, self.c_imag, self.nombre)

    def como_array(self) -> np.ndarray:
        return np.array([self.c_real, self.c_imag])

    @classmethod
    def desde_array(cls, arr, nombre='julia'):
        return cls(float(arr[0]), float(arr[1]), nombre)


# Presets clásicos del conjunto de Julia
# c elegidos dentro o cerca del borde del Mandelbrot para formas ricas
PRESETS_JULIA = [
    ParamsJulia(-0.700,  0.270, 'conejo'),      # Douady rabbit — trilobular
    ParamsJulia(-0.400,  0.600, 'dendrita'),    # rama densa, tipo árbol
    ParamsJulia( 0.285,  0.010, 'espiral'),     # espiral delicada
    ParamsJulia(-0.835, -0.232, 'clasico'),     # clásico denso
    ParamsJulia(-0.727,  0.189, 'caballo'),     # seahorse valley
    ParamsJulia(-0.123,  0.745, 'coliflor'),   # forma orgánica bulbosa
    ParamsJulia( 0.000,  0.800, 'circulo'),    # casi círculo, borde fractal
    ParamsJulia(-0.600,  0.440, 'espina'),     # espina central prominente
]


# Parámetros de generación
_N_TRAJ  = 2000    # trayectorias paralelas
_WARMUP  = 80      # pasos de calentamiento (descartar)
_N_PASOS = 100     # pasos acumulados por trayectoria
_MAX_R2  = 4.0     # radio² máximo antes de descartar punto


def generar_julia(params: ParamsJulia, n_puntos: int = 200_000):
    """
    Genera la nube de puntos del conjunto de Julia por iteración inversa.

    Retorna:
        xs, ys : arrays numpy float64 normalizados a [-1, 1]
    """
    c_r = params.c_real
    c_i = params.c_imag

    rng = np.random.default_rng()

    # Calcular cuántos pasos necesitamos dado n_puntos y n_traj
    pasos_necesarios = max(_N_PASOS, (n_puntos + _N_TRAJ - 1) // _N_TRAJ)

    # Inicializar trayectorias con puntos aleatorios en el disco unitario
    theta0 = rng.uniform(0, 2 * np.pi, _N_TRAJ)
    r0     = np.sqrt(rng.uniform(0, 1, _N_TRAJ))
    xr = r0 * np.cos(theta0)   # parte real
    xi = r0 * np.sin(theta0)   # parte imaginaria

    # Colectores
    xs_out = np.empty(0, dtype=np.float64)
    ys_out = np.empty(0, dtype=np.float64)

    for paso in range(_WARMUP + pasos_necesarios):
        # z - c
        wr = xr - c_r
        wi = xi - c_i

        # |z - c|
        r = np.sqrt(wr * wr + wi * wi)
        r = np.maximum(r, 1e-12)  # evitar división por cero

        # Parte real e imaginaria de √(z - c)
        # Re(√w) = sqrt((r + Re(w)) / 2)
        # Im(√w) = sign(Im(w)) * sqrt((r - Re(w)) / 2)
        half_rp = np.maximum((r + wr) * 0.5, 0.0)
        half_rm = np.maximum((r - wr) * 0.5, 0.0)

        sqrt_r = np.sqrt(half_rp)
        sqrt_i = np.sign(wi) * np.sqrt(half_rm)

        # Elegir rama aleatoriamente (±) por trayectoria
        signo = rng.choice([-1.0, 1.0], size=_N_TRAJ)
        xr = signo * sqrt_r
        xi = signo * sqrt_i

        # Descartar puntos que escapan (no deberían en inversa, pero por
        # acumulación de error numérico puede ocurrir)
        r2 = xr * xr + xi * xi
        mask = r2 < _MAX_R2
        if not np.any(mask):
            # Reinicializar todas las trayectorias
            theta_r = rng.uniform(0, 2 * np.pi, _N_TRAJ)
            r_r     = np.sqrt(rng.uniform(0, 1, _N_TRAJ))
            xr = r_r * np.cos(theta_r)
            xi = r_r * np.sin(theta_r)
            continue

        # Reinicializar las que escaparon
        n_escapados = np.sum(~mask)
        if n_escapados > 0:
            theta_e = rng.uniform(0, 2 * np.pi, n_escapados)
            r_e     = np.sqrt(rng.uniform(0, 1, n_escapados))
            xr[~mask] = r_e * np.cos(theta_e)
            xi[~mask] = r_e * np.sin(theta_e)

        # Acumular después del warmup
        if paso >= _WARMUP:
            xs_out = np.append(xs_out, xr[mask])
            ys_out = np.append(ys_out, xi[mask])

        if len(xs_out) >= n_puntos:
            break

    # Truncar si acumulamos de más
    xs_out = xs_out[:n_puntos]
    ys_out = ys_out[:n_puntos]

    if len(xs_out) < 100:
        # Fallback: nube aleatoria (no debería ocurrir con presets válidos)
        xs_out = rng.uniform(-1, 1, n_puntos)
        ys_out = rng.uniform(-1, 1, n_puntos)

    xs_out = _normalizar(xs_out)
    ys_out = _normalizar(ys_out)

    return xs_out, ys_out


def _normalizar(arr):
    """Normaliza a [-1, 1] usando percentiles para robustez."""
    p1, p99 = np.percentile(arr, [1, 99])
    rango = p99 - p1
    if rango < 1e-9:
        return np.zeros_like(arr)
    return np.clip((arr - p1) / rango * 2 - 1, -1, 1)


def interpolar_julia(p1: ParamsJulia, p2: ParamsJulia, t: float) -> ParamsJulia:
    """
    Interpola linealmente entre dos conjuntos de Julia.
    t=0 → p1, t=1 → p2.
    """
    t_c = float(np.clip(t, 0.0, 1.0))
    c_r = p1.c_real * (1 - t_c) + p2.c_real * t_c
    c_i = p1.c_imag * (1 - t_c) + p2.c_imag * t_c
    nombre = p1.nombre if t_c < 0.5 else p2.nombre
    return ParamsJulia(c_r, c_i, nombre)
