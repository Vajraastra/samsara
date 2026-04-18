"""
loopback.py — Captura audio del sistema vía PipeWire/PulseAudio monitor.

Busca automáticamente el dispositivo monitor (loopback del sistema).
No usa micrófono: captura lo que la PC está reproduciendo.
"""

import os
import subprocess
import numpy as np
import sounddevice as sd
import threading
import logging

log = logging.getLogger(__name__)

# Configuración de captura
SAMPLE_RATE = 48000     # PipeWire usa 48000 Hz por defecto
BLOCK_SIZE = 2048       # Frames por bloque (~42ms a 48000Hz)
CHANNELS = 2            # Estéreo — el monitor PipeWire es 2ch; se mezcla a mono en el callback


def _encontrar_monitor_via_pactl():
    """
    Fallback: usa pactl para encontrar el nombre del monitor source de PipeWire.
    Retorna el nombre del source (ej: alsa_output.*.monitor) o None.
    Preferencia: monitor analógico RUNNING sobre HDMI o suspendidos.
    """
    try:
        resultado = subprocess.run(
            ['pactl', 'list', 'sources', 'short'],
            capture_output=True, text=True, timeout=3
        )
        if resultado.returncode != 0:
            return None

        candidatos = []
        for linea in resultado.stdout.splitlines():
            if '.monitor' not in linea:
                continue
            partes = linea.split()
            if len(partes) < 4:
                continue
            nombre = partes[1]
            estado = partes[3] if len(partes) > 3 else ''
            # Descartar HDMI, preferir analógico
            es_hdmi = 'hdmi' in nombre.lower()
            es_running = estado == 'RUNNING'
            candidatos.append((nombre, es_running, not es_hdmi))

        if not candidatos:
            return None

        # Ordenar: primero RUNNING, luego analógico
        candidatos.sort(key=lambda x: (x[1], x[2]), reverse=True)
        mejor = candidatos[0][0]
        log.info(f"Monitor PipeWire encontrado via pactl: {mejor}")
        return mejor

    except FileNotFoundError:
        log.debug("pactl no disponible en este sistema.")
        return None
    except Exception as e:
        log.debug(f"Error al consultar pactl: {e}")
        return None


def encontrar_monitor():
    """
    Busca el dispositivo monitor de PipeWire/PulseAudio.
    En Linux el monitor es el loopback del audio del sistema.

    Estrategia:
      1. Busca "monitor" en el nombre de los dispositivos ALSA (PulseAudio clásico).
      2. Si no encuentra, consulta pactl para obtener el monitor source de PipeWire
         y configura PIPEWIRE_NODE para que el device 'default' de ALSA lo use.

    Retorna el índice del dispositivo sounddevice o None si no encuentra.
    """
    dispositivos = sd.query_devices()
    candidatos = []

    for i, dev in enumerate(dispositivos):
        nombre = dev['name'].lower()
        entradas = dev['max_input_channels']

        # El monitor siempre tiene canales de entrada y contiene "monitor" en el nombre
        if entradas > 0 and 'monitor' in nombre:
            candidatos.append((i, dev['name']))
            log.info(f"Monitor ALSA encontrado: [{i}] {dev['name']}")

    if candidatos:
        # Preferir el primero que no sea loopback interno
        for idx, nombre in candidatos:
            if 'loopback' not in nombre.lower():
                return idx
        return candidatos[0][0]

    # Fallback PipeWire: buscar via pactl y configurar PIPEWIRE_NODE
    monitor_pw = _encontrar_monitor_via_pactl()
    if monitor_pw:
        os.environ['PIPEWIRE_NODE'] = monitor_pw
        log.info(f"PIPEWIRE_NODE={monitor_pw} — usando device 'default' como loopback")

        # Buscar el índice del device 'default' o 'pipewire' de ALSA
        for i, dev in enumerate(dispositivos):
            if dev['name'].lower() in ('default', 'pipewire') and dev['max_input_channels'] > 0:
                log.info(f"Device seleccionado para loopback PipeWire: [{i}] {dev['name']}")
                return i

    log.warning("No se encontró dispositivo monitor. Verificar PipeWire/PulseAudio.")
    return None


