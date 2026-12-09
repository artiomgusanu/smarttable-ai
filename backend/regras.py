"""Regras do SmartTable (Fase 5): liga a lógica (regras_logica.py) ao broker MQTT.

Subscreve a ocupação das mesas e o heartbeat das câmaras, aplica as regras e
publica o estado das mesas e os alertas. Reconecta sozinho se o broker cair.

Uso (a partir da pasta backend, com o .venv ativo):
  python regras.py [--cam-offline 30] [--camaras 1]

Lê o broker e as credenciais de backend/.env (MQTT_HOST, MQTT_PORTA,
MQTT_USER, MQTT_PASS). Ctrl+C para sair.
"""
import argparse
import json
import sys
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt

import historico
from regras_logica import MensagemInvalida, Regras

SUBSCRICOES = ["smarttable/mesa/+/ocupacao", "smarttable/cam/+/status"]


def log(texto):
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {texto}", flush=True)


def ler_env(caminho):
    """Lê o ficheiro .env (linhas NOME=valor) sem bibliotecas extra."""
    if not caminho.exists():
        sys.exit(f"Não encontrei {caminho}. Ver backend/README.md (credenciais do broker).")
    env = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            nome, valor = linha.split("=", 1)
            env[nome.strip()] = valor.strip()
    return env


def main():
    sys.stdout.reconfigure(encoding="utf-8")   # acentos certos também quando o log vai para ficheiro
    parser = argparse.ArgumentParser(description="Regras do SmartTable")
    parser.add_argument("--cam-offline", type=float, default=30,
                        help="segundos sem heartbeat até ao alerta camara_offline (defeito: 30)")
    parser.add_argument("--camaras", default="1",
                        help="IDs das câmaras a vigiar, separados por vírgulas (defeito: 1)")
    parser.add_argument("--env", default=str(Path(__file__).with_name(".env")))
    parser.add_argument("--bd", default=str(historico.BD_POR_DEFEITO),
                        help="base de dados SQLite do histórico (defeito: backend/smarttable.db)")
    args = parser.parse_args()

    env = ler_env(Path(args.env))
    host = env.get("MQTT_HOST", "127.0.0.1")
    porta = int(env.get("MQTT_PORTA", "1883"))
    camaras = [int(c) for c in args.camaras.split(",") if c.strip()]

    regras = Regras(time.time(), cam_offline_s=args.cam_offline, camaras=camaras)
    trinco = threading.Lock()   # as mensagens chegam noutra thread (a do paho)
    gravador = historico.Gravador(args.bd)

    cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="smarttable-regras")
    cliente.username_pw_set(env.get("MQTT_USER"), env.get("MQTT_PASS"))
    cliente.reconnect_delay_set(min_delay=1, max_delay=5)   # volta a tentar em ≤ 5 s

    def publicar(saidas, gravar=True):
        """Publica no broker e grava no histórico.

        gravar=False para a republicação depois de religar: não é um evento novo
        e gravá-lo criaria mudanças de estado que não aconteceram.
        """
        for s in saidas:
            texto = json.dumps(s.dados)
            cliente.publish(s.topico, texto, qos=1, retain=s.retain)
            log(f"PUBLICA {s.topico} {texto}{'  (retain)' if s.retain else ''}")
            if gravar:
                try:
                    gravador.gravar(s)
                except Exception as erro:   # a BD não pode parar as regras
                    log(f"ERRO ao gravar no histórico: {erro}")

    def ao_ligar(cliente, _userdata, _flags, codigo, _props):
        if codigo.is_failure:
            log(f"Broker recusou a ligação: {codigo} (utilizador/password em backend/.env?)")
            return
        # Subscrever sempre que liga: depois de uma reconexão as subscrições perdem-se
        cliente.subscribe([(t, 1) for t in SUBSCRICOES])
        log(f"Ligado ao broker {host}:{porta}. A ouvir: {', '.join(SUBSCRICOES)}")
        # Se o broker reiniciou, perdeu os estados com retain: voltar a publicá-los
        with trinco:
            saidas = regras.estados()
        publicar(saidas, gravar=False)

    def ao_desligar(_cliente, _userdata, _flags, codigo, _props):
        log(f"Desligado do broker ({codigo}). A tentar de novo...")

    def ao_receber(_cliente, _userdata, msg):
        try:
            with trinco:
                saidas = regras.mensagem(msg.topic, msg.payload, time.time())
        except MensagemInvalida as erro:
            log(f"IGNORADA {msg.topic}: {erro}")
            return
        log(f"RECEBE  {msg.topic} {msg.payload.decode('utf-8', 'replace')}")
        publicar(saidas)

    cliente.on_connect = ao_ligar
    cliente.on_disconnect = ao_desligar
    cliente.on_message = ao_receber

    log(f"Regras: câmaras vigiadas {camaras}, alerta offline ao fim de {args.cam_offline:g} s")
    log(f"Histórico em {args.bd}")
    # connect_async: se o broker ainda não estiver ligado, o paho continua a tentar
    cliente.connect_async(host, porta, keepalive=30)
    cliente.loop_start()
    try:
        while True:
            time.sleep(1)
            with trinco:
                saidas = regras.verificar(time.time())
            publicar(saidas)
    except KeyboardInterrupt:
        log("A sair.")
    finally:
        cliente.loop_stop()
        cliente.disconnect()
        gravador.fechar()


if __name__ == "__main__":
    main()
