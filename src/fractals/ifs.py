"""
ifs.py — Iterated Function Systems con Chaos Game.

Un IFS es un conjunto de transformaciones afines. El Chaos Game aplica
una transformación aleatoria (ponderada) N veces → emerge el fractal.

Cada transformación afin tiene la forma:
    x' = a*x + b*y + e
    y' = c*x + d*y + f

Implementa:
  - Helecho de Barnsley  : el clásico helecho fractal
  - Sierpinski           : triángulo de Sierpinski
  - IFS personalizado    : generado desde parámetros de audio
  - Árbol fractal        : árbol con ramas recursivas
  - Copo de nieve IFS    : forma cristalina
"""

import math

import numpy as np
from dataclasses import dataclass, field
from typing import List


@dataclass
class Transformacion:
    """Una sola transformación afin del IFS."""
    a: float; b: float; c: float; d: float; e: float; f: float
    prob: float  # Probabilidad de ser elegida [0, 1]


@dataclass
class ParamsIFS:
    """Conjunto de transformaciones que definen un IFS."""
    transformaciones: List[Transformacion]
    nombre: str = 'custom'

    def copiar(self):
        return ParamsIFS(
            [Transformacion(t.a, t.b, t.c, t.d, t.e, t.f, t.prob)
             for t in self.transformaciones],
            self.nombre
        )


# --- IFS predefinidos ---

def _barnsley_fern():
    return ParamsIFS([
        Transformacion( 0.00,  0.00,  0.00,  0.16,  0.00,  0.00, 0.01),
        Transformacion( 0.85,  0.04, -0.04,  0.85,  0.00,  1.60, 0.85),
        Transformacion( 0.20, -0.26,  0.23,  0.22,  0.00,  1.60, 0.07),
        Transformacion(-0.15,  0.28,  0.26,  0.24,  0.00,  0.44, 0.07),
    ], 'barnsley_fern')

def _sierpinski():
    return ParamsIFS([
        Transformacion(0.5, 0.0, 0.0, 0.5,  0.0,  0.0,  1/3),
        Transformacion(0.5, 0.0, 0.0, 0.5,  0.5,  0.0,  1/3),
        Transformacion(0.5, 0.0, 0.0, 0.5, 0.25, 0.43,  1/3),
    ], 'sierpinski')

def _arbol():
    return ParamsIFS([
        Transformacion(0.0,   0.0,   0.0,   0.5,  0.0,  0.0,  0.05),
        Transformacion(0.42, -0.42,  0.42,  0.42,  0.0,  0.2,  0.40),
        Transformacion(0.42,  0.42, -0.42,  0.42,  0.0,  0.2,  0.40),
        Transformacion(0.1,   0.0,   0.0,  -0.1,  0.0,  0.2,  0.15),
    ], 'arbol')

def _cristal():
    """IFS que genera formas cristalinas simétricas."""
    return ParamsIFS([
        Transformacion( 0.5,  0.0,  0.0,  0.5,  0.25, 0.0,   0.25),
        Transformacion( 0.5,  0.0,  0.0,  0.5, -0.25, 0.0,   0.25),
        Transformacion( 0.5,  0.0,  0.0,  0.5,  0.0,  0.25,  0.25),
        Transformacion( 0.5,  0.0,  0.0,  0.5,  0.0, -0.25,  0.25),
    ], 'cristal')

def _dragon():
    """Curva del dragón."""
    return ParamsIFS([
        Transformacion( 0.5, -0.5,  0.5,  0.5,  0.0,  0.0,  0.5),
        Transformacion(-0.5, -0.5,  0.5, -0.5,  1.0,  0.0,  0.5),
    ], 'dragon')


def _levy():
    """Curva de Levy C — curva de sustitución geométrica con simetría de 45°."""
    return ParamsIFS([
        Transformacion( 0.5, -0.5,  0.5,  0.5,  0.0,  0.0,  0.5),
        Transformacion( 0.5,  0.5, -0.5,  0.5,  0.5,  0.5,  0.5),
    ], 'levy')


