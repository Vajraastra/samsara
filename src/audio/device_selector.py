"""
device_selector.py — Selector interactivo de fuente de audio para Samsara.

Al primer arranque (o con --reset) muestra una lista de fuentes disponibles
con nivel de señal en tiempo real, y guarda la elección en config.json.

Fuentes soportadas:
  - Monitors PipeWire (loopback del sistema: bocinas, HDMI, Bluetooth, USB...)
  - Entradas físicas ALSA (micrófonos, line-in)
"""

import json
import logging
import math
import os
import subprocess

import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)

# ─── Constantes de medición ───────────────────────────────────────────────────

_MEDIR_DURACION = 0.25   # segundos de muestra por fuente
_MEDIR_RATE     = 48000  # Hz (nativo de PipeWire)
_MEDIR_CANALES  = 2      # estéreo
_BARRA_ANCHO    = 14     # caracteres de la barra
_DB_PISO        = -54.0  # dB mínimo representado en la barra
_DB_SILENCIO    = -48.0  # por debajo de esto → "sin señal"


# ─── Helpers de descripción ───────────────────────────────────────────────────

def _desc_monitor(nombre):
    """Genera descripción amigable a partir del nombre del source PipeWire."""
    n = nombre.lower()
    if 'hdmi' in n:
        return 'Salida HDMI'
    if 'usb' in n:
        return 'Salida USB'
    if 'bluetooth' in n or 'bluez' in n:
        return 'Salida Bluetooth'
    if 'analog' in n or 'stereo' in n:
        return 'Salida analógica (bocinas / headphones)'
    if 'virtual' in n or 'null' in n:
        return 'Sink virtual'
    return 'Salida de audio'


def _desc_alsa(nombre):
    """Descripción amigable para dispositivos ALSA."""
    n = nombre.lower()
    if 'mic' in n or 'input' in n:
        return f'Micrófono: {nombre}'
    return f'Entrada: {nombre}'


# ─── Listado de fuentes ───────────────────────────────────────────────────────

def listar_fuentes():
    """
    Devuelve todas las fuentes de audio disponibles como lista de dicts:
      {
        'id':      str  — identificador para guardar en config
        'desc':    str  — nombre amigable para mostrar al usuario
        'detalle': str  — nombre técnico completo
        'tipo':    str  — 'monitor' | 'entrada'
        'estado':  str  — 'ACTIVO' | '' (RUNNING en pactl)
      }
    """
    fuentes = []

    # 1. Monitor sources via pactl (loopback del sistema)
    try:
        resultado = subprocess.run(
            ['pactl', 'list', 'sources', 'short'],
            capture_output=True, text=True, timeout=3
        )
        for linea in resultado.stdout.splitlines():
            if '.monitor' not in linea:
                continue
            partes = linea.split()
            if len(partes) < 2:
                continue
            nombre    = partes[1]
            estado_pw = partes[3] if len(partes) > 3 else ''
            fuentes.append({
                'id':      nombre,
                'desc':    _desc_monitor(nombre),
                'detalle': nombre,
                'tipo':    'monitor',
                'estado':  'ACTIVO' if estado_pw == 'RUNNING' else '',
            })
    except FileNotFoundError:
        log.debug("pactl no disponible — omitiendo monitors PipeWire")
    except Exception as e:
        log.debug(f"Error listando monitors: {e}")

    # 2. Entradas físicas ALSA (micrófonos, line-in) — excluir virtuales
    EXCLUIR = {'default', 'pipewire', 'pulse', 'sysdefault'}
    try:
        for i, dev in enumerate(sd.query_devices()):
            if dev['max_input_channels'] == 0:
                continue
            nombre = dev['name']
            if nombre.lower() in EXCLUIR:
                continue
            fuentes.append({
                'id':      f'alsa:{i}',
                'desc':    _desc_alsa(nombre),
                'detalle': nombre,
                'tipo':    'entrada',
                'estado':  '',
            })
    except Exception as e:
        log.debug(f"Error listando entradas ALSA: {e}")

    return fuentes


