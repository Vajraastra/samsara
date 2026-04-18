"""
shaders/mandelbox_deep.py — Mandelbox con 12 pliegues y cámara interior.

Variante del Mandelbox estándar con el doble de iteraciones IFS (12 vs 7),
generando estructuras microscópicas de detalle infinito. La cámara vuela
a radio 0.50 (vs 0.90 del base), literalmente dentro de los corredores.

El resultado visual es más claustrofóbico y caótico: paredes del fractal
muy cercanas, microestructuras emergiendo en cada ángulo, paleta cósmica
para dar la sensación de espacio profundo dentro de la geometría.
"""

import math
import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class MandelboxDeepShader(ShaderBase):

    NOMBRE          = 'mandelbox_deep'
    PALETA_SUGERIDA = 'cosmic'

    FRAG = """
#version 330 core
#define MAX_STEPS  80
#define MAX_DIST   12.0
#define SURF_DIST  0.003
#define FOLDS      12
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_scale;
uniform vec3  u_cam_pos;
uniform vec3  u_cam_dir;
uniform vec3  u_cam_up;

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
float DE_mandelbox(vec3 pos) {
    vec3  z  = pos;
    float dr = 1.0;
    float minR = 0.5, fixR = 1.0;
    for (int i = 0; i < FOLDS; i++) {
        z = clamp(z, -1.0, 1.0) * 2.0 - z;
        float r2 = dot(z, z);
        if (r2 < minR*minR) {
            float t = (fixR*fixR) / (minR*minR);
            z  *= t; dr *= t;
        } else if (r2 < fixR*fixR) {
            float t = (fixR*fixR) / r2;
            z  *= t; dr *= t;
        }
        z  = z * u_scale + pos;
        dr = dr * abs(u_scale) + 1.0;
    }
    return length(z) / max(abs(dr), 1e-6);
}

vec3 normal_mb(vec3 p) {
    float e = 0.002;
    return normalize(vec3(
        DE_mandelbox(p+vec3(e,0,0)) - DE_mandelbox(p-vec3(e,0,0)),
        DE_mandelbox(p+vec3(0,e,0)) - DE_mandelbox(p-vec3(0,e,0)),
        DE_mandelbox(p+vec3(0,0,e)) - DE_mandelbox(p-vec3(0,0,e))
    ));
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    vec3 fwd   = normalize(u_cam_dir);
    vec3 right = normalize(cross(fwd, u_cam_up));
    vec3 up    = cross(right, fwd);
    vec3 rd    = normalize(fwd * 1.3 + uv.x * right + uv.y * up);
    vec3 ro    = u_cam_pos;

    float t = 0.03;
    int steps = 0;
    for (int i = 0; i < MAX_STEPS; i++) {
        float d = DE_mandelbox(ro + rd * t);
        if (d < SURF_DIST || t > MAX_DIST) { steps = i; break; }
        t += d * 0.60;
        steps = i;
    }

    vec3 col;
    if (t > MAX_DIST) {
        float t_bg = mod(u_pal_offset + u_centroide*0.4 + u_time*0.018, 1.0);
        col = paleta(t_bg) * (0.18 + u_rms * 0.16);
    } else {
        vec3 p = ro + rd * t;
        vec3 n = normal_mb(p);
        float ao   = 1.0 - float(steps) / float(MAX_STEPS);
        float diff = max(0.0, dot(n, -rd));

        float t_col = mod(
            dot(n, vec3(0.5)) * 0.5 + 0.5
            + u_pal_offset + u_centroide * 0.40
            + t * 0.028,
            1.0
        );
        vec3 col_base = paleta(t_col);
        vec3 col_ao   = paleta(mod(t_col + 0.5, 1.0));
        col = mix(col_ao, col_base, diff) * ao;

        col *= 0.55 + u_rms * 0.40;
        col += paleta(mod(u_pal_offset + 0.25, 1.0)) * u_bajos * 0.14 * diff;
        col  = mix(col, vec3(0.0), smoothstep(3.0, MAX_DIST, t));
    }

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._scale    = -2.30
        self._yaw      = 0.0
        self._pitch    = 0.0
        self._vel_yaw  = 0.06
        self._yaw_dir  = 1.0
        # Posición fija en el interior del corredor del Mandelbox.
        # El punto (0.6, 0.0, 0.0) está en espacio abierto con scale≈-2.3:
        # suficientemente lejos del origen (donde el atractor tiene DE≈0)
        # y dentro del corredor principal a lo largo del eje x.
        self._cam_pos  = (0.60, 0.0, 0.0)

    def on_activar(self):
        self._yaw     = random.uniform(0.0, 6.2832)
        self._yaw_dir = random.choice([-1.0, 1.0])
        # Variar la posición dentro del rango seguro del corredor
        ox = random.uniform(0.50, 0.70)
        oy = random.uniform(-0.08, 0.08)
        self._cam_pos = (ox, oy, 0.0)

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        vel_target = 0.05 + features.energia_bajos * 0.04
        self._vel_yaw += (vel_target - self._vel_yaw) * 0.010 * dt * 60
        self._vel_yaw  = max(0.03, min(0.12, self._vel_yaw))
        self._yaw    += self._yaw_dir * self._vel_yaw * dt
        self._pitch   = 0.22 * math.sin(self._t * 0.048)
        # Scale oscila sutilmente — cambia la microestructura visible
        scale_target = -2.30 + math.sin(self._t * 0.06) * 0.12
        self._scale += (scale_target - self._scale) * 0.006 * dt * 60
        self._scale  = max(-2.55, min(-2.05, self._scale))

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)

        # Cámara estática en el corredor del Mandelbox — la vista gira.
        # Sin translación = sin atravesar paredes. La microestructura del
        # fractal rodea la cámara y aparece moverse al girar la visión.
        cy = math.cos(self._yaw)
        sy = math.sin(self._yaw)
        cp = math.cos(self._pitch)
        sp = math.sin(self._pitch)
        fwd = (sy * cp, sp, cy * cp)

        _set(prog, 'u_scale',   self._scale)
        _set(prog, 'u_cam_pos', self._cam_pos)
        _set(prog, 'u_cam_dir', fwd)
        _set(prog, 'u_cam_up',  (0.0, 1.0, 0.0))
