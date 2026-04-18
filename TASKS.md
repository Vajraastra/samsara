# TASKS — Samsara POC

## Estado actual: v0.6 — Shaders relajantes (reemplazo 3D cavernosos)

---

## ✅ Completado

- [x] Estructura modular del proyecto
- [x] `audio/loopback.py` — captura PipeWire monitor (audio del sistema)
- [x] `audio/analyzer.py` — 5 features suavizadas con EMA lento
- [x] `fractals/attractors.py` — Clifford (10), De Jong (5), Bedhead (4), Gumowski-Mira (4) = 23 presets
- [x] `fractals/simetricos.py` — Atractores simétricos de orden n (3-7): 8 presets, nuevo tipo
- [x] `fractals/ifs.py` — 11 presets: Barnsley, Sierpinski, árbol, cristal, dragón, Levy C, Culcita, Galaxia, Pentágono, Tapiz, Espiral doble
- [x] `fractals/seed.py` — selección 5-vías (atractor/ifs/simetrico/julia/caleidoscopio) modulada por audio
- [x] `core/capacidades.py` — detección de GPU vía sysfs + nvidia-smi + moderngl; ConfigSesion adaptativa
- [x] `fractals/julia.py` — Conjuntos de Julia por iteración inversa, 8 presets
- [x] `fractals/caleidoscopio.py` — Simetría diedral D_n (órdenes 3-8) como post-proceso
- [x] `visual/color.py` — paletas coseno + GestorColor con respiración
- [x] `visual/renderer.py` — pygame con surfarray, fade trail, cámara suave
- [x] `visual/transition.py` — morphing de coordenadas con ease quíntico
- [x] `cycle/manager.py` — ciclos automáticos, generación en background
- [x] `src/main.py` — loop principal con controles de teclado
- [x] `run.sh` — script de lanzamiento con venv auto
- [x] `requirements.txt`

---

## 🔜 Pendiente (siguiente iteración)

### Prioridad alta
- [x] Remover shaders 3D cavernosos con problemas (mandelbox, menger, mandelbulb, apollonian)
- [x] `visual/shaders/warp_streaks.py` — viaje estelar relajante, velocidad constante
- [x] `visual/shaders/geo_bloom.py` — formas geométricas aleatorias creciendo del centro
- [x] `visual/shaders/plasma.py` — plasma clásico orgánico (demoscene)
- [x] `visual/shaders/aurora.py` — aurora boreal procedural con FBM
- [x] `visual/shaders/lissajous.py` — figuras de Lissajous / Spirograph animadas
- [x] `visual/shaders/mandala.py` — mandala geométrico rotante N-fold
- [ ] Probar los 6 shaders nuevos en vivo — validar visualmente

### Prioridad media
- [ ] Mandelbrot / Buddhabrot con moderngl (shader de escape time)
- [ ] Agregar validación std > 0.1 en background para detectar colapsos generativos
- [ ] Implementar modo sin audio (fractales en ciclo autónomo)
- [ ] Añadir control de velocidad de ciclo desde teclado (+ / -)

### Prioridad baja
- [ ] Numba JIT para generación CPU más rápida de atractores
- [ ] Config file (TOML) para parámetros ajustables sin tocar código
- [ ] Sistema de presets guardables con teclas 1-9
- [ ] Soporte de múltiples monitores

---

## Notas de arquitectura

**Filosofía de diseño:**
El sonido influye al fractal como una ola, no como un analizador.
Features con ventanas largas (5-10 seg) → el fractal siente el mood,
no los beats individuales.

**Ciclo de vida de un fractal:**
```
Generación (background) → Transición (25 seg) → Estable (3-5 min) → repite
```

**Semilla de audio:**
El mismo fragmento de música siempre genera el mismo fractal.
La semilla se toma como snapshot en el momento del cambio.
