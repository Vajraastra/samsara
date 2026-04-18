"""
main.py — Loop principal de Samsara.

Pipeline:
  1. Detección de hardware (GPU, OpenGL)
  2. Selección de fuente de audio (PipeWire loopback)
  3. Análisis de audio + motor de entropía orgánica
  4. RendererShader: shaders fullscreen procedurales
  5. ShaderCycleManager: ciclo con crossfade entre modos

Shaders disponibles (ciclan con el tiempo y reaccionan al audio):
  tunnel       — túnel procedural infinito
  julia_zoom   — caída dentro de conjuntos de Julia
  mandelbox    — vuelo por el Mandelbox 3D
  menger       — vuelo por la esponja de Menger
  burning_ship — exploración del Burning Ship

Teclas:
  ESC / Q  : Salir
  F        : Fullscreen
  SPACE    : Forzar cambio de shader ahora
  D        : Mostrar/ocultar debug overlay
"""

import sys
import json
import logging
import pygame

import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.audio.loopback       import AudioLoopback
from src.audio.analyzer       import Analyzer
from src.audio.entropy        import EntropyEngine
from src.audio.device_selector import seleccionar, cargar_config, guardar_config
from src.audio.mood_selector   import seleccionar as seleccionar_mood, cargar_mood, guardar_mood
from src.visual.color         import GestorColor
from src.visual.renderer_shader import RendererShader
from src.visual.shaders       import SHADERS_DEFAULT
from src.cycle.shader_manager import ShaderCycleManager
from src.core.capacidades     import detectar, configurar_sesion, imprimir_reporte

import numpy as np

CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'config.json',
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    datefmt='%H:%M:%S',
)
log = logging.getLogger('samsara')

FPS_TARGET    = 60
FULLSCREEN    = False
MOSTRAR_DEBUG = False


# ---------------------------------------------------------------------------
# Carga de config
# ---------------------------------------------------------------------------

def _cargar_config_completa(path: str) -> dict:
    """Lee config.json completo. Devuelve defaults si no existe o falla."""
    defaults = {
        'cycle_minutes':    2,
        'transition_secs':  4,
        'energy_threshold': 0.75,
    }
    try:
        with open(path) as f:
            data = json.load(f)
        for k, v in defaults.items():
            data.setdefault(k, v)
        return data
    except (FileNotFoundError, json.JSONDecodeError):
        return defaults


# ---------------------------------------------------------------------------
# Debug overlay (solo con renderer que tenga Surface pygame — no OpenGL puro)
# ---------------------------------------------------------------------------

