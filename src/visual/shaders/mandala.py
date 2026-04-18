"""
shaders/mandala.py — Mandala geométrico rotante.

Simetría rotacional N-fold (6-12 brazos) con simetría especular
dentro de cada sector. Los anillos concéntricos rotan: los exteriores
en una dirección, los interiores en la opuesta — efecto hipnótico clásico.

Capas de patrón:
  1. Anillos concéntricos (base)
  2. Subdivisiones angulares por sector (pétalos/rayos)
  3. Patrón de detalle en la zona interior
  4. Resplandor central pulsante

Audio:
  RMS        → brillo general
  bajos      → pulso radial (como un latido en el centro)
  centroide  → desplazamiento del color en la paleta
  varianza   → complejidad del patrón interno (+ varianza = más detalle)
  geo_drift  → perturbación de la velocidad de rotación
"""

import math
import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class MandalaShader(ShaderBase):

    NOMBRE          = 'mandala'
    PALETA_SUGERIDA = 'bosque'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_n_sym;       // número de brazos de simetría (6-12, como float)
uniform float u_outer_rot;   // velocidad de rotación de los anillos exteriores
uniform float u_inner_rot;   // velocidad de rotación de los anillos interiores
uniform float u_ring_freq;   // frecuencia de los anillos concéntricos
uniform float u_detail;      // multiplicador de complejidad interna

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    float r = length(uv);
    float a = atan(uv.y, uv.x);

    float sym_a = 2.0 * PI / u_n_sym;

    // --- Simetría exterior (anillos exteriores giran hacia la derecha) ---
    float a_out  = mod(a + u_time * u_outer_rot, sym_a);
    // Simetría especular dentro del sector (efecto mandala)
    if (a_out > sym_a * 0.5) a_out = sym_a - a_out;

    // --- Simetría interior (anillos interiores giran en sentido opuesto) ---
    float a_in   = mod(a - u_time * u_inner_rot + PI, sym_a);
    if (a_in > sym_a * 0.5) a_in = sym_a - a_in;

    // --- Patrón compuesto ---
    float v = 0.0;

    // Capa 1: anillos concéntricos suaves
    v += sin(r * u_ring_freq - u_time * 0.35) * 0.40;

    // Capa 2: subdivisiones angulares exteriores (pétalos)
    v += sin(a_out * u_n_sym * 2.0 + u_time * 0.28) * 0.32;

    // Capa 3: anillos interiores más finos (zona central)
    v += sin(r * u_ring_freq * 1.73 + u_time * 0.50) * 0.20
       * smoothstep(0.6, 0.2, r);  // solo visible cerca del centro

    // Capa 4: detalle interior — subdivisiones más finas
    float detail_w = u_detail * (0.4 + u_varianza * 0.6);
    v += sin(a_in * u_n_sym * 3.0 - u_time * 0.42) * 0.18 * detail_w;

    // Gradiente radial suave: el centro es más brillante
    float radial_fade = 1.0 - smoothstep(0.0, 1.2, r);

    // --- Color ---
    float t_col = mod(v * 0.45 + 0.5
                    + r * 0.06
                    + u_pal_offset
                    + u_centroide * 0.20, 1.0);
    vec3 col = paleta(t_col) * (0.65 + u_rms * 0.50) * (0.4 + radial_fade * 0.6);

    // Pulso de bajo: los anillos "laten" hacia afuera desde el centro
    float ring_lat = sin(r * u_ring_freq * 0.5 - u_time * 1.5);
    col += paleta(mod(t_col + 0.5, 1.0))
         * max(0.0, ring_lat) * u_bajos * 0.35
         * exp(-r * 1.5);

    // Resplandor central
    col += paleta(mod(u_pal_offset + 0.25, 1.0))
         * exp(-r * 6.0) * 0.55 * (0.5 + u_rms * 0.5);

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._n_sym      = 8.0
        self._outer_rot  = 0.12
        self._inner_rot  = 0.09
        self._ring_freq  = 14.0
        self._detail     = 1.0

    def on_activar(self):
        # Número de brazos: par e impar para variedad visual
        self._n_sym     = float(random.choice([6, 7, 8, 9, 10, 12]))
        # Velocidad de rotación: lenta para que el ojo pueda seguirla
        base_rot = random.choice([0.07, 0.10, 0.14, 0.18])
        self._outer_rot = base_rot
        # Interior rota opuesto, a velocidad ligeramente distinta → nunca se sincroniza
        self._inner_rot = base_rot * random.choice([0.70, 0.85, 1.15, 1.30])
        # Densidad de anillos: espaciados (zen) a densos (cristal)
        self._ring_freq = random.choice([10.0, 14.0, 18.0, 22.0])
        # Complejidad interna
        self._detail    = random.choice([0.6, 1.0, 1.4])

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        geo = ent_out.geo_drift if ent_out else 0.0
        # geo_drift perturba suavemente la velocidad de rotación
        # → el mandala "respira" con la entropía del silencio
        self._outer_rot_live = self._outer_rot * (1.0 + geo * 0.15)
        self._inner_rot_live = self._inner_rot * (1.0 - geo * 0.12)

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_n_sym',     self._n_sym)
        _set(prog, 'u_outer_rot', getattr(self, '_outer_rot_live', self._outer_rot))
        _set(prog, 'u_inner_rot', getattr(self, '_inner_rot_live', self._inner_rot))
        _set(prog, 'u_ring_freq', self._ring_freq)
        _set(prog, 'u_detail',    self._detail)
