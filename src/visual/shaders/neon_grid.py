"""
shaders/neon_grid.py — Rejilla neón (estilo Tron).

Vista en perspectiva de un plano de rejilla infinito: líneas de neón
sobre fondo negro con pulsos de datos desplazándose por los ejes.

La cámara vuela hacia adelante sobre el plano; la bruma de distancia
crea profundidad sin necesidad de ray marching — solo intersección
analítica con el plano y modulación de rejilla en UV del suelo.

Elementos visuales:
  - Líneas de rejilla con glow suave
  - Nodos de intersección (más brillantes)
  - Pulsos de datos viajando a lo largo de los ejes X y Z
  - Celdas "activas" con diagonal interior (traza de circuito)
  - Brillo de horizonte difuso

Cada activación elige densidad, velocidad de vuelo y velocidad de pulsos.
"""

import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class NeonGridShader(ShaderBase):

    NOMBRE          = 'neon_grid'
    PALETA_SUGERIDA = 'aurora'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_cell_scale;  // densidad de la rejilla
uniform float u_vel;         // velocidad de vuelo hacia adelante
uniform float u_pulse_vel;   // velocidad de pulsos de datos

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
float hash1(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    vec3 col = vec3(0.0);

    // Cámara volando hacia +z con ligera elevación
    vec3 ro = vec3(0.0, 0.55, u_time * u_vel);
    // Rayo apuntando ligeramente hacia abajo — perspectiva al plano del suelo
    vec3 rd = normalize(vec3(uv.x * 0.85, uv.y - 0.18, -1.0));

    // --- Plano del suelo (y = 0) ---
    if (rd.y < -0.001) {
        float t = -ro.y / rd.y;

        if (t < 55.0) {
            vec3 p = ro + rd * t;
            // Bruma de distancia: exponencial para horizonte suave
            float fog = exp(-t * 0.050);

            vec2 gc_raw = p.xz * u_cell_scale;
            vec2 gc_id  = floor(gc_raw);
            vec2 gc_f   = fract(gc_raw);

            // Distancia a cada línea de la rejilla
            float dx = min(gc_f.x, 1.0 - gc_f.x);
            float dy = min(gc_f.y, 1.0 - gc_f.y);

            // Glow de líneas — suavizado para evitar aliasing
            float line_w = 0.055;
            float glow_x = smoothstep(line_w, 0.0, dx);
            float glow_y = smoothstep(line_w, 0.0, dy);
            float glow   = max(glow_x, glow_y);

            // Color base de la rejilla
            float t_col = mod(u_pal_offset + u_centroide * 0.35, 1.0);
            col += paleta(t_col) * glow * fog * (0.50 + u_rms * 0.35);

            // Nodos de intersección: más brillantes, dan sensación de circuito
            float nd = length(gc_f - 0.5) * 2.0;
            float node = smoothstep(0.22, 0.0, nd - 0.75);
            col += paleta(mod(t_col + 0.15, 1.0)) * node * fog * 1.6;

            // Pulsos de datos viajando a lo largo del eje Z (sobre líneas X)
            float pulse_t = fract(gc_raw.y * 0.5 - u_time * u_pulse_vel);
            float pulse_z = exp(-pulse_t * 5.5) * glow_x;
            col += paleta(mod(t_col + 0.42, 1.0)) * pulse_z * fog
                   * (0.75 + u_bajos * 1.10);

            // Pulsos secundarios a lo largo del eje X (más lentos)
            float pulse_t2 = fract(gc_raw.x * 0.5 + u_time * u_pulse_vel * 0.6);
            float pulse_x  = exp(-pulse_t2 * 7.0) * glow_y * 0.55;
            col += paleta(mod(t_col + 0.28, 1.0)) * pulse_x * fog
                   * (0.45 + u_bajos * 0.70);

            // Celdas activas: diagonal interna (traza de circuito — estilo PCB/Tron)
            float cell_h = hash1(gc_id);
            if (cell_h > 0.72) {
                float diag = abs(gc_f.x - gc_f.y);
                float diag_glow = smoothstep(0.07, 0.0, diag) * 0.30;
                col += paleta(mod(t_col + 0.58, 1.0)) * diag_glow * fog
                       * (0.28 + u_rms * 0.25);
            }
        }
    }

    // --- Brillo difuso en el horizonte ---
    // El suelo desaparece en la distancia dejando un resplandor neón
    float horiz_dist = abs(uv.y - 0.18 + 0.13);
    float horiz = exp(-horiz_dist * 16.0) * 0.14;
    col += paleta(mod(u_pal_offset + 0.48, 1.0)) * horiz * (1.0 + u_rms * 0.55);

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._cell_scale = 5.0
        self._vel        = 1.2
        self._pulse_vel  = 0.9

    def on_activar(self):
        # Densidad: rejilla espaciada (ciudad) a rejilla densa (circuito)
        self._cell_scale = random.choice([3.5, 5.0, 7.0, 10.0])
        # Velocidad de vuelo: paseo lento a sprint
        self._vel        = random.choice([0.7, 1.1, 1.7])
        # Pulsos: lentos y cinematográficos a rápidos y reactivos
        self._pulse_vel  = random.choice([0.5, 0.9, 1.5, 2.2])

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_cell_scale', self._cell_scale)
        _set(prog, 'u_vel',        self._vel)
        _set(prog, 'u_pulse_vel',  self._pulse_vel)
