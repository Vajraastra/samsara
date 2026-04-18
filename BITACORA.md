# BITACORA — Samsara

Registro de implementación, errores encontrados y soluciones.

---

## 2026-03-27 — v0.6: Reemplazo de shaders 3D cavernosos

### Problema identificado

Los 6 shaders 3D con raymarching de fractales cavernosos (mandelbox, mandelbox_deep,
menger, menger_corridors, mandelbulb, apollonian) producían un "mess de colores
pulsante" estresante. Causa raíz: el raymarching con SDF de fractales 3D coloca la
cámara *dentro* de la estructura. El rayo nunca converge limpiamente, el fallback
es ruido de color sin geometría legible. No es un bug de código — la técnica es
incompatible con una experiencia visual relajante.

**Decisión**: remover los 6 shaders cavernosos y reemplazar por shaders puramente
2D/analíticos que siguen el patrón de los que sí funcionan (neon_grid, rain_surface,
tunnel): geometría analítica, fondo oscuro, elementos que emiten luz.

### Shaders removidos

- `mandelbox.py`, `mandelbox_deep.py` — corredores Mandelbox 3D
- `menger.py`, `menger_corridors.py` — esponja Menger 3D
- `mandelbulb.py` — erizo de mar esférico 3D
- `apollonian.py` — espuma de esferas Apollonian 3D

### Shaders nuevos (6)

**`warp_streaks.py`** — 200 estrellas distribuidas en disco, proyección perspectiva.
Velocidad CONSTANTE y lenta (el audio NO acelera el viaje). Audio varía: brillo
(RMS), tinte de color (centroide), nebulosa de fondo (bajos), deriva del punto de
fuga (geo_drift). Trail = delta-Z entre frame actual y pasado reciente.

**`geo_bloom.py`** — 25 ondas simultáneas con formas aleatorias (11 tipos: círculo,
polígono 3-8 lados, estrellas 4/5/6 puntas, rosas de 4 y 3 pétalos). Cada onda
nace en el centro, se expande y se desvanece. Formas determinadas por hash único
por onda. La forma rosa crea el efecto de una flor abriéndose.

**`plasma.py`** — Suma de 4 ondas sinusoidales con ratios irracionales de frecuencia.
Clásico de demoscene. Patrones orgánicos, nunca agresivos. Audio modula la complejidad
del patrón (varianza) y el offset de color (centroide).

**`aurora.py`** — 4 cortinas de aurora boreal generadas con FBM de 5 octavas.
Cada cortina tiene: altura, ondulación horizontal, rayos verticales, gradiente de
color. Los rayos suben desde el horizonte. Audio: flash de trueno con los bajos,
aurora sube con el centroide.

**`lissajous.py`** — 3 curvas de Lissajous con ratios clásicos (1:2, 2:3, 3:4…).
Trail de 320 puntos por curva renderizado hacia atrás en el tiempo: la punta es
brillante, la cola se apaga. Las curvas morphean suavemente al variar la fase δ
con el centroide. La varianza espectral desafina ligeramente los ratios.

**`mandala.py`** — Simetría N-fold (6-12 brazos) con simetría especular. Anillos
exteriores e interiores rotan en sentidos opuestos a velocidades distintas (nunca
se sincronizan). Los bajos producen un pulso radial desde el centro. La varianza
controla la complejidad interna.

### Patrón de diseño (todos los nuevos shaders)

- Sin raymarching — geometría analítica o campos 2D directos
- Fondo negro + elementos que emiten luz (contraste limpio)
- Movimiento predecible — el ojo sabe a dónde mirar
- Audio como ola lenta, no como trigger beat-by-beat

---

## 2026-03-26 — Detector de hardware y sesión adaptativa

### Lo que se construyó

**`src/core/capacidades.py`** — módulo de detección y configuración

Detección en 3 capas:
1. `/sys/class/drm/cardX/device/vendor` — vendor ID PCI (NVIDIA=0x10de, AMD=0x1002, Intel=0x8086)
2. `nvidia-smi` — nombre y VRAM para NVIDIA; `/sys/class/drm/.../mem_info_vram_total` para AMD
3. `moderngl.create_standalone_context()` — verifica OpenGL real, obtiene version string y renderer

