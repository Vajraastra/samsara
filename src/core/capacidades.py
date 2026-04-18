"""
core/capacidades.py — Detección de GPU y configuración de sesión.

Detecta hardware disponible al inicio y devuelve una ConfigSesion que
el resto de los módulos consulta para saber qué backends usar y con
cuántos recursos trabajar.

Métodos de detección (en orden de confiabilidad):
  1. /sys/class/drm/ — PCI vendor/device IDs (Linux, sin deps)
  2. /proc/driver/nvidia/version — confirma driver NVIDIA activo
  3. AMD mem_info VRAM — tamaño real de VRAM en tarjetas AMD
  4. nvidia-smi — VRAM y nombre para NVIDIA
  5. moderngl create_standalone_context — verifica que OpenGL funciona
     y obtiene renderer/version string real

La sesión resultante expone flags y límites que los módulos usan:
  - renderer.py   → usa_gpu_render, max_puntos, resolucion
  - manager.py    → n_puntos_*, fractales_disponibles
  - main.py       → lo imprime al inicio y lo pasa a los demás
"""

import os
import subprocess
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constantes de vendor PCI
# ---------------------------------------------------------------------------
_VENDOR_NVIDIA = '0x10de'
_VENDOR_AMD    = '0x1002'
_VENDOR_INTEL  = '0x8086'


# ---------------------------------------------------------------------------
# Estructuras de datos
# ---------------------------------------------------------------------------

@dataclass
class InfoGPU:
    """Información de hardware de la GPU detectada."""
    disponible: bool      = False
    vendor: str           = 'ninguno'   # 'nvidia', 'amd', 'intel', 'desconocido'
    nombre: str           = 'N/A'
    vram_mb: int          = 0           # 0 = no se pudo leer
    opengl_ok: bool       = False
    opengl_version: str   = ''          # '4.6 Core', etc.
    opengl_renderer: str  = ''          # nombre del driver GL
    ruta_drm: str         = ''          # /sys/class/drm/cardX


@dataclass
class ConfigSesion:
    """
    Configuración derivada de las capacidades detectadas.
    El resto de los módulos lee estos valores en lugar de constantes fijas.
    """
    gpu: InfoGPU

    # --- Renderer ---
    # Qué backend usar. 'pygame' siempre disponible; 'moderngl' requiere GPU.
    renderer_backend: str = 'pygame'    # 'pygame' | 'moderngl' (futuro)

    # --- Puntos por fractal ---
    n_puntos_atractor:  int = 200_000
    n_puntos_ifs:       int = 120_000
    n_puntos_simetrico: int = 200_000
    n_puntos_julia:     int = 200_000

    # --- Resolución de pantalla ---
    resolucion: tuple = (1280, 720)

    # --- Fractales disponibles ---
    # CPU: siempre. GPU: requieren aceleración para ser viables en tiempo real.
    fractales_cpu: List[str] = field(default_factory=lambda: [
        'atractor', 'ifs', 'simetrico', 'julia', 'caleidoscopio'
    ])
    fractales_gpu: List[str] = field(default_factory=list)  # mandelbrot, buddhabrot

    @property
    def fractales_disponibles(self) -> List[str]:
        return self.fractales_cpu + self.fractales_gpu

    @property
    def usa_gpu(self) -> bool:
        return self.renderer_backend != 'pygame'

    def resumen(self) -> str:
        """Texto de una línea para logging."""
        gpu = self.gpu
        if not gpu.disponible:
            return "Sesión CPU-only | pygame renderer | fractales: CPU"
        extra = f" | fractales GPU: {self.fractales_gpu}" if self.fractales_gpu else ""
        return (
            f"Sesión GPU ({gpu.vendor.upper()} {gpu.nombre} "
            f"{gpu.vram_mb}MB) | {self.renderer_backend} renderer"
            f" | OpenGL {gpu.opengl_version}{extra}"
        )


# ---------------------------------------------------------------------------
# Detección de hardware vía /sys/class/drm/
# ---------------------------------------------------------------------------

def _leer_sys(ruta: str) -> str:
    """Lee un archivo sysfs y devuelve su contenido limpio, o '' si no existe."""
    try:
        return Path(ruta).read_text().strip().lower()
    except OSError:
        return ''


