"""Teste de estabilidade da ESP32-CAM (Tarefa 1.2).

Pede uma captura por segundo a /capture e regista o resultado num CSV.
Uso: python teste_estabilidade.py <IP_DA_CAMARA> [duracao_em_segundos]
"""
import sys
import time
import urllib.request

IP = sys.argv[1] if len(sys.argv) > 1 else "10.123.205.77"
DURACAO = int(sys.argv[2]) if len(sys.argv) > 2 else 60 * 60  # 1 hora
URL = f"http://{IP}/capture"

ok = falhas = 0
inicio = time.time()
with open("teste_estabilidade.csv", "w") as log:
    log.write("instante_s,resultado,tempo_ms,detalhe\n")
    while time.time() - inicio < DURACAO:
        t0 = time.time()
        try:
            dados = urllib.request.urlopen(URL, timeout=5).read()
            ok += 1
            log.write(f"{t0-inicio:.0f},ok,{(time.time()-t0)*1000:.0f},{len(dados)} bytes\n")
        except Exception as e:
            falhas += 1
            log.write(f"{t0-inicio:.0f},falha,,{type(e).__name__}\n")
        log.flush()
        time.sleep(max(0, 1 - (time.time() - t0)))

total = ok + falhas
print(f"OK: {ok} | Falhas: {falhas} | Sucesso: {100*ok/total:.1f}%")