def resolver_device_id(device_id):
    """
    Traduce un device_id (guardado en config.json) al índice numérico de sounddevice.

    Formatos soportados:
      - None              → auto-detect via encontrar_monitor()
      - 'alsa:N'          → índice N directo (entrada física)
      - 'nombre.monitor'  → monitor PipeWire; setea PIPEWIRE_NODE y usa device 'pipewire'
    """
    if device_id is None:
        return encontrar_monitor()

    # Entrada física ALSA: 'alsa:10'
    if device_id.startswith('alsa:'):
        try:
            return int(device_id.split(':', 1)[1])
        except ValueError:
            log.warning(f"device_id inválido '{device_id}', usando auto-detect.")
            return encontrar_monitor()

    # Monitor PipeWire: setear PIPEWIRE_NODE y usar device 'pipewire'/'default'
    if '.monitor' in device_id:
        os.environ['PIPEWIRE_NODE'] = device_id
        log.info(f"PIPEWIRE_NODE={device_id}")
        for i, dev in enumerate(sd.query_devices()):
            if dev['name'].lower() in ('pipewire', 'default') and dev['max_input_channels'] > 0:
                log.info(f"Device loopback PipeWire: [{i}] {dev['name']}")
                return i
        log.warning(f"No se encontró device 'pipewire'/'default' para el monitor.")
        return None

    # Fallback: buscar por nombre exacto en ALSA
    for i, dev in enumerate(sd.query_devices()):
        if dev['name'] == device_id and dev['max_input_channels'] > 0:
            return i

    log.warning(f"device_id '{device_id}' no encontrado. Usando auto-detect.")
    return encontrar_monitor()


def listar_dispositivos():
    """Imprime todos los dispositivos de audio disponibles. Útil para debug."""
    print("\n=== Dispositivos de audio disponibles ===")
    for i, dev in enumerate(sd.query_devices()):
        tipo = []
        if dev['max_input_channels'] > 0:
            tipo.append("IN")
        if dev['max_output_channels'] > 0:
            tipo.append("OUT")
        print(f"  [{i:2d}] {'|'.join(tipo):6s} {dev['name']}")
    print("=========================================\n")


class AudioLoopback:
    """
    Stream de audio del sistema en tiempo real.

    Mantiene un buffer circular del último bloque de audio.
    Thread-safe: el callback llena el buffer desde el hilo de audio,
    el hilo principal lo lee cuando quiera.
    """

    def __init__(self, device_id=None):
        self.device_idx = resolver_device_id(device_id)
        self.buffer = np.zeros(BLOCK_SIZE, dtype=np.float32)
        self._lock = threading.Lock()
        self._stream = None
        self.activo = False

        if self.device_idx is None:
            log.error("Sin dispositivo monitor. El visualizador correrá sin audio.")

    def _callback(self, indata, frames, time_info, status):
        """Callback del stream — corre en hilo separado de sounddevice."""
        if status:
            log.debug(f"Audio status: {status}")

        # Mezclar canales a mono (promedio, no solo canal izquierdo)
        mono = indata.mean(axis=1) if indata.ndim > 1 else indata.flatten()

        with self._lock:
            # Tomar los últimos BLOCK_SIZE samples
            n = min(len(mono), BLOCK_SIZE)
            self.buffer[-n:] = mono[-n:]

    def iniciar(self):
        """Abre el stream de audio. No bloquea."""
        if self.device_idx is None:
            log.warning("Corriendo sin audio — dispositivo monitor no disponible.")
            self.activo = False
            return False

        try:
            self._stream = sd.InputStream(
                device=self.device_idx,
                samplerate=SAMPLE_RATE,
                blocksize=BLOCK_SIZE,
                channels=CHANNELS,
                dtype='float32',
                callback=self._callback,
            )
            self._stream.start()
            self.activo = True
            log.info(f"Audio loopback activo: dispositivo [{self.device_idx}]")
            return True
        except Exception as e:
            log.error(f"Error al abrir stream de audio: {e}")
            self.activo = False
            return False

    def obtener_buffer(self):
        """Retorna una copia del buffer actual. Thread-safe."""
        with self._lock:
            return self.buffer.copy()

    def detener(self):
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        self.activo = False
        log.info("Audio loopback detenido.")

    def __enter__(self):
        self.iniciar()
        return self

    def __exit__(self, *args):
        self.detener()
