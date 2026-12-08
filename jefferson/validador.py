"""Validación de la notación Jefferson en una transcripción.

Distingue dos niveles:
- "error": la notación está rota (un símbolo de apertura sin cierre, una pausa
  mal escrita) y conviene corregirla antes de exportar.
- "aviso": algo que suele indicar un descuido, pero que puede ser una decisión
  del transcriptor (por ejemplo, no marcar el final de un solapamiento).

El validador no corrige nada por su cuenta: señala la línea y explica el problema.
"""
import re
from dataclasses import dataclass

from .pausas import PAUSA_CANDIDATA, es_pausa_valida, normalizar_pausas
from .turnos import leer_transcripcion

ERROR = "error"
AVISO = "aviso"


@dataclass
class Hallazgo:
    tipo: str
    linea: int
    hablante: str
    mensaje: str

    def como_fila(self):
        return [self.tipo, self.linea, self.hablante or "(silencio)", self.mensaje]


COMENTARIO = re.compile(r"\(\([^()]*\)\)")


def _pausas(texto):
    problemas = []
    for m in PAUSA_CANDIDATA.finditer(texto):
        marca = m.group(0)
        if marca.replace(" ", "") == "()":
            continue  # ( ) es fragmento inaudible
        if es_pausa_valida(marca):
            if marca == "(0.0)":
                problemas.append((AVISO, "La pausa (0.0) no mide nada; bórrala o usa (.) si hubo micropausa."))
            continue
        sugerida, _ = normalizar_pausas(marca)
        if sugerida != marca:
            problemas.append((ERROR, f"Pausa mal formada {marca}: escríbela como {sugerida} (segundos con una décima y punto decimal)."))
        else:
            problemas.append((ERROR, f"Pausa mal formada {marca}: usa (.) para micropausa o segundos con una décima, como (0.5)."))
    return problemas


def _parentesis(texto):
    problemas = []
    abre2, cierra2 = texto.count("(("), texto.count("))")
    if abre2 > cierra2:
        problemas.append((ERROR, "Hay (( sin su )) de cierre en un comentario del transcriptor."))
    elif cierra2 > abre2:
        problemas.append((ERROR, "Hay )) sin su (( de apertura."))
    sin_comentarios = COMENTARIO.sub("", texto)
    profundidad = 0
    for c in sin_comentarios:
        if c == "(":
            profundidad += 1
        elif c == ")":
            profundidad -= 1
            if profundidad < 0:
                break
    if abre2 == cierra2:
        if profundidad > 0:
            problemas.append((ERROR, "Hay un paréntesis ( sin cerrar."))
        elif profundidad < 0:
            problemas.append((ERROR, "Hay un paréntesis ) sin apertura."))
    return problemas


def _velocidad(texto):
    """> < marca habla rápida y < > habla lenta; cada apertura necesita su cierre."""
    pila = []
    for c in texto:
        if c not in "<>":
            continue
        if pila and ((pila[-1] == ">" and c == "<") or (pila[-1] == "<" and c == ">")):
            pila.pop()
        else:
            pila.append(c)
    problemas = []
    for c in pila:
        if c == ">":
            problemas.append((ERROR, "Hay > sin su < de cierre (habla rápida: >así<)."))
        else:
            problemas.append((ERROR, "Hay < sin su > de cierre (habla lenta: <así>). "
                                     "Si marcaste un arranque apresurado con < antes de una palabra, ignora este aviso."))
    return problemas


def _corchetes(texto):
    problemas = []
    abiertos = 0
    for c in texto:
        if c == "[":
            abiertos += 1
        elif c == "]":
            if abiertos == 0:
                problemas.append((ERROR, "Hay ] sin [ previo: el fin de un solapamiento necesita su inicio."))
            else:
                abiertos -= 1
    if abiertos:
        problemas.append((AVISO, "Hay [ sin ] de cierre: si conoces el final del solapamiento, márcalo con ]."))
    return problemas


def validar(texto):
    """Devuelve la lista de hallazgos, ordenada por línea."""
    turnos = leer_transcripcion(texto)
    hallazgos = []

    def agregar(turno, problemas):
        for tipo, msg in problemas:
            hallazgos.append(Hallazgo(tipo, turno.linea or 0, turno.hablante, msg))

    for t in turnos:
        x = t.texto
        agregar(t, _pausas(x))
        if t.es_silencio:
            continue
        if t.hablante == "?":
            agregar(t, [(AVISO, "Línea sin etiqueta de hablante: escribe el turno como HABLANTE: texto.")])
        agregar(t, _parentesis(x))
        if x.count("°") % 2:
            agregar(t, [(ERROR, "Hay un ° sin pareja: el habla en volumen bajo va entre dos °, como °así°.")])
        agregar(t, _velocidad(x))
        agregar(t, _corchetes(x))
        if x.count("_") % 2:
            agregar(t, [(AVISO, "Hay un _ sin pareja: el énfasis se escribe entre guiones bajos, como _así_.")])
        if "¿" in x or "¡" in x:
            agregar(t, [(AVISO, "¿ y ¡ no son símbolos Jefferson: la entonación ascendente se marca con ? al final "
                                "de la unidad y el volumen alto con MAYÚSCULAS.")])

    habla = [t for t in turnos if not t.es_silencio]
    for i, t in enumerate(habla):
        previo = habla[i - 1] if i > 0 else None
        siguiente = habla[i + 1] if i + 1 < len(habla) else None
        if "[" in t.texto:
            vecinos = [v for v in (previo, siguiente) if v is not None and v.hablante != t.hablante]
            if not any("[" in v.texto for v in vecinos):
                agregar(t, [(AVISO, "Este turno marca un solapamiento con [ pero el turno vecino de otro hablante no tiene [.")])
        if t.texto.rstrip().endswith("=") and not (siguiente and siguiente.texto.lstrip().startswith("=")):
            agregar(t, [(AVISO, "El turno termina con = (enganche) pero el siguiente no empieza con =.")])
        if t.texto.lstrip().startswith("=") and not (previo and previo.texto.rstrip().endswith("=")):
            agregar(t, [(AVISO, "El turno empieza con = (enganche) pero el anterior no termina con =.")])

    hallazgos.sort(key=lambda h: (h.linea, h.tipo != ERROR))
    return hallazgos


def resumen(hallazgos):
    errores = sum(h.tipo == ERROR for h in hallazgos)
    avisos = len(hallazgos) - errores
    if not hallazgos:
        return "Sin problemas de notación detectados. Revisa igual la transcripción contra el audio."
    return f"{errores} error(es) y {avisos} aviso(s). Revisa cada línea indicada."
