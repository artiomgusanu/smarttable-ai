"""Testes da lógica das regras (sem broker).

Correr a partir da pasta backend:
  python -m unittest discover -s tests -v
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from regras_logica import MensagemInvalida, Regras  # noqa: E402

T0 = 1_731_770_000


def ocup(ocupada, ts, pessoas=1):
    return json.dumps({"ts": ts, "pessoas": pessoas, "ocupada": ocupada}).encode()


HEARTBEAT = json.dumps({"uptime_s": 120, "rssi": -55, "heap": 180000}).encode()


class TestMesas(unittest.TestCase):
    def setUp(self):
        self.r = Regras(T0, cam_offline_s=30, camaras=())

    def test_primeira_ocupacao_publica_estado_com_retain(self):
        s = self.r.mensagem("smarttable/mesa/1/ocupacao", ocup(True, T0), T0)
        self.assertEqual(len(s), 1)
        self.assertEqual(s[0].topico, "smarttable/mesa/1/estado")
        self.assertEqual(s[0].dados, {"ts": T0, "estado": "ocupada", "desde": T0})
        self.assertTrue(s[0].retain)

    def test_primeira_mensagem_livre_tambem_publica(self):
        s = self.r.mensagem("smarttable/mesa/1/ocupacao", ocup(False, T0), T0)
        self.assertEqual(s[0].dados["estado"], "livre")

    def test_mesmo_estado_nao_repete(self):
        self.r.mensagem("smarttable/mesa/1/ocupacao", ocup(True, T0), T0)
        s = self.r.mensagem("smarttable/mesa/1/ocupacao", ocup(True, T0 + 5, pessoas=3), T0 + 5)
        self.assertEqual(s, [])
        self.assertEqual(self.r.mesas[1]["desde"], T0)    # "desde" não muda

    def test_ocupada_depois_livre(self):
        self.r.mensagem("smarttable/mesa/1/ocupacao", ocup(True, T0), T0)
        s = self.r.mensagem("smarttable/mesa/1/ocupacao", ocup(False, T0 + 600), T0 + 600)
        self.assertEqual(s[0].dados, {"ts": T0 + 600, "estado": "livre", "desde": T0 + 600})

    def test_estados_para_republicar(self):
        self.assertEqual(self.r.estados(), [])
        self.r.mensagem("smarttable/mesa/2/ocupacao", ocup(True, T0), T0)
        self.r.mensagem("smarttable/mesa/1/ocupacao", ocup(False, T0 + 3), T0 + 3)
        s = self.r.estados()
        self.assertEqual([x.topico for x in s],
                         ["smarttable/mesa/1/estado", "smarttable/mesa/2/estado"])
        self.assertEqual(s[1].dados, {"ts": T0, "estado": "ocupada", "desde": T0})
        self.assertTrue(all(x.retain for x in s))

    def test_mesas_independentes(self):
        self.r.mensagem("smarttable/mesa/1/ocupacao", ocup(True, T0), T0)
        s = self.r.mensagem("smarttable/mesa/2/ocupacao", ocup(True, T0 + 1), T0 + 1)
        self.assertEqual(s[0].topico, "smarttable/mesa/2/estado")
        self.assertEqual(self.r.mesas[1]["estado"], "ocupada")
        self.assertEqual(self.r.mesas[2]["estado"], "ocupada")


class TestMensagensInvalidas(unittest.TestCase):
    def setUp(self):
        self.r = Regras(T0, cam_offline_s=30, camaras=())
        self.r.mensagem("smarttable/mesa/1/ocupacao", ocup(True, T0), T0)

    def invalida(self, topico, payload):
        with self.assertRaises(MensagemInvalida):
            self.r.mensagem(topico, payload, T0 + 1)
        self.assertEqual(self.r.mesas[1]["estado"], "ocupada")   # estado intacto

    def test_json_malformado(self):
        self.invalida("smarttable/mesa/1/ocupacao", b"{ocupada:false}")

    def test_json_que_nao_e_objeto(self):
        self.invalida("smarttable/mesa/1/ocupacao", b"[1, 2]")

    def test_sem_campo_ocupada(self):
        self.invalida("smarttable/mesa/1/ocupacao", b'{"ts": 1731770001, "pessoas": 0}')

    def test_ocupada_nao_booleano(self):
        self.invalida("smarttable/mesa/1/ocupacao", b'{"ts": 1731770001, "ocupada": 0}')
        self.invalida("smarttable/mesa/1/ocupacao", b'{"ts": 1731770001, "ocupada": "false"}')

    def test_ts_em_falta_ou_errado(self):
        self.invalida("smarttable/mesa/1/ocupacao", b'{"ocupada": false}')
        self.invalida("smarttable/mesa/1/ocupacao", b'{"ts": "agora", "ocupada": false}')
        self.invalida("smarttable/mesa/1/ocupacao", b'{"ts": true, "ocupada": false}')

    def test_id_de_mesa_invalido(self):
        self.invalida("smarttable/mesa/abc/ocupacao", ocup(False, T0 + 1))
        self.invalida("smarttable/mesa/0/ocupacao", ocup(False, T0 + 1))

    def test_bytes_que_nao_sao_utf8(self):
        self.invalida("smarttable/mesa/1/ocupacao", b"\xff\xfe")


class TestCamara(unittest.TestCase):
    def setUp(self):
        self.r = Regras(T0, cam_offline_s=30, camaras=(1,))

    def test_sem_alerta_antes_do_limite(self):
        self.assertEqual(self.r.verificar(T0 + 29), [])

    def test_camara_que_nunca_liga_gera_alerta(self):
        s = self.r.verificar(T0 + 30)
        self.assertEqual(len(s), 1)
        self.assertEqual(s[0].topico, "smarttable/alertas")
        self.assertEqual(s[0].dados, {"ts": T0 + 30, "tipo": "camara_offline", "cam": 1})
        self.assertFalse(s[0].retain)

    def test_heartbeat_regular_evita_alerta(self):
        for t in range(0, 120, 10):
            self.r.mensagem("smarttable/cam/1/status", HEARTBEAT, T0 + t)
            self.assertEqual(self.r.verificar(T0 + t + 9), [])

    def test_alerta_offline_so_uma_vez(self):
        self.r.mensagem("smarttable/cam/1/status", HEARTBEAT, T0)
        self.assertEqual(len(self.r.verificar(T0 + 30)), 1)
        self.assertEqual(self.r.verificar(T0 + 31), [])
        self.assertEqual(self.r.verificar(T0 + 300), [])

    def test_volta_a_ligar_gera_camara_online_uma_vez(self):
        self.r.verificar(T0 + 30)                                   # offline
        s = self.r.mensagem("smarttable/cam/1/status", HEARTBEAT, T0 + 40)
        self.assertEqual(s[0].dados, {"ts": T0 + 40, "tipo": "camara_online", "cam": 1})
        self.assertEqual(self.r.mensagem("smarttable/cam/1/status", HEARTBEAT, T0 + 50), [])
        self.assertEqual(self.r.verificar(T0 + 60), [])

    def test_camara_nao_configurada_passa_a_ser_vigiada(self):
        self.r.mensagem("smarttable/cam/2/status", HEARTBEAT, T0)
        alertas = self.r.verificar(T0 + 30)
        self.assertEqual(sorted(a.dados["cam"] for a in alertas), [1, 2])

    def test_topico_desconhecido(self):
        with self.assertRaises(MensagemInvalida):
            self.r.mensagem("smarttable/outra/coisa", b"{}", T0)


if __name__ == "__main__":
    unittest.main()