`ConfigSesion` se adapta por VRAM:
- Sin GPU: 200k puntos, 1280×720, solo fractales CPU
- GPU ≥4GB: 500k puntos, 1920×1080
- GPU 1-4GB: 350k puntos, 1920×1080
- GPU integrada: 200k puntos, 1280×720

`CycleManager` recibe `sesion=` opcional, usa `self._n_atr/ifs/sim/jul` en lugar de constantes.

### Resultado en tu máquina
```
GPU : NVIDIA — NVIDIA GeForce RTX 5060 Ti
VRAM: 16311 MB → tier ≥4GB → 500k puntos, 1080p
OpenGL: no verificado (moderngl no instalado aún)
```

### Pendiente
- Instalar `moderngl` para que OpenGL se verifique y el reporte sea completo
- Implementar renderer moderngl para activar fractales GPU (mandelbrot, buddhabrot)

---

## 2026-03-26 — Conjuntos de Julia e simetría caleidoscópica

### Lo que se construyó

**`src/fractals/julia.py`** — Conjuntos de Julia por iteración inversa
- Técnica: backward IFS, `z → ±√(z-c)` con 2000 trayectorias paralelas
- 80 pasos de warmup + 100 pasos de acumulación → 200k puntos en 25-170ms
- 8 presets: conejo, dendrita, espiral, clasico, caballo, coliflor, circulo, espina
- Presets generativos desde audio: c_real/c_imag mapeados desde rms, bajos, agudos, centroide
- `interpolar_julia(p1, p2, t)` para micro-morph

**`src/fractals/caleidoscopio.py`** — Simetría diedral D_n post-proceso
- `aplicar_simetria(xs, ys, n_fold)`: dobla puntos al sector fundamental y replica 2n veces
- Órdenes disponibles: 3-8 (trioide, cuadroide, pentoide, hexoide, septoide, octoide)
- Tiempo: 90-230ms dependiendo del orden; se aplica encima de cualquier fractal base
- Nombres resultantes: `hexoide_atractor`, `pentoide_julia`, `trioide_ifs`, etc.

**`src/fractals/seed.py`** — Integración de nuevos tipos
- `semilla_a_julia(vector)`: generativo cuando centroide > 0.55 o varianza > 0.60
- `n_caleidoscopio_desde_audio(vector)`: orden de simetría mapeado del centroide
- `siguiente_fractal()` actualizado a 5 vías: atractor/ifs/simetrico/julia/caleidoscopio
- Probabilidades: atractor≈0.28, simetrico≈0.22, ifs≈0.18, julia≈0.15+agudos×0.08, caleidoscopio=resto
- Caleidoscopio retorna tupla `(tipo_base, params_base, n_fold)`

**`src/cycle/manager.py`** — Integración en el ciclo
- `_generar_fractal()` maneja 'julia' y 'caleidoscopio'
- `_params_micro_morph()` maneja `ParamsJulia` (delta×0.3, muy sensible a c) y caleidoscopio (micro-morph del tipo base)

### Resultado de pruebas
- Julia: std_x ∈ [0.62, 0.75] — nubes bien distribuidas, sin colapso con presets
- Caleidoscopio: std_x ∈ [0.50, 0.67] — simetría perfecta verificada
- Tiempos: Julia 25-170ms (en background), Caleidoscopio 90-730ms (incluye base)

### Nota sobre parámetros generativos
- De Jong con centroide alto y varianza alta puede colapsar (std=0.000)
- Causa: algunos valores de (a,b,c,d) generados por audio llevan a punto fijo
- Workaround futuro: validar std > 0.1 en background y reintentar si colapsa

---

## 2026-03-25 — POC v0.1 Implementado

### Lo que se construyó

POC completo del visualizador fractal reactivo al sonido del sistema.

**Stack:**
- Python 3 + pygame + numpy + sounddevice
- Audio: PipeWire loopback monitor (sin micrófono)
- Fractales: Clifford, De Jong, Bedhead (atractores) + Barnsley, Sierpinski, Árbol, Cristal, Dragón (IFS)
- Color: paletas coseno procedurales
- Transición: morphing de coordenadas con ease quíntico

**Decisiones de diseño:**
- EMA lento (α=0.01-0.03) para que el fractal sienta el mood, no los beats
- Generación del siguiente fractal en hilo background (no bloquea el render)
- Interpolación de coordenadas entre fractales (más barato que recalcular)
- Semilla determinística: mismo audio = mismo fractal

