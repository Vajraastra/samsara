"""
entropy.py — Motor de entropía orgánica para Samsara.

Genera movimiento visual autónomo incluso durante silencio o ritmos lentos,
usando dos mecanismos complementarios:

  1. Osciladores irracionales:
     8 osciladores con frecuencias en razones irracionales (φ, √2, √3, √5, π).
     Su combinación nunca se repite exactamente — el ciclo completo sería de
     décadas. Dan ritmo suave y predecible sin ser mecánicos.

  2. Caminata aleatoria amortiguada (Ornstein-Uhlenbeck):
     Movimiento Browniano con fuerza restauradora suave. Deriva libremente
     pero nunca se desboca — da el elemento de sorpresa orgánica.

Salida:
  - features   : Features sintéticas (mismo formato que Analyzer)
  - color_vel  : velocidad extra de derivación de paleta
  - geo_drift  : float [-1, 1] para derivación de geometría en shaders
  - peso       : cuánto pesa la entropía vs el audio (0=audio, 1=entropía)

Integración en main.py:
  effective = entropy.mezclar(audio_features, dt)
  gestor_color._offset += effective.color_vel * dt
"""

import math
import numpy as np
from dataclasses import dataclass

from src.audio.analyzer import Features


# ---------------------------------------------------------------------------
# Constantes de osciladores
# ---------------------------------------------------------------------------

_PHI  = (1.0 + math.sqrt(5.0)) / 2.0   # razón áurea ≈ 1.618

# 8 frecuencias construidas a partir de irracionales —
# ninguna combinación entera entre ellas produce un ciclo corto.
_FREQS = np.array([
    1.0,
    _PHI,               # φ  ≈ 1.618
    math.sqrt(2.0),     # √2 ≈ 1.414
    math.sqrt(3.0),     # √3 ≈ 1.732
    _PHI ** 2,          # φ² ≈ 2.618
    math.pi / 2.0,      # π/2≈ 1.571
    _PHI * math.sqrt(2.0),  # φ√2 ≈ 2.288
    math.sqrt(5.0),     # √5 ≈ 2.236
], dtype=np.float64)

# Período base en segundos — el ciclo más corto de un oscilador.
# 53 segundos es primo, reduce resonancias accidentales.
_BASE_PERIOD = 53.0


# ---------------------------------------------------------------------------
# Dataclass de salida
# ---------------------------------------------------------------------------

@dataclass
class EntropyOutput:
    """Resultado de una actualización del motor de entropía."""
    features:   Features  = None   # features sintéticas mezcladas
    color_vel:  float     = 0.0    # velocidad extra de derivación de paleta
    geo_drift:  float     = 0.0    # deriva de geometría para shaders [-1, 1]
    peso:       float     = 1.0    # cuánto pesa la entropía (0=audio, 1=ent.)


# ---------------------------------------------------------------------------
# Motor principal
# ---------------------------------------------------------------------------

