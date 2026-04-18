"""
color.py — Paletas de color procedurales basadas en coseno.

Técnica de Inigo Quilez: paletas infinitas con 4 vectores RGB.
    color(t) = a + b * cos(2π * (c*t + d))

donde a, b, c, d son vectores RGB [0,1].

Esto produce paletas suaves, continuas y visualmente ricas.
Los parámetros se generan desde el audio para que cada fractal
tenga su identidad cromática.

La pulsación del color: el offset `t` se mueve lentamente
en función del RMS del audio → el color "respira".
"""

import random as _random

import numpy as np
from dataclasses import dataclass


@dataclass
class Paleta:
    """Define una paleta coseno con 4 vectores RGB."""
    a: np.ndarray   # offset [R,G,B]
    b: np.ndarray   # amplitud [R,G,B]
    c: np.ndarray   # frecuencia [R,G,B]
    d: np.ndarray   # fase [R,G,B]
    nombre: str = 'custom'

    def copiar(self):
        return Paleta(
            self.a.copy(), self.b.copy(),
            self.c.copy(), self.d.copy(),
            self.nombre
        )

    def como_array(self) -> np.ndarray:
        return np.concatenate([self.a, self.b, self.c, self.d])

    @classmethod
    def desde_array(cls, arr, nombre='custom'):
        return cls(
            arr[0:3].copy(), arr[3:6].copy(),
            arr[6:9].copy(), arr[9:12].copy(),
            nombre
        )


# --- Paletas hippie/ácidas — TODAS con a=0.5, b=0.5 ---
# Fórmula: color = a + b*cos(2π*(c*t+d))
# Con a=0.5, b=0.5 → rango [0,1] completo por canal.
# Las fases d están a 1/3 de ciclo entre canales: cuando un canal
# pica en 1.0, los otros están en 0.25 → con el boost de saturación
# del shader (×2.6) eso se convierte en primario puro (1.0, 0.0, 0.0).
# Variando d se elige qué familia de colores aparece primero.

PALETAS = {
    # Arcoíris ácido completo — rojo→amarillo→verde→cian→azul→magenta
    # d en tresillo perfecto: máxima separación entre canales
    'prisma': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([1.0,  1.0,  1.0]),
        d=np.array([0.0,  0.33, 0.67]),
        nombre='prisma'
    ),
    # Neón 90s: magenta caliente → cian eléctrico (R vs G+B en oposición)
    'plasma': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([1.0,  1.0,  1.0]),
        d=np.array([0.0,  0.50, 0.50]),
        nombre='plasma'
    ),
    # Fuego hippie: amarillo→naranja→rojo→magenta (zona cálida del espectro)
    'fuego': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([1.0,  1.0,  1.0]),
        d=np.array([0.0,  0.20, 0.60]),
        nombre='fuego'
    ),
    # Verde-lima ácido → cian → azul eléctrico (zona fría)
    'neon': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([1.0,  1.0,  1.0]),
        d=np.array([0.38, 0.72, 0.05]),
        nombre='neon'
    ),
    # Violeta→azul→magenta (B domina con c desigual para textura)
    'portal': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([1.0,  0.5,  1.0]),
        d=np.array([0.50, 0.00, 0.10]),
        nombre='portal'
    ),
    # Ámbar ácido: G cicla 1.5× más rápido → destello amarillo/verde frecuente
    'dorado': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([1.0,  1.5,  0.5]),
        d=np.array([0.0,  0.10, 0.65]),
        nombre='dorado'
    ),
    # Hot pink: R cicla 2× → destellos rojos/magentas intensos
    'lava': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([2.0,  1.0,  1.0]),
        d=np.array([0.05, 0.50, 0.75]),
        nombre='lava'
    ),
    # Aurora boreal: R lento → G+B dominan → verde/turquesa/azul
    'aurora': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([0.5,  1.0,  1.0]),
        d=np.array([0.45, 0.10, 0.75]),
        nombre='aurora'
    ),
    # Atardecer: naranja→rosa→violeta (R lidera, B cicla rápido)
    'sunset': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([1.0,  1.0,  2.0]),
        d=np.array([0.05, 0.38, 0.72]),
        nombre='sunset'
    ),
    # Ácido puro: R×3 + G×2 + B×1 → batido de todos los primarios, máximo caos
    'acid': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([3.0,  2.0,  1.0]),
        d=np.array([0.0,  0.33, 0.67]),
        nombre='acid'
    ),
    # Cósmico: azul profundo → violeta → destello blanco estelar
    'cosmic': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([0.5,  0.5,  1.0]),
        d=np.array([0.58, 0.82, 0.10]),
        nombre='cosmic'
    ),
    # Esmeralda: verde→dorado→turquesa (B cicla lento → dominan G y R)
    'esmeralda': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([1.0,  1.0,  0.5]),
        d=np.array([0.22, 0.0,  0.60]),
        nombre='esmeralda'
    ),
    # Selva: verdes profundos, lima, turquesa oscuro (G lidera con B lento)
    'selva': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([1.0,  1.0,  0.5]),
        d=np.array([0.30, 0.02, 0.72]),
        nombre='selva'
    ),
    # Nebulosa: magenta→azul→violeta (G cicla a media velocidad, R+B dominan)
    'nebulosa': Paleta(
        a=np.array([0.50, 0.50, 0.50]),
        b=np.array([0.50, 0.50, 0.50]),
        c=np.array([1.0,  0.5,  1.0]),
        d=np.array([0.0,  0.40, 0.10]),
        nombre='nebulosa'
    ),
}

