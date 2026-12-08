"""Conversor de pausas. Datos sintéticos."""
import pytest

from jefferson.pausas import es_pausa_valida, formato_pausa, normalizar_pausas


@pytest.mark.parametrize("segundos, marca", [
    (0.0, ""), (0.05, ""), (0.1, "(.)"), (0.19, "(.)"), (0.2, "(0.2)"),
    (0.25, "(0.3)"), (0.5, "(0.5)"), (1.24, "(1.2)"), (1.25, "(1.3)"), (2, "(2.0)"), (12.04, "(12.0)"),
])
def test_formato_pausa(segundos, marca):
    assert formato_pausa(segundos) == marca


def test_umbral_y_micropausa_configurables():
    assert formato_pausa(0.08, umbral=0.05) == "(.)"
    assert formato_pausa(0.25, micropausa=0.3) == "(.)"


def test_pausa_negativa_lanza_error():
    with pytest.raises(ValueError):
        formato_pausa(-0.3)


@pytest.mark.parametrize("entrada, salida", [
    ("eh (0,5) bueno", "eh (0.5) bueno"),
    ("eh (.5) bueno", "eh (0.5) bueno"),
    ("eh ( 0.5 ) bueno", "eh (0.5) bueno"),
    ("eh (0.5 s) bueno", "eh (0.5) bueno"),
    ("eh (2) bueno", "eh (2.0) bueno"),
    ("eh (1.25) bueno", "eh (1.3) bueno"),
])
def test_normalizar_pausas(entrada, salida):
    corregido, n = normalizar_pausas(entrada)
    assert corregido == salida
    assert n == 1


def test_normalizar_no_toca_lo_valido():
    texto = "sí (.) claro (0.5) ( ) ((risas)) (inaudible)"
    assert normalizar_pausas(texto) == (texto, 0)


@pytest.mark.parametrize("marca, valida", [
    ("(.)", True), ("(0.5)", True), ("(10.2)", True), ("(0,5)", False), ("(.5)", False), ("(1.25)", False), ("(2)", False),
])
def test_es_pausa_valida(marca, valida):
    assert es_pausa_valida(marca) is valida
