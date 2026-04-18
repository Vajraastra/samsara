"""
shaders/kifs.py — Kaleidoscopic IFS fractal 3D.

El KIFS aplica una pliegue angular de n sectores antes de ejecutar la
iteración Mandelbox. Esto impone simetría rotacional de orden n sobre la
estructura resultante, generando geometrías completamente distintas:

  n=3 → tetraédrica / tres puntas
  n=4 → cúbica / diamante
  n=5 → pentagonal / quasicristal
  n=6 → hexagonal / panal de miel
  n=7 → heptagonal / roseta

Cada vez que el shader se activa en el ciclo, n_fold y la escala se
eligen al azar — garantizando una figura visualmente distinta.
La cámara orbita en el exterior a radio 2.5, mirando siempre al origen.
"""

import math
import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class KIFSShader(ShaderBase):

    NOMBRE          = 'kifs'
    PALETA_SUGERIDA = 'aurora'

    FRAG = """
#version 330 core
#define MAX_STEPS  70
#define MAX_DIST   12.0
#define SURF_DIST  0.004
""" + GLSL_UNIFORMS_COMUNES + """
uniform vec3  u_cam_pos;
uniform vec3  u_cam_dir;
uniform vec3  u_cam_up;
uniform int   u_n_fold;      // simetría angular: 3-7
uniform float u_kifs_scale;  // escala Mandelbox: -1.8 a -2.4

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
float DE_kifs(vec3 pos) {
    // Pliegue angular: impone simetría de orden n_fold alrededor del eje z.
    // Todos los puntos en el mismo sector fundamental producen idéntico resultado,
    // por lo que la estructura fractal se repite n_fold veces en ángulo.
    float a = atan(pos.y, pos.x);
    float sector = PI / float(u_n_fold);
    a = abs(mod(a + sector, 2.0 * sector) - sector);
    float r_xy = length(pos.xy);
    pos.xy = r_xy * vec2(cos(a), sin(a));

    // Mandelbox sobre la posición plegada
    float scale = u_kifs_scale;
    vec3  z     = pos;
    float dr    = 1.0;
    float minR  = 0.5, fixR = 1.0;

    for (int i = 0; i < 9; i++) {
        z = clamp(z, -1.0, 1.0) * 2.0 - z;

        float r2 = dot(z, z);
        if (r2 < minR * minR) {
            float k = (fixR * fixR) / (minR * minR);
            z  *= k;  dr *= k;
        } else if (r2 < fixR * fixR) {
            float k = (fixR * fixR) / r2;
            z  *= k;  dr *= k;
        }

        z  = z * scale + pos;
        dr = dr * abs(scale) + 1.0;
    }
    return length(z) / max(abs(dr), 1e-6);
}

vec3 normal_kifs(vec3 p) {
    float e = 0.003;
    return normalize(vec3(
        DE_kifs(p+vec3(e,0,0)) - DE_kifs(p-vec3(e,0,0)),
        DE_kifs(p+vec3(0,e,0)) - DE_kifs(p-vec3(0,e,0)),
        DE_kifs(p+vec3(0,0,e)) - DE_kifs(p-vec3(0,0,e))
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

    float t = 0.05;
    int steps = 0;
    for (int i = 0; i < MAX_STEPS; i++) {
        float d = DE_kifs(ro + rd * t);
        if (d < SURF_DIST || t > MAX_DIST) { steps = i; break; }
        t += d * 0.80;
        steps = i;
    }

    vec3 col;
    if (t > MAX_DIST) {
        float t_bg = mod(u_pal_offset + u_centroide*0.40 + u_time*0.014, 1.0);
        col = paleta(t_bg) * (0.22 + u_rms * 0.18);
    } else {
        vec3 p = ro + rd * t;
        vec3 n = normal_kifs(p);

        float ao   = 1.0 - float(steps) / float(MAX_STEPS);
        float diff = max(0.0, dot(n, normalize(vec3(1.0, 1.5, -1.0))));

        float t_col = mod(
            dot(n, vec3(0.333)) + 0.5
            + u_pal_offset + u_centroide * 0.35
            + t * 0.025,
            1.0
        );
        col = paleta(t_col) * (0.30 + diff * 0.70) * ao;

        // Especular suave
        vec3 h    = normalize(normalize(vec3(1.0, 1.5, -1.0)) - rd);
        float spec = pow(max(0.0, dot(n, h)), 20.0) * 0.30;
        col += paleta(mod(t_col + 0.35, 1.0)) * spec;

        col *= 0.75 + u_rms * 0.50;
        col += paleta(mod(u_pal_offset + 0.28, 1.0)) * u_bajos * 0.22 * diff;
        col  = mix(col, vec3(0.0), smoothstep(5.0, MAX_DIST, t));
    }

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._n_fold     = 4
        self._kifs_scale = -2.0
        self._ang_h      = math.pi * 0.5   # empezar en 90° — mejor ángulo para KIFS
        self._ang_v      = 0.0
        self._vel_orb    = 0.055

    def on_activar(self):
        self._n_fold     = random.choice([3, 4, 5, 6, 7])
        self._kifs_scale = random.choice([-1.8, -2.0, -2.2, -2.4])

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        geo = ent_out.geo_drift if ent_out else 0.0

        vel_target = 0.05 + features.energia_bajos * 0.05
        self._vel_orb += (vel_target - self._vel_orb) * 0.025 * dt * 60

        self._ang_h += self._vel_orb * dt
        self._ang_v  = 0.50 * math.sin(self._t * 0.07 + geo * 0.4)

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)

        # Órbita exterior a r=5.0 — distancia suficiente para ver la estructura completa
        r_orb = 5.0
        ch = math.cos(self._ang_h)
        sh = math.sin(self._ang_h)
        sv = math.sin(self._ang_v * 0.5)
        cv = math.sqrt(max(0.0, 1.0 - sv * sv))

        cam_pos = (r_orb * sh * cv, r_orb * sv, r_orb * ch * cv)
        mag = math.sqrt(sum(v*v for v in cam_pos))
        fwd = tuple(-v / mag for v in cam_pos)

        _set(prog, 'u_cam_pos',    cam_pos)
        _set(prog, 'u_cam_dir',    fwd)
        _set(prog, 'u_cam_up',     (0.0, 1.0, 0.0))
        _set(prog, 'u_n_fold',     self._n_fold)
        _set(prog, 'u_kifs_scale', self._kifs_scale)