def _culcita():
    """Helecho Culcita — variante del helecho de Barnsley, forma más redondeada."""
    return ParamsIFS([
        Transformacion( 0.00,  0.00,  0.00,  0.25,  0.00, -0.14, 0.02),
        Transformacion( 0.85,  0.02, -0.02,  0.83,  0.00,  1.00, 0.84),
        Transformacion( 0.09, -0.28,  0.30,  0.11,  0.00,  0.60, 0.07),
        Transformacion(-0.09,  0.28,  0.30,  0.09,  0.00,  0.70, 0.07),
    ], 'culcita')


def _galaxia():
    """
    Galaxia espiral de 3 brazos — 3 transformaciones rotadas 120° con giro extra
    para crear el efecto de brazos espirales.
    """
    s     = 0.55   # escala (contracción por brazo)
    twist = 0.45   # giro espiral extra en radianes
    radio = 0.44   # distancia del centro al punto focal de cada brazo
    transformaciones = []
    for i in range(3):
        ang_brazo     = i * 2.0 * math.pi / 3.0
        ang_transform = ang_brazo + twist
        cos_t = s * math.cos(ang_transform)
        sin_t = s * math.sin(ang_transform)
        e = radio * math.cos(ang_brazo)
        f = radio * math.sin(ang_brazo)
        transformaciones.append(Transformacion(cos_t, -sin_t, sin_t, cos_t, e, f, 1/3))
    return ParamsIFS(transformaciones, 'galaxia')


def _pentagono():
    """
    Pentágono fractal — 5 copias de escala 1/3 en los vértices de un pentágono regular.
    Genera un patrón con simetría pentagonal tipo Penrose simplificado.
    """
    s = 1.0 / 3.0
    r = 0.60   # radio de los centros
    transformaciones = []
    for i in range(5):
        ang = i * 2.0 * math.pi / 5.0
        transformaciones.append(
            Transformacion(s, 0.0, 0.0, s,
                           r * math.cos(ang), r * math.sin(ang),
                           1.0 / 5.0)
        )
    return ParamsIFS(transformaciones, 'pentagono')


def _tapiz():
    """
    Tapiz de Sierpinski — variante 2D del triángulo de Sierpinski.
    8 copias de escala 1/3 en una cuadrícula 3×3 sin el centro.
    """
    s   = 1.0 / 3.0
    p   = 1.0 / 8.0
    pos = [-2.0/3.0, 0.0, 2.0/3.0]
    transformaciones = []
    for i in range(3):
        for j in range(3):
            if i == 1 and j == 1:   # omitir centro
                continue
            transformaciones.append(
                Transformacion(s, 0.0, 0.0, s, pos[i], pos[j], p)
            )
    return ParamsIFS(transformaciones, 'tapiz')


def _espiral_doble():
    """
    Espiral doble — dos contracciones con rotación opuesta que crean
    una estructura en forma de dos brazos entrelazados.
    """
    return ParamsIFS([
        Transformacion( 0.68, -0.22,  0.22,  0.68, -0.26, -0.18, 0.5),
        Transformacion( 0.68,  0.22, -0.22,  0.68,  0.26,  0.18, 0.5),
    ], 'espiral_doble')


PRESETS_IFS = [
    _barnsley_fern(),
    _sierpinski(),
    _arbol(),
    _cristal(),
    _dragon(),
    # Nuevos
    _levy(),
    _culcita(),
    _galaxia(),
    _pentagono(),
    _tapiz(),
    _espiral_doble(),
]


def generar_ifs(params: ParamsIFS, n_puntos: int = 200_000):
    """
    Genera la nube de puntos del IFS con Chaos Game.

    Retorna:
        xs, ys : arrays numpy float64 normalizados a [-1, 1]
    """
    transformaciones = params.transformaciones
    n_t = len(transformaciones)

    # Extraer parámetros y probabilidades
    mats = np.array([[t.a, t.b, t.c, t.d] for t in transformaciones])
    tras = np.array([[t.e, t.f] for t in transformaciones])
    probs = np.array([t.prob for t in transformaciones])
    probs = probs / probs.sum()  # Normalizar a suma 1
    probs_cum = np.cumsum(probs)

    xs = np.empty(n_puntos, dtype=np.float64)
    ys = np.empty(n_puntos, dtype=np.float64)

    x, y = 0.0, 0.0

    # Chaos Game
    rands = np.random.random(n_puntos)

    for i in range(n_puntos):
        # Elegir transformación según probabilidad
        idx = np.searchsorted(probs_cum, rands[i])
        idx = min(idx, n_t - 1)

        a, b, c, d = mats[idx]
        e, f = tras[idx]

        xn = a * x + b * y + e
        yn = c * x + d * y + f
        xs[i] = xn
        ys[i] = yn
        x, y = xn, yn

    # Normalizar a [-1, 1]
    xs = _normalizar(xs)
    ys = _normalizar(ys)

    return xs, ys


