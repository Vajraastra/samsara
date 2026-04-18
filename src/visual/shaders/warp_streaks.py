"""
shaders/warp_streaks.py — Viaje estelar relajante (estilo warp).

350 estrellas distribuidas uniformemente en un disco se proyectan en
perspectiva: a medida que su profundidad Z disminuye (se acercan) se
desplazan hacia los bordes de la pantalla dejando un trail radial.

La velocidad de avance es CONSTANTE y siempre lenta — el audio no
acelera el viaje, solo modifica:
  - RMS        → brillo de los trails
  - centroide  → tinte de color (estrellas cálidas vs frías)
  - bajos      → pulso de la nebulosa de fondo
  - geo_drift  → deriva suavísima del punto de fuga (como flotar)

Cada activación elige velocidad (todas lentas) y longitud de trail
(desde puntitos hasta rayas de hiperespacio).
"""

import math
import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class WarpStreaksShader(ShaderBase):

    NOMBRE          = 'warp_streaks'
    PALETA_SUGERIDA = 'nebulosa'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_vel;      // velocidad de avance (lenta, constante)
uniform float u_trail_k;  // delta-Z del trail → longitud de las rayas
uniform vec2  u_drift;    // desviación del punto de fuga (geo_drift suave)

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """

#define N_STARS 350

float hash1(float n) {
    return fract(sin(n * 127.1) * 43758.5453);
}

// Distancia de punto p al segmento [a, b]
float seg_dist(vec2 p, vec2 a, vec2 b) {
    vec2 ab = b - a;
    float len2 = dot(ab, ab);
    if (len2 < 1e-10) return length(p - a);
    float t = clamp(dot(p - a, ab) / len2, 0.0, 1.0);
    return length(p - (a + ab * t));
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    // Nebulosa de fondo: resplandor difuso desde el punto de fuga
    float bg_r = length(uv - u_drift);
    vec3 col = paleta(mod(u_pal_offset + 0.5, 1.0))
               * exp(-bg_r * 2.0) * 0.09 * (1.0 + u_bajos * 0.9);

    for (int i = 0; i < N_STARS; i++) {
        float fi = float(i);

        // Posición fija de la estrella en su "carril" 3D.
        // sqrt() → distribución uniforme de área (densidad constante en el disco).
        float angle  = hash1(fi * 1.23) * 2.0 * PI;
        float r_base = sqrt(hash1(fi * 2.34)) * 1.35;
        float sx     = cos(angle) * r_base;
        float sy     = sin(angle) * r_base;

        // Profundidad Z: 1=lejos, 0=cerca. Cicla continuamente.
        // El offset de fase distribuye las estrellas a lo largo del tiempo
        // para evitar que todas "nazcan" a la vez.
        float z_phase = hash1(fi * 3.87);
        float z = 1.0 - fract(u_time * u_vel * 0.13 + z_phase);
        z = max(z, 0.008);

        // Proyección perspectiva desde el punto de fuga
        vec2 pos_now = u_drift + vec2(sx, sy) / z;

        // Extremo posterior del trail: misma estrella, ligeramente más lejos
        float z_trail = min(z + u_trail_k, 0.97);
        vec2 pos_trail = u_drift + vec2(sx, sy) / z_trail;

        // Optimización: ignorar si ambos extremos están fuera de pantalla
        if (length(pos_now) > 3.5 && length(pos_trail) > 3.5) continue;

        // Brillo: máximo cuando la estrella está cerca (z pequeño)
        float closeness = pow(1.0 - z, 2.5);
        // Fade-in gradual al aparecer desde la distancia
        float fade_in = smoothstep(1.0, 0.70, z);
        float bright  = closeness * fade_in * (0.75 + u_rms * 0.65);

        // Grosor del trail: fino cuando lejos, más visible cuando cerca
        float width = mix(0.0022, 0.009, closeness);

        // El ángulo de la estrella cubre todo el espectro de la paleta
        float col_t = mod(angle / (2.0 * PI)
                        + u_pal_offset
                        + u_centroide * 0.25, 1.0);

        // Distancia del pixel al trail y glow resultante
        float d    = seg_dist(uv, pos_trail, pos_now);
        float glow = exp(-d / width) * bright;

        col += paleta(col_t) * glow;
    }

    // Viñeta muy sutil: oscurece ligeramente las esquinas para enmarcar el viaje
    float vig = 1.0 - length(uv) * 0.12;
    col *= max(vig, 0.55);

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._vel      = 0.32
        self._trail_k  = 0.10
        self._drift_x  = 0.0
        self._drift_y  = 0.0

    def on_activar(self):
        # Todas las velocidades son lentas — la experiencia apunta a la relajación
        self._vel     = random.choice([0.20, 0.28, 0.36, 0.44])
        # Trail corto (puntos) a largo (rayas de hiperespacio)
        self._trail_k = random.choice([0.06, 0.10, 0.16, 0.22])
        # Resetear deriva al activar para empezar siempre centrado
        self._drift_x = 0.0
        self._drift_y = 0.0

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        geo = ent_out.geo_drift if ent_out else 0.0
        # Deriva muy suave del punto de fuga — como flotar en el espacio
        # geo_drift añade una leve curvatura al trayecto
        self._drift_x += math.sin(self._t * 0.11 + geo * 1.5) * 0.0035 * dt * 60
        self._drift_y += math.cos(self._t * 0.083)             * 0.0025 * dt * 60
        # Acotar la deriva para que la vista no abandone el centro de pantalla
        self._drift_x = max(-0.20, min(0.20, self._drift_x))
        self._drift_y = max(-0.13, min(0.13, self._drift_y))

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_vel',     self._vel)
        _set(prog, 'u_trail_k', self._trail_k)
        _set(prog, 'u_drift',   (self._drift_x, self._drift_y))
