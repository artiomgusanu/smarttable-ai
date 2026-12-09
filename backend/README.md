# Backend (Pessoa B)

Broker MQTT, regras (máquina de estados da mesa) e FastAPI + SQLite. Ver `docs/PLANO.md`, Fases 2, 5 e 6.

## Broker Mosquitto

Configuração em [`mosquitto/mosquitto.conf`](mosquitto/mosquitto.conf):

| Porta | Protocolo | Para quem |
| --- | --- | --- |
| 1883 | MQTT | ESP32-CAM, visão (Pessoa C), regras |
| 9001 | MQTT por WebSockets | Dashboard no tablet (MQTT.js) |

Sem acesso anónimo: todos os clientes entram com o utilizador `smarttable` e a password guardada em `backend/.env`. Nem o `.env` nem o `mosquitto/passwd` vão para o GitHub.

### Instalar (uma vez, Windows)

1. Instalar o Mosquitto 2.x: `winget install EclipseFoundation.Mosquitto` (fica em `C:\Program Files\mosquitto`).
2. O instalador cria um **serviço do Windows** que arranca sozinho com a configuração por defeito (só aceita ligações do próprio PC) e ocupa a porta 1883. Desligá-lo, num **PowerShell como administrador**:

   ```powershell
   Stop-Service mosquitto
   Set-Service mosquitto -StartupType Manual
   ```

   O broker passa a ser arrancado à mão (passo "Arrancar"), com a configuração do repositório e o registo visível no terminal.
3. Abrir as portas na firewall, no mesmo PowerShell de administrador. Só aceita ligações da rede local (o hotspot), não da Internet:

   ```powershell
   New-NetFirewallRule -DisplayName "SmartTable MQTT 1883" -Direction Inbound -Protocol TCP -LocalPort 1883 -RemoteAddress LocalSubnet -Action Allow -Profile Any
   New-NetFirewallRule -DisplayName "SmartTable MQTT WebSockets 9001" -Direction Inbound -Protocol TCP -LocalPort 9001 -RemoteAddress LocalSubnet -Action Allow -Profile Any
   ```

   `-Profile Any` porque o Windows costuma classificar o hotspot do telemóvel como rede **pública**.
4. Criar o utilizador (se ainda não houver `mosquitto/passwd`), numa consola normal:

   ```
   cd backend\mosquitto
   "C:\Program Files\mosquitto\mosquitto_passwd.exe" -c passwd smarttable
   ```

   Guardar a mesma password em `backend/.env` (`MQTT_USER=smarttable`, `MQTT_PASS=...`). Partilhar a password com o grupo por mensagem privada, nunca no repositório.

### Arrancar

```
cd backend\mosquitto
"C:\Program Files\mosquitto\mosquitto.exe" -c mosquitto.conf
```

Comando para o **cmd**. No PowerShell é preciso pôr `&` antes do caminho: `& "C:\Program Files\mosquitto\mosquitto.exe" -c mosquitto.conf`.

Tem de ser a partir de `backend\mosquitto`: o caminho do `passwd` é relativo a essa pasta. Deixar a janela aberta; cada ligação aparece no registo.

### Testar

Numa segunda consola (**cmd**, não PowerShell: o PowerShell 5.1 apaga as aspas do JSON no `-m`):

```
cd "C:\Program Files\mosquitto"
mosquitto_sub -h 127.0.0.1 -u smarttable -P <password> -t "smarttable/#" -v
```

Numa terceira:

```
cd "C:\Program Files\mosquitto"
mosquitto_pub -h 127.0.0.1 -u smarttable -P <password> -t smarttable/mesa/1/ocupacao -m "{\"ts\":1731770000,\"pessoas\":2,\"ocupada\":true}"
```

| Teste | Esperado |
| --- | --- |
| Publicar com utilizador e password | A mensagem aparece no `mosquitto_sub` |
| Publicar sem `-u`/`-P` | `Connection Refused: not authorised` |
| Publicar com a password errada | `Connection Refused: not authorised` |
| Telemóvel no hotspot, app cliente MQTT, IP do PC, porta 1883 | Liga e recebe as mensagens de `smarttable/#` |
| O mesmo pela porta 9001 (WebSockets) | Liga e recebe |

### Problemas conhecidos