# ─── Medición de niveles ──────────────────────────────────────────────────────

def _resolver_idx_para_medicion(device_id):
    """
    Traduce device_id a índice sounddevice y configura PIPEWIRE_NODE si aplica.
    Retorna (idx, pw_anterior) para poder restaurar el entorno tras la medición.
    """
    pw_anterior = os.environ.get('PIPEWIRE_NODE')

    if '.monitor' in device_id:
        os.environ['PIPEWIRE_NODE'] = device_id
        for i, dev in enumerate(sd.query_devices()):
            if dev['name'].lower() in ('pipewire', 'default') and dev['max_input_channels'] > 0:
                return i, pw_anterior
        return None, pw_anterior

    if device_id.startswith('alsa:'):
        try:
            return int(device_id.split(':', 1)[1]), pw_anterior
        except ValueError:
            pass

    return None, pw_anterior


def _restaurar_pw(pw_anterior):
    """Restaura PIPEWIRE_NODE a su valor previo (o lo elimina si no existía)."""
    if pw_anterior is None:
        os.environ.pop('PIPEWIRE_NODE', None)
    else:
        os.environ['PIPEWIRE_NODE'] = pw_anterior


def _medir_rms(device_id):
    """
    Abre brevemente la fuente y mide su nivel RMS.
    Retorna float [0.0, 1.0]. Retorna 0.0 en caso de error.
    Las mediciones deben ser SECUENCIALES (PIPEWIRE_NODE es global al proceso).
    """
    idx, pw_anterior = _resolver_idx_para_medicion(device_id)
    try:
        if idx is None:
            return 0.0
        n = int(_MEDIR_RATE * _MEDIR_DURACION)
        datos = sd.rec(n, samplerate=_MEDIR_RATE, channels=_MEDIR_CANALES,
                       dtype='float32', device=idx, blocking=True)
        return float(np.sqrt(np.mean(datos ** 2)))
    except Exception:
        return 0.0
    finally:
        _restaurar_pw(pw_anterior)


def _rms_a_indicador(rms):
    """
    Convierte RMS a indicador visual.
    Retorna (barra, etiqueta, tiene_señal):
      barra      — string de _BARRA_ANCHO chars con bloques Unicode
      etiqueta   — '+ X dB' o 'sin señal'
      tiene_señal— bool
    """
    if rms < 1e-5:
        return '░' * _BARRA_ANCHO, 'sin señal', False

    db = 20.0 * math.log10(rms + 1e-10)

    if db < _DB_SILENCIO:
        return '░' * _BARRA_ANCHO, 'sin señal', False

    nivel   = max(0.0, min(1.0, (db - _DB_PISO) / (-_DB_PISO)))
    llenas  = int(round(nivel * _BARRA_ANCHO))
    barra   = '█' * llenas + '░' * (_BARRA_ANCHO - llenas)
    return barra, f'{db:+.0f} dB', True


def medir_niveles(fuentes):
    """
    Mide el nivel de señal de cada fuente secuencialmente.
    Muestra progreso inline durante la medición.
    Retorna dict { device_id: (barra, etiqueta, tiene_señal) }.
    """
    print(f"\n  Midiendo {len(fuentes)} fuente(s)", end='', flush=True)
    resultados = {}
    for f in fuentes:
        print(' .', end='', flush=True)
        rms = _medir_rms(f['id'])
        resultados[f['id']] = _rms_a_indicador(rms)
    print()
    return resultados


# ─── Selector interactivo en terminal ─────────────────────────────────────────

