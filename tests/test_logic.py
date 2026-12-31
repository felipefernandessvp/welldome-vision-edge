from agent.logic import Reading, TrackManager, fix_format, is_plate, norm


def leitura(t, texto, conf=0.9, cx=0.5, cy=0.6, w=0.10):
    return Reading(t=t, text=texto, conf=conf, cx=cx, cy=cy, w=w)


def test_normaliza_e_corrige_formato():
    assert norm("abc-1d23") == "ABC1D23"
    assert fix_format("8BC1D23") == "BBC1D23"   # 8 na posicao de letra
    assert fix_format("ABCID23") == "ABC1D23"   # I na posicao de digito
    assert fix_format("ABC1D2B") == "ABC1D28"   # B na posicao de digito
    assert fix_format("ABC1O23") == "ABC1O23"   # posicao 5 (4) aceita letra e digito: nao mexe
    assert is_plate("abc 1d23") and is_plate("ABC1234") and not is_plate("ABC1D2E") and not is_plate("AB1")
    assert is_plate("ABCD123")  # o D na posicao de digito e corrigido para 0 (ABC0123)


def test_consenso_corrige_leitura_ruim_por_votacao():
    tm = TrackManager(min_conf=0.5)
    ts = [0.0, 0.25, 0.5, 0.75, 1.0]
    for t, txt in zip(ts, ["ABC1D23", "ABC1D23", "A8C1D23", "ABC1D23", "ABC1023"]):
        tm.update(t, [leitura(t, txt)])
    ev = tm.finalize(10.0)
    assert len(ev) == 1
    assert ev[0]["candidates"][0]["plate"] == "ABC1D23"
    assert len(ev[0]["candidates"]) >= 2  # as outras leituras viram candidatos para o servidor


def test_sentido_aproximando_e_afastando():
    for quando, widths, esperado in [
        ("approaching", [0.08, 0.09, 0.11, 0.13, 0.15], "entrada"),
        ("approaching", [0.15, 0.13, 0.11, 0.09, 0.08], "saida"),
        ("receding", [0.15, 0.13, 0.11, 0.09, 0.08], "entrada"),
    ]:
        tm = TrackManager(entrada_when=quando)
        for i, w in enumerate(widths):
            tm.update(i * 0.25, [leitura(i * 0.25, "ABC1D23", w=w)])
        assert tm.finalize(20.0)[0]["direction"] == esperado


def test_sentido_horizontal_e_indefinido_quando_parado():
    tm = TrackManager(entrada_when="left_to_right")
    for i, cx in enumerate([0.2, 0.3, 0.45, 0.6, 0.7]):
        tm.update(i * 0.25, [leitura(i * 0.25, "ABC1D23", cx=cx)])
    assert tm.finalize(20.0)[0]["direction"] == "entrada"
    tm = TrackManager(entrada_when="left_to_right")
    for i in range(5):
        tm.update(i * 0.25, [leitura(i * 0.25, "ABC1D23", cx=0.5 + 0.005 * i)])
    assert tm.finalize(20.0)[0]["direction"] == "indef"


def test_trilha_so_fecha_depois_do_intervalo():
    tm = TrackManager()
    for i in range(3):
        tm.update(i * 0.25, [leitura(i * 0.25, "ABC1D23")])
    assert tm.finalize(1.5) == []            # carro ainda no quadro
    assert len(tm.finalize(5.0)) == 1        # sumiu: fecha


def test_dois_carros_viram_duas_trilhas():
    tm = TrackManager(min_conf=0.5)
    for i in range(4):
        t = i * 0.25
        tm.update(t, [leitura(t, "ABC1D23", cx=0.2), leitura(t, "XYZ9K88", cx=0.8)])
    assert {e["candidates"][0]["plate"] for e in tm.finalize(20.0)} == {"ABC1D23", "XYZ9K88"}


def test_ruido_e_cooldown():
    tm = TrackManager(min_conf=0.6, cooldown_s=60)
    tm.update(0.0, [leitura(0.0, "AB1", conf=0.9)])            # lixo: nao e placa
    tm.update(0.1, [leitura(0.1, "ABC1D23", conf=0.3)])        # confianca baixa
    assert tm.finalize(10.0) == []
    for t in (20.0, 20.25, 20.5):
        tm.update(t, [leitura(t, "ABC1D23")])
    assert len(tm.finalize(30.0)) == 1
    for t in (40.0, 40.25, 40.5):                               # mesmo carro parado: dentro do cooldown
        tm.update(t, [leitura(t, "ABC1D23")])
    assert tm.finalize(50.0) == []
    for t in (100.0, 100.25, 100.5):                            # depois do cooldown volta a registrar
        tm.update(t, [leitura(t, "ABC1D23")])
    assert len(tm.finalize(110.0)) == 1


def test_leitura_unica_precisa_ser_muito_confiavel():
    tm = TrackManager(min_conf=0.6)
    tm.update(0.0, [leitura(0.0, "ABC1D23", conf=0.7)])
    assert tm.finalize(10.0) == []
    tm.update(20.0, [leitura(20.0, "DEF2G34", conf=0.95)])
    assert len(tm.finalize(30.0)) == 1
