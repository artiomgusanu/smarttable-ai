"""Testes do histórico em SQLite (sem broker e sem servidor).

Correr a partir da pasta backend:
  python -m unittest discover -s tests -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import historico  # noqa: E402
from regras_logica import Saida  # noqa: E402

T0 = 1_731_770_000


def estado(mesa, valor, ts):
    return Saida(f"smarttable/mesa/{mesa}/estado", {"ts": ts, "estado": valor, "desde": ts}, True)


def alerta(tipo, cam, ts):
    return Saida("smarttable/alertas", {"ts": ts, "tipo": tipo, "cam": cam})


class BaseTeste(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.caminho = Path(self.pasta.name) / "teste.db"
        self.g = historico.Gravador(self.caminho)
        self.con = historico.abrir(self.caminho)

    def tearDown(self):
        self.con.close()
        self.g.fechar()
        self.pasta.cleanup()

    def gravar(self, *saidas):
        for s in saidas:
            self.g.gravar(s)


class TestGravarEConsultar(BaseTeste):
    def test_bd_vazia(self):
        self.assertEqual(historico.mesas(self.con), [])
        self.assertEqual(historico.eventos(self.con), [])
        self.assertFalse(historico.existe_mesa(self.con, 1))

    def test_grava_estado_e_alerta(self):
        self.gravar(estado(1, "ocupada", T0), alerta("camara_offline", 1, T0 + 5))
        ev = historico.eventos(self.con)
        self.assertEqual(len(ev), 2)
        self.assertEqual({k: ev[0][k] for k in ("ts", "tipo", "mesa", "cam", "valor")},
                         {"ts": T0 + 5, "tipo": "alerta", "mesa": None, "cam": 1,
                          "valor": "camara_offline"})
        self.assertEqual({k: ev[1][k] for k in ("ts", "tipo", "mesa", "cam", "valor")},
                         {"ts": T0, "tipo": "estado", "mesa": 1, "cam": None, "valor": "ocupada"})

    def test_eventos_filtro_por_mesa_e_limite(self):
        self.gravar(estado(1, "ocupada", T0), estado(2, "ocupada", T0 + 1),
                    estado(1, "livre", T0 + 2), alerta("camara_offline", 1, T0 + 3))
        self.assertEqual([e["valor"] for e in historico.eventos(self.con, mesa=1)],
                         ["livre", "ocupada"])
        self.assertEqual(len(historico.eventos(self.con, limite=2)), 2)
        self.assertEqual(historico.eventos(self.con, limite=2)[0]["ts"], T0 + 3)

    def test_mesas_estado_atual(self):
        self.gravar(estado(1, "ocupada", T0), estado(2, "ocupada", T0 + 1),
                    estado(1, "livre", T0 + 60))
        self.assertEqual(historico.mesas(self.con), [
            {"mesa": 1, "estado": "livre", "desde": T0 + 60},
            {"mesa": 2, "estado": "ocupada", "desde": T0 + 1},
        ])

    def test_desde_ignora_repeticao_depois_de_reiniciar_as_regras(self):
        # As regras reiniciaram e voltaram a gravar "ocupada": o início é o primeiro
        self.gravar(estado(1, "ocupada", T0), estado(1, "ocupada", T0 + 300))
        self.assertEqual(historico.mesas(self.con)[0]["desde"], T0)

    def test_persiste_depois_de_fechar(self):
        # Critério da Fase 6: os eventos persistem após reinício
        self.gravar(estado(1, "ocupada", T0))
        self.g.fechar()
        self.con.close()
        self.g = historico.Gravador(self.caminho)
        self.con = historico.abrir(self.caminho)
        self.assertEqual(historico.mesas(self.con)[0]["estado"], "ocupada")


class TestOcupacoes(BaseTeste):
    def test_periodo_fechado(self):
        self.gravar(estado(1, "ocupada", T0), estado(1, "livre", T0 + 600))
        self.assertEqual(historico.ocupacoes(self.con, 1, T0 + 1000),
                         [{"inicio": T0, "fim": T0 + 600, "duracao_s": 600}])

    def test_periodo_em_curso(self):
        self.gravar(estado(1, "ocupada", T0))
        self.assertEqual(historico.ocupacoes(self.con, 1, T0 + 90),
                         [{"inicio": T0, "fim": None, "duracao_s": 90}])

    def test_varios_periodos_mais_recente_primeiro(self):
        self.gravar(estado(1, "livre", T0), estado(1, "ocupada", T0 + 10),
                    estado(1, "livre", T0 + 70), estado(1, "ocupada", T0 + 100),
                    estado(1, "livre", T0 + 400))
        p = historico.ocupacoes(self.con, 1, T0 + 500)
        self.assertEqual([x["duracao_s"] for x in p], [300, 60])
        self.assertEqual(len(historico.ocupacoes(self.con, 1, T0 + 500, limite=1)), 1)

    def test_ocupada_repetida_nao_abre_periodo_novo(self):
        self.gravar(estado(1, "ocupada", T0), estado(1, "ocupada", T0 + 50),
                    estado(1, "livre", T0 + 100))
        self.assertEqual(historico.ocupacoes(self.con, 1, T0 + 200),
                         [{"inicio": T0, "fim": T0 + 100, "duracao_s": 100}])

    def test_so_livre_nao_tem_periodos(self):
        self.gravar(estado(1, "livre", T0))
        self.assertEqual(historico.ocupacoes(self.con, 1, T0 + 10), [])

    def test_mesas_nao_se_misturam(self):
        self.gravar(estado(1, "ocupada", T0), estado(2, "ocupada", T0 + 5),
                    estado(1, "livre", T0 + 20))
        self.assertEqual(historico.ocupacoes(self.con, 2, T0 + 30),
                         [{"inicio": T0 + 5, "fim": None, "duracao_s": 25}])


if __name__ == "__main__":
    unittest.main()
