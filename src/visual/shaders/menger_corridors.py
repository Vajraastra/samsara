"""
shaders/menger_corridors.py — Esponja de Menger con trayectoria de Lissajous.

Variante del Menger con trayectoria en tres dimensiones usando frecuencias
irracionales (ningún múltiplo común → nunca repite exactamente la misma vista).

La figura de Lissajous 3D cubre el espacio interior de la esponja de forma
más completa que la hélice circular del menger base, revelando los corredores
tubulares desde ángulos que el helix nunca alcanzaría: diagonales, cruces,
y perspectivas de túnel a lo largo de los ejes principales.
"""

import math
import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class MengerCorridorsShader(ShaderBase):

    NOMBRE          = 'menger_corridors'
    PALETA_SUGERIDA = 'esmeralda'

    FRAG = """
#version 330 core
#define MAX_STEPS  90
#define MAX_DIST   20.0
#define SURF_DIST  0.003
""" + GLSL_UNIFORMS_COMUNES + """
uniform vec3  u_cam_pos;
uniform vec3  u_cam_dir;
uniform float u_escala;

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
float DE_menger(vec3 z) {
    z *= u_escala;
    float s = 1.0 / u_escala;
    for (int n = 0; n < 4; n++) {
        z = abs(z);
        if (z.x < z.y) z.xy = z.yx;
        if (z.x < z.z) z.xz = z.zx;
        if (z.y < z.z) z.yz = z.zy;
        z = z * 3.0 - vec3(2.0, 2.0, 0.0);
        if (z.z < -1.0) z.z += 2.0;
        s /= 3.0;
    }
    return length(max(abs(z) - vec3(1.0), 0.0)) * s;
}

vec3 normal_menger(vec3 p) {
    float e = 0.003;
    return normalize(vec3(
        DE_menger(p+vec3(e,0,0)) - DE_menger(p-vec3(e,0,0)),
        DE_menger(p+vec3(0,e,0)) - DE_menger(p-vec3(0,e,0)),
        DE_menger(p+vec3(0,0,e)) - DE_menger(p-vec3(0,0,e))
    ));
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    vec3 fwd   = normalize(u_cam_dir);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up    = cross(right, fwd);
    vec3 rd    = normalize(fwd * 1.4 + uv.x * right + uv.y * up);
    vec3 ro    = u_cam_pos;

    float t = 0.02;
    int steps = 0;
    for (int i = 0; i < MAX_STEPS; i++) {
        float d = DE_menger(ro + rd * t);
        if (d < SURF_DIST || t > MAX_DIST) { steps = i; break; }
        t += d * 0.55;
        steps = i;
    }

    vec3 col;
    if (t > MAX_DIST) {
        float t_bg = mod(u_pal_offset + 0.5 + u_time * 0.012, 1.0);
        col = paleta(t_bg) * (0.28 + u_rms * 0.20);
    } else {
        vec3 p = ro + rd * t;
        vec3 n = normal_menger(p);
        float diff = max(0.0, dot(n, normalize(vec3(1.0, 1.5, -1.0))));
        float ao   = 1.0 - float(steps) / float(MAX_STEPS);
        float face = abs(n.x)*0.33 + abs(n.y)*0.33 + abs(n.z)*0.34;
        float t_col = mod(face + u_pal_offset + u_centroide*0.30 + t*0.012, 1.0);
        col = paleta(t_col) * (0.35 + diff * 0.65) * ao;
        float edge = 1.0 - max(abs(n.x), max(abs(n.y), abs(n.z)));
        col *= 1.0 - edge * 0.55;
        col *= 0.55 + u_rms * 0.40;
        col += paleta(mod(t_col+0.4,1.0)) * u_bajos * 0.15 * diff;
        col  = mix(col, vec3(0.0), smoothstep(5.0, MAX_DIST, t));
    }

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._yaw      = 1.2    # ángulo horizontal inicial (fase diferente al Menger base)
        self._pitch    = 0.0
        self._vel_yaw  = 0.05
        self._yaw_dir  = -1.0   # gira en sentido contrario al Menger base por defecto
        self._escala   = 1.0

    def on_activar(self):
        self._yaw     = random.uniform(0.0, 6.2832)
        self._yaw_dir = random.choice([-1.0, 1.0])

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        vel_target = 0.045 + features.energia_bajos * 0.03
        self._vel_yaw += (vel_target - self._vel_yaw) * 0.010 * dt * 60
        self._vel_yaw  = max(0.03, min(0.10, self._vel_yaw))
        self._yaw    += self._yaw_dir * self._vel_yaw * dt
        # Pitch con frecuencia ligeramente distinta al Menger base para variedad
        self._pitch   = 0.18 * math.sin(self._t * 0.042)
        esc_target = 1.0 + math.sin(self._t * 0.05) * 0.08
        self._escala += (esc_target - self._escala) * 0.006 * dt * 60
        self._escala  = max(0.90, min(1.10, self._escala))

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)

        # Idéntico principio al Menger base: cámara fija en el origen,
        # solo cambia la dirección de visión. Sin translación = sin colisiones.
        cam_pos = (0.0, 0.0, 0.0)

        cy = math.cos(self._yaw)
        sy = math.sin(self._yaw)
        cp = math.cos(self._pitch)
        sp = math.sin(self._pitch)
        fwd = (sy * cp, sp, cy * cp)

        _set(prog, 'u_cam_pos', cam_pos)
        _set(prog, 'u_cam_dir', fwd)
        _set(prog, 'u_escala',  self._escala)
