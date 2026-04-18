"""
cycle/manager.py — Orquesta el ciclo de vida de los fractales.

Dos niveles de cambio:
  1. MICRO-MORPH (cada 10-20s): mutación pequeña de parámetros.
     La forma evoluciona sutilmente — como si el fractal respirara.
     Duración de transición: 6s.

  2. CICLO COMPLETO (cada 60-120s): cambio a un tipo/forma diferente.
     Puede cambiar entre atractor e IFS, con paleta nueva.
     Duración de transición: 20s.
"""

import numpy as np
import threading
import logging
from enum import Enum

from ..fractals.attractors import (
    generar_atractor, ParamsAtractor, PRESETS_CLIFFORD
)
from ..fractals.ifs import generar_ifs, PRESETS_IFS
from ..fractals.simetricos import generar_simetrico, ParamsSimetrico, PRESETS_SIMETRICO
from ..fractals.julia import generar_julia, ParamsJulia, PRESETS_JULIA
from ..fractals.caleidoscopio import aplicar_simetria, nombre_simetria
from ..fractals.seed import siguiente_fractal
from ..visual.transition import EstadoFractal, GestorTransicion
from ..visual.color import GestorColor, paleta_desde_audio
from ..core.capacidades import ConfigSesion

log = logging.getLogger(__name__)


class EstadoCiclo(Enum):
    INICIANDO = "iniciando"
    ESTABLE = "estable"
    GENERANDO = "generando"
    TRANSICION = "transicion"


# --- Tiempos ---
DURACION_CICLO_MIN = 60.0     # 1 min por fractal
DURACION_CICLO_MAX = 120.0    # máx 2 min
DURACION_TRANSICION = 20.0    # morphing entre ciclos completos

DURACION_MICRO_MIN = 10.0     # micro-morph cada ~10-20s
DURACION_MICRO_MAX = 20.0
DURACION_MICRO_TRANS = 6.0    # duración del morphing micro

# Magnitud de mutación de parámetros en micro-morph
MICRO_DELTA_BASE = 0.12
MICRO_DELTA_AUDIO = 0.15      # extra según varianza espectral

# Valores por defecto (CPU-only). Se sobreescriben desde ConfigSesion si se pasa.
_N_PUNTOS_ATRACTOR  = 200_000
_N_PUNTOS_IFS       = 120_000
_N_PUNTOS_SIMETRICO = 200_000
_N_PUNTOS_JULIA     = 200_000


def _generar_fractal(tipo: str, params, n_atr: int, n_ifs: int,
                     n_sim: int, n_jul: int) -> EstadoFractal:
    if tipo == 'atractor':
        xs, ys = generar_atractor(params, n_atr)
        nombre = params.tipo
    elif tipo == 'ifs':
        xs, ys = generar_ifs(params, n_ifs)
        nombre = params.nombre
    elif tipo == 'simetrico':
        xs, ys = generar_simetrico(params, n_sim)
        nombre = params.nombre
    elif tipo == 'julia':
        xs, ys = generar_julia(params, n_jul)
        nombre = params.nombre
    elif tipo == 'caleidoscopio':
        # params es una tupla (tipo_base, params_base, n_fold)
        tipo_base, params_base, n_fold = params
        if tipo_base == 'atractor':
            xs, ys = generar_atractor(params_base, n_atr)
            base_nombre = params_base.tipo
        elif tipo_base == 'ifs':
            xs, ys = generar_ifs(params_base, n_ifs)
            base_nombre = params_base.nombre
        elif tipo_base == 'julia':
            xs, ys = generar_julia(params_base, n_jul)
            base_nombre = params_base.nombre
        else:  # simetrico
            xs, ys = generar_simetrico(params_base, n_sim)
            base_nombre = params_base.nombre
        xs, ys = aplicar_simetria(xs, ys, n_fold)
        nombre = f'{nombre_simetria(n_fold)}_{base_nombre}'
    else:
        raise ValueError(f"Tipo de fractal desconocido: {tipo}")
    return EstadoFractal(xs=xs, ys=ys, tipo=tipo, nombre=nombre)


