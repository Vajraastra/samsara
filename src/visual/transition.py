"""
transition.py — Morphing suave entre fractales.

La transición interpola los parámetros del fractal actual al siguiente
a lo largo de N segundos. En cada frame se genera un fractal con
parámetros intermedios → el fractal "muta" orgánicamente.

Para no recalcular cada frame (costoso), se usa una estrategia mixta:
  - Se generan dos nubes de puntos (origen y destino)
  - Se interpolan las COORDENADAS de los puntos frame a frame
  - Más eficiente que recalcular el fractal en cada frame intermedio

Función de ease: cúbica (ease-in-out) para que la transición
se sienta natural, no mecánica.
"""

import numpy as np
from dataclasses import dataclass
from typing import Optional, Callable, Tuple


@dataclass
class EstadoFractal:
    """Snapshot completo del estado de un fractal renderizable."""
    xs: np.ndarray
    ys: np.ndarray
    tipo: str           # 'atractor' o 'ifs'
    nombre: str         # nombre del fractal específico


def ease_in_out_cubico(t: float) -> float:
    """Ease in-out cúbico: lento al inicio y al final, rápido en el medio."""
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ease_in_out_quintico(t: float) -> float:
    """Ease in-out quíntico: más suave que el cúbico en los extremos."""
    t = np.clip(t, 0.0, 1.0)
    return t * t * t * (t * (t * 6 - 15) + 10)


class GestorTransicion:
    """
    Gestiona la transición suave entre dos nubes de puntos.

    La interpolación funciona así:
      1. Se tienen xs_a, ys_a (fractal actual) y xs_b, ys_b (fractal siguiente)
      2. Cada frame: xs = lerp(xs_a, xs_b, ease(t))
      3. t va de 0 a 1 durante la duración de la transición

    Nota: los dos arrays deben tener el mismo número de puntos.
    Si no, se submuestrea el mayor.
    """

    def __init__(self):
        self._origen: Optional[EstadoFractal] = None
        self._destino: Optional[EstadoFractal] = None
        self._en_transicion: bool = False
        self._t: float = 1.0           # Progreso [0, 1], 1.0 = completada
        self._duracion: float = 30.0   # Segundos de transición
        self._completada_cb: Optional[Callable] = None

    @property
    def en_transicion(self) -> bool:
        return self._en_transicion and self._t < 1.0

    @property
    def progreso(self) -> float:
        return self._t

    def iniciar(self, origen: EstadoFractal, destino: EstadoFractal,
                duracion: float = 30.0, al_completar: Callable = None):
        """
        Inicia una transición entre dos fractales.

        origen: fractal de partida
        destino: fractal de llegada
        duracion: segundos que dura la transición
        al_completar: callback cuando t=1.0
        """
        self._origen = origen
        self._destino = destino
        self._duracion = max(duracion, 1.0)
        self._t = 0.0
        self._en_transicion = True
        self._completada_cb = al_completar

        # Asegurar que los arrays tengan el mismo tamaño
        self._alinear_puntos()

    def _alinear_puntos(self):
        """Submuestrea el array mayor para igualar tamaños."""
        if self._origen is None or self._destino is None:
            return

        n_a = len(self._origen.xs)
        n_b = len(self._destino.xs)

        if n_a == n_b:
            return

        n_min = min(n_a, n_b)

        if n_a > n_min:
            idx = np.linspace(0, n_a - 1, n_min, dtype=np.int32)
            self._origen = EstadoFractal(
                self._origen.xs[idx],
                self._origen.ys[idx],
                self._origen.tipo,
                self._origen.nombre,
            )

        if n_b > n_min:
            idx = np.linspace(0, n_b - 1, n_min, dtype=np.int32)
            self._destino = EstadoFractal(
                self._destino.xs[idx],
                self._destino.ys[idx],
                self._destino.tipo,
                self._destino.nombre,
            )

    def actualizar(self, dt: float):
        """
        Avanza la transición. dt: segundos desde el último frame.
        Retorna (xs, ys) interpolados para el frame actual.
        """
        if not self._en_transicion:
            if self._destino:
                return self._destino.xs, self._destino.ys
            return np.array([]), np.array([])

        # Avanzar t
        self._t += dt / self._duracion
        self._t = min(self._t, 1.0)

        # Ease para suavidad
        t_ease = ease_in_out_quintico(self._t)

        # Interpolar coordenadas
        xs = self._origen.xs * (1 - t_ease) + self._destino.xs * t_ease
        ys = self._origen.ys * (1 - t_ease) + self._destino.ys * t_ease

        # Verificar si completó
        if self._t >= 1.0:
            self._en_transicion = False
            if self._completada_cb:
                self._completada_cb()

        return xs, ys

    def fractal_actual(self) -> Optional[EstadoFractal]:
        """Retorna el fractal destino (el que se está mostrando o hacia donde va)."""
        return self._destino

    def fractal_origen(self) -> Optional[EstadoFractal]:
        return self._origen
