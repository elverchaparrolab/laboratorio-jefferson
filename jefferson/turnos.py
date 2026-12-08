"""Turnos de habla: construcción desde segmentos con tiempos, lectura de texto
pegado y numeración de líneas al estilo del análisis de la conversación.

Formato de texto que entiende el laboratorio:

    E:  ¿cómo empezó (0.4) el proyecto?
        (1.2)
    P1: bueno (.) yo creo que [fue en
    E:                        [en dos mil diez

- Cada turno empieza con la etiqueta del hablante seguida de dos puntos y un espacio.
  La etiqueta empieza con mayúscula o número (E, P1, Ana, Entrevistadora).
- Las líneas que siguen sin etiqueta continúan el turno anterior.
- Una línea que solo contiene una pausa, como (1.2), es un silencio entre turnos.
- Se ignoran los números de línea al inicio y las líneas que empiezan con #.
"""
import re
import textwrap
from dataclasses import dataclass, field
from typing import List, Optional

from .pausas import MICROPAUSA, UMBRAL_MINIMO, formato_pausa


@dataclass
class Palabra:
    inicio: float
    fin: float
    texto: str


@dataclass
class Segmento:
    inicio: float
    fin: float
    hablante: str
    texto: str
    palabras: Optional[List[Palabra]] = None


@dataclass
class Turno:
    hablante: str            # "" para una línea de silencio entre turnos
    texto: str
    inicio: Optional[float] = None
    fin: Optional[float] = None
    linea: Optional[int] = None  # línea de origen cuando se lee de un texto

    @property
    def es_silencio(self):
        return self.hablante == ""


PUNTUACION = re.compile(r"[.,;:!?¡¿«»“”\"…]")


def quitar_puntuacion(texto):
    """Quita la puntuación ortográfica del reconocedor automático.

    En Jefferson el punto, la coma y la interrogación marcan entonación y los dos
    puntos marcan alargamiento; la puntuación ortográfica de un reconocedor no mide
    eso, así que se retira y la entonación se marca escuchando el audio.
    """
    return re.sub(r"\s{2,}", " ", PUNTUACION.sub("", texto)).strip()


def _pseudopalabras(seg):
    """Reparte el texto del segmento en tramos iguales cuando no hay tiempos por palabra."""
    fichas = seg.texto.split()
    if not fichas:
        return []
    paso = max(seg.fin - seg.inicio, 0) / len(fichas)
    return [
        Palabra(seg.inicio + i * paso, seg.inicio + (i + 1) * paso, f)
        for i, f in enumerate(fichas)
    ]


def _marcar_solapamientos(segs, palabras, umbral):
    """Devuelve, por segmento, los índices de palabra que abren y cierran solapamiento."""
    abre = [set() for _ in segs]
    cierra = [set() for _ in segs]
    for j, b in enumerate(segs):
        for i in range(j):
            a = segs[i]
            if a.hablante == b.hablante:
                continue
            ini = b.inicio
            fin = min(a.fin, b.fin)
            if fin - ini < umbral or not palabras[i] or not palabras[j]:
                continue
            # En el segmento que ya estaba sonando.
            pa = palabras[i]
            k0 = next((k for k, p in enumerate(pa) if p.fin > ini), None)
            k1 = max((k for k, p in enumerate(pa) if p.inicio < fin), default=None)
            # En el segmento que entra encima.
            pb = palabras[j]
            m1 = max((k for k, p in enumerate(pb) if p.inicio < fin), default=0)
            if k0 is None or k1 is None or k1 < k0:
                continue
            abre[i].add(k0)
            cierra[i].add(k1)
            abre[j].add(0)
            cierra[j].add(m1)
    return abre, cierra


def _render(palabras, abre, cierra, umbral, micropausa):
    partes = []
    for k, p in enumerate(palabras):
        if k > 0:
            marca = formato_pausa(max(p.inicio - palabras[k - 1].fin, 0), micropausa, umbral)
            if marca:
                partes.append(marca)
        t = p.texto.strip()
        if k in abre:
            t = "[" + t
        if k in cierra:
            t = t + "]"
        partes.append(t)
    return " ".join(x for x in partes if x)


