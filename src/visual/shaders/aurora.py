"""
shaders/aurora.py — Aurora boreal procedural.

3-4 cortinas de luz vertical animadas con FBM (fractal brownian motion)
que imitan la aurora boreal: ondulaciones horizontales lentas, rayos
que suben desde el horizonte, gradiente de color vertical.

Cada cortina tiene:
  - Altura base (posición vertical)
  - Velocidad de ondulación horizontal (todas lentas)
  - Ancho y opacidad únicos

La paleta controla la gama de colores; el sistema de mood elige
paletas que naturalmente producen verdes, azules y púrpuras.

Audio:
  RMS        → brillo general de las cortinas
  bajos      → flash breve (como un trueno iluminando la aurora)
  centroide  → desplazamiento vertical suave (la aurora "sube" con los agudos)
  geo_drift  → velocidad de ondulación horizontal
"""

import math
import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class AuroraShader(ShaderBase):

    NOMBRE          = 'aurora'
    PALETA_SUGERIDA = 'aurora'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_wave_freq;   // frecuencia horizontal de la ondulación
uniform float u_wave_amp;    // amplitud de la ondulación vertical
uniform float u_brightness;  // multiplicador de brillo base
uniform float u_y_shift;     // desplazamiento vertical de toda la aurora

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """

// FBM estándar con ruido de valor bilinear
float hash21(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);    // interpolación suave
    return mix(
        mix(hash21(i + vec2(0,0)), hash21(i + vec2(1,0)), u.x),
        mix(hash21(i + vec2(0,1)), hash21(i + vec2(1,1)), u.x),
        u.y) * 2.0 - 1.0;
}

float fbm(vec2 p) {
    float v = 0.0, a = 0.5;
    for (int i = 0; i < 5; i++) {
        v += a * vnoise(p);
        p  = p * 2.13 + vec2(3.71, 1.39);  // offsets distintos en cada octava
        a *= 0.50;
    }
    return v;
}

// Contribución de una sola cortina de aurora
// band_y  : altura central de la cortina
// hue_off : offset de color relativo a la paleta
// width   : qué tan ancha es la cortina
// opacity : intensidad de esta cortina
vec3 curtain(vec2 uv, float band_y, float hue_off, float width, float opacity) {
    // El FBM ondula horizontalmente la posición vertical de la cortina
    float waver = fbm(vec2(uv.x * u_wave_freq,
                           u_time * 0.06 + hue_off * 2.71)) * u_wave_amp;

    float dy = uv.y - (band_y + u_y_shift + waver);

    // Forma de la cortina: más brillante en el centro y la parte inferior,
    // cae suavemente hacia arriba (los rayos suben) y más rápido hacia abajo
    float shape = exp(-max(0.0,  dy) * (3.0 / width))   // caída hacia arriba (rayos)
                * exp(-max(0.0, -dy) * (7.0 / width));   // caída hacia abajo (horizonte)

    // Modulación de rayos: líneas verticales finas que danzan
    float ray_x = fbm(vec2(uv.x * u_wave_freq * 2.5 + hue_off,
                           u_time * 0.04)) * 0.45 + 0.55;
    shape *= ray_x;

    // Color: varia verticalmente dentro de la cortina (verde abajo → púrpura arriba)
    float height_t = clamp((-dy / width) * 0.5 + 0.5, 0.0, 1.0);
    float col_t = mod(u_pal_offset + hue_off + height_t * 0.28
                    + u_centroide * 0.12, 1.0);

    return paleta(col_t) * shape * opacity * (0.6 + u_rms * 0.4);
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    vec3 col = vec3(0.0);

    // Gradiente de fondo: cielo nocturno muy oscuro
    float sky = exp(-(uv.y + 1.0) * 0.8);
    col += paleta(mod(u_pal_offset + 0.55, 1.0)) * sky * 0.04;

    // --- Cortinas principales ---
    // Cada curtain() llama a fbm() que tiene 5 octavas → suave y orgánico

    // Cortina 1: principal, ancha, en el tercio superior
    col += curtain(uv,  0.15, 0.00, 0.55, u_brightness * 0.90);

    // Cortina 2: media, más estrecha, ligeramente más baja
    col += curtain(uv, -0.08, 0.33, 0.38, u_brightness * 0.70);

    // Cortina 3: sutil, horizonte bajo, color complementario
    col += curtain(uv, -0.30, 0.62, 0.28, u_brightness * 0.45);

    // Cortina 4 (opcional): muy alta y tenue, solo visible con audio fuerte
    col += curtain(uv,  0.45, 0.17, 0.30, u_brightness * 0.30 * u_rms);

    // Flash de trueno: iluminación instantánea con los bajos
    col *= 1.0 + u_bajos * 0.45;

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._wave_freq  = 1.8
        self._wave_amp   = 0.32
        self._brightness = 1.0
        self._y_shift    = 0.0

    def on_activar(self):
        # Frecuencia de ondulación: suave a ligeramente turbulenta
        self._wave_freq  = random.choice([1.2, 1.8, 2.5, 3.2])
        # Amplitud: ondulación sutil a dramática
        self._wave_amp   = random.choice([0.22, 0.32, 0.44])
        # Brillo base
        self._brightness = random.uniform(0.75, 1.15)
        self._y_shift    = 0.0

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        # El centroide desplaza suavemente la aurora hacia arriba (agudos = más alta)
        target_y = (features.centroide - 0.5) * 0.20
        self._y_shift += (target_y - self._y_shift) * 0.005 * dt * 60

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_wave_freq',  self._wave_freq)
        _set(prog, 'u_wave_amp',   self._wave_amp)
        _set(prog, 'u_brightness', self._brightness)
        _set(prog, 'u_y_shift',    self._y_shift)
