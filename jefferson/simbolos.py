"""Símbolos básicos del sistema Jefferson usados por la paleta del editor.

Referencia: Jefferson, G. (2004). Glossary of transcript symbols with an
introduction. En G. H. Lerner (Ed.), Conversation analysis: Studies from the
first generation (pp. 13-31). John Benjamins.
https://doi.org/10.1075/pbns.125.02jef

Cada símbolo se define como (botón, antes, después, qué registra). Si "después"
no está vacío, el símbolo envuelve el texto seleccionado en el editor.

Convención de texto plano: como un archivo .txt no admite subrayado, el énfasis
se escribe entre guiones bajos (_palabra_). Al exportar a Word se convierte en
subrayado real.
"""

SIMBOLOS = [
    ("[ ]", "[", "]", "Inicio y fin de un solapamiento entre hablantes"),
    ("=", "=", "", "Enganche: un turno sigue a otro sin pausa"),
    ("(0.5)", "(0.5)", "", "Pausa medida en segundos y décimas"),
    ("(.)", "(.)", "", "Micropausa, menor de dos décimas de segundo"),
    (":", ":", "", "Alargamiento del sonido anterior"),
    ("↑", "↑", "", "Subida marcada de la entonación"),
    ("↓", "↓", "", "Bajada marcada de la entonación"),
    ("_énfasis_", "_", "_", "Énfasis (subrayado en Word)"),
    ("°bajo°", "°", "°", "Volumen más bajo que el habla que la rodea"),
    (">rápido<", ">", "<", "Habla más rápida"),
    ("<lento>", "<", ">", "Habla más lenta"),
    (".hh", ".hh", "", "Inspiración audible"),
    ("hh", "hh", "", "Espiración audible"),
    ("( )", "( ", ")", "Fragmento inaudible o transcripción dudosa"),
    ("((comentario))", "((", "))", "Comentario del transcriptor: risas, gestos, acciones"),
]

REFERENCIA = (
    "Jefferson, G. (2004). Glossary of transcript symbols with an introduction. "
    "En G. H. Lerner (Ed.), Conversation analysis: Studies from the first generation "
    "(pp. 13-31). John Benjamins. https://doi.org/10.1075/pbns.125.02jef"
)


def tabla_simbolos():
    """Filas (símbolo, qué registra) para mostrar o exportar."""
    filas = []
    for boton, _antes, _despues, descripcion in SIMBOLOS:
        filas.append((boton, descripcion))
    filas.append(("PALABRA", "Volumen más alto que el habla que la rodea"))
    filas.append((". , ?", "Entonación descendente, continuativa y ascendente (no son puntuación)"))
    return filas
