"""
renderer_shader.py — Renderer fullscreen para shaders de fractal.

Reemplaza RendererGL para el nuevo sistema de shaders procedurales.
Cada frame renderiza un shader fullscreen (quad de 4 vértices).

Transiciones: crossfade suave entre dos shaders vía dos FBOs.
Durante la transición ambos shaders siguen actualizándose — no se congela
el shader saliente.

API pública (compatible con main.py):
  iniciar()
  compilar_shaders(lista_shaders)
  set_shader(shader)
  iniciar_transicion(shader_siguiente, duracion_secs)
  dibujar(gestor_color, features, ent_out)
  flip()
  tick(fps) → dt float
  fps() → float
  cerrar()
  pantalla        → siempre None (ventana OpenGL)
  _toggle_fullscreen()
"""

import math
import logging
import numpy as np
import pygame
import moderngl

from .shaders.base import VERT_QUAD

log = logging.getLogger(__name__)

# Fragment shader de mezcla para el crossfade entre dos shaders
_FRAG_BLEND = """
#version 330 core
uniform sampler2D u_tex_a;
uniform sampler2D u_tex_b;
uniform float     u_blend;    // 0.0 = tex_a, 1.0 = tex_b

in  vec2 v_uv;
out vec4 f_color;

void main() {
    vec4 a = texture(u_tex_a, v_uv);
    vec4 b = texture(u_tex_b, v_uv);
    // Smoothstep cúbico: sin snap al inicio/final de la transición
    float t = u_blend * u_blend * (3.0 - 2.0 * u_blend);
    f_color = mix(a, b, t);
}
"""


