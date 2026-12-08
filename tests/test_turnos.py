"""Construcción de turnos, lectura de texto y numeración. Datos sintéticos inventados."""
from jefferson.turnos import (Palabra, Segmento, construir_turnos, leer_transcripcion, numerar,
                              quitar_puntuacion, turnos_a_texto)


def seg(ini, fin, h, palabras):
    ps = [Palabra(a, b, t) for a, b, t in palabras]
    return Segmento(ini, fin, h, " ".join(p.texto for p in ps), ps)


def test_pausas_dentro_del_turno():
    s = seg(0.0, 3.0, "E", [(0.0, 0.4, "y"), (1.0, 1.4, "entonces"), (1.55, 2.0, "qué"), (2.05, 3.0, "pasó")])
    (t,) = construir_turnos([s])
    assert t.texto == "y (0.6) entonces (.) qué pasó"


def test_silencio_entre_turnos_en_linea_propia():
    a = seg(0.0, 1.0, "E", [(0.0, 1.0, "cuéntame")])
    b = seg(2.4, 3.0, "P1", [(2.4, 3.0, "bueno")])
    turnos = construir_turnos([a, b])
    assert [(t.hablante, t.texto) for t in turnos] == [("E", "cuéntame"), ("", "(1.4)"), ("P1", "bueno")]
    assert turnos[1].es_silencio


def test_segmentos_seguidos_del_mismo_hablante_se_unen():
    a = seg(0.0, 1.0, "P1", [(0.0, 1.0, "primero")])
    b = seg(1.8, 2.5, "P1", [(1.8, 2.5, "después")])
    (t,) = construir_turnos([a, b])
    assert t.texto == "primero (0.8) después"
    assert (t.inicio, t.fin) == (0.0, 2.5)


def test_solapamiento_aproximado():
    a = seg(0.0, 2.0, "P1", [(0.0, 0.5, "yo"), (0.5, 1.0, "creo"), (1.0, 1.4, "que"), (1.4, 2.0, "fue")])
    b = seg(1.5, 1.9, "E", [(1.5, 1.9, "mhm")])
    turnos = construir_turnos([a, b])
    assert turnos[0].texto == "yo creo que [fue]"
    assert turnos[1].texto == "[mhm]"


def test_sin_solapamientos_si_se_desactiva():
    a = seg(0.0, 2.0, "P1", [(0.0, 1.0, "yo"), (1.0, 2.0, "creo")])
    b = seg(1.5, 2.5, "E", [(1.5, 2.5, "ajá")])
    turnos = construir_turnos([a, b], solapamientos=False)
    assert "[" not in turnos_a_texto(turnos)


def test_segmento_sin_tiempos_por_palabra():
    s = Segmento(0.0, 2.0, "E", "texto editado a mano")
    (t,) = construir_turnos([s])
    assert t.texto == "texto editado a mano"


def test_quitar_puntuacion():
    assert quitar_puntuacion("¿Y entonces, qué pasó?") == "Y entonces qué pasó"


def test_leer_transcripcion():
    texto = (
        "# encabezado que se ignora\n"
        "E: ¿cómo empezó\n"
        "   el proyecto?\n"
        "(1.2)\n"
        "P1: bueno: (.) no sé\n"
        "sin etiqueta tras silencio\n"
    )
    turnos = leer_transcripcion("(0.5)\n" + texto)
    assert [(t.hablante, t.texto) for t in turnos] == [
        ("", "(0.5)"), ("E", "¿cómo empezó el proyecto?"), ("", "(1.2)"),
        ("P1", "bueno: (.) no sé sin etiqueta tras silencio"),
    ]
    assert turnos[1].linea == 3


def test_leer_transcripcion_numerada():
    texto = "01 E:  hola\n02     (0.8)\n03 P1: sí 2010 fue\n04      el año"
    turnos = leer_transcripcion(texto)
    assert [(t.hablante, t.texto) for t in turnos] == [("E", "hola"), ("", "(0.8)"), ("P1", "sí 2010 fue el año")]


def test_no_borra_numeros_de_habla_si_no_esta_numerada():
    turnos = leer_transcripcion("P1: en el año\n2010 todo cambió")
    assert turnos[0].texto == "en el año 2010 todo cambió"


def test_numerar_lineas():
    turnos = leer_transcripcion("E: hola\n(0.8)\nP1: " + "palabra " * 20)
    lineas = numerar(turnos, ancho=40)
    assert lineas[0] == "01 E:  hola"
    assert lineas[1] == "02     (0.8)"
    assert lineas[2].startswith("03 P1: palabra")
    assert lineas[3].startswith("04     palabra")
    assert all(len(l) <= 40 for l in lineas)


def test_numerar_alinea_solapamiento():
    turnos = leer_transcripcion("P1: yo creo que [fue\nE: [mhm")
    l1, l2 = numerar(turnos)
    assert l1.index("[") == l2.index("[")