- **IP do PC:** o hotspot pode dar outro IP ao PC de um dia para o outro (ver com `ipconfig`, adaptador Wi-Fi). Se mudar, atualizar o broker na câmara (`set broker <IP>`, `save`, `reset` pela série).
- **VPN:** com uma VPN ativa (ex.: NordVPN) os outros dispositivos podem não conseguir chegar ao PC. Desligar a VPN, ou permitir o tráfego da rede local, durante os testes.
- **Telemóvel não liga mas o PC sim:** confirmar que o broker não está a correr como serviço (`Get-Service mosquitto` deve dizer `Stopped`) e que as regras da firewall existem.

## Regras (Fase 5)

Estados da mesa: **livre** e **ocupada** (sem atendimento, decisão de 2026-12-09). Mensagens em `docs/interfaces.md`.

| Ficheiro | O que faz |
| --- | --- |
| `regras_logica.py` | Só a lógica, sem MQTT: recebe uma mensagem e devolve o que publicar |
| `regras.py` | Liga a lógica ao broker: subscreve, publica e reconecta sozinho |
| `tests/test_regras.py` | Testes da lógica, sem broker |

| Entrada | Regra | Saída |
| --- | --- | --- |
| `smarttable/mesa/{id}/ocupacao` com `ocupada` diferente do estado atual (ou a primeira dessa mesa) | A mesa muda de estado | `smarttable/mesa/{id}/estado` com retain |
| `smarttable/mesa/{id}/ocupacao` com o mesmo estado | Nada muda (o `desde` mantém-se) | Nada |
| Nenhum heartbeat em `smarttable/cam/{id}/status` durante 30 s (ou desde o arranque) | Câmara em baixo | Alerta `camara_offline`, uma só vez |
| Heartbeat depois de `camara_offline` | Câmara voltou | Alerta `camara_online` |
| JSON malformado, campos em falta ou de tipo errado, ID inválido | Mensagem ignorada, estado intacto | Linha `IGNORADA` no log |
| Reconexão ao broker | O broker pode ter perdido os retain | Republica o estado de todas as mesas |

### Instalar (uma vez)

```
cd backend
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
```

### Correr

Com o broker já a correr e o `.venv` ativo:

```
cd backend
python regras.py
```

Opções: `--cam-offline 30` (segundos sem heartbeat até ao alerta) e `--camaras 1` (IDs das câmaras a vigiar, separados por vírgulas). Ctrl+C para sair.

### Testar

Testes da lógica (não precisam do broker):

```
cd backend
python -m unittest discover -s tests -v
```

Teste com o broker e mensagens falsas (cmd, com `regras.py` a correr). Numa consola, ver o que as regras publicam:

```
cd "C:\Program Files\mosquitto"
mosquitto_sub -u smarttable -P <password> -t "smarttable/mesa/+/estado" -t smarttable/alertas -v
```

Noutra, fazer de visão e de câmara:

```
cd "C:\Program Files\mosquitto"
mosquitto_pub -u smarttable -P <password> -t smarttable/mesa/1/ocupacao -m "{\"ts\":1731770000,\"pessoas\":2,\"ocupada\":true}"
mosquitto_pub -u smarttable -P <password> -t smarttable/mesa/1/ocupacao -m "{\"ts\":1731770600,\"pessoas\":0,\"ocupada\":false}"
mosquitto_pub -u smarttable -P <password> -t smarttable/cam/1/status -m "{\"uptime_s\":10,\"rssi\":-50,\"heap\":180000}"
```

| # | Cenário | Esperado |
| --- | --- | --- |
| 1 | Arrancar as regras sem câmara e esperar 30 s | `camara_offline` com `"cam":1`, só uma vez |
| 2 | Enviar um heartbeat | `camara_online` |
| 3 | Mesa 1 ocupada | `estado` `ocupada` com `desde` igual ao `ts` |
| 4 | Mesa 1 ocupada outra vez (outro número de pessoas) | Nada publicado |
| 5 | Mesa 2 ocupada | `estado` da mesa 2; a mesa 1 não muda |
| 6 | JSON malformado ou `ts` inválido | `IGNORADA` no log; nada publicado |
| 7 | Mesa 1 livre | `estado` `livre` |
| 8 | Novo `mosquitto_sub` ao `estado` | Recebe logo o estado das duas mesas (retain) |
| 9 | Reiniciar o broker | As regras religam sozinhas e republicam o estado das mesas |