class EntropyEngine:
    """
    Motor de entropía orgánica.

    Uso típico en el loop principal:
        entropy = EntropyEngine()
        ...
        out = entropy.actualizar(dt, audio_features)
        # out.features ya tiene la mezcla lista para usar
        gestor_color._offset = (gestor_color._offset + out.color_vel * dt) % 1.0
    """

    # Umbral de RMS bajo el cual la entropía toma el control total
    _RMS_SILENCIO = 0.05
    # RMS donde la entropía desaparece completamente
    _RMS_ACTIVO   = 0.28
    # Mínimo de entropía que siempre permanece activo (movimiento de fondo)
    _PISO_ENT     = 0.08

    def __init__(self, seed: int = None):
        rng = np.random.default_rng(seed)

        # Fases iniciales aleatorias — cada sesión empieza en un punto diferente
        self._fases = rng.uniform(0.0, 2.0 * math.pi, len(_FREQS))

        # Caminata aleatoria en 5 dimensiones:
        # [rms, bajos, centroide, varianza, geo]
        self._rw     = rng.uniform(-0.2, 0.2, 5)
        self._rw_vel = rng.uniform(-0.015, 0.015, 5)

        # Estado interno de color
        self._color_vel = 0.00035   # velocidad de deriva de paleta

        # Features sintéticas actuales (inicializadas con valores neutros)
        self._features_ent = Features(
            rms=0.12,
            centroide=0.45,
            energia_bajos=0.18,
            energia_agudos=0.10,
            varianza_esp=0.22,
            activo=True,
        )

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def actualizar(self, dt: float, audio: Features) -> EntropyOutput:
        """
        Actualiza el estado interno y retorna la mezcla lista para renderizar.

        dt    : tiempo en segundos desde el último frame
        audio : features del audio real (del Analyzer)
        """
        self._step_osciladores(dt)
        self._step_rw(dt)
        self._step_color(dt, audio.rms)

        peso = self._calcular_peso(audio.rms)
        features_mezcladas = self._mezclar(audio, peso)

        return EntropyOutput(
            features  = features_mezcladas,
            color_vel = self._color_vel * peso,   # más deriva en silencio
            geo_drift = float(np.tanh(self._rw[4])),
            peso      = peso,
        )

    # ------------------------------------------------------------------
    # Pasos internos
    # ------------------------------------------------------------------

    def _step_osciladores(self, dt: float):
        """Avanza los 8 osciladores y actualiza features sintéticas."""
        self._fases += (2.0 * math.pi / _BASE_PERIOD) * _FREQS * dt
        osc = np.sin(self._fases)   # (8,) en [-1, 1]

        # Cada feature sintética usa una mezcla diferente de osciladores
        # para que no se muevan todas en fase.
        f = self._features_ent
        f.rms = np.clip(
            0.10 + 0.07 * (0.35*osc[0] + 0.30*osc[2] + 0.35*osc[4]),
            0.03, 0.25,
        )
        f.energia_bajos = np.clip(
            0.15 + 0.18 * abs(0.40*osc[1] + 0.35*osc[3] + 0.25*osc[5]),
            0.0, 0.55,
        )
        f.centroide = np.clip(
            0.48 + 0.30 * (0.45*osc[2] + 0.30*osc[6] + 0.25*osc[7]),
            0.10, 0.90,
        )
        f.varianza_esp = np.clip(
            0.28 + 0.20 * (0.55*osc[4] + 0.45*osc[0]),
            0.05, 0.65,
        )
        f.energia_agudos = np.clip(
            0.12 + 0.12 * abs(0.6*osc[5] + 0.4*osc[1]),
            0.0, 0.40,
        )
        f.activo = True

    def _step_rw(self, dt: float):
        """
        Caminata aleatoria Ornstein-Uhlenbeck.
        Se mueve libremente con pequeños impulsos de ruido,
        pero una fuerza restauradora suave evita que se desboque.
        """
        # Impulso de ruido (escala pequeña para movimiento suave)
        kick = np.random.normal(0.0, 0.010, 5) * math.sqrt(dt)
        self._rw_vel += kick

        # Fuerza restauradora hacia cero — Ornstein-Uhlenbeck
        theta = 0.35   # qué tan fuerte es la restauración
        self._rw_vel -= theta * self._rw * dt

        # Amortiguación (previene oscilaciones de alta frecuencia)
        self._rw_vel *= math.exp(-0.25 * dt)

        # Avanzar posición
        self._rw += self._rw_vel * dt

        # Sumar derivación de caminata a los osciladores (acotada por tanh)
        rw_n = np.tanh(self._rw)
        f = self._features_ent
        f.rms           = float(np.clip(f.rms         + rw_n[0] * 0.04, 0.02, 0.28))
        f.energia_bajos = float(np.clip(f.energia_bajos + rw_n[1] * 0.10, 0.0,  0.60))
        f.centroide     = float(np.clip(f.centroide   + rw_n[2] * 0.12, 0.08, 0.92))
        f.varianza_esp  = float(np.clip(f.varianza_esp + rw_n[3] * 0.08, 0.02, 0.70))
        # rw_n[4] se usa para geo_drift — no modifica features

    def _step_color(self, dt: float, rms_audio: float):
        """
        Deriva la velocidad de color lentamente.
        En silencio: deriva más rápido y más variable.
        Con música: se aquieta (el audio ya mueve el color).
        """
        silencio_w = max(0.0, 1.0 - rms_audio / self._RMS_ACTIVO)
        # Velocidad objetivo: oscila con el oscilador más lento
        vel_base   = 0.00020
        vel_max    = 0.00090
        vel_target = vel_base + vel_max * abs(math.sin(self._fases[0]))
        vel_target *= (0.3 + 0.7 * silencio_w)   # más lento con música

        self._color_vel = self._color_vel * 0.985 + vel_target * 0.015

    def _calcular_peso(self, rms_audio: float) -> float:
        """
        Peso de entropía [_PISO_ENT, 1.0].
        silencio → 1.0, audio fuerte → _PISO_ENT
        Transición suave con smoothstep cúbico.
        """
        t = max(0.0, min(1.0,
            (rms_audio - self._RMS_SILENCIO)
            / (self._RMS_ACTIVO - self._RMS_SILENCIO)
        ))
        # smoothstep: 0→1 suave sin artefactos de velocidad en los bordes
        t_smooth = t * t * (3.0 - 2.0 * t)
        return self._PISO_ENT + (1.0 - t_smooth) * (1.0 - self._PISO_ENT)

    def _mezclar(self, audio: Features, peso: float) -> Features:
        """
        Mezcla features de audio con las sintéticas de entropía.

        Estrategia diferenciada:
          - Energías (rms, bajos, agudos): entropía es un PISO —
            max(audio, entropía × peso). Audio nunca queda por debajo.
          - Espectrales (centroide, varianza): PROMEDIO PONDERADO —
            entropía puede desplazar el color/complejidad incluso con música.
        """
        e = self._features_ent
        a = audio

        # --- Energías: entropía pone un piso, nunca tapa el audio ---
        rms_ent     = e.rms * peso
        bajos_ent   = e.energia_bajos * peso
        agudos_ent  = e.energia_agudos * peso * 0.6  # menos agresivo en agudos

        rms_eff     = max(a.rms,           rms_ent)
        bajos_eff   = max(a.energia_bajos, bajos_ent)
        agudos_eff  = max(a.energia_agudos, agudos_ent)

        # --- Espectrales: promedio ponderado (entropía empuja color/complejidad) ---
        # Máximo 55% de influencia espectral para no sofocar el carácter del audio
        w_esp = min(peso, 0.55)
        centroide_eff  = a.centroide   * (1.0 - w_esp) + e.centroide   * w_esp
        varianza_eff   = a.varianza_esp * (1.0 - w_esp) + e.varianza_esp * w_esp

        return Features(
            rms           = float(rms_eff),
            centroide     = float(centroide_eff),
            energia_bajos = float(bajos_eff),
            energia_agudos= float(agudos_eff),
            varianza_esp  = float(varianza_eff),
            activo        = a.activo or (rms_eff > 0.06),
        )