class RendererShader:
    """Renderer de shaders fullscreen con transiciones crossfade."""

    def __init__(self, ancho: int = 1920, alto: int = 1080,
                 titulo: str = "Samsara", fullscreen: bool = False):
        self.ancho      = ancho
        self.alto       = alto
        self.titulo     = titulo
        self.fullscreen = fullscreen
        self.pantalla   = None    # siempre None con ventana OpenGL

        self._ctx            = None
        self._vbo_quad       = None
        self._vao_cache      = {}   # shader → VAO (se crean bajo demanda)
        self._prog_blend     = None
        self._vao_blend      = None
        self._tex_a          = None
        self._tex_b          = None
        self._fbo_a          = None
        self._fbo_b          = None

        self._shader_actual    = None
        self._shader_siguiente = None
        self._t_transicion     = 1.0    # 1.0 = sin transición activa
        self._dur_transicion   = 4.0

        self._shaders_todos  = []    # lista completa para recompilación en fullscreen

        self.reloj       = None
        self._fps_real   = 60.0

    # ------------------------------------------------------------------
    # Ciclo de vida
    # ------------------------------------------------------------------

    def iniciar(self):
        """Crea ventana OpenGL 3.3 Core y todos los recursos GL base."""
        pygame.init()
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(
            pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)

        flags = pygame.OPENGL | pygame.DOUBLEBUF
        if self.fullscreen:
            flags |= pygame.FULLSCREEN

        pygame.display.set_mode((self.ancho, self.alto), flags)
        pygame.display.set_caption(self.titulo)
        pygame.mouse.set_visible(False)

        self._ctx = moderngl.create_context()
        self._ctx.viewport = (0, 0, self.ancho, self.alto)

        self._init_quad()
        self._init_blend()
        self._init_fbos()
        self.reloj = pygame.time.Clock()

        log.info(
            f"RendererShader iniciado — {self.ancho}×{self.alto} "
            f"| {self._ctx.info.get('GL_VERSION','?')} "
            f"| {self._ctx.info.get('GL_RENDERER','?')}"
        )

    def compilar_shaders(self, shaders: list):
        """Compila todos los shaders y pre-crea sus VAOs en el contexto activo.

        Los VAOs se crean aquí (no de forma lazy) para garantizar que tanto el
        programa como el VAO pertenezcan al mismo contexto GL. La creación lazy
        puede fallar si el contexto ya no es el contexto activo en el momento
        del primer render del shader.
        """
        self._shaders_todos = list(shaders)
        for s in shaders:
            s.compilar(self._ctx)
            # Pre-crear VAO inmediatamente — mismo contexto que el programa
            key = id(s.programa())
            self._vao_cache[key] = self._ctx.vertex_array(
                s.programa(),
                [(self._vbo_quad, '2f', 'in_vert')],
            )
            log.debug(f"Shader compilado: {s.NOMBRE}")

    def cerrar(self):
        if self._ctx:
            self._ctx.release()
            self._ctx = None
        pygame.mouse.set_visible(True)
        pygame.quit()

    # ------------------------------------------------------------------
    # Control de shaders
    # ------------------------------------------------------------------

    def set_shader(self, shader):
        """Cambia al shader dado inmediatamente (sin crossfade)."""
        self._shader_actual    = shader
        self._shader_siguiente = None
        self._t_transicion     = 1.0

    def iniciar_transicion(self, shader_siguiente, duracion: float = 4.0):
        """Inicia un crossfade hacia shader_siguiente."""
        if self._shader_actual is None:
            self.set_shader(shader_siguiente)
            return
        if shader_siguiente is self._shader_actual:
            return
        self._shader_siguiente = shader_siguiente
        self._t_transicion     = 0.0
        self._dur_transicion   = max(duracion, 0.5)

    # ------------------------------------------------------------------
    # Loop principal
    # ------------------------------------------------------------------

    def dibujar(self, gestor_color, features, ent_out, dt: float = 0.016):
        """Renderiza el frame actual con el shader activo o crossfade."""
        if self._shader_actual is None:
            return

        ctx = self._ctx
        W, H = self.ancho, self.alto

        if self._t_transicion >= 1.0 or self._shader_siguiente is None:
            # Render directo a pantalla
            ctx.screen.use()
            ctx.viewport = (0, 0, W, H)
            self._render_shader(self._shader_actual, W, H,
                                gestor_color, features, ent_out)
        else:
            # Crossfade: renderizar ambos en FBOs y mezclar
            self._fbo_a.use()
            ctx.viewport = (0, 0, W, H)
            self._render_shader(self._shader_actual, W, H,
                                gestor_color, features, ent_out)

            self._fbo_b.use()
            ctx.viewport = (0, 0, W, H)
            self._render_shader(self._shader_siguiente, W, H,
                                gestor_color, features, ent_out)

            # Mezclar a pantalla
            ctx.screen.use()
            ctx.viewport = (0, 0, W, H)
            self._prog_blend['u_blend'].value = self._t_transicion
            self._prog_blend['u_tex_a'].value = 0
            self._prog_blend['u_tex_b'].value = 1
            self._tex_a.use(location=0)
            self._tex_b.use(location=1)
            self._vao_blend.render(moderngl.TRIANGLE_STRIP)

            # Avanzar transición
            self._t_transicion += dt / self._dur_transicion
            if self._t_transicion >= 1.0:
                self._t_transicion  = 1.0
                self._shader_actual = self._shader_siguiente
                self._shader_siguiente = None
                log.debug(f"Transición completa → {self._shader_actual.NOMBRE}")

    def flip(self):
        pygame.display.flip()

    def tick(self, fps: int = 60) -> float:
        ms = self.reloj.tick(fps)
        self._fps_real = 1000.0 / max(ms, 1)
        return ms / 1000.0

    def fps(self) -> float:
        return self._fps_real

    def procesar_eventos(self) -> bool:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    return False
                if event.key == pygame.K_f:
                    self._toggle_fullscreen()
        return True

    # ------------------------------------------------------------------
    # Fullscreen
    # ------------------------------------------------------------------

    def _toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        if self._ctx:
            self._ctx.release()
            self._ctx = None

        flags = pygame.OPENGL | pygame.DOUBLEBUF
        if self.fullscreen:
            flags |= pygame.FULLSCREEN
        pygame.display.set_mode((self.ancho, self.alto), flags)
        pygame.mouse.set_visible(not self.fullscreen)

        self._ctx = moderngl.create_context()
        self._ctx.viewport = (0, 0, self.ancho, self.alto)
        self._vao_cache = {}   # los VAOs del contexto anterior ya no son válidos

        self._init_quad()
        self._init_blend()
        self._init_fbos()

        # Recompilar TODOS los shaders registrados y pre-crear sus VAOs.
        # Recompilar solo los activos dejaba los demás con programas del
        # contexto destruido, causando "program belongs to a different context"
        # al intentar usarlos por primera vez después del toggle.
        for s in self._shaders_todos:
            s.compilar(self._ctx)
            key = id(s.programa())
            self._vao_cache[key] = self._ctx.vertex_array(
                s.programa(),
                [(self._vbo_quad, '2f', 'in_vert')],
            )

    # ------------------------------------------------------------------
    # Inicialización interna
    # ------------------------------------------------------------------

    def _init_quad(self):
        """Crea el VBO del quad fullscreen (4 vértices TRIANGLE_STRIP)."""
        quad = np.array([
            -1.0, -1.0,
             1.0, -1.0,
            -1.0,  1.0,
             1.0,  1.0,
        ], dtype=np.float32)
        self._vbo_quad = self._ctx.buffer(quad.tobytes())

    def _init_blend(self):
        """Compila el programa de mezcla para el crossfade."""
        self._prog_blend = self._ctx.program(
            vertex_shader=VERT_QUAD,
            fragment_shader=_FRAG_BLEND,
        )
        self._vao_blend = self._ctx.vertex_array(
            self._prog_blend,
            [(self._vbo_quad, '2f', 'in_vert')],
        )

    def _init_fbos(self):
        """Crea las dos texturas RGBA8 + FBOs para el crossfade."""
        W, H = self.ancho, self.alto
        self._tex_a = self._ctx.texture((W, H), 4)
        self._tex_b = self._ctx.texture((W, H), 4)
        for tex in (self._tex_a, self._tex_b):
            tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self._fbo_a = self._ctx.framebuffer(color_attachments=[self._tex_a])
        self._fbo_b = self._ctx.framebuffer(color_attachments=[self._tex_b])

    def _get_vao(self, shader):
        """Devuelve (creando si es necesario) el VAO para el shader dado."""
        key = id(shader.programa())
        if key not in self._vao_cache:
            self._vao_cache[key] = self._ctx.vertex_array(
                shader.programa(),
                [(self._vbo_quad, '2f', 'in_vert')],
            )
        return self._vao_cache[key]

    def _render_shader(self, shader, W, H, gestor_color, features, ent_out):
        """Renderiza un shader en el framebuffer actualmente ligado."""
        prog = shader.programa()
        shader.bind_uniforms(prog, W, H, gestor_color, features, ent_out)
        vao = self._get_vao(shader)
        vao.render(moderngl.TRIANGLE_STRIP)
