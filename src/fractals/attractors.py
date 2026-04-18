"""
attractors.py — Atractores extraños generados con numpy vectorizado.

Implementa:
  - Clifford Attractor  : el más musical, 4 parámetros a,b,c,d
  - Peter de Jong       : similar a Clifford, formas distintas
  - Bedhead Attractor   : más orgánico, asimétricas

Todos usan el Chaos Game: se itera la ecuación N veces para generar
una nube de puntos. Con numpy vectorizado, millones de puntos en < 100ms.

Los parámetros a,b,c,d controlan la forma. Pequeños cambios = grandes
variaciones visuales. El rango útil es aproximadamente [-3, 3].
"""

import numpy as np
from dataclasses import dataclass


@dataclass
class ParamsAtractor:
    """Parámetros que definen un atractor extraño."""
    a: float = 1.7
    b: float = 1.7
    c: float = 0.6
    d: float = 1.2
    tipo: str = 'clifford'   # 'clifford', 'dejong', 'bedhead'

    def copiar(self):
        return ParamsAtractor(self.a, self.b, self.c, self.d, self.tipo)

    def como_array(self) -> np.ndarray:
        return np.array([self.a, self.b, self.c, self.d])

    @classmethod
    def desde_array(cls, arr, tipo='clifford'):
        return cls(float(arr[0]), float(arr[1]), float(arr[2]), float(arr[3]), tipo)


# --- Parámetros predefinidos visualmente interesantes ---
PRESETS_CLIFFORD = [
    ParamsAtractor(-1.7,  1.3,  -0.1, -1.2, 'clifford'),
    ParamsAtractor( 1.5, -1.8,   1.6, -0.9, 'clifford'),
    ParamsAtractor(-1.4,  1.6,   1.0, -0.6, 'clifford'),
    ParamsAtractor( 1.7,  0.6,  -0.9, -1.7, 'clifford'),
    ParamsAtractor(-1.8, -1.3,  -0.2,  1.5, 'clifford'),
    ParamsAtractor(-1.3,  1.8,  -0.7, -1.0, 'clifford'),
    ParamsAtractor( 1.9,  1.0,   0.5, -1.8, 'clifford'),
    ParamsAtractor(-1.5, -1.1,   1.2,  0.8, 'clifford'),
    ParamsAtractor( 1.1, -1.9,   0.3,  1.6, 'clifford'),
    ParamsAtractor(-0.9, -1.6,   1.7, -0.3, 'clifford'),
]

PRESETS_DEJONG = [
    ParamsAtractor( 1.641,  1.902,  0.316,  1.525, 'dejong'),
    ParamsAtractor(-2.0,   -2.0,   -1.2,    2.0,   'dejong'),
    ParamsAtractor( 1.4,   -2.3,    2.4,   -2.1,   'dejong'),
    ParamsAtractor(-0.827, -1.637,  1.659, -0.943, 'dejong'),
    ParamsAtractor(-1.5,    2.3,   -0.4,   -2.2,   'dejong'),
]

PRESETS_BEDHEAD = [
    ParamsAtractor(-0.81, -0.92, 0.0, 0.0, 'bedhead'),
    ParamsAtractor(-0.40,  0.90, 0.0, 0.0, 'bedhead'),
    ParamsAtractor( 0.48, -0.55, 0.0, 0.0, 'bedhead'),
    ParamsAtractor(-0.72,  0.36, 0.0, 0.0, 'bedhead'),
]

# Gumowski-Mira: espirales tipo galaxia.
# Usa: a=a, b=b, c=mu (parámetro de memoria), d ignorado.
# f(x) = mu*x + 2*(1-mu)*x² / (1+x²)
# x' = y + a*(1 - b*y²)*y + f(x)
# y' = -x + f(x')
# Gumowski-Mira funciona bien con a=0.0 (mapa conservativo Hamiltoniano).
# Produce regiones tipo KAM: islas de estabilidad rodeadas de caos,
# visualmente muy distinto a los atractores disipativos.
# a=0.0 elimina el término de amortiguamiento, b queda irrelevante.
PRESETS_GUMOWSKI = [
    ParamsAtractor(0.0, 1.0, -0.40, 0.0, 'gumowski'),  # espirales amplias
    ParamsAtractor(0.0, 1.0, -0.60, 0.0, 'gumowski'),  # cobertura densa
    ParamsAtractor(0.0, 1.0, -0.70, 0.0, 'gumowski'),  # espiral grande
    ParamsAtractor(0.0, 1.0,  0.20, 0.0, 'gumowski'),  # patrón expansivo
]

TODOS_PRESETS = (PRESETS_CLIFFORD + PRESETS_DEJONG
                 + PRESETS_BEDHEAD + PRESETS_GUMOWSKI)


def _iterar_clifford(x, y, a, b, c, d, n):
    """
    Clifford Attractor — iteración vectorizada con numpy.
    x(n+1) = sin(a*y) + c*cos(a*x)
    y(n+1) = sin(b*x) + d*cos(b*y)
    """
    xs = np.empty(n, dtype=np.float64)
    ys = np.empty(n, dtype=np.float64)
    xs[0], ys[0] = x, y

    # Bloque vectorizado para mayor velocidad
    BLOQUE = 50000
    xi, yi = x, y

    for inicio in range(0, n - 1, BLOQUE):
        fin = min(inicio + BLOQUE, n - 1)
        tam = fin - inicio

        # Iterar en bloques para evitar overflow de memoria
        xarr = np.empty(tam + 1)
        yarr = np.empty(tam + 1)
        xarr[0], yarr[0] = xi, yi

        for k in range(tam):
            xarr[k+1] = np.sin(a * yarr[k]) + c * np.cos(a * xarr[k])
            yarr[k+1] = np.sin(b * xarr[k]) + d * np.cos(b * yarr[k])

        xs[inicio:fin] = xarr[:tam]
        ys[inicio:fin] = yarr[:tam]
        xi, yi = xarr[tam], yarr[tam]

    return xs, ys


