"""
shaders/apollonian.py — Espuma Apoloniana 3D (Apollonian foam).

La espuma Apoloniana es un fractal formado por esferas anidadas infinitas
generadas mediante inversiones esféricas repetidas: plegar el espacio en
[-1,1]³ y aplicar k = s/r² provoca que cada iteración cree una copia
escalada del patrón, llenando el volumen con burbujas de radio decreciente.

Visualmente: paredes translúcidas de esferas que se subdividen en esferas
más pequeñas hasta el infinito. Totalmente distinto a Menger (cúbico) y
Mandelbox (angular) — aquí todo es redondo y suave.

La cámara vuela en línea recta a través de la espuma — siempre rodeada
de burbujas. El parámetro escala controla la densidad (más cerca de 1.4
= burbujas grandes; más cerca de 2.4 = burbujas muy compactas).
"""

import math
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class ApollonianShader(ShaderBase):

    NOMBRE          = 'apollonian'
    PALETA_SUGERIDA = 'cosmic'

    FRAG = """
#version 330 core
#define MAX_STEPS  80
#define MAX_DIST   8.0
#define SURF_DIST  0.004
""" + GLSL_UNIFORMS_COMUNES + """
uniform vec3  u_cam_pos;
uniform vec3  u_cam_dir;
uniform float u_escala;   // densidad de esferas (1.4 – 2.4)

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
float DE_apollonian(vec3 p) {
    float scale = 1.0;
    float s = u_escala;

    for (int i = 0; i < 12; i++) {
        // Plegar al dominio fundamental [-1, 1]³ (crea copias periódicas)
        p = -1.0 + 2.0 * fract(0.5 * p + 0.5);

        // Inversión esférica con clamp: mapea el exterior al interior
        // max(..., 1.0) evita explosión numérica cuando r → 0
        float r2 = dot(p, p);
        float k  = max(s / r2, 1.0);
        p     *= k;
        scale *= k;
    }

    return 0.5 * length(p) / abs(scale);
}

vec3 normal_apollonian(vec3 p) {
    float e = 0.003;
    return normalize(vec3(
        DE_apollonian(p+vec3(e,0,0)) - DE_apollonian(p-vec3(e,0,0)),
        DE_apollonian(p+vec3(0,e,0)) - DE_apollonian(p-vec3(0,e,0)),
        DE_apollonian(p+vec3(0,0,e)) - DE_apollonian(p-vec3(0,0,e))
    ));
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    vec3 fwd   = normalize(u_cam_dir);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up    = cross(right, fwd);
    vec3 rd    = normalize(fwd * 1.3 + uv.x * right + uv.y * up);
    vec3 ro    = u_cam_pos;

    // Step conservador (0.65): el DE de la espuma puede subestimar
    float t = 0.01;
    int steps = 0;
    for (int i = 0; i < MAX_STEPS; i++) {
        float d = DE_apollonian(ro + rd * t);
        if (d < SURF_DIST || t > MAX_DIST) { steps = i; break; }
        t += d * 0.65;
        steps = i;
    }

    vec3 col;
    if (t > MAX_DIST) {
        float t_bg = mod(u_pal_offset + u_centroide*0.35 + u_time*0.014, 1.0);
        col = paleta(t_bg) * (0.22 + u_rms * 0.18);
    } else {
        vec3 p = ro + rd * t;
        vec3 n = normal_apollonian(p);

        float ao   = 1.0 - float(steps) / float(MAX_STEPS);
        float diff = max(0.0, dot(n, -rd));

        float t_col = mod(
            dot(n, vec3(0.5)) * 0.5 + 0.5
            + u_pal_offset + u_centroide * 0.40
            + t * 0.12,
            1.0
        );
        vec3 col_base = paleta(t_col);
        vec3 col_rim  = paleta(mod(t_col + 0.5, 1.0));
        col = mix(col_rim, col_base, diff) * ao;

        col *= 0.65 + u_rms * 0.85;
        col += paleta(mod(u_pal_offset + 0.30, 1.0)) * u_bajos * 0.30 * diff;
        col  = mix(col, vec3(0.0), smoothstep(2.5, MAX_DIST, t));
    }

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._vel_vuelo = 0.35
        self._escala    = 1.9
        self._deriva_x  = 0.0
        self._deriva_y  = 0.0

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        geo = ent_out.geo_drift if ent_out else 0.0

        # Velocidad de vuelo constante y suave — reacciona poco al audio
        vel_target = 0.22 + features.energia_bajos * 0.06 + abs(geo) * 0.02
        self._vel_vuelo += (vel_target - self._vel_vuelo) * 0.012 * dt * 60
        self._vel_vuelo  = max(0.16, self._vel_vuelo)

        # Escala oscila: distintas densidades de esferas.
        # Máximo 2.0 (antes 2.4): con escala > 2.0 las burbujas son tan pequeñas
        # y densas que la cámara queda atrapada en una mezcla difusa sin estructura visible.
        esc_target = 1.9 + features.varianza_esp * 0.20 + math.sin(self._t * 0.07) * 0.15
        self._escala += (esc_target - self._escala) * 0.010 * dt * 60
        self._escala  = max(1.4, min(2.0, self._escala))

        # Deriva lateral suave — frecuencias muy lentas, sin influencia de geo
        # para evitar sacudidas. La trayectoria es casi recta con una ligera curva.
        self._deriva_x = 0.14 * math.sin(self._t * 0.09)
        self._deriva_y = 0.09 * math.cos(self._t * 0.07)

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)

        # Vuelo lineal hacia +z: el fractal es periódico → siempre hay contenido
        cam_pos = (self._deriva_x, self._deriva_y, self._t * self._vel_vuelo)
        cam_dir = (0.0, 0.0, 1.0)

        _set(prog, 'u_cam_pos', cam_pos)
        _set(prog, 'u_cam_dir', cam_dir)
        _set(prog, 'u_escala',  self._escala)
