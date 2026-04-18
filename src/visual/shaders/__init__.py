"""Shaders de fractal para Samsara."""
from .tunnel            import TunnelShader
from .polygon_tunnel    import PolygonTunnelShader
from .newton            import NewtonShader
from .fbm_warp          import FbmWarpShader
from .kifs              import KIFSShader
from .voronoi           import VoronoiShader
from .rain_surface      import RainSurfaceShader
from .neon_grid         import NeonGridShader
# Nuevos shaders relajantes (reemplazan los 3D cavernosos)
from .warp_streaks      import WarpStreaksShader
from .geo_bloom         import GeoBloomShader
from .plasma            import PlasmaShader
from .aurora            import AuroraShader
from .lissajous         import LissajousShader
from .mandala           import MandalaShader

# Orden del ciclo: alterna tipo de movimiento para máxima variedad.
# 14 shaders × 3 min ≈ 42 min de rotación completa.
#
#  fluido → espacial → cristal → geométrico → plasma → fluido2 →
#  aurora → agua → Lissajous → neón → formas → mandala →
#  túnel → polígono
SHADERS_DEFAULT = [
    FbmWarpShader,         # 2D — domain warp fluido
    WarpStreaksShader,     # 2D — viaje estelar warp (espacial, relajante)
    VoronoiShader,         # 2D — células cristalinas
    GeoBloomShader,        # 2D — formas geométricas creciendo del centro
    PlasmaShader,          # 2D — plasma clásico orgánico
    TunnelShader,          # 2D — túnel circular con ondas
    AuroraShader,          # 2D — aurora boreal procedural
    RainSurfaceShader,     # 2D — gotas en superficie reflectante
    LissajousShader,       # 2D — figuras de Lissajous / Spirograph
    NeonGridShader,        # 2D — rejilla neón estilo Tron
    NewtonShader,          # 2D — cuencas de atracción Newton
    MandalaShader,         # 2D — mandala geométrico rotante
    KIFSShader,            # 3D — kaleidoscopio IFS
    PolygonTunnelShader,   # 2D — túnel poligonal
]

__all__ = [
    'TunnelShader', 'PolygonTunnelShader',
    'NewtonShader', 'FbmWarpShader',
    'KIFSShader', 'VoronoiShader', 'RainSurfaceShader', 'NeonGridShader',
    'WarpStreaksShader', 'GeoBloomShader', 'PlasmaShader',
    'AuroraShader', 'LissajousShader', 'MandalaShader',
    'SHADERS_DEFAULT',
]