---

## Errores resueltos

### 2026-03-25 — pygame no compila en Python 3.14

**Síntoma:** `pip install pygame` falla buscando SDL2-devel y freetype2 en el sistema.

**Causa raíz:** Python 3.14 es demasiado nuevo — pygame no tiene wheel precompilado para esa versión y el build desde fuente requiere libs del sistema (SDL2-devel, freetype-devel) que no están instaladas.

**Solución:** Usar `pygame-ce` (Community Edition) en lugar de `pygame`. Es drop-in compatible (el import sigue siendo `import pygame`), tiene wheels precompilados para Python 3.14, y está más activamente mantenido.

**Cambios:** `requirements.txt` → `pygame-ce>=2.5.0`. `run.sh` → mapeo `pygame-ce` → import `pygame`.

**Prevención futura:** En Python >= 3.13 siempre preferir `pygame-ce`. No intentar instalar `pygame` (sin sufijo).

### 2026-03-26 — Monitor de audio no detectado en PipeWire (Bazzite)

**Síntoma:** Al iniciar la app, `loopback.py` reportaba "No se encontró dispositivo monitor" y el visualizador corría con features neutras (sin reacción al audio).

**Causa raíz:** `sounddevice` usa el backend ALSA y enumera dispositivos vía portaudio. En PipeWire, el monitor del sistema no se expone como un device ALSA con "monitor" en el nombre — solo existe como source de PulseAudio (`alsa_output.*.monitor`) visible via `pactl list sources`.

**Solución:** Fallback en dos pasos:
1. `_encontrar_monitor_via_pactl()` — ejecuta `pactl list sources short` para encontrar el nombre del monitor source (preferencia: analógico RUNNING sobre HDMI).
2. Setea `PIPEWIRE_NODE=<nombre_monitor>` en el entorno antes de abrir el stream — esto hace que el ALSA plugin de PipeWire enrute el device `default`/`pipewire` al monitor correcto.
3. Devuelve el índice del device `pipewire` o `default` de sounddevice.

También se ajustó `SAMPLE_RATE = 48000` (PipeWire default) y `CHANNELS = 2` (el monitor es 2ch, el callback ya mezcla a mono).

**Verificado:** Stream activo con RMS real (~0.03), no silencio.

**Prevención futura:** En sistemas PipeWire sin PulseAudio clásico, el monitor source no tiene "monitor" en el nombre ALSA — siempre usar el fallback pactl.

### 2026-03-26 — Selector de fuente de audio

**Motivación:** Distintos usuarios usan distintas salidas (bocinas analógicas, barra de sonido, HDMI, Bluetooth). La auto-detección siempre tomaba el primer monitor disponible.

**Solución:** Nuevo módulo `src/audio/device_selector.py`:
- `listar_fuentes()` — combina pactl (monitors PipeWire) + sounddevice (entradas físicas)
- `seleccionar()` — selector interactivo en terminal al primer arranque
- `cargar_config()`/`guardar_config()` — persiste elección en `config.json`

Flujo: primer arranque muestra el selector → guarda en `config.json` → arranques siguientes usan config directamente. `./run.sh --reset` fuerza re-selección.

`loopback.py` recibió `resolver_device_id(device_id)` que maneja tres formatos:
  - `alsa_output.*.monitor` → setea PIPEWIRE_NODE, usa device 'pipewire'
  - `alsa:N` → índice directo (entradas físicas)
  - `None` → auto-detect (comportamiento anterior)

## Pendientes de prueba

### Template de entrada:
```
## YYYY-MM-DD — [Nombre del error]

**Síntoma:**

**Causa raíz:**

**Solución:**

**Prevención futura:**
```

---

## Lecciones aprendidas

- Los atractores de Clifford son los más musicales: 4 parámetros → rango enorme de formas
- EMA con α muy bajo (0.01) puede hacer que el fractal no responda si el audio es demasiado constante — considerar ventana mínima de variación
- surfarray de pygame es ~100x más rápido que set_at() para dibujar nubes de puntos
- La normalización por percentiles (p1/p99 en lugar de min/max) es crítica para robustez con outliers en los atractores
