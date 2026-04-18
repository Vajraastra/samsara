"""
shaders/rain_surface.py — Gotas de lluvia cayendo en superficie reflectante.

Implementación del Approach A (IQ-style): el plano se divide en una cuadrícula
de celdas. Cada celda tiene una gota con timing aleatorio reproducible:

  1. La gota cae: aparece como un círculo de impacto
  2. Se expande: anillo radial que crece hacia afuera
  3. Oscila: ondas concéntricas decayendo (ripples)
  4. Desaparece: fade exponencial

Los ripples perturban la normal de la superficie, que actúa como espejo.
La refracción cambia el ángulo de muestreo de la paleta → ilusión de agua.

Se usan dos capas superpuestas:
  - Capa gruesa: gotas grandes, lenta
  - Capa fina:   llovizna, más rápida

Cada activación elige densidad de gotas (intensidad de lluvia) y
reflectividad de la superficie.
"""

import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class RainSurfaceShader(ShaderBase):

    NOMBRE          = 'rain_surface'
    PALETA_SUGERIDA = 'nebulosa'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_cell_scale;    // densidad de gotas (lluvia ligera a intensa)
uniform float u_vel_gota;      // velocidad del ciclo de vida de cada gota

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
// Hash reproducible por celda — misma celda → misma gota siempre
vec2 hash2(vec2 p) {
    p = vec2(dot(p, vec2(127.1, 311.7)),
             dot(p, vec2(269.5, 183.3)));
    return fract(sin(p) * 43758.5453);
}

// Contribución de color de una gota — fondo negro, cada gota emite su luz.
// Retorna vec3(color) directamente en vez de perturbación de normal.
vec3 gota_color(vec2 uv_local, vec2 cell_id, float time) {
    vec2 h = hash2(cell_id);

    float period = 2.5 + h.y * 2.5;
    float t      = mod(time + h.x * period, period);
    float age    = t / period;

    float r      = length(uv_local);
    float ring_r = age * 0.46;
    float fade   = exp(-age * 3.5);

    float rim    = smoothstep(0.05, 0.0, abs(r - ring_r)) * fade;
    float ripple = sin((r - ring_r * 0.65) * 28.0 - time * 2.5)
                 * exp(-r * 5.5) * fade * 0.35;

    float w = max(0.0, rim + ripple);

    // Color único e inmutable por celda — deriva muy lentamente con el tiempo
    float col_t = mod(h.x * 7.31 + h.y * 3.73 + u_pal_offset + time * 0.006, 1.0);
    return paleta(col_t) * w;
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    float t_anim = u_time * u_vel_gota;

    // Fondo negro — las gotas son la única fuente de luz
    vec3 col = vec3(0.0);

    // --- Capa 1: gotas principales ---
    vec2 uv1 = uv * u_cell_scale;
    vec2 i1  = floor(uv1);
    vec2 f1  = fract(uv1) - 0.5;

    for (int x = -1; x <= 1; x++) {
        for (int y = -1; y <= 1; y++) {
            vec2 n = vec2(float(x), float(y));
            col += gota_color(f1 - n, i1 + n, t_anim) * 3.2;
        }
    }

    // --- Capa 2: llovizna fina ---
    vec2 uv2 = uv * u_cell_scale * 2.8 + vec2(31.7, 47.3);
    vec2 i2  = floor(uv2);
    vec2 f2  = fract(uv2) - 0.5;

    for (int x = -1; x <= 1; x++) {
        for (int y = -1; y <= 1; y++) {
            vec2 n = vec2(float(x), float(y));
            col += gota_color(f2 - n, i2 + n, t_anim * 1.35) * 1.6;
        }
    }

    // Los bajos aumentan el brillo momentáneamente (como trueno iluminando la lluvia)
    col *= 0.85 + u_rms * 0.45 + u_bajos * 0.35;

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._cell_scale      = 6.0
        self._vel_gota        = 0.9
        self._vel_gota_base   = 0.9   # referencia fija para el smoothing — evita drift
        self._reflectividad   = 0.7

    def on_activar(self):
        # Intensidad de lluvia: desde llovizna (4) hasta tormenta (11)
        self._cell_scale    = random.choice([4.0, 5.5, 7.5, 11.0])
        # Reflectividad: desde agua tranquila (0.5) hasta espejo perturbado (0.9)
        self._reflectividad = random.uniform(0.45, 0.90)
        # Velocidad base del ciclo de gotas: se guarda como referencia fija
        self._vel_gota_base = random.uniform(0.7, 1.2)
        self._vel_gota      = self._vel_gota_base

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        # Usar _vel_gota_base como referencia: cuando los bajos bajan,
        # vel_target vuelve a la base y la velocidad regresa suavemente.
        geo = ent_out.geo_drift if ent_out else 0.0
        vel_target = self._vel_gota_base * (1.0 + features.energia_bajos * 0.25 + abs(geo) * 0.10)
        self._vel_gota += (vel_target - self._vel_gota) * 0.008 * dt * 60
        self._vel_gota  = max(0.5, min(2.5, self._vel_gota))

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_cell_scale',    self._cell_scale)
        _set(prog, 'u_vel_gota',      self._vel_gota)
        _set(prog, 'u_reflectividad', self._reflectividad)