def seleccionar(device_previo=None):
    """
    Mide los niveles de todas las fuentes, muestra la lista con indicadores
    de actividad y pide al usuario que elija una.

    device_previo : str o None — device_id guardado en config.json.
                    Si se pasa, esa fuente aparece marcada con ★ y se
                    pre-selecciona como opción por defecto.

    Retorna el 'id' de la fuente seleccionada, o None si no hay fuentes
    o el usuario cancela (Ctrl+C).
    """
    fuentes = listar_fuentes()

    if not fuentes:
        print("\n[Samsara] No se encontraron fuentes de audio. Corriendo sin audio.\n")
        return None

    print("\n" + "═" * 62)
    print("  Samsara — Seleccionar fuente de audio")
    print("═" * 62)

    niveles = medir_niveles(fuentes)

    monitors = [f for f in fuentes if f['tipo'] == 'monitor']
    entradas = [f for f in fuentes if f['tipo'] == 'entrada']

    idx_global  = 1
    mapa        = {}
    sugerido    = 1
    idx_previo  = None   # índice del dispositivo guardado anteriormente

    def _imprimir_fuente(f, n):
        barra, etiqueta, tiene_señal = niveles.get(f['id'], ('░' * _BARRA_ANCHO, '?', False))

        # Indicador de señal: ◉ activo  ○ silencio
        indicador = '◉' if tiene_señal else '○'
        tag_señal = '  ◄ con señal' if tiene_señal else ''

        # Marca el dispositivo guardado anteriormente
        tag_previo = '  ★ último usado' if f['id'] == device_previo else ''

        print(f"  [{n}] {f['desc']}{tag_previo}")
        print(f"       {indicador} {barra}  {etiqueta}{tag_señal}")
        print(f"       {f['detalle']}")

    if monitors:
        print("\n  Monitor / loopback del sistema (lo que suena en tus bocinas):\n")
        for f in monitors:
            _imprimir_fuente(f, idx_global)
            mapa[idx_global] = f
            barra, etiq, tiene_señal = niveles.get(f['id'], ('', '', False))
            # Prioridad de sugerencia: 1) con señal activa, 2) último usado
            if tiene_señal and sugerido == 1:
                sugerido = idx_global
            if f['id'] == device_previo:
                idx_previo = idx_global
            idx_global += 1

    if entradas:
        print("\n  Entradas de audio (micrófono, line-in):\n")
        for f in entradas:
            _imprimir_fuente(f, idx_global)
            mapa[idx_global] = f
            if f['id'] == device_previo:
                idx_previo = idx_global
            idx_global += 1

    # Si ningún dispositivo tiene señal activa pero hay uno guardado, sugerirlo
    if sugerido == 1 and idx_previo is not None:
        sugerido = idx_previo
    elif sugerido == 1 and mapa:
        sugerido = 1

    print(f"\n  Enter para usar [{sugerido}], o escribe un número:\n")

    try:
        entrada = input("  Selección: ").strip()
    except (KeyboardInterrupt, EOFError):
        print("\n  Cancelado. Corriendo sin audio.")
        return None

    if entrada == '':
        eleccion = sugerido
    else:
        try:
            eleccion = int(entrada)
        except ValueError:
            print(f"  Entrada inválida. Usando [{sugerido}].")
            eleccion = sugerido

    if eleccion not in mapa:
        print(f"  Número fuera de rango. Usando [{sugerido}].")
        eleccion = sugerido

    seleccionada = mapa[eleccion]
    print(f"\n  ✓ Fuente seleccionada: {seleccionada['desc']}")
    print("═" * 62 + "\n")
    return seleccionada['id']


# ─── Persistencia en config.json ─────────────────────────────────────────────

def cargar_config(config_path):
    """Lee config.json y retorna el device_id guardado, o None si no existe."""
    try:
        with open(config_path, 'r') as f:
            data = json.load(f)
        return data.get('audio_device')
    except FileNotFoundError:
        return None
    except Exception as e:
        log.warning(f"Error leyendo config: {e}")
        return None


def guardar_config(config_path, device_id):
    """Escribe (o actualiza) config.json con el device_id seleccionado."""
    try:
        try:
            with open(config_path, 'r') as f:
                data = json.load(f)
        except FileNotFoundError:
            data = {}

        data['audio_device'] = device_id

        with open(config_path, 'w') as f:
            json.dump(data, f, indent=2)
        log.info(f"Config guardada: audio_device={device_id}")
    except Exception as e:
        log.warning(f"No se pudo guardar config: {e}")
