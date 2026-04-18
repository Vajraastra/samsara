"""
analyzer.py — Extrae features de audio suavizadas con ventanas largas.

La filosofía es la de una ola: el fractal no reacciona a cada beat,
siente el "mood" de la música a lo largo del tiempo.

Features extraídas:
  - rms           : energía total (volumen percibido)
  - centroide     : "brillo" — frecuencia media ponderada por energía
  - energia_bajos : potencia en frecuencias graves (< 250 Hz)
  - energia_agudos: potencia en frecuencias altas (> 4000 Hz)
  - varianza_esp  : cuánta variedad hay en el espectro (complejidad)

Todas se suavizan con EMA (Exponential Moving Average) de ventana lenta.
"""

import numpy as np
from dataclasses import dataclass

# Frecuencia de muestreo esperada (debe coincidir con loopback.py)
SAMPLE_RATE = 44100

# Velocidad de suavizado EMA
# 0.01 = muy lento (ola suave), 0.1 = medio, 0.3 = rápido
ALPHA_LENTO = 0.02  # Para features estructurales (centroide, varianza)
ALPHA_MEDIO = 0.06  # Para energías de banda
ALPHA_RMS = 0.04    # Para volumen general


@dataclass
class Features:
    """Snapshot de las features actuales del audio. Todos valores [0, 1]."""
    rms: float = 0.3            # Energía total normalizada
    centroide: float = 0.3      # Brillo espectral normalizado
    energia_bajos: float = 0.3  # Potencia graves normalizada
    energia_agudos: float = 0.1 # Potencia agudos normalizada
    varianza_esp: float = 0.2   # Complejidad espectral normalizada
    activo: bool = False        # Si hay audio real o silencio


class Analyzer:
    """
    Analiza bloques de audio y mantiene features suavizadas.

    Uso:
        analyzer = Analyzer()
        # En el loop:
        analyzer.procesar(buffer)
        features = analyzer.features
    """

    def __init__(self):
        self.features = Features()
        self._freqs = None          # Caché de frecuencias FFT
        self._n_fft = None          # Tamaño del último FFT

        # Límites de normalización (se aprenden durante la ejecución)
        self._rms_max = 0.01
        self._centroide_max = 8000.0
        self._bajos_max = 0.01
        self._agudos_max = 0.01
        self._varianza_max = 0.01

    def _get_freqs(self, n):
        """Frecuencias correspondientes a cada bin FFT (con caché)."""
        if self._n_fft != n:
            self._freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
            self._n_fft = n
        return self._freqs

    def _normalizar(self, valor, maximo, margen=1.1):
        """
        Normaliza valor a [0, 1] con techo adaptativo.
        El techo crece si el valor lo supera, permitiendo adaptarse
        a diferentes niveles de volumen sin configuración manual.
        """
        if valor > maximo:
            self._actualizar_max(valor, margen)
        return min(valor / (maximo + 1e-9), 1.0)

    def _actualizar_max(self, valor, margen):
        """Se llama cuando un valor supera el máximo conocido."""
        # Esto no es directo — se actualiza por feature en procesar()
        pass

    def procesar(self, buffer: np.ndarray):
        """
        Procesa un bloque de audio y actualiza features suavizadas.
        buffer: array 1D float32 de cualquier tamaño.
        """
        if buffer is None or len(buffer) == 0:
            return

        n = len(buffer)

        # --- RMS (energía total) ---
        rms_raw = float(np.sqrt(np.mean(buffer ** 2)))

        # Silencio: si el RMS es muy bajo, el audio no está activo
        silencio = rms_raw < 5e-4

        # Actualizar techo adaptativo
        if rms_raw > self._rms_max:
            self._rms_max = rms_raw * 1.1

        # --- FFT ---
        ventana = np.hanning(n)
        espectro = np.abs(np.fft.rfft(buffer * ventana))
        freqs = self._get_freqs(n)

        # Potencia espectral (evitar división por cero)
        potencia = espectro ** 2
        pot_total = np.sum(potencia) + 1e-12

        # --- Centroide espectral ---
        centroide_raw = float(np.sum(freqs * potencia) / pot_total)
        if centroide_raw > self._centroide_max:
            self._centroide_max = centroide_raw * 1.1

        # --- Energía de bajos (20–250 Hz) ---
        mask_bajos = (freqs >= 20) & (freqs <= 250)
        bajos_raw = float(np.sum(potencia[mask_bajos]))
        if bajos_raw > self._bajos_max:
            self._bajos_max = bajos_raw * 1.1

        # --- Energía de agudos (4000–16000 Hz) ---
        mask_agudos = (freqs >= 4000) & (freqs <= 16000)
        agudos_raw = float(np.sum(potencia[mask_agudos]))
        if agudos_raw > self._agudos_max:
            self._agudos_max = agudos_raw * 1.1

        # --- Varianza espectral (complejidad / riqueza tonal) ---
        # Entropía simplificada: desviación del espectro normalizado
        esp_norm = potencia / pot_total
        varianza_raw = float(
            np.sum(esp_norm * (freqs - centroide_raw) ** 2) ** 0.5
        )
        if varianza_raw > self._varianza_max:
            self._varianza_max = varianza_raw * 1.1

        # --- Normalizar a [0, 1] ---
        rms_n = min(rms_raw / (self._rms_max + 1e-9), 1.0)
        centroide_n = min(centroide_raw / (self._centroide_max + 1e-9), 1.0)
        bajos_n = min(bajos_raw / (self._bajos_max + 1e-9), 1.0)
        agudos_n = min(agudos_raw / (self._agudos_max + 1e-9), 1.0)
        varianza_n = min(varianza_raw / (self._varianza_max + 1e-9), 1.0)

        # --- Suavizado EMA (la ola) ---
        # Si hay silencio, suavizamos hacia valores neutros muy lentamente
        if silencio:
            target_rms = 0.15
            target_centroide = self.features.centroide
            target_bajos = self.features.energia_bajos
            target_agudos = self.features.energia_agudos
            target_varianza = self.features.varianza_esp
        else:
            target_rms = rms_n
            target_centroide = centroide_n
            target_bajos = bajos_n
            target_agudos = agudos_n
            target_varianza = varianza_n

        a_rms = ALPHA_RMS
        a_lento = ALPHA_LENTO
        a_medio = ALPHA_MEDIO

        f = self.features
        f.rms = f.rms * (1 - a_rms) + target_rms * a_rms
        f.centroide = f.centroide * (1 - a_lento) + target_centroide * a_lento
        f.energia_bajos = (
            f.energia_bajos * (1 - a_medio) + target_bajos * a_medio
        )
        f.energia_agudos = (
            f.energia_agudos * (1 - a_medio) + target_agudos * a_medio
        )
        f.varianza_esp = (
            f.varianza_esp * (1 - a_lento) + target_varianza * a_lento
        )
        self.features.activo = not silencio

    def como_vector(self) -> np.ndarray:
        """
        Retorna las features como array numpy [0,1] para usar como semilla.
        Orden: [rms, centroide, bajos, agudos, varianza]
        """
        f = self.features
        return np.array([
            f.rms,
            f.centroide,
            f.energia_bajos,
            f.energia_agudos,
            f.varianza_esp,
        ], dtype=np.float64)
