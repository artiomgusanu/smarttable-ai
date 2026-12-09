"""Histórico de eventos em SQLite (Fase 6).

As regras (regras.py) gravam aqui cada evento novo que publicam; a API
(api.py) só lê. Guarda apenas eventos (hora, mesa/câmara, estado ou alerta):
nenhuma imagem.

Tabela eventos:
  id     inteiro, automático
  ts     segundos Unix do evento
  tipo   'estado' (mudança de estado de uma mesa) ou 'alerta'
  mesa   ID da mesa (só nos eventos de estado)
  cam    ID da câmara (só nos alertas de câmara)
  valor  'livre'/'ocupada' (estado) ou 'camara_offline'/'camara_online' (alerta)
"""
import sqlite3
import threading
from pathlib import Path

BD_POR_DEFEITO = Path(__file__).with_name("smarttable.db")

ESQUEMA = """
CREATE TABLE IF NOT EXISTS eventos (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    ts    INTEGER NOT NULL,
    tipo  TEXT    NOT NULL CHECK (tipo IN ('estado', 'alerta')),
    mesa  INTEGER,
    cam   INTEGER,
    valor TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS eventos_mesa_ts ON eventos (mesa, ts);
"""


def abrir(caminho=BD_POR_DEFEITO):
    """Abre (ou cria) a base de dados.

    WAL: as regras podem escrever enquanto a API lê, sem se bloquearem.
    """
    con = sqlite3.connect(str(caminho), timeout=5, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(ESQUEMA)
    return con


class Gravador:
    """Usado pelas regras: grava os eventos que elas publicam."""

    def __init__(self, caminho=BD_POR_DEFEITO):
        self.con = abrir(caminho)
        self.trinco = threading.Lock()   # as regras gravam a partir de duas threads

    def gravar(self, saida):
        """Grava uma Saida das regras (estado de mesa ou alerta)."""
        d = saida.dados
        if saida.topico.endswith("/estado"):
            linha = (d["ts"], "estado", int(saida.topico.split("/")[2]), None, d["estado"])
        else:
            linha = (d["ts"], "alerta", d.get("mesa"), d.get("cam"), d["tipo"])
        with self.trinco, self.con:      # "with con" faz commit (ou rollback se falhar)
            self.con.execute(
                "INSERT INTO eventos (ts, tipo, mesa, cam, valor) VALUES (?, ?, ?, ?, ?)", linha)

    def fechar(self):
        self.con.close()


# ---------------- Consultas (usadas pela API) ----------------

def mesas(con):
    """Estado atual de cada mesa: o último evento de estado de cada uma."""
    linhas = con.execute("""
        SELECT mesa, valor AS estado, ts FROM eventos e
        WHERE tipo = 'estado' AND id = (SELECT MAX(id) FROM eventos
                                        WHERE tipo = 'estado' AND mesa = e.mesa)
        ORDER BY mesa
    """).fetchall()
    resultado = []
    for l in linhas:
        resultado.append({"mesa": l["mesa"], "estado": l["estado"],
                          "desde": _inicio_do_estado(con, l["mesa"], l["estado"], l["ts"])})
    return resultado


def _inicio_do_estado(con, mesa, estado, ts_ultimo):
    """Quando começou o estado atual.

    Se as regras reiniciarem, voltam a publicar (e a gravar) o mesmo estado:
    o início é o primeiro evento da sequência de eventos iguais, não o último.
    """
    anterior = con.execute("""
        SELECT MAX(ts) FROM eventos
        WHERE tipo = 'estado' AND mesa = ? AND valor <> ? AND ts <= ?
    """, (mesa, estado, ts_ultimo)).fetchone()[0]
    primeiro = con.execute("""
        SELECT MIN(ts) FROM eventos
        WHERE tipo = 'estado' AND mesa = ? AND valor = ? AND ts > ?
    """, (mesa, estado, anterior if anterior is not None else -1)).fetchone()[0]
    return primeiro


def eventos(con, mesa=None, limite=50):
    """Últimos eventos (do mais recente para o mais antigo), opcionalmente de uma mesa."""
    sql = "SELECT id, ts, tipo, mesa, cam, valor FROM eventos"
    params = []
    if mesa is not None:
        sql += " WHERE mesa = ?"
        params.append(mesa)
    sql += " ORDER BY ts DESC, id DESC LIMIT ?"
    params.append(limite)
    return [dict(l) for l in con.execute(sql, params)]


def existe_mesa(con, mesa):
    return con.execute("SELECT 1 FROM eventos WHERE mesa = ? LIMIT 1", (mesa,)).fetchone() is not None


def ocupacoes(con, mesa, agora, limite=50):
    """Períodos em que a mesa esteve ocupada, do mais recente para o mais antigo.

    Cada período vai de um evento 'ocupada' até ao 'livre' seguinte. Eventos
    repetidos (ex.: depois de as regras reiniciarem) não abrem um período novo.
    O período em curso tem fim = None e a duração conta até agora.
    """
    linhas = con.execute("""
        SELECT ts, valor FROM eventos
        WHERE tipo = 'estado' AND mesa = ? ORDER BY ts, id
    """, (mesa,)).fetchall()

    periodos = []
    inicio = None
    for l in linhas:
        if l["valor"] == "ocupada" and inicio is None:
            inicio = l["ts"]
        elif l["valor"] == "livre" and inicio is not None:
            periodos.append({"inicio": inicio, "fim": l["ts"], "duracao_s": l["ts"] - inicio})
            inicio = None
    if inicio is not None:
        periodos.append({"inicio": inicio, "fim": None, "duracao_s": max(0, int(agora) - inicio)})

    periodos.reverse()
    return periodos[:limite]