LISTA_PALETAS = list(PALETAS.values())

# ---------------------------------------------------------------------------
# Moods — grupos temáticos de paletas con rango de micro-variación por audio
# ---------------------------------------------------------------------------
#
# variacion: máximo Δd (desplazamiento de fase) permitido por audio.
# Valores pequeños (0.04-0.06) = cambios sutiles dentro del mood.
# Valores grandes  (0.08-0.10) = variaciones más audaces pero sin salir del grupo.

MOODS = {
    'psicodelico': {
        'nombre':      'Psicodelico',
        'descripcion': 'Todo el espectro — maxima saturacion, hippie/acid',
        'paletas':     ['prisma', 'acid', 'plasma', 'lava'],
        'variacion':   0.08,
    },
    'cosmico': {
        'nombre':      'Cosmico',
        'descripcion': 'Azules profundos, violetas, negro estelar',
        'paletas':     ['cosmic', 'portal', 'nebulosa', 'aurora'],
        'variacion':   0.05,
    },
    'calor': {
        'nombre':      'Calor',
        'descripcion': 'Rojos, naranjas, amarillos, rosa ardiente',
        'paletas':     ['fuego', 'lava', 'sunset', 'dorado'],
        'variacion':   0.06,
    },
    'bosque': {
        'nombre':      'Bosque',
        'descripcion': 'Verdes profundos, turquesa, dorado organico',
        'paletas':     ['selva', 'esmeralda', 'aurora', 'neon'],
        'variacion':   0.05,
    },
    'electrico': {
        'nombre':      'Electrico',
        'descripcion': 'Neon puro: cyan electrico, magenta, lima acido',
        'paletas':     ['neon', 'plasma', 'acid', 'nebulosa'],
        'variacion':   0.10,
    },
    'random': {
        'nombre':      'Random',
        'descripcion': 'Paleta aleatoria en cada cambio de fractal — todas disponibles',
        'paletas':     list(PALETAS.keys()),  # las 14 paletas
        'variacion':   0.08,
    },
}

LISTA_MOODS = list(MOODS.keys())


def evaluar_paleta(paleta: Paleta, t: np.ndarray) -> np.ndarray:
    """
    Evalúa la paleta en los valores t (array 1D [0,1]).
    Retorna array (N, 3) con valores RGB en [0, 1].
    """
    # t shape: (N,) → necesitamos (N, 1) para broadcast con vectores RGB
    t_ = t[:, np.newaxis]  # (N, 1)

    # color(t) = a + b * cos(2π * (c*t + d))
    rgb = paleta.a + paleta.b * np.cos(2 * np.pi * (paleta.c * t_ + paleta.d))

    # Clamp a [0, 1]
    return np.clip(rgb, 0.0, 1.0)


def paleta_desde_audio(vector: np.ndarray) -> Paleta:
    """
    Genera una paleta coseno única desde el vector de features de audio.
    El mismo audio siempre genera la misma paleta (determinístico).
    """
    if len(vector) < 5:
        vector = np.pad(vector, (0, 5 - len(vector)), constant_values=0.5)

    rms, centroide, bajos, agudos, varianza = vector[:5]

    # Semilla reproducible
    seed = int((rms * 1e4 + centroide * 1e3 + bajos * 1e2 + agudos * 10 + varianza) * 100) % (2**31)
    rng = np.random.default_rng(seed)

    # a=0.5 fijo: con el boost de saturación del shader esto da primarios puros
    a = np.array([0.50, 0.50, 0.50])

    # b siempre alto para máxima saturación
    b = np.array([0.50, 0.50, 0.50])

    # c: frecuencia — centroide alto = colores más fríos, varianza = asimetría
    c_base = 0.8 + centroide * 0.4
    c = np.clip(rng.normal(c_base, 0.15, 3), 0.5, 2.0)

    # d: fase separada ~1/3 entre canales para colores vívidos,
    # desplazada hacia zona cálida si hay muchos bajos
    d_offset = bajos * 0.25
    base_d = rng.uniform(0, 1)
    d = np.array([base_d, base_d + 0.33, base_d + 0.67]) + d_offset
    d = d % 1.0  # Mantener en [0, 1]

    return Paleta(a=a, b=b, c=c, d=d, nombre='audio_paleta')