def _detectar_drm() -> Optional[InfoGPU]:
    """
    Detecta GPUs discretas leyendo /sys/class/drm/cardX/device/.
    Devuelve InfoGPU con disponible=True si encuentra algo usable,
    o None si /sys/class/drm no existe.
    """
    drm_base = Path('/sys/class/drm')
    if not drm_base.exists():
        return None

    # Buscar todas las tarjetas (card0, card1, …) excluyendo renders (renderD*)
    tarjetas = sorted(drm_base.glob('card[0-9]*'))
    # Filtrar solo entradas que son directorios reales de dispositivo
    tarjetas = [c for c in tarjetas if (c / 'device' / 'vendor').exists()]

    mejor: Optional[InfoGPU] = None

    for tarjeta in tarjetas:
        dev = tarjeta / 'device'
        vendor_id = _leer_sys(str(dev / 'vendor'))
        device_id = _leer_sys(str(dev / 'device'))

        if vendor_id == _VENDOR_NVIDIA:
            vendor = 'nvidia'
        elif vendor_id == _VENDOR_AMD:
            vendor = 'amd'
        elif vendor_id == _VENDOR_INTEL:
            vendor = 'intel'
        else:
            vendor = 'desconocido'

        # Intentar leer VRAM (solo AMD expone esto en sysfs directamente)
        vram_mb = 0
        vram_path = dev / 'mem_info_vram_total'
        if vram_path.exists():
            try:
                vram_mb = int(_leer_sys(str(vram_path))) // (1024 * 1024)
            except ValueError:
                pass

        # Leer nombre del driver PCI si está disponible
        nombre = _leer_sys(str(dev / 'product_name')) or f'{vendor_id}:{device_id}'

        gpu = InfoGPU(
            disponible=True,
            vendor=vendor,
            nombre=nombre,
            vram_mb=vram_mb,
            ruta_drm=str(tarjeta),
        )

        # Priorizar: NVIDIA > AMD > Intel > desconocido
        _prioridad = {'nvidia': 3, 'amd': 2, 'intel': 1, 'desconocido': 0}
        if mejor is None or _prioridad[vendor] > _prioridad[mejor.vendor]:
            mejor = gpu

    return mejor


def _vram_nvidia(gpu: InfoGPU) -> int:
    """Intenta obtener VRAM NVIDIA vía nvidia-smi. Retorna MB o 0."""
    try:
        out = subprocess.check_output(
            ['nvidia-smi', '--query-gpu=memory.total',
             '--format=csv,noheader,nounits'],
            stderr=subprocess.DEVNULL, timeout=3, text=True
        ).strip().splitlines()
        if out:
            return int(out[0].strip())
    except (FileNotFoundError, subprocess.TimeoutExpired,
            subprocess.CalledProcessError, ValueError):
        pass
    return 0


def _nombre_nvidia(gpu: InfoGPU) -> str:
    """Obtiene nombre de GPU NVIDIA vía nvidia-smi."""
    try:
        out = subprocess.check_output(
            ['nvidia-smi', '--query-gpu=name', '--format=csv,noheader'],
            stderr=subprocess.DEVNULL, timeout=3, text=True
        ).strip().splitlines()
        if out:
            return out[0].strip()
    except (FileNotFoundError, subprocess.TimeoutExpired,
            subprocess.CalledProcessError):
        pass
    return gpu.nombre


def _verificar_opengl(gpu: InfoGPU) -> None:
    """
    Intenta crear un contexto OpenGL standalone con moderngl.
    Si funciona, rellena gpu.opengl_ok, gpu.opengl_version, gpu.opengl_renderer.
    Modifica gpu in-place.
    """
    try:
        import moderngl
        ctx = moderngl.create_standalone_context()
        gpu.opengl_ok = True
        gpu.opengl_version  = ctx.info.get('GL_VERSION', '?')
        gpu.opengl_renderer = ctx.info.get('GL_RENDERER', '?')
        ctx.release()
    except ImportError:
        log.debug("moderngl no instalado — OpenGL no verificado")
    except Exception as e:
        log.debug(f"OpenGL no disponible: {e}")


# ---------------------------------------------------------------------------
# Punto de entrada principal
# ---------------------------------------------------------------------------

def detectar() -> InfoGPU:
    """
    Detecta la GPU disponible. Devuelve InfoGPU.
    Llama a esto una sola vez al inicio.
    """
    # Paso 1: detección por sysfs
    gpu = _detectar_drm()

    if gpu is None:
        # /sys/class/drm no disponible (no-Linux, VM, etc.)
        log.warning("No se encontró /sys/class/drm — asumiendo CPU-only")
        return InfoGPU(disponible=False)

    if not gpu.disponible:
        return InfoGPU(disponible=False)

    # Paso 2: completar info específica por vendor
    if gpu.vendor == 'nvidia':
        if gpu.vram_mb == 0:
            gpu.vram_mb = _vram_nvidia(gpu)
        gpu.nombre = _nombre_nvidia(gpu)

        # Confirmar que el driver está activo
        if not Path('/proc/driver/nvidia/version').exists():
            log.warning("GPU NVIDIA detectada pero driver no activo")
            gpu.disponible = False
            return gpu

    elif gpu.vendor == 'amd':
        # El nombre legible suele estar en uevent
        uevent = _leer_sys(f'{gpu.ruta_drm}/device/uevent')
        for linea in uevent.splitlines():
            if 'driver' in linea.lower():
                pass  # solo info
        # Nombre más legible desde modalias si product_name vacío
        if gpu.nombre.startswith('0x'):
            modalias = _leer_sys(f'{gpu.ruta_drm}/device/modalias')
            if modalias:
                gpu.nombre = modalias.split(':')[0].upper()

    # Paso 3: verificar OpenGL (requiere moderngl)
    _verificar_opengl(gpu)

    return gpu


