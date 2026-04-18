"""
seed.py — Convierte features de audio en parámetros de fractales.

La semilla es un "snapshot" del audio en un momento dado.
El mismo audio siempre produce el mismo fractal — es determinístico.

El mapeo respeta la filosofía de la ola:
  - No es una relación directa 1:1 rígida
  - Usa interpolación y transformaciones suaves
  - Los parámetros resultantes están en rangos visualmente ricos
"""

import numpy as np
from .attractors import (ParamsAtractor, PRESETS_CLIFFORD, PRESETS_DEJONG,
                         PRESETS_BEDHEAD, PRESETS_GUMOWSKI)
from .ifs import ParamsIFS, PRESETS_IFS, ifs_desde_audio
from .simetricos import ParamsSimetrico, PRESETS_SIMETRICO
from .julia import ParamsJulia, PRESETS_JULIA
from .caleidoscopio import ORDENES_DISPONIBLES, nombre_simetria


# Rangos de parámetros visualmente ricos para cada tipo de atractor.
# Fuera de estos rangos los atractores colapsan o son poco interesantes.
RANGOS_CLIFFORD = {
    'a': (-2.0, 2.0),
    'b': (-2.0, 2.0),
    'c': (-1.5, 1.5),
    'd': (-1.5, 1.5),
}

RANGOS_DEJONG = {
    'a': (-2.5, 2.5),
    'b': (-2.5, 2.5),
    'c': (-2.5, 2.5),
    'd': (-2.5, 2.5),
}

RANGOS_BEDHEAD = {
    'a': (-1.0, 1.0),
    'b': (-1.0, 1.0),
    'c': (0.0, 0.0),    # no usado en bedhead
    'd': (0.0, 0.0),
}

RANGOS_GUMOWSKI = {
    'a': (0.0, 0.0),    # fijo en 0.0 — con a≠0 la trayectoria colapsa
    'b': (1.0, 1.0),    # irrelevante cuando a=0
    'c': (-0.8, 0.25),  # mu — controla la forma del mapa (evitar mu=-0.5)
    'd': (0.0, 0.0),
}

# Rangos para atractores simétricos generativos
RANGOS_SIMETRICO = {
    'lam':   (1.3,  1.9),
    'alpha': (-2.5, -0.5),
    'beta':  (-0.20, 0.20),
    'omega': (-0.30, 0.30),
}

# Rangos para conjuntos de Julia generativos
# c dentro del conjunto de Mandelbrot produce Julia conexo (visual rico)
RANGOS_JULIA = {
    'c_real': (-0.9, 0.4),
    'c_imag': (-0.7, 0.7),
}


def _mapear(valor_01, rango_min, rango_max):
    """Mapea un valor [0,1] a [rango_min, rango_max]."""
    return rango_min + valor_01 * (rango_max - rango_min)


def _hash_features(vector: np.ndarray) -> int:
    """Genera un entero determinístico desde el vector de features."""
    # Combina los valores en un entero reproducible
    val = 0
    for i, v in enumerate(vector):
        val += int(v * 1e5) * (31 ** i)
    return abs(val) % (2**31)


def semilla_a_atractor(vector: np.ndarray, tipo: str = None) -> ParamsAtractor:
    """
    Convierte el vector de features [rms, centroide, bajos, agudos, varianza]
    en parámetros para un atractor extraño.
    Si tipo es None, se elige basado en el audio.
    """
    if len(vector) < 5:
        vector = np.pad(vector, (0, 5 - len(vector)), constant_values=0.5)

    rms, centroide, bajos, agudos, varianza = vector[:5]

    if tipo is None:
        # Reglas de selección por características del audio
        if centroide > 0.65:
            tipo = 'dejong'         # centroide alto → formas angulosas
        elif bajos > 0.7 and centroide < 0.35:
            tipo = 'bedhead'        # bajos dominantes → orgánico
        elif varianza < 0.25 and rms > 0.45:
            tipo = 'gumowski'       # estable y fuerte → espirales galaxia
        else:
            tipo = 'clifford'       # default musical

    if tipo == 'clifford':
        rangos = RANGOS_CLIFFORD
    elif tipo == 'dejong':
        rangos = RANGOS_DEJONG
    elif tipo == 'gumowski':
        rangos = RANGOS_GUMOWSKI
    else:
        rangos = RANGOS_BEDHEAD

    a = _mapear(rms * 0.4 + centroide * 0.6,               *rangos['a'])
    b = _mapear(bajos * 0.5 + varianza * 0.5,              *rangos['b'])
    c = _mapear(agudos * 0.6 + rms * 0.4,                  *rangos['c'])
    d = _mapear(varianza * 0.4 + centroide * 0.3 + bajos * 0.3, *rangos['d'])

    return ParamsAtractor(a=a, b=b, c=c, d=d, tipo=tipo)


