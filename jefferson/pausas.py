"""Conversión de silencios medidos a notación Jefferson.

- Pausa medida: segundos con una décima entre paréntesis, por ejemplo (0.5) o (1.2).
- Micropausa: (.) para silencios menores de dos décimas de segundo.
- Por debajo de un umbral mínimo no se marca nada: las marcas temporales de un
  reconocedor automático no tienen precisión suficiente para silencios tan breves.
"""
import re
from decimal import ROUND_HALF_UP, Decimal

MICROPAUSA = 0.2      # segundos: por debajo se escribe (.)
UMBRAL_MINIMO = 0.1   # segundos: por debajo no se marca pausa

# Pausa bien formada: (.) o (N.N) con una sola décima.
PAUSA_VALIDA = re.compile(r"^\((?:\.|\d+\.\d)\)$")
# Grupo entre paréntesis que parece una pausa (números, puntos, comas, "s").
PAUSA_CANDIDATA = re.compile(
    r"\(\s*(?P<num>\d*[.,]?\d*)\s*(?P<unidad>s|seg|segs|segundos?)?\.?\s*\)",
    re.IGNORECASE,
)


def redondear_decima(segundos):
    """Redondea a una décima con la regla escolar (0.25 -> 0.3)."""
    return Decimal(str(segundos)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def formato_pausa(segundos, micropausa=MICROPAUSA, umbral=UMBRAL_MINIMO):
    """Devuelve la marca Jefferson de un silencio, o "" si es demasiado breve.

    >>> formato_pausa(0.15)
    '(.)'
    >>> formato_pausa(1.24)
    '(1.2)'
    """
    if segundos is None:
        return ""
    s = float(segundos)
    if s < 0:
        raise ValueError("Una pausa no puede durar menos de cero segundos.")
    if s < umbral:
        return ""
    if s < micropausa:
        return "(.)"
    return f"({redondear_decima(s)})"


def es_pausa_valida(marca):
    return bool(PAUSA_VALIDA.match(marca.strip()))


def normalizar_pausas(texto):
    """Corrige pausas escritas con formatos frecuentes pero no estándar.

    (0,5) -> (0.5) · (.5) -> (0.5) · ( 0.5 ) -> (0.5) · (0.5 s) -> (0.5)
    (2) -> (2.0) · (1.25) -> (1.3)

    Devuelve (texto_corregido, número_de_cambios). No toca (.) ni los
    paréntesis que contienen palabras.
    """
    cambios = 0

    def _arreglar(m):
        nonlocal cambios
        original = m.group(0)
        num = m.group("num").replace(",", ".")
        if num in ("", "."):
            # "( )" es inaudible; "(.)" ya es micropausa; "(. s)" se deja al validador.
            return original
        try:
            valor = float(num)
        except ValueError:
            return original
        nuevo = f"({redondear_decima(valor)})"
        if nuevo != original:
            cambios += 1
        return nuevo

    corregido = PAUSA_CANDIDATA.sub(_arreglar, texto)
    return corregido, cambios
