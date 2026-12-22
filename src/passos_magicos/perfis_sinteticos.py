"""Perfis sintéticos para demonstração (App, cliente e vídeo). Nenhum é um estudante real.

Os valores foram escolhidos à mão para ilustrar três situações típicas; não foram
copiados nem derivados de registros individuais da base.
"""

PERFIS = {
    "Intermediário": {
        "fase": 3, "idade": 12, "anos_no_programa": 2, "escola_publica": 1,
        "inde": 6.4, "pedra": "Ágata", "iaa": 8.0, "ieg": 6.0, "ips": 6.5, "ipp": 6.8,
        "ida": 5.2, "ipv": 6.1, "ian": 5.0, "mat": 5.0, "por": 5.5, "ing": None,
        "defasagem": -1, "inde_ano_anterior": 6.9, "pedra_ano_anterior": "Ágata",
    },
    "Atenção maior": {
        "fase": 3, "idade": 13, "anos_no_programa": 2, "escola_publica": 1,
        "inde": 5.1, "pedra": "Quartzo", "iaa": 8.0, "ieg": 4.0, "ips": 6.5, "ipp": 6.8,
        "ida": 3.2, "ipv": 5.0, "ian": 2.5, "mat": 3.0, "por": 3.5, "ing": None,
        "defasagem": -3, "inde_ano_anterior": 5.8, "pedra_ano_anterior": "Quartzo",
    },
    "Trajetória estável": {
        "fase": 3, "idade": 11, "anos_no_programa": 3, "escola_publica": 1,
        "inde": 8.7, "pedra": "Topázio", "iaa": 8.0, "ieg": 9.5, "ips": 6.5, "ipp": 6.8,
        "ida": 8.9, "ipv": 8.6, "ian": 10.0, "mat": 9.0, "por": 8.8, "ing": None,
        "defasagem": 0, "inde_ano_anterior": 8.4, "pedra_ano_anterior": "Topázio",
    },
}
