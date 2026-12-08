"""Validador de notación Jefferson. Transcripciones sintéticas inventadas."""
from jefferson.validador import AVISO, ERROR, resumen, validar

LIMPIA = """E: y cuando llegaste (0.6) qué encontraste?
(1.4)
P1: bueno (.) el pa:tio >todo lleno< de [gente]
E: [mhm]
P1: y yo °no sabía° <despacio> ((risas)) .hh
E: _nadie_ te recibió=
P1: =NADIE ( ) fue raro"""


def tipos(texto):
    return [(h.tipo, h.linea) for h in validar(texto)]


def mensajes(texto):
    return " ".join(h.mensaje for h in validar(texto))


def test_transcripcion_limpia_sin_hallazgos():
    assert validar(LIMPIA) == []
    assert "Sin problemas" in resumen([])


def test_corchete_sin_cerrar_es_aviso():
    h = validar("P1: yo [creo\nE: [ajá]")
    assert [(x.tipo, x.linea) for x in h] == [(AVISO, 1)]


def test_cierre_sin_apertura_es_error():
    assert (ERROR, 1) in tipos("P1: yo creo] que\nE: ajá")


def test_solapamiento_sin_pareja_en_otro_hablante():
    assert "turno vecino" in mensajes("P1: yo [creo]\nE: ajá")


def test_grado_sin_pareja():
    assert tipos("E: hola\nP1: °no sé") == [(ERROR, 2)]


def test_velocidad_desbalanceada():
    assert "habla rápida" in mensajes("P1: >muy rápido y sigue")
    assert "habla lenta" in mensajes("P1: <muy lento y sigue")
    assert validar("P1: >rápido< y <lento>") == []


def test_pausas_mal_formadas():
    m = mensajes("P1: eh (0,5) bueno (5 s) ya (1.25)")
    assert "(0,5)" in m and "(0.5)" in m
    assert "(5 s)" in m and "(5.0)" in m
    assert "(1.25)" in m
    assert all(h.tipo == ERROR for h in validar("P1: eh (0,5) bueno"))


def test_pausa_cero_es_aviso():
    assert tipos("P1: eh (0.0) bueno") == [(AVISO, 1)]


def test_comentario_sin_cerrar():
    assert "((" in mensajes("P1: ((risas y sigue")


def test_parentesis_sin_cerrar():
    assert "sin cerrar" in mensajes("P1: (dudoso y sigue")


def test_enganche_sin_pareja():
    assert "enganche" in mensajes("E: y entonces=\nP1: bueno")
    assert "enganche" in mensajes("E: y entonces\nP1: =bueno")


def test_signos_de_apertura_y_linea_sin_etiqueta():
    m = mensajes("sin etiqueta\nE: ¿qué tal?")
    assert "etiqueta" in m and "¿" in m


def test_numero_de_linea_del_hallazgo():
    texto = "E: uno\n(0.5)\nP1: dos\nE: tres °bajo"
    assert tipos(texto) == [(ERROR, 4)]
