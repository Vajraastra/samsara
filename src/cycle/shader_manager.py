"""
cycle/shader_manager.py — Gestor del ciclo de shaders de fractal.

Administra la rotación entre shaders con dos mecanismos de cambio:

  1. Timer de ciclo:
     Cada `cycle_secs` segundos hace una transición al siguiente shader.
     Configurable desde config.json (cycle_minutes).

  2. Trigger de audio:
     Si la energía de bajos supera `energy_threshold` durante varios frames
     consecutivos, adelanta la transición. Tiene un cooldown mínimo para
     evitar cambios demasiado frecuentes.

El gestor también actualiza TODOS los shaders cada frame (no solo el activo)
para que sus parámetros internos sigan evolucionando durante el crossfade.
"""

import logging
import random

from src.visual.color import PALETAS

log = logging.getLogger(__name__)


class ShaderCycleManager:
    """
    Gestiona la rotación de shaders y dispara transiciones.

    Args:
        renderer   : RendererShader — el renderer a controlar
        shaders    : lista de instancias de ShaderBase ya compiladas
        cycle_secs : segundos entre cambios por timer (default 180 = 3 min)
        trans_secs : duración del crossfade en segundos (default 4)
        energy_threshold : nivel de bajos para trigger de audio (default 0.75)
        cooldown_secs    : mínimo de segundos entre cambios por audio (default 25)
    """

    def __init__(self, renderer, shaders: list,
                 gestor_color=None,
                 cycle_secs: float   = 180.0,
                 trans_secs: float   = 4.0,
                 energy_threshold: float = 0.75,
                 cooldown_secs: float = 25.0):

        self._renderer         = renderer
        self._shaders          = shaders
        self._gestor_color     = gestor_color
        self._cycle_secs       = cycle_secs
        self._trans_secs       = trans_secs
        self._energy_threshold = energy_threshold
        self._cooldown_secs    = cooldown_secs

        self._idx              = 0
        self._timer            = 0.0    # tiempo total transcurrido
        self._ultimo_cambio    = 0.0    # timer en el último cambio
        self._cooldown_audio   = 0.0    # cuenta regresiva cooldown de audio
        self._frames_energia   = 0      # frames consecutivos sobre el umbral

        # Inicializar con el primer shader
        if shaders:
            shaders[0].on_activar()
            renderer.set_shader(shaders[0])
            log.info(f"Shader inicial: {shaders[0].NOMBRE}")

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def actualizar(self, dt: float, features, ent_out):
        """
        Llamar cada frame. Actualiza todos los shaders y comprueba triggers.
        """
        self._timer          += dt
        self._cooldown_audio  = max(0.0, self._cooldown_audio - dt)

        # Actualizar TODOS los shaders (siguen evolucionando aunque no sean el activo)
        for shader in self._shaders:
            shader.actualizar(dt, features, ent_out)

        en_transicion = (self._renderer._t_transicion < 1.0)

        # --- Trigger por timer ---
        if (self._timer - self._ultimo_cambio >= self._cycle_secs
                and not en_transicion):
            self._cambiar(razon='timer')
            return

        # --- Trigger por audio (bajos fuertes sostenidos) ---
        if features.energia_bajos >= self._energy_threshold:
            self._frames_energia += 1
        else:
            self._frames_energia  = 0

        # 4 frames consecutivos sobre umbral + cooldown cumplido
        if (self._frames_energia >= 4
                and self._cooldown_audio == 0.0
                and not en_transicion
                and self._timer - self._ultimo_cambio > 15.0):  # mínimo 15s
            self._cambiar(razon='audio')

    def forzar_cambio(self):
        """Fuerza una transición inmediata (tecla SPACE)."""
        if self._renderer._t_transicion >= 1.0:
            self._cambiar(razon='manual')

    def shader_actual(self):
        return self._shaders[self._idx] if self._shaders else None

    def nombre_actual(self) -> str:
        s = self.shader_actual()
        return s.NOMBRE if s else '—'

    def tiempo_para_cambio(self) -> float:
        """Segundos hasta el próximo cambio por timer."""
        transcurrido = self._timer - self._ultimo_cambio
        return max(0.0, self._cycle_secs - transcurrido)

    # ------------------------------------------------------------------
    # Interno
    # ------------------------------------------------------------------

    def _cambiar(self, razon: str = 'timer'):
        """Selecciona el siguiente shader e inicia la transición."""
        if len(self._shaders) < 2:
            return

        # Avanzar al siguiente en la lista (orden circular)
        self._idx = (self._idx + 1) % len(self._shaders)
        siguiente = self._shaders[self._idx]

        # Randomizar variante antes de activar
        siguiente.on_activar()

        self._renderer.iniciar_transicion(siguiente, self._trans_secs)
        self._ultimo_cambio   = self._timer
        self._cooldown_audio  = self._cooldown_secs
        self._frames_energia  = 0

        # Selección de paleta para la transición:
        # — Si hay mood activo: rotar por las paletas del mood (coherencia tonal)
        # — Si no hay mood: usar la paleta sugerida por el shader
        if self._gestor_color is not None:
            pal_mood = self._gestor_color.siguiente_paleta_mood()
            if pal_mood is not None:
                self._gestor_color.iniciar_transicion(pal_mood, duracion_seg=self._trans_secs)
                pal_nombre = pal_mood.nombre
            else:
                pal_nombre = getattr(siguiente, 'PALETA_SUGERIDA', None)
                if pal_nombre and pal_nombre in PALETAS:
                    self._gestor_color.iniciar_transicion(
                        PALETAS[pal_nombre].copiar(), duracion_seg=self._trans_secs
                    )
            log.debug(f"Paleta → {pal_nombre}")

        log.info(
            f"Transición → {siguiente.NOMBRE}  [{razon}]  "
            f"(próximo en {self._cycle_secs:.0f}s)"
        )
