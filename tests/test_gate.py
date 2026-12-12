import pytest

from passos_magicos.gate import avaliar_criterios, carregar_gate, decidir_promocao


@pytest.fixture
def gate():
    return carregar_gate()


def metricas_boas(**ajustes):
    base = {
        "pr_auc_sobre_prevalencia": 3.5,
        "recall_threshold": 0.72,
        "precisao_sobre_prevalencia": 2.4,
        "brier_skill_score": 0.18,
        "menor_recall_segmento": 0.61,
        "desvio_pr_auc_repeticoes": 0.015,
        "contrato_aprovado": True,
        "ganho_pr_auc_sobre_melhor_baseline": 0.05,
        "ic_inferior_ganho_pr_auc_sobre_melhor_baseline": 0.01,
    }
    return {**base, **ajustes}


def test_gate_congelado_tem_os_criterios_do_plano(gate):
    assert gate["versao"] == 2
    a6 = gate["criterios_absolutos"]["A6"]
    assert a6["metrica"] == "desvio_pr_auc_repeticoes"
    assert (a6["limite"], len(a6["sementes"])) == (0.03, 5)
    assert set(gate["criterios_absolutos"]) == {"A1", "A2", "A3", "A4", "A5", "A6", "A7"}
    assert set(gate["criterio_superioridade"]) == {"S1"}
    assert gate["politica_threshold"]["custo_fn_sobre_fp"] == 3


def test_candidato_que_atende_tudo_e_promovido(gate):
    decisao = decidir_promocao(metricas_boas(), metricas_boas(), gate)
    assert decisao["promovido"] == "candidato"
    assert decisao["candidato"]["reprovados"] == []


def test_sem_ganho_significativo_promove_o_logistico(gate):
    candidato = metricas_boas(ic_inferior_ganho_pr_auc_sobre_melhor_baseline=-0.01)
    decisao = decidir_promocao(candidato, metricas_boas(), gate)
    assert decisao["promovido"] == "baseline_logistico"
    assert decisao["candidato"]["reprovados"] == ["S1"]


def test_nenhum_aprovado_nao_promove(gate):
    fraco = metricas_boas(recall_threshold=0.30, pr_auc_sobre_prevalencia=1.2)
    decisao = decidir_promocao(fraco, fraco, gate)
    assert decisao["promovido"] is None
    assert set(decisao["candidato"]["reprovados"]) >= {"A1", "A2"}


def test_metrica_ausente_reprova(gate):
    metricas = metricas_boas()
    del metricas["brier_skill_score"]
    resultado = avaliar_criterios(metricas, gate)
    assert not resultado["aprovado"]
    a4 = next(c for c in resultado["criterios"] if c["id"] == "A4")
    assert a4["motivo"] == "métrica ausente"


def test_contrato_reprovado_bloqueia(gate):
    resultado = avaliar_criterios(metricas_boas(contrato_aprovado=False), gate)
    assert resultado["reprovados"] == ["A7"]


@pytest.mark.parametrize(
    ("metrica", "valor_no_limite", "aprovado"),
    [
        ("recall_threshold", 0.60, True),
        ("desvio_pr_auc_repeticoes", 0.03, True),
        ("desvio_pr_auc_repeticoes", 0.031, False),
        ("brier_skill_score", 0.0, False),
    ],
)
def test_limites_exatos(gate, metrica, valor_no_limite, aprovado):
    resultado = avaliar_criterios(metricas_boas(**{metrica: valor_no_limite}), gate)
    assert resultado["aprovado"] is aprovado