def paleta_preset_desde_audio(vector: np.ndarray) -> Paleta:
    """
    Elige una paleta predefinida basada en el carácter del audio.
    Más predecible que paleta_desde_audio(), útil para IFS predefinidos.
    """
    if len(vector) < 5:
        vector = np.pad(vector, (0, 5 - len(vector)), constant_values=0.5)

    rms, centroide, bajos, agudos, varianza = vector[:5]

    # Mapeo semántico: el sonido sugiere colores
    if bajos > 0.6:
        candidatas = ['fuego', 'dorado', 'lava', 'sunset']
    elif centroide > 0.6:
        candidatas = ['neon', 'aurora', 'acid', 'esmeralda']
    elif varianza > 0.5:
        candidatas = ['plasma', 'lava', 'acid', 'cosmic']
    else:
        candidatas = ['portal', 'prisma', 'aurora', 'cosmic', 'esmeralda']

    # Elegir determinísticamente
    hash_val = int(rms * 1000 + centroide * 100) % len(candidatas)
    nombre = candidatas[hash_val]
    return PALETAS[nombre].copiar()


def interpolar_paleta(p1: Paleta, p2: Paleta, t: float) -> Paleta:
    """
    Interpolación suave entre dos paletas.
    t=0 → p1, t=1 → p2
    """
    t_c = np.clip(t, 0.0, 1.0)
    return Paleta(
        a = p1.a * (1 - t_c) + p2.a * t_c,
        b = p1.b * (1 - t_c) + p2.b * t_c,
        c = p1.c * (1 - t_c) + p2.c * t_c,
        d = p1.d * (1 - t_c) + p2.d * t_c,
        nombre = p1.nombre if t_c < 0.5 else p2.nombre
    )