class CycleManager:

    def __init__(self, gestor_transicion: GestorTransicion,
                 gestor_color: GestorColor,
                 sesion: ConfigSesion = None):
        self.transicion = gestor_transicion
        self.color = gestor_color

        # Límites de puntos desde la sesión (o defaults CPU-only)
        if sesion is not None:
            self._n_atr = sesion.n_puntos_atractor
            self._n_ifs = sesion.n_puntos_ifs
            self._n_sim = sesion.n_puntos_simetrico
            self._n_jul = sesion.n_puntos_julia
        else:
            self._n_atr = _N_PUNTOS_ATRACTOR
            self._n_ifs = _N_PUNTOS_IFS
            self._n_sim = _N_PUNTOS_SIMETRICO
            self._n_jul = _N_PUNTOS_JULIA

        self.estado = EstadoCiclo.INICIANDO

        # Estado del fractal actual
        self._tipo_actual = None
        self._params_actual = None
        self._fractal_actual = None

        # Estado del fractal en preparación
        self._fractal_siguiente = None
        self._tipo_siguiente = None
        self._params_siguiente = None
        self._es_micro = False          # ¿El siguiente es micro-morph?

        # Timers
        self._timer_ciclo = DURACION_CICLO_MIN
        self._timer_micro = DURACION_MICRO_MIN
        self._duracion_ciclo = DURACION_CICLO_MIN

        self._generando = False
        self._lock = threading.Lock()

        self._iniciar_primer_fractal()

    def _iniciar_primer_fractal(self):
        params = PRESETS_CLIFFORD[0]
        fractal = _generar_fractal('atractor', params,
                                   self._n_atr, self._n_ifs,
                                   self._n_sim, self._n_jul)
        self._fractal_actual = fractal
        self._tipo_actual = 'atractor'
        self._params_actual = params

        self.transicion.iniciar(fractal, fractal, duracion=0.1)
        self._timer_ciclo = self._duracion_ciclo
        self._timer_micro = DURACION_MICRO_MIN
        self.estado = EstadoCiclo.ESTABLE
        log.info(f"Primer fractal: {fractal.nombre}")

    # --- Generación en background ---

    def _generar_en_bg(self, tipo, params, es_micro=False):
        """Lanza generación del siguiente fractal en hilo background."""
        if self._generando:
            return
        self._generando = True

        def tarea():
            try:
                fractal = _generar_fractal(tipo, params,
                                           self._n_atr, self._n_ifs,
                                           self._n_sim, self._n_jul)
                with self._lock:
                    self._fractal_siguiente = fractal
                    self._tipo_siguiente = tipo
                    self._params_siguiente = params
                    self._es_micro = es_micro
                log.info(
                    f"{'Micro-morph' if es_micro else 'Siguiente fractal'} "
                    f"listo: {fractal.nombre}"
                )
            except Exception as e:
                log.error(f"Error generando fractal: {e}")
            finally:
                self._generando = False

        threading.Thread(target=tarea, daemon=True).start()

    def _params_micro_morph(self, vector: np.ndarray):
        """
        Genera params ligeramente mutados del fractal actual para el micro-morph.
        - Atractores: perturbación pequeña de a, b, c, d
        - Simétricos: perturbación de lam, alpha, beta, omega (n fijo)
        - IFS: avanzar al siguiente preset (son frágiles a perturbación libre)
        """
        varianza = vector[4] if len(vector) > 4 else 0.3
        delta    = MICRO_DELTA_BASE + varianza * MICRO_DELTA_AUDIO
        rng      = np.random.default_rng()

        if isinstance(self._params_actual, ParamsAtractor):
            arr     = self._params_actual.como_array()
            new_arr = np.clip(arr + rng.uniform(-delta, delta, 4), -2.5, 2.5)
            return 'atractor', ParamsAtractor.desde_array(
                new_arr, self._params_actual.tipo
            )

        if isinstance(self._params_actual, ParamsSimetrico):
            arr     = self._params_actual.como_array()
            # Delta más pequeño para simétricos — son más sensibles a cambios
            delta_s = delta * 0.5
            bounds  = np.array([[1.2, 2.0], [-2.8, -0.4], [-0.25, 0.25], [-0.35, 0.35]])
            new_arr = np.clip(arr + rng.uniform(-delta_s, delta_s, 4),
                              bounds[:, 0], bounds[:, 1])
            return 'simetrico', ParamsSimetrico.desde_array(
                new_arr, self._params_actual.n, self._params_actual.nombre
            )

        if isinstance(self._params_actual, ParamsJulia):
            arr     = self._params_actual.como_array()
            # Delta muy pequeño en Julia — pequeños cambios de c son dramáticos
            delta_j = delta * 0.3
            bounds  = np.array([[-0.9, 0.4], [-0.7, 0.7]])
            new_arr = np.clip(arr + rng.uniform(-delta_j, delta_j, 2),
                              bounds[:, 0], bounds[:, 1])
            return 'julia', ParamsJulia.desde_array(new_arr, self._params_actual.nombre)

        if isinstance(self._params_actual, tuple):
            # Caleidoscopio: micro-morph del tipo base
            tipo_base, params_base, n_fold = self._params_actual
            # Reutilizar lógica según el tipo base
            if isinstance(params_base, ParamsAtractor):
                arr     = params_base.como_array()
                new_arr = np.clip(arr + rng.uniform(-delta, delta, 4), -2.5, 2.5)
                new_base = ParamsAtractor.desde_array(new_arr, params_base.tipo)
            elif isinstance(params_base, ParamsJulia):
                arr     = params_base.como_array()
                new_arr = np.clip(arr + rng.uniform(-delta * 0.3, delta * 0.3, 2),
                                  [-0.9, -0.7], [0.4, 0.7])
                new_base = ParamsJulia.desde_array(new_arr, params_base.nombre)
            else:
                # IFS o Simétrico: rotar al siguiente preset
                new_base = params_base
            return 'caleidoscopio', (tipo_base, new_base, n_fold)

        # Para IFS: rotar al siguiente preset
        try:
            idx = PRESETS_IFS.index(self._params_actual) + 1
        except ValueError:
            idx = 0
        return 'ifs', PRESETS_IFS[idx % len(PRESETS_IFS)]

    def _iniciar_transicion(self, vector: np.ndarray):
        """Inicia la transición hacia el fractal siguiente ya generado."""
        with self._lock:
            siguiente = self._fractal_siguiente
            tipo_sig = self._tipo_siguiente
            params_sig = self._params_siguiente
            es_micro = self._es_micro

        if siguiente is None:
            # No está listo aún — extender timer
            self._timer_ciclo = max(self._timer_ciclo, 10.0)
            self._timer_micro = max(self._timer_micro, 5.0)
            return

        duracion = DURACION_MICRO_TRANS if es_micro else DURACION_TRANSICION

        # Nueva paleta solo en ciclos completos
        if not es_micro:
            nueva_paleta = paleta_desde_audio(vector)
            self.color.iniciar_transicion(nueva_paleta, duracion)

        def al_completar():
            self._fractal_actual = siguiente
            self._tipo_actual = tipo_sig
            self._params_actual = params_sig
            self._fractal_siguiente = None
            self._tipo_siguiente = None
            self._params_siguiente = None
            # Reiniciar timers
            self._timer_ciclo = self._duracion_ciclo
            self._timer_micro = np.random.uniform(
                DURACION_MICRO_MIN, DURACION_MICRO_MAX
            )
            self.estado = EstadoCiclo.ESTABLE
            log.info(f"Transición completa → {siguiente.nombre}")

        self.transicion.iniciar(
            self._fractal_actual,
            siguiente,
            duracion=duracion,
            al_completar=al_completar,
        )
        self.estado = EstadoCiclo.TRANSICION
        log.info(
            f"{'Micro' if es_micro else 'Ciclo'}: "
            f"{self._fractal_actual.nombre} → {siguiente.nombre} "
            f"({duracion:.0f}s)"
        )

    def actualizar(self, dt: float, features):
        vector = np.array([
            features.rms,
            features.centroide,
            features.energia_bajos,
            features.energia_agudos,
            features.varianza_esp,
        ])

        # Siempre actualizar el color (respiración)
        self.color.actualizar(dt, features.rms)

        if self.estado != EstadoCiclo.ESTABLE:
            return

        self._timer_ciclo -= dt
        self._timer_micro -= dt

        # Ajustar duración del ciclo con varianza espectral (suavizado)
        rango = DURACION_CICLO_MAX - DURACION_CICLO_MIN
        dur_t = DURACION_CICLO_MIN + features.varianza_esp * rango
        self._duracion_ciclo = self._duracion_ciclo * 0.999 + dur_t * 0.001

        # --- MICRO-MORPH (prioritario si el timer llega a 0) ---
        if self._timer_micro <= 0 and not self._generando:
            tipo_m, params_m = self._params_micro_morph(vector)
            self._generar_en_bg(tipo_m, params_m, es_micro=True)
            # Reiniciar timer micro mientras se genera
            self._timer_micro = np.random.uniform(
                DURACION_MICRO_MIN, DURACION_MICRO_MAX
            )

        # Arrancar transición cuando el fractal esté listo
        with self._lock:
            siguiente_listo = self._fractal_siguiente is not None

        if siguiente_listo:
            self._iniciar_transicion(vector)
            return

        # --- CICLO COMPLETO ---
        # Anticipar generación 30s antes
        anticipa = self._timer_ciclo < 30.0
        if anticipa and not self._generando and not siguiente_listo:
            tipo_s, params_s = siguiente_fractal(vector, self._tipo_actual)
            self._generar_en_bg(tipo_s, params_s, es_micro=False)

        if self._timer_ciclo <= 0.0 and siguiente_listo:
            self._iniciar_transicion(vector)

    def obtener_frame(self, dt: float):
        return self.transicion.actualizar(dt)

    def forzar_cambio(self, vector: np.ndarray):
        if self.estado != EstadoCiclo.ESTABLE or self._generando:
            return
        log.info("Cambio forzado.")
        tipo_s, params_s = siguiente_fractal(vector, self._tipo_actual)
        self._generar_en_bg(tipo_s, params_s, es_micro=False)
        self._timer_ciclo = 0.0

    def tiempo_restante(self) -> float:
        return max(0.0, self._timer_ciclo)

    def tiempo_micro(self) -> float:
        return max(0.0, self._timer_micro)

    def nombre_fractal_actual(self) -> str:
        return self._fractal_actual.nombre if self._fractal_actual else "---"