def _iterar_clifford_rapido(a, b, c, d, n):
    """
    Versión vectorizada más rápida usando acumulación directa.
    Usa un loop Python pero con operaciones numpy por punto.
    Para n grande (~500k+) es la opción práctica sin Numba.
    """
    xs = np.empty(n, dtype=np.float64)
    ys = np.empty(n, dtype=np.float64)

    x, y = 0.1, 0.1
    for i in range(n):
        xn = np.sin(a * y) + c * np.cos(a * x)
        yn = np.sin(b * x) + d * np.cos(b * y)
        xs[i] = xn
        ys[i] = yn
        x, y = xn, yn

    return xs, ys


def _iterar_dejong(a, b, c, d, n):
    """
    Peter de Jong Attractor.
    x(n+1) = sin(a*y) - cos(b*x)
    y(n+1) = sin(c*x) - cos(d*y)
    """
    xs = np.empty(n, dtype=np.float64)
    ys = np.empty(n, dtype=np.float64)

    x, y = 0.1, 0.1
    for i in range(n):
        xn = np.sin(a * y) - np.cos(b * x)
        yn = np.sin(c * x) - np.cos(d * y)
        xs[i] = xn
        ys[i] = yn
        x, y = xn, yn

    return xs, ys


def _iterar_gumowski(a, b, mu, n):
    """
    Gumowski-Mira Attractor — espirales tipo galaxia, muy orgánicas.
    f(x) = mu*x + 2*(1-mu)*x² / (1+x²)
    x' = y + a*(1 - b*y²)*y + f(x)
    y' = -x + f(x')
    a ∈ [-0.8, 0.8], b ∈ [0.5, 1.0], mu ∈ [-0.7, 0.3]
    """
    xs = np.empty(n, dtype=np.float64)
    ys = np.empty(n, dtype=np.float64)

    x, y  = 0.5, 0.1
    b_s   = b if abs(b) > 1e-9 else 1e-9
    mu_s  = float(np.clip(mu, -0.999, 0.999))

    for i in range(n):
        fx   = mu_s * x + 2.0 * (1.0 - mu_s) * x * x / (1.0 + x * x)
        xn   = y + a * (1.0 - b_s * y * y) * y + fx
        fxn  = mu_s * xn + 2.0 * (1.0 - mu_s) * xn * xn / (1.0 + xn * xn)
        yn   = -x + fxn
        xs[i], ys[i] = xn, yn
        x, y = xn, yn

    return xs, ys


def _iterar_bedhead(a, b, n):
    """
    Bedhead Attractor.
    x(n+1) = sin(x*y/b)*y + cos(a*x-y)
    y(n+1) = x + sin(y)/b
    """
    xs = np.empty(n, dtype=np.float64)
    ys = np.empty(n, dtype=np.float64)

    x, y = 0.1, 0.1
    b_safe = b if abs(b) > 1e-6 else 1e-6

    for i in range(n):
        xn = np.sin(x * y / b_safe) * y + np.cos(a * x - y)
        yn = x + np.sin(y) / b_safe
        xs[i] = xn
        ys[i] = yn
        x, y = xn, yn

    return xs, ys


def generar_atractor(params: ParamsAtractor, n_puntos: int = 300_000):
    """
    Genera la nube de puntos del atractor según el tipo en params.

    Retorna:
        xs, ys : arrays numpy float64 con coordenadas normalizadas [-1, 1]
    """
    a, b, c, d = params.a, params.b, params.c, params.d

    if params.tipo == 'clifford':
        xs, ys = _iterar_clifford_rapido(a, b, c, d, n_puntos)
    elif params.tipo == 'dejong':
        xs, ys = _iterar_dejong(a, b, c, d, n_puntos)
    elif params.tipo == 'bedhead':
        xs, ys = _iterar_bedhead(a, b, n_puntos)
    elif params.tipo == 'gumowski':
        xs, ys = _iterar_gumowski(a, b, c, n_puntos)   # c = mu
    else:
        raise ValueError(f"Tipo de atractor desconocido: {params.tipo}")

    # Normalizar a [-1, 1]
    xs = _normalizar(xs)
    ys = _normalizar(ys)

    return xs, ys


def _normalizar(arr):
    """Normaliza un array a [-1, 1] usando percentiles para robustez."""
    p1, p99 = np.percentile(arr, [1, 99])
    rango = p99 - p1
    if rango < 1e-9:
        return np.zeros_like(arr)
    return np.clip((arr - p1) / rango * 2 - 1, -1, 1)


def interpolar_params(p1: ParamsAtractor, p2: ParamsAtractor, t: float) -> ParamsAtractor:
    """
    Interpola linealmente entre dos conjuntos de parámetros.
    t=0 → p1, t=1 → p2.
    El tipo cambia en t=0.5 para que la transición sea suave.
    """
    t_c = np.clip(t, 0.0, 1.0)
    arr = p1.como_array() * (1 - t_c) + p2.como_array() * t_c
    tipo = p1.tipo if t_c < 0.5 else p2.tipo
    return ParamsAtractor.desde_array(arr, tipo)
