"""
shaders/voronoi.py — Campo de células Voronoi cristalinas reactivo al audio.

Divide el plano en células Voronoi: cada píxel pertenece a la semilla más
cercana. Los bordes entre células brillan como cristal. Las semillas se
animan con ondas sinusoidales — al ritmo de la música las fronteras pulsan
y se reorganizan.

Cada activación elige una escala de célula distinta:
  escala pequeña (3.0) → pocas células grandes, forma hexagonal orgánica
  escala media   (5.0) → densidad media, estructura variada
  escala grande  (8.0) → muchas células pequeñas, textura cristalina fina

La velocidad de animación de las semillas también varía — desde movimiento
lento y contemplativo hasta danza frenética.
"""

import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class VoronoiShader(ShaderBase):

    NOMBRE          = 'voronoi'
    PALETA_SUGERIDA = 'cosmic'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_cell_scale;   // densidad de células
uniform float u_vel_seed;     // velocidad de animación de semillas

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
// Hash pseudo-aleatorio reproducible por celda
vec2 hash2(vec2 p) {
    p = vec2(dot(p, vec2(127.1, 311.7)),
             dot(p, vec2(269.5, 183.3)));
    return fract(sin(p) * 43758.5453);
}

// Voronoi: retorna (dist_minima, dist_borde, id_celda)
// dist_borde = d2 - d1: 0 en los bordes, >0 en el interior
vec3 voronoi(vec2 uv, float speed) {
    vec2 i = floor(uv);
    vec2 f = fract(uv);

    float d1 = 1e10, d2 = 1e10;
    float cell_id = 0.0;

    for (int x = -2; x <= 2; x++) {
        for (int y = -2; y <= 2; y++) {
            vec2 n   = vec2(float(x), float(y));
            vec2 g   = hash2(i + n);
            // Animar semillas con ondas sinusoidales de frecuencias irracionales
            vec2 pos = n + g + 0.45 * sin(g * 6.2831 + speed);
            float d  = length(pos - f);

            if (d < d1) {
                d2      = d1;
                d1      = d;
                cell_id = g.x + g.y * 57.0;
            } else if (d < d2) {
                d2 = d;
            }
        }
    }
    return vec3(d1, d2 - d1, cell_id);
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    // Deriva suave del campo de visión con el tiempo
    vec2 uv_s = uv * u_cell_scale + vec2(u_time * 0.04, u_time * 0.03);

    float speed = u_time * u_vel_seed * (1.0 + u_rms * 0.5);
    vec3 vor    = voronoi(uv_s, speed);

    float d1     = vor.x;   // distancia al centro de célula
    float edge   = vor.y;   // 0 en bordes, >0 interior
    float cid    = vor.z;   // identificador de célula

    // Color de la célula: id único → posición distinta en la paleta
    float cell_t = fract(cid * 0.01731 + u_pal_offset + u_centroide * 0.30
                         + u_time * 0.008);

    // Interior de célula: degradado suave desde el centro hacia el borde
    float inner_t = mod(cell_t + d1 * 0.55 + u_time * 0.015, 1.0);
    vec3 col_cell = paleta(inner_t);

    // Bordes: brillo intenso donde d2 ≈ d1 (frontera entre células)
    float edge_w   = 1.0 - smoothstep(0.0, 0.04 + u_rms * 0.025, edge);
    float edge_t   = mod(cell_t + 0.40, 1.0);
    float edge_amp = 2.5 + u_bajos * 2.5;
    vec3 col_edge  = paleta(edge_t) * edge_amp;

    // Combinar interior y borde
    vec3 col = mix(col_cell, col_edge, edge_w);

    // Brillo reactivo al audio
    col *= 0.55 + u_rms * 0.80;

    // Pulso de bajos: destello en celdas con centro cerca
    col += paleta(mod(cell_t + 0.5, 1.0))
         * u_bajos * 0.25 * max(0.0, 1.0 - d1 * 2.5);

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._cell_scale = 5.0
        self._vel_seed   = 0.8

    def on_activar(self):
        self._cell_scale = random.choice([3.0, 4.5, 6.0, 8.5])
        self._vel_seed   = random.choice([0.4, 0.8, 1.3, 1.8])

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_cell_scale', self._cell_scale)
        _set(prog, 'u_vel_seed',   self._vel_seed)
