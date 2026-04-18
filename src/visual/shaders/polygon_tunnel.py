"""
shaders/polygon_tunnel.py — Túnel con sección transversal poligonal.

Variante del túnel clásico donde la sección del tubo es un polígono
regular de n lados en vez de un círculo:

  n=3 → triángulo equilátero — bordes pronunciados, esquinas afiladas
  n=4 → cuadrado — corredores ortogonales, ángulos perfectos
  n=5 → pentágono — asimetría sutil, spirales complejas
  n=6 → hexágono — panal, simetría perfecta con paredes planas
  n=7 → heptágono — quasicristalino, nunca cierra perfectamente

Cada activación elige n al azar. Los bordes del polígono brillan con
color complementario, creando líneas de neón que corren hacia el
infinito. La simetría del polígono se propaga en los patrones de la pared.
"""

import math
import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class PolygonTunnelShader(ShaderBase):

    NOMBRE          = 'polygon_tunnel'
    PALETA_SUGERIDA = 'neon'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform int   u_n_sides;   // lados del polígono: 3-7
uniform float u_vel;
uniform float u_freq_u;
uniform float u_freq_v;
uniform float u_twist;

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
// Radio del polígono regular de n lados en la dirección del ángulo a.
// Normalizado para que el radio inscrito (inradius) sea 1.
float poly_radius(float a, int n) {
    float sector  = 2.0 * PI / float(n);
    float a_mod   = mod(a, sector) - sector * 0.5;
    float inradius = cos(PI / float(n));
    return inradius / max(cos(a_mod), 0.001);
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    float a = atan(uv.y, uv.x);
    float r = length(uv);

    // Radio del polígono en esta dirección angular
    float pr = poly_radius(a, u_n_sides) * 0.85;

    // Coordenada de profundidad: pr/r → ∞ en el centro (fondo del túnel)
    float t_v = pr / max(r, 0.005) * 0.28 + u_time * u_vel;

    // Coordenada angular con simetría del polígono (n períodos por vuelta)
    float t_u = a / (2.0 * PI) * float(u_n_sides)
                + u_twist * log(max(pr / max(r, 0.001), 0.001)) * 0.08;

    // Patrón en las paredes con simetría n
    float p1 = sin(t_u * u_freq_u + u_time * 0.75)
             * cos(t_v * u_freq_v + u_time * 0.30);
    float p2 = sin(t_u * u_freq_u * 1.41 - u_time * 0.50)
             * sin(t_v * u_freq_v * 1.27 + u_time * 0.42);
    float p3 = cos(t_u * u_freq_u * 0.71 + t_v * 0.28 + u_time * 0.22);

    float varianza_w = 0.30 + u_varianza * 0.70;
    float patron = p1 * 0.50 + p2 * 0.30 * varianza_w + p3 * 0.20;

    // Brillo en los bordes del polígono (ángulos múltiplos de 2π/n)
    float sector    = 2.0 * PI / float(u_n_sides);
    float a_mod     = mod(a + sector * 0.5, sector);
    float edge_norm = 2.0 * abs(a_mod / sector - 0.5);  // 0 en borde, 1 en centro
    float edge_glow = pow(max(0.0, 1.0 - edge_norm), 6.0)
                    * clamp(r / max(pr, 0.001), 0.0, 1.0);

    // Color base
    float t_col = mod(abs(patron) + t_v * 0.04 + u_centroide * 0.25 + u_pal_offset, 1.0);
    vec3 col = paleta(t_col);

    // Líneas de borde: neón del color complementario
    col += paleta(mod(t_col + 0.45, 1.0)) * edge_glow * (2.5 + u_bajos * 2.0);

    col *= 0.80 + u_rms * 0.65;

    // Ocultar singularidad central
    col *= smoothstep(0.0, 0.06, r);

    // Flash de bajos en las paredes cercanas
    float wall_prox = max(0.0, 1.0 - r / max(pr, 0.001));
    col += paleta(mod(t_col + 0.25, 1.0)) * u_bajos * 0.28 * wall_prox;

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._n_sides = 6
        self._vel     = 0.65
        self._freq_u  = 7.0
        self._freq_v  = 5.5
        self._twist   = 0.40

    def on_activar(self):
        self._n_sides = random.choice([3, 4, 5, 6, 7])
        # Frecuencias ligeramente distintas en cada activación
        self._freq_u = random.uniform(5.0, 12.0)
        self._freq_v = random.uniform(3.5, 9.0)

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        geo = ent_out.geo_drift if ent_out else 0.0

        vel_target = 0.60 + features.energia_bajos * 0.22 + geo * 0.07
        self._vel += (vel_target - self._vel) * 0.025 * dt * 60
        self._vel  = max(0.50, self._vel)

        self._twist += geo * 0.004 * dt * 60
        self._twist  = max(-2.5, min(2.5, self._twist))

        self._freq_u += math.sin(self._t * 0.06 + geo) * 0.003 * dt * 60
        self._freq_v += math.cos(self._t * 0.05 + geo * 0.7) * 0.0025 * dt * 60
        self._freq_u  = max(4.0, min(14.0, self._freq_u))
        self._freq_v  = max(3.0, min(11.0, self._freq_v))

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_n_sides', self._n_sides)
        _set(prog, 'u_vel',     self._vel)
        _set(prog, 'u_freq_u',  self._freq_u)
        _set(prog, 'u_freq_v',  self._freq_v)
        _set(prog, 'u_twist',   self._twist)