class GestorColor:
    """
    Mantiene el estado del color con tres capas de variación:

    1. Transición suave entre paletas (al cambiar de shader o mood).
    2. Respiración: el offset de `t` se mueve con el RMS (el color "late").
    3. Micro-variación por audio: pequeño desplazamiento de `d` reactivo al
       centroide espectral, acotado por el rango de variación del mood activo.
       Esto hace que los colores se muevan levemente al ritmo de la música
       sin salir de la zona cromática del mood elegido.
    """

    ALPHA_RESPIRACION = 0.02    # Qué tan rápido respira

    def __init__(self):
        self.paleta_actual   = PALETAS['aurora'].copiar()
        self.paleta_objetivo = PALETAS['aurora'].copiar()
        self._offset         = 0.0       # Posición actual en la paleta
        self._velocidad      = 0.0008    # Velocidad del offset (~20s por ciclo)
        self._t_transicion   = 1.0       # Progreso de transición [0,1]
        self._duracion_trans = 0.0       # Duración de la transición en segundos

        # --- Mood ---
        self._mood_nombre    = None      # nombre del mood activo (str o None)
        self._mood_paletas   = []        # lista de nombres de paletas del mood
        self._mood_idx       = 0         # índice actual en la rotación del mood
        self._variacion_rango = 0.0      # máximo |Δd| permitido por el mood

        # --- Micro-variación por audio ---
        # Δd por canal: se mueve suavemente hacia un target reactivo al audio.
        # Valores en [-variacion_rango, +variacion_rango].
        self._d_var = np.zeros(3)

    # ------------------------------------------------------------------
    # Mood
    # ------------------------------------------------------------------

    def configurar_mood(self, mood_nombre: str):
        """
        Activa un mood: carga su grupo de paletas y rango de variación.
        Inicia transición hacia la primera paleta del mood.
        """
        if mood_nombre not in MOODS:
            return
        mood = MOODS[mood_nombre]
        self._mood_nombre    = mood_nombre
        self._mood_paletas   = mood['paletas']
        self._variacion_rango = mood['variacion']
        self._mood_idx       = 0
        primera = PALETAS[self._mood_paletas[0]].copiar()
        self.iniciar_transicion(primera, duracion_seg=2.0)

    def siguiente_paleta_mood(self):
        """
        Retorna la siguiente paleta del mood activo.
        — Mood 'random': escoge una paleta al azar de las 14 disponibles,
          evitando repetir la que acaba de usarse.
        — Otros moods: rota en orden circular por las paletas del grupo.
        Retorna None si no hay mood configurado.
        """
        if not self._mood_paletas:
            return None

        if self._mood_nombre == 'random':
            # Excluir la paleta actual para garantizar cambio visual
            actual = self._mood_paletas[self._mood_idx]
            candidatas = [p for p in self._mood_paletas if p != actual]
            elegida = _random.choice(candidatas)
            self._mood_idx = self._mood_paletas.index(elegida)
        else:
            self._mood_idx = (self._mood_idx + 1) % len(self._mood_paletas)

        return PALETAS[self._mood_paletas[self._mood_idx]].copiar()

    @property
    def mood_activo(self):
        return self._mood_nombre

    # ------------------------------------------------------------------
    # Ciclo de vida
    # ------------------------------------------------------------------

    def iniciar_transicion(self, nueva_paleta: Paleta, duracion_seg: float):
        """Inicia una transición suave hacia una nueva paleta."""
        self.paleta_objetivo = nueva_paleta
        self._t_transicion   = 0.0
        self._duracion_trans = max(duracion_seg, 0.1)

    def actualizar(self, dt: float, rms: float, features=None):
        """
        Actualiza el estado del color cada frame.

        features: objeto AudioFeatures opcional. Si se pasa, activa la
                  micro-variación reactiva al audio (centroide → desplaza d).
        """
        # 1. Respiración: la velocidad del offset sube con el RMS
        vel_target  = 0.0004 + rms * 0.0012
        self._velocidad = (self._velocidad * (1 - self.ALPHA_RESPIRACION) +
                           vel_target * self.ALPHA_RESPIRACION)
        self._offset = (self._offset + self._velocidad * dt * 60) % 1.0

        # 2. Avanzar transición de paleta
        if self._t_transicion < 1.0 and self._duracion_trans > 0:
            self._t_transicion = min(
                self._t_transicion + dt / self._duracion_trans, 1.0
            )
            if self._t_transicion >= 1.0:
                self.paleta_actual = self.paleta_objetivo.copiar()

        # 3. Micro-variación de d por audio (solo si mood activo y features disponibles)
        if features is not None and self._variacion_rango > 0.0:
            centroide = getattr(features, 'centroide', 0.5)
            # Target: shift proporcional al centroide, diferente por canal
            # para que los tres canales se muevan de forma ligeramente independiente.
            target = centroide * self._variacion_rango * np.array([0.50, 0.35, 0.22])
            # Suavizado lento → cambios graduales, no abruptos
            alpha = 0.015 * dt * 60
            self._d_var += (target - self._d_var) * alpha
            self._d_var = np.clip(self._d_var, -self._variacion_rango, self._variacion_rango)

    def paleta_interpolada(self) -> Paleta:
        """
        Retorna la paleta actual con transición + micro-variación aplicadas.
        """
        if self._t_transicion >= 1.0:
            base = self.paleta_objetivo
        else:
            t = self._t_transicion
            t_ease = t * t * (3 - 2 * t)   # ease in-out cúbico
            base = interpolar_paleta(self.paleta_actual, self.paleta_objetivo, t_ease)

        # Aplicar micro-variación de d si hay mood activo
        if self._variacion_rango > 0.0 and np.any(self._d_var != 0):
            return Paleta(
                a=base.a, b=base.b, c=base.c,
                d=(base.d + self._d_var) % 1.0,
                nombre=base.nombre,
            )
        return base

    def colorear_puntos(self, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
        """
        Asigna colores a una nube de puntos (xs, ys) en [-1, 1].
        Retorna array (N, 3) uint8 con colores RGB.
        """
        angulo = (np.arctan2(ys, xs) / (2 * np.pi) + 0.5)
        r = np.sqrt(xs**2 + ys**2)
        t = (angulo * 0.65 + r * 0.35 + self._offset) % 1.0

        paleta = self.paleta_interpolada()
        rgb_f = evaluar_paleta(paleta, t)
        return (rgb_f * 255).astype(np.uint8)

    def completar_transicion(self):
        """Llama esto cuando la transición termina para limpiar estado."""
        self.paleta_actual = self.paleta_objetivo.copiar()
        self._t_transicion = 1.0