def dibujar_debug(pantalla, renderer, shader_mgr, analyzer,
                  fuente, ent_peso: float = 0.0):
    features = analyzer.features
    lineas = [
        f"FPS           : {renderer.fps():.0f}",
        f"Shader        : {shader_mgr.nombre_actual()}",
        f"Próx. cambio  : {shader_mgr.tiempo_para_cambio():.0f}s",
        f"RMS           : {features.rms:.3f}",
        f"Centroide     : {features.centroide:.3f}",
        f"Bajos         : {features.energia_bajos:.3f}",
        f"Agudos        : {features.energia_agudos:.3f}",
        f"Varianza      : {features.varianza_esp:.3f}",
        f"Audio activo  : {features.activo}",
        f"Entropía peso : {ent_peso:.2f}",
    ]
    y = 10
    for linea in lineas:
        surf = fuente.render(linea, True, (180, 180, 180))
        pantalla.blit(surf, (10, y))
        y += 20


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    global MOSTRAR_DEBUG

    log.info("=== Samsara iniciando ===")

    # --- Detección de hardware ---
    gpu    = detectar()
    sesion = configurar_sesion(gpu)
    imprimir_reporte(gpu, sesion)

    # --- Config completa ---
    cfg = _cargar_config_completa(CONFIG_PATH)
    cycle_secs       = float(cfg['cycle_minutes']) * 60.0
    transition_secs  = float(cfg['transition_secs'])
    energy_threshold = float(cfg['energy_threshold'])

    # --- Selección de fuente de audio ---
    # Siempre preguntar al iniciar. Si hay un dispositivo guardado, se marca
    # con ★ y se pre-selecciona como opción por defecto (Enter para aceptar).
    device_previo = cargar_config(CONFIG_PATH)
    device_id     = seleccionar(device_previo=device_previo)
    if device_id is not None:
        guardar_config(CONFIG_PATH, device_id)

    # --- Selección de mood visual ---
    # El mood agrupa paletas por zona cromática y define la micro-variación
    # por audio. El mood guardado se pre-selecciona; Enter para aceptar.
    mood_previo = cargar_mood(CONFIG_PATH)
    mood_elegido = seleccionar_mood(mood_previo=mood_previo)
    guardar_mood(CONFIG_PATH, mood_elegido)

    # --- Audio ---
    loopback = AudioLoopback(device_id=device_id)
    audio_ok = loopback.iniciar()
    if not audio_ok:
        log.warning("Sin audio — entropía generará movimiento autónomo.")

    analyzer = Analyzer()
    entropy  = EntropyEngine()

    # --- Color ---
    gestor_color  = GestorColor()
    gestor_color.configurar_mood(mood_elegido)   # carga paletas + rango de variación del mood

    # --- Renderer de shaders ---
    ancho, alto = sesion.resolucion
    renderer = RendererShader(
        ancho=ancho, alto=alto,
        titulo="Samsara", fullscreen=FULLSCREEN,
    )
    renderer.iniciar()

    # Instanciar y compilar todos los shaders
    shaders = [cls() for cls in SHADERS_DEFAULT]
    renderer.compilar_shaders(shaders)

    # --- Gestor de ciclo ---
    shader_mgr = ShaderCycleManager(
        renderer         = renderer,
        shaders          = shaders,
        gestor_color     = gestor_color,
        cycle_secs       = cycle_secs,
        trans_secs       = transition_secs,
        energy_threshold = energy_threshold,
    )

    # --- Fuente debug (pygame.font funciona aunque no haya Surface) ---
    pygame.font.init()
    fuente_debug = pygame.font.SysFont('monospace', 14)

    log.info(
        f"Loop iniciado | shaders: {[s.NOMBRE for s in shaders]} | "
        f"ciclo: {cycle_secs/60:.0f}min | trans: {transition_secs}s"
    )

    # --- Loop principal ---
    corriendo = True
    dt = 1.0 / FPS_TARGET
    ent_out = entropy.actualizar(dt, analyzer.features)   # inicializar

    while corriendo:

        # 1. Eventos
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                corriendo = False
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    corriendo = False
                elif event.key == pygame.K_f:
                    renderer._toggle_fullscreen()
                elif event.key == pygame.K_d:
                    MOSTRAR_DEBUG = not MOSTRAR_DEBUG
                elif event.key == pygame.K_SPACE:
                    shader_mgr.forzar_cambio()

        # 2. Audio
        if audio_ok:
            buffer = loopback.obtener_buffer()
            analyzer.procesar(buffer)

        # 3. Entropía — mezcla audio real con movimiento autónomo
        ent_out  = entropy.actualizar(dt, analyzer.features)
        features = ent_out.features

        # 4. Color — actualizar paleta + deriva de entropía + micro-variación por mood
        gestor_color.actualizar(dt, features.rms, features)
        gestor_color._offset = (
            gestor_color._offset + ent_out.color_vel * dt
        ) % 1.0

        # 5. Ciclo de shaders — actualizar todos + comprobar triggers
        shader_mgr.actualizar(dt, features, ent_out)

        # 6. Render
        renderer.dibujar(gestor_color, features, ent_out, dt=dt)

        # 7. Debug overlay
        # El renderer shader no tiene Surface pygame, así que el overlay
        # no está disponible en el modo GL puro.
        # (renderer.pantalla es siempre None en RendererShader)

        # 8. Flip + tick
        renderer.flip()
        dt = renderer.tick(FPS_TARGET)
        dt = max(dt, 1.0 / FPS_TARGET)

    # --- Cleanup ---
    log.info("Cerrando Samsara...")
    loopback.detener()
    renderer.cerrar()
    log.info("¡Hasta luego!")


if __name__ == '__main__':
    main()