def semilla_a_ifs(vector: np.ndarray) -> ParamsIFS:
    """
    Convierte el vector de features en parámetros para un IFS.
    Con varianza alta genera un IFS único desde el audio.
    Con varianza baja elige un preset estable.
    """
    if len(vector) < 5:
        vector = np.pad(vector, (0, 5 - len(vector)), constant_values=0.5)

    rms, centroide, bajos, agudos, varianza = vector[:5]

    if varianza > 0.5:
        return ifs_desde_audio(vector)
    else:
        hash_val = _hash_features(vector)
        idx = hash_val % len(PRESETS_IFS)
        return PRESETS_IFS[idx].copiar()


def semilla_a_simetrico(vector: np.ndarray) -> ParamsSimetrico:
    """
    Convierte el vector de features en parámetros para un atractor simétrico.
    Con varianza alta genera parámetros desde el audio (determinístico).
    Con varianza baja elige un preset conocido.
    """
    if len(vector) < 5:
        vector = np.pad(vector, (0, 5 - len(vector)), constant_values=0.5)

    rms, centroide, bajos, agudos, varianza = vector[:5]
    hash_val = _hash_features(vector)

    if varianza > 0.55:
        # Generativo: parámetros mapeados desde audio
        lam   = _mapear(rms * 0.3 + centroide * 0.7,    *RANGOS_SIMETRICO['lam'])
        alpha = _mapear(bajos * 0.5 + varianza * 0.5,   *RANGOS_SIMETRICO['alpha'])
        beta  = _mapear(agudos * 0.6 + rms * 0.4,       *RANGOS_SIMETRICO['beta'])
        omega = _mapear(centroide * 0.4 + varianza * 0.6, *RANGOS_SIMETRICO['omega'])
        # Orden de simetría determinístico por hash (3-7)
        n     = 3 + (hash_val % 5)
        return ParamsSimetrico(lam=lam, alpha=alpha, beta=beta,
                               omega=omega, n=n, nombre=f'sym{n}')
    else:
        idx = hash_val % len(PRESETS_SIMETRICO)
        return PRESETS_SIMETRICO[idx].copiar()


def semilla_a_julia(vector: np.ndarray) -> ParamsJulia:
    """
    Convierte el vector de features en parámetros para un conjunto de Julia.
    Con centroide alto (sonido brillante) genera Julia desde el audio.
    Con centroide bajo elige un preset espectacular conocido.
    """
    if len(vector) < 5:
        vector = np.pad(vector, (0, 5 - len(vector)), constant_values=0.5)

    rms, centroide, bajos, agudos, varianza = vector[:5]
    hash_val = _hash_features(vector)

    if centroide > 0.55 or varianza > 0.60:
        # Generativo: c determinístico desde audio
        # Mantener c dentro del borde del Mandelbrot para Julia conexo
        c_real = _mapear(rms * 0.4 + bajos * 0.6,       *RANGOS_JULIA['c_real'])
        c_imag = _mapear(agudos * 0.5 + centroide * 0.5, *RANGOS_JULIA['c_imag'])
        return ParamsJulia(c_real, c_imag, 'julia_audio')
    else:
        idx = hash_val % len(PRESETS_JULIA)
        return PRESETS_JULIA[idx].copiar()