def configurar_sesion(gpu: InfoGPU) -> ConfigSesion:
    """
    Construye la ConfigSesion a partir de la InfoGPU detectada.
    Ajusta puntos, resolución y fractales disponibles según el renderer activo.

    IMPORTANTE: los recursos (n_puntos, resolución) se escalan según el
    renderer_backend, NO según la VRAM. Con renderer pygame/CPU los valores
    altos solo sobrecargarían el CPU sin beneficio visual.
    """
    sesion = ConfigSesion(gpu=gpu)

    # El renderer se decide primero — todo lo demás depende de él.
    # 'moderngl' requiere: GPU detectada + OpenGL verificado por moderngl.
    # Si no se cumplen ambas condiciones, cae a pygame (CPU).
    if gpu.disponible and gpu.opengl_ok:
        sesion.renderer_backend = 'moderngl'
    else:
        sesion.renderer_backend = 'pygame'

    if sesion.renderer_backend == 'pygame':
        # Renderer CPU: valores conservadores independientemente de la GPU.
        # El np.bincount es O(n_puntos + n_píxeles) — escalar puntos o
        # resolución sin GPU real solo ralentiza el render.
        sesion.n_puntos_atractor  = 200_000
        sesion.n_puntos_ifs       = 120_000
        sesion.n_puntos_simetrico = 200_000
        sesion.n_puntos_julia     = 200_000
        sesion.resolucion         = (1280, 720)
        sesion.fractales_gpu      = []
        return sesion

    # --- Renderer moderngl (futuro) ---
    # Solo llega aquí cuando renderer_backend == 'moderngl'.
    # En ese caso sí tiene sentido escalar según la VRAM disponible.
    vram = gpu.vram_mb

    if vram >= 4096 or (vram == 0 and gpu.vendor in ('nvidia', 'amd')):
        # GPU dedicada con 4GB+ (o VRAM no leída pero vendor conocido)
        sesion.n_puntos_atractor  = 500_000
        sesion.n_puntos_ifs       = 300_000
        sesion.n_puntos_simetrico = 500_000
        sesion.n_puntos_julia     = 500_000
        sesion.resolucion         = (1920, 1080)
    elif vram >= 1024:
        # GPU dedicada con 1-4GB
        sesion.n_puntos_atractor  = 350_000
        sesion.n_puntos_ifs       = 200_000
        sesion.n_puntos_simetrico = 350_000
        sesion.n_puntos_julia     = 350_000
        sesion.resolucion         = (1920, 1080)
    else:
        # GPU integrada / VRAM compartida pequeña
        sesion.n_puntos_atractor  = 200_000
        sesion.n_puntos_ifs       = 120_000
        sesion.n_puntos_simetrico = 200_000
        sesion.n_puntos_julia     = 200_000
        sesion.resolucion         = (1280, 720)

    if gpu.opengl_ok:
        sesion.fractales_gpu = ['mandelbrot', 'buddhabrot']
    else:
        sesion.fractales_gpu = []

    return sesion


def imprimir_reporte(gpu: InfoGPU, sesion: ConfigSesion) -> None:
    """Imprime un reporte legible en terminal al inicio de la sesión."""
    sep = '─' * 52

    print(f"\n{sep}")
    print(" Samsara — Detección de hardware")
    print(sep)

    if not gpu.disponible:
        print(" GPU          : no detectada")
        print(" Renderer     : pygame (CPU)")
    else:
        vendor_tag = gpu.vendor.upper()
        print(f" GPU          : {vendor_tag} — {gpu.nombre}")
        print(f" VRAM         : {gpu.vram_mb} MB" if gpu.vram_mb else " VRAM         : desconocida")
        if gpu.opengl_ok:
            print(f" OpenGL       : {gpu.opengl_version}")
            print(f" Driver GL    : {gpu.opengl_renderer}")
        else:
            print(" OpenGL       : no verificado (moderngl no instalado)")
        if sesion.renderer_backend == 'pygame':
            print(" Renderer     : pygame (CPU)  ← GPU detectada, renderer GPU pendiente")
        else:
            print(f" Renderer     : {sesion.renderer_backend}")

    print(f" Puntos/frame : atractor={sesion.n_puntos_atractor:,}  "
          f"ifs={sesion.n_puntos_ifs:,}  julia={sesion.n_puntos_julia:,}")
    print(f" Resolución   : {sesion.resolucion[0]}×{sesion.resolucion[1]}")

    cpu_str = ', '.join(sesion.fractales_cpu)
    print(f" Fractales CPU: {cpu_str}")
    if sesion.fractales_gpu:
        gpu_str = ', '.join(sesion.fractales_gpu)
        print(f" Fractales GPU: {gpu_str}")
    else:
        print(" Fractales GPU: (requieren renderer moderngl — pendiente)")

    print(sep + "\n")
