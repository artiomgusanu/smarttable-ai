"""Regras do SmartTable (Fase 5): só a lógica, sem MQTT.

Recebe as mensagens que chegam ao broker (tópico + conteúdo) e devolve as
mensagens a publicar. Não sabe nada de rede, por isso testa-se sem broker
(ver tests/test_regras.py). A ligação ao broker está em regras.py.

Entradas (docs/interfaces.md):
  smarttable/mesa/{id}/ocupacao   {"ts":..., "pessoas":2, "ocupada":true}   (visão, Pessoa C)
  smarttable/cam/{id}/status      {"uptime_s":..., "rssi":..., "heap":...}  (câmara)

Saídas:
  smarttable/mesa/{id}/estado     {"ts":..., "estado":"ocupada", "desde":...}   com retain
  smarttable/alertas              {"ts":..., "tipo":"camara_offline", "cam":1}
                                  {"ts":..., "tipo":"camara_online",  "cam":1}

Estados da mesa: livre e ocupada (sem atendimento, decisão de 2026-12-09).
"""
import json
from dataclasses import dataclass

TOPICO_ESTADO = "smarttable/mesa/{}/estado"
TOPICO_ALERTAS = "smarttable/alertas"


@dataclass
class Saida:
    """Uma mensagem a publicar."""
    topico: str
    dados: dict
    retain: bool = False


class MensagemInvalida(ValueError):
    """Mensagem com tópico, JSON ou campos errados: é ignorada e fica no log."""


def _id_do_topico(topico, posicao):
    """Lê o número da mesa/câmara no tópico (ex.: smarttable/mesa/3/ocupacao -> 3)."""
    partes = topico.split("/")
    try:
        valor = int(partes[posicao])
    except (IndexError, ValueError):
        raise MensagemInvalida(f"ID inválido no tópico '{topico}'")
    if valor < 1:
        raise MensagemInvalida(f"ID inválido no tópico '{topico}'")
    return valor


def _ler_json(payload):
    """Converte o conteúdo da mensagem num dicionário."""
    try:
        dados = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise MensagemInvalida("JSON malformado")
    if not isinstance(dados, dict):
        raise MensagemInvalida("o JSON tem de ser um objeto {...}")
    return dados


def _inteiro(dados, campo):
    """Campo inteiro obrigatório (True/False não contam como número)."""
    valor = dados.get(campo)
    if not isinstance(valor, int) or isinstance(valor, bool):
        raise MensagemInvalida(f"campo '{campo}' em falta ou não é um inteiro")
    return valor


class Regras:
    """Estado de todas as mesas e câmaras.

    cam_offline_s: segundos sem heartbeat até lançar o alerta camara_offline.
    camaras: IDs das câmaras a vigiar desde o arranque (uma câmara que nunca
             chega a ligar também gera o alerta).
    """

    def __init__(self, agora, cam_offline_s=30, camaras=(1,)):
        self.cam_offline_s = cam_offline_s
        self.mesas = {}     # id -> {"estado": "livre"/"ocupada", "desde": ts}
        # Conta a partir do arranque: se a câmara nunca aparecer, também é alerta
        self.camaras = {c: {"ultimo": agora, "offline": False} for c in camaras}

    # ---------- entrada principal ----------

    def mensagem(self, topico, payload, agora):
        """Processa uma mensagem recebida; devolve a lista de Saida a publicar.

        Lança MensagemInvalida se a mensagem não respeitar docs/interfaces.md;
        nesse caso o estado não muda.
        """
        if topico.startswith("smarttable/mesa/") and topico.endswith("/ocupacao"):
            return self._ocupacao(_id_do_topico(topico, 2), _ler_json(payload))
        if topico.startswith("smarttable/cam/") and topico.endswith("/status"):
            return self._heartbeat(_id_do_topico(topico, 2), _ler_json(payload), agora)
        raise MensagemInvalida(f"tópico desconhecido '{topico}'")

    def estados(self):
        """Estado atual de todas as mesas, para republicar depois de (re)ligar ao broker.

        O broker não guarda os retain em disco: se reiniciar, perde-os. Sem isto,
        um dashboard aberto depois disso não saberia o estado das mesas.
        """
        return [Saida(TOPICO_ESTADO.format(mesa),
                      {"ts": m["desde"], "estado": m["estado"], "desde": m["desde"]}, retain=True)
                for mesa, m in sorted(self.mesas.items())]

    def verificar(self, agora):
        """Chamado periodicamente (1 vez por segundo): deteta câmaras sem heartbeat."""
        saidas = []
        for cam, info in self.camaras.items():
            if not info["offline"] and agora - info["ultimo"] >= self.cam_offline_s:
                info["offline"] = True
                saidas.append(Saida(TOPICO_ALERTAS,
                                    {"ts": int(agora), "tipo": "camara_offline", "cam": cam}))
        return saidas

    # ---------- regras ----------

    def _ocupacao(self, mesa, dados):
        ocupada = dados.get("ocupada")
        if not isinstance(ocupada, bool):
            raise MensagemInvalida("campo 'ocupada' em falta ou não é true/false")
        ts = _inteiro(dados, "ts")

        novo = "ocupada" if ocupada else "livre"
        atual = self.mesas.get(mesa)
        if atual is not None and atual["estado"] == novo:
            return []                       # sem mudança: não repete o estado
        self.mesas[mesa] = {"estado": novo, "desde": ts}
        return [Saida(TOPICO_ESTADO.format(mesa),
                      {"ts": ts, "estado": novo, "desde": ts}, retain=True)]

    def _heartbeat(self, cam, dados, agora):
        # O conteúdo (uptime, rssi, heap) é para o dashboard; aqui só conta ter chegado
        info = self.camaras.setdefault(cam, {"ultimo": agora, "offline": False})
        info["ultimo"] = agora
        if info["offline"]:
            info["offline"] = False
            return [Saida(TOPICO_ALERTAS,
                          {"ts": int(agora), "tipo": "camara_online", "cam": cam})]
        return []