def n_caleidoscopio_desde_audio(vector: np.ndarray) -> int:
    """
    Elige el orden de simetría caleidoscópica según el audio.
    Centroide alto → más sectores (más complejo).
    """
    rms, centroide, bajos, agudos, varianza = vector[:5]
    # Mapear centroide a índice en ORDENES_DISPONIBLES [3,4,5,6,7,8]
    idx = int(centroide * (len(ORDENES_DISPONIBLES) - 1) + 0.5)
    idx = max(0, min(len(ORDENES_DISPONIBLES) - 1, idx))
    return ORDENES_DISPONIBLES[idx]


def siguiente_fractal(vector: np.ndarray, tipo_actual: str = None):
    """
    Genera el siguiente fractal basado en el audio actual.
    Alterna entre cinco categorías: atractor, ifs, simetrico, julia, caleidoscopio.

    El caleidoscopio aplica simetría diedral sobre cualquier atractor IFS
    o Julia ya generado — se devuelve como par ('caleidoscopio', (tipo_base, params, n)).

    Retorna:
        ('atractor',     ParamsAtractor)
      | ('ifs',          ParamsIFS)
      | ('simetrico',    ParamsSimetrico)
      | ('julia',        ParamsJulia)
      | ('caleidoscopio', (tipo_base_str, params_base, n_fold))
    """
    if len(vector) < 5:
        vector = np.pad(vector, (0, 5 - len(vector)), constant_values=0.5)

    hash_val = _hash_features(vector)
    rms, centroide, bajos, agudos, varianza = vector[:5]

    # Probabilidades base
    prob_atractor     = 0.28 + (centroide - 0.5) * 0.12
    prob_simetrico    = 0.22 + varianza * 0.10
    prob_ifs          = 0.18
    prob_julia        = 0.15 + agudos * 0.08    # tonos agudos → más Julia
    prob_caleido      = max(0.08, 1.0 - prob_atractor - prob_simetrico
                            - prob_ifs - prob_julia)

    # Penalizar tipo actual para forzar variedad
    # El caleidoscopio nunca se penaliza — siempre es bienvenido
    penalizados = {
        'atractor':     'prob_atractor',
        'ifs':          'prob_ifs',
        'simetrico':    'prob_simetrico',
        'julia':        'prob_julia',
    }
    if tipo_actual in penalizados:
        if tipo_actual == 'atractor':
            prob_atractor  *= 0.25
        elif tipo_actual == 'ifs':
            prob_ifs       *= 0.25
        elif tipo_actual == 'simetrico':
            prob_simetrico *= 0.25
        elif tipo_actual == 'julia':
            prob_julia     *= 0.25

    # Normalizar
    total = (prob_atractor + prob_ifs + prob_simetrico
             + prob_julia + prob_caleido)
    prob_atractor  /= total
    prob_ifs       /= total
    prob_simetrico /= total
    prob_julia     /= total
    # prob_caleido = remainder

    # Umbrales acumulados sobre 100
    u_atractor  = prob_atractor * 100
    u_ifs       = u_atractor + prob_ifs * 100
    u_simetrico = u_ifs + prob_simetrico * 100
    u_julia     = u_simetrico + prob_julia * 100
    r = hash_val % 100

    if r < u_atractor:
        return 'atractor',  semilla_a_atractor(vector)
    elif r < u_ifs:
        return 'ifs',       semilla_a_ifs(vector)
    elif r < u_simetrico:
        return 'simetrico', semilla_a_simetrico(vector)
    elif r < u_julia:
        return 'julia',     semilla_a_julia(vector)
    else:
        # Caleidoscopio: elige un tipo base y añade simetría
        # Usa los bits altos del hash para el tipo base (independiente de r)
        tipo_base_idx = (hash_val >> 8) % 4
        tipos_base    = ['atractor', 'ifs', 'julia', 'simetrico']
        tipo_base     = tipos_base[tipo_base_idx]
        if tipo_base == 'atractor':
            params_base = semilla_a_atractor(vector)
        elif tipo_base == 'ifs':
            params_base = semilla_a_ifs(vector)
        elif tipo_base == 'julia':
            params_base = semilla_a_julia(vector)
        else:
            params_base = semilla_a_simetrico(vector)
        n_fold = n_caleidoscopio_desde_audio(vector)
        return 'caleidoscopio', (tipo_base, params_base, n_fold)
