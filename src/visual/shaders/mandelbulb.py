"""
shaders/mandelbulb.py — Fractal Mandelbulb (Mandelbrot en 3D esférico).

El Mandelbulb extiende el Mandelbrot al espacio 3D usando coordenadas
esféricas: z → z^n + c con n típicamente 8. Con n=8 produce la forma
clásica de "erizo de mar" con brazos bulbosos infinitamente detallados.
Con n más bajo (4-6) el aspecto es más suave y orgánico.

El exponente oscila lentamente entre 4 y 10, morfoseando el fractal
entre formas distintas. La cámara orbita en espiral mostrando la
superficie exterior desde todos los ángulos.

Visualmente completamente distinto al Mandelbox: donde el Mandelbox es
angular y arquitectónico, el Mandelbulb es esférico y orgánico.
"""

import math
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class MandelbulbShader(ShaderBase):

    NOMBRE          = 'mandelbulb'
    PALETA_SUGERIDA = 'lava'

    FRAG = """
#version 330 core
#define MAX_STEPS  80
#define MAX_DIST   10.0
#define SURF_DIST  0.003
""" + GLSL_UNIFORMS_COMUNES + """
uniform vec3  u_cam_pos;
uniform vec3  u_cam_dir;
uniform vec3  u_cam_up;
uniform float u_power;   // exponente n del bulbo (4.0 – 10.0)

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
float DE_mandelbulb(vec3 pos) {
    vec3  z  = pos;
    float dr = 1.0;
    float r  = 0.0;
    float pw = u_power;

    for (int i = 0; i < 15; i++) {
        r = length(z);
        if (r > 2.0) break;

        // Coordenadas esféricas
        float theta = acos(clamp(z.z / r, -1.0, 1.0));
        float phi   = atan(z.y, z.x);

        // Actualizar derivada (para el DE)
        dr = pow(r, pw - 1.0) * pw * dr + 1.0;

        // Elevar a la potencia n en coordenadas esféricas
        float zr = pow(r, pw);
        theta   *= pw;
        phi     *= pw;

        // Volver a cartesianas y sumar c (= pos)
        z = zr * vec3(sin(theta)*cos(phi), sin(theta)*sin(phi), cos(theta));
        z += pos;
    }
    return 0.5 * log(r) * r / max(dr, 1e-6);
}

vec3 normal_bulb(vec3 p) {
    float e = 0.002;
    return normalize(vec3(
        DE_mandelbulb(p+vec3(e,0,0)) - DE_mandelbulb(p-vec3(e,0,0)),
        DE_mandelbulb(p+vec3(0,e,0)) - DE_mandelbulb(p-vec3(0,e,0)),
        DE_mandelbulb(p+vec3(0,0,e)) - DE_mandelbulb(p-vec3(0,0,e))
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
        float d = DE_mandelbulb(ro + rd * t);
        if (d < SURF_DIST || t > MAX_DIST) { steps = i; break; }
        t += d * 0.85;
        steps = i;
    }

    vec3 col;
    if (t > MAX_DIST) {
        float t_bg = mod(u_pal_offset + u_centroide*0.40 + u_time*0.015, 1.0);
        col = paleta(t_bg) * (0.22 + u_rms * 0.20);
    } else {
        vec3 p = ro + rd * t;
        vec3 n = normal_bulb(p);

        float ao   = 1.0 - float(steps) / float(MAX_STEPS);
        float diff = max(0.0, dot(n, normalize(vec3(1.0, 2.0, -1.0))));

        float t_col = mod(
            dot(n, vec3(0.333)) + 0.5
            + u_pal_offset + u_centroide * 0.35
            + t * 0.03,
            1.0
        );
        col = paleta(t_col) * (0.30 + diff * 0.70) * ao;

        // Highlight especular suave
        vec3 h    = normalize(normalize(vec3(1.0, 2.0, -1.0)) - rd);
        float spec = pow(max(0.0, dot(n, h)), 24.0) * 0.35;
        col += paleta(mod(t_col + 0.30, 1.0)) * spec;

        col *= 0.65 + u_rms * 0.85;
        col += paleta(mod(u_pal_offset + 0.25, 1.0)) * u_bajos * 0.28 * diff;
        col  = mix(col, vec3(0.0), smoothstep(4.0, MAX_DIST, t));
    }

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._ang_h       = 0.0
        self._ang_v       = 0.0
        self._vel_orb     = 0.055
        self._power       = 8.0
        self._power_phase = 0.0

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        geo = ent_out.geo_drift if ent_out else 0.0

        vel_target = 0.05 + features.energia_bajos * 0.06
        self._vel_orb += (vel_target - self._vel_orb) * 0.025 * dt * 60

        self._ang_h += self._vel_orb * dt
        self._ang_v  = 0.55 * math.sin(self._t * 0.08 + geo * 0.4)

        # Potencia oscila entre 4 y 10 — cada valor da aspecto visual distinto
        self._power_phase += (0.0008 + abs(geo) * 0.0003) * dt * 60
        self._power = 4.0 + 6.0 * (0.5 + 0.5 * math.sin(self._power_phase))

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)

        # Radio 1.5: órbita exterior al bulbo (radio fractal ~1.2)
        r_orb = 1.5
        ch = math.cos(self._ang_h)
        sh = math.sin(self._ang_h)
        sv = math.sin(self._ang_v)
        cv = math.sqrt(max(0.0, 1.0 - sv * sv))

        cam_pos = (r_orb * sh * cv, r_orb * sv, r_orb * ch * cv)

        # Mirar siempre al origen (donde está el bulbo)
        mag = math.sqrt(sum(v*v for v in cam_pos))
        fwd = tuple(-v / mag for v in cam_pos)

        _set(prog, 'u_cam_pos', cam_pos)
        _set(prog, 'u_cam_dir', fwd)
        _set(prog, 'u_cam_up',  (0.0, 1.0, 0.0))
        _set(prog, 'u_power',   self._power)