def _normalizar(arr):
    """Normaliza a [-1, 1] usando percentiles para robustez."""
    p1, p99 = np.percentile(arr, [1, 99])
    rango = p99 - p1
    if rango < 1e-9:
        return np.zeros_like(arr)
    return np.clip((arr - p1) / rango * 2 - 1, -1, 1)


def ifs_desde_audio(vector: np.ndarray) -> ParamsIFS:
    """
    Genera un IFS personalizado a partir del vector de features de audio.
    vector: [rms, centroide, bajos, agudos, varianza] en [0, 1]

    El resultado es determinístico: el mismo audio → el mismo IFS.
    """
    rms, centroide, bajos, agudos, varianza = vector[:5]

    # Número de transformaciones según complejidad espectral
    n_trans = int(2 + varianza * 4)  # 2 a 6 transformaciones
    n_trans = max(2, min(6, n_trans))

    # Semilla para reproducibilidad
    seed_int = int((rms * 1000 + centroide * 100 + bajos * 10) * 1e4) % (2**31)
    rng = np.random.default_rng(seed_int)

    # Generar transformaciones con restricciones para convergencia
    # Las matrices deben tener norma < 1 para que el IFS sea contractivo
    transformaciones = []
    prob_base = 1.0 / n_trans

    for i in range(n_trans):
        # Escala: usar bajos y agudos para variar la escala de cada transformación
        escala = 0.3 + (bajos * 0.3 if i % 2 == 0 else agudos * 0.3)
        escala = np.clip(escala, 0.2, 0.6)

        # Ángulo de rotación influenciado por centroide
        angulo = rng.uniform(0, 2 * np.pi) * (0.5 + centroide * 0.5)

        # Matriz de rotación-escala
        cos_a = np.cos(angulo) * escala
        sin_a = np.sin(angulo) * escala

        # Traslación
        e = rng.uniform(-0.5, 0.5) * (1 + rms)
        f = rng.uniform(-0.5, 0.5) * (1 + rms)

        # Variación en probabilidades según varianza espectral
        prob = prob_base * rng.uniform(0.5 + varianza * 0.5, 1.5)

        transformaciones.append(Transformacion(
            a=cos_a, b=-sin_a, c=sin_a, d=cos_a,
            e=e, f=f, prob=prob
        ))

    return ParamsIFS(transformaciones, 'audio_ifs')


def interpolar_ifs(p1: ParamsIFS, p2: ParamsIFS, t: float) -> ParamsIFS:
    """
    Interpola entre dos IFS. Si tienen distinto número de transformaciones,
    se usa el mínimo para la interpolación.
    t=0 → p1, t=1 → p2
    """
    t_c = np.clip(t, 0.0, 1.0)
    n = min(len(p1.transformaciones), len(p2.transformaciones))

    nuevas = []
    for i in range(n):
        t1, t2 = p1.transformaciones[i], p2.transformaciones[i]
        nuevas.append(Transformacion(
            a    = t1.a    * (1 - t_c) + t2.a    * t_c,
            b    = t1.b    * (1 - t_c) + t2.b    * t_c,
            c    = t1.c    * (1 - t_c) + t2.c    * t_c,
            d    = t1.d    * (1 - t_c) + t2.d    * t_c,
            e    = t1.e    * (1 - t_c) + t2.e    * t_c,
            f    = t1.f    * (1 - t_c) + t2.f    * t_c,
            prob = t1.prob * (1 - t_c) + t2.prob * t_c,
        ))

    nombre = p1.nombre if t_c < 0.5 else p2.nombre
    return ParamsIFS(nuevas, nombre)