def construir_turnos(segmentos, umbral=UMBRAL_MINIMO, micropausa=MICROPAUSA, solapamientos=True):
    """Convierte segmentos con tiempos en turnos con notación Jefferson.

    - Pausas dentro del turno: se miden entre palabras (o entre segmentos seguidos
      del mismo hablante) y se escriben en línea: (0.6), (.).
    - Silencios entre turnos de hablantes distintos: línea propia, (1.4).
    - Solapamientos: si un segmento empieza antes de que termine el de otro
      hablante, se marcan con [ ] de forma aproximada según los tiempos.
    """
    segs = sorted(segmentos, key=lambda s: (s.inicio, s.fin))
    palabras = [s.palabras if s.palabras else _pseudopalabras(s) for s in segs]
    if solapamientos:
        abre, cierra = _marcar_solapamientos(segs, palabras, umbral)
    else:
        abre = cierra = [set() for _ in segs]

    turnos = []
    fin_max = None
    for i, s in enumerate(segs):
        texto = _render(palabras[i], abre[i], cierra[i], umbral, micropausa)
        if not texto:
            continue
        actual = turnos[-1] if turnos else None
        hueco = None if fin_max is None else s.inicio - fin_max
        if actual is not None and not actual.es_silencio and actual.hablante == s.hablante:
            marca = formato_pausa(max(s.inicio - actual.fin, 0), micropausa, umbral)
            actual.texto = " ".join(x for x in (actual.texto, marca, texto) if x)
            actual.fin = max(actual.fin, s.fin)
        else:
            if hueco is not None and hueco > 0:
                marca = formato_pausa(hueco, micropausa, umbral)
                if marca:
                    turnos.append(Turno("", marca, fin_max, s.inicio))
            turnos.append(Turno(s.hablante, texto, s.inicio, s.fin))
        fin_max = s.fin if fin_max is None else max(fin_max, s.fin)
    return turnos


# ---------------------------------------------------------------------------
# Lectura de texto pegado
# ---------------------------------------------------------------------------
NUMERO_LINEA = re.compile(r"^\s*\d{1,5}(?:\s+|$)")
ETIQUETA = re.compile(
    r"^(?P<h>[A-ZÁÉÍÓÚÑ0-9][\wÁÉÍÓÚÑáéíóúñü.\-]{0,24}(?: [\wÁÉÍÓÚÑáéíóúñü.\-]{1,20}){0,2})"
    r":(?:\s+|$)(?P<t>.*)$"
)
SOLO_PAUSA = re.compile(r"^\((?:\.|\d+(?:[.,]\d+)?)\)$")


def leer_transcripcion(texto):
    """Lee un texto con turnos HABLANTE: habla y devuelve la lista de turnos."""
    turnos = []
    brutas = (texto or "").splitlines()
    llenas = [b for b in brutas if b.strip()]
    # Solo se quitan números de línea si casi todas las líneas los traen;
    # así no se borra un número dicho al comienzo de una línea de habla.
    numerado = bool(llenas) and sum(bool(NUMERO_LINEA.match(b)) for b in llenas) >= 0.8 * len(llenas)
    for n, bruta in enumerate(brutas, start=1):
        linea = (NUMERO_LINEA.sub("", bruta, count=1) if numerado else bruta).strip()
        if not linea or linea.startswith("#"):
            continue
        m = ETIQUETA.match(linea)
        if SOLO_PAUSA.match(linea):
            turnos.append(Turno("", linea, linea=n))
        elif m:
            turnos.append(Turno(m.group("h").strip(), m.group("t").strip(), linea=n))
        elif turnos and not turnos[-1].es_silencio:
            turnos[-1].texto = (turnos[-1].texto + " " + linea).strip()
        else:
            # Habla sin etiqueta al comienzo o después de un silencio.
            turnos.append(Turno("?", linea, linea=n))
    return turnos


def turnos_a_texto(turnos):
    """Texto editable (sin numerar): un turno por línea."""
    lineas = []
    for t in turnos:
        lineas.append(t.texto if t.es_silencio else f"{t.hablante}: {t.texto}")
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Numeración de líneas
# ---------------------------------------------------------------------------
def numerar(turnos, ancho=72):
    """Devuelve las líneas numeradas, con etiquetas alineadas y turnos partidos.

    Si un turno empieza con [ y la línea anterior de otro hablante tiene [, se
    desplaza para alinear visualmente el inicio del solapamiento.
    """
    etiquetas = [f"{t.hablante}:" for t in turnos if not t.es_silencio]
    ancho_etq = max((len(e) for e in etiquetas), default=2)
    filas = []  # (etiqueta, texto, hablante del turno)
    for t in turnos:
        etq = "" if t.es_silencio else f"{t.hablante}:"
        sangria = ""
        if t.texto.startswith("[") and filas and filas[-1][2] not in ("", t.hablante):
            col = filas[-1][1].rfind("[")
            if col > 0:
                sangria = " " * col
        cuerpo = textwrap.wrap(
            t.texto, width=max(ancho - ancho_etq - 1, 20), initial_indent=sangria,
            break_long_words=False, break_on_hyphens=False,
        ) or [""]
        filas.append((etq, cuerpo[0], t.hablante))
        for resto in cuerpo[1:]:
            filas.append(("", resto, t.hablante))
    total = len(filas)
    ancho_num = max(len(str(total)), 2)
    return [
        f"{i:0{ancho_num}d} {etq:<{ancho_etq}} {txt}".rstrip()
        for i, (etq, txt, _h) in enumerate(filas, start=1)
    ]
