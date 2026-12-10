# Backend (Pessoa B)

Broker MQTT, regras (estado das mesas e alertas) e histórico (FastAPI + SQLite). Ver `docs/PLANO.md`, Fases 2, 5 e 6.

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
| `regras.py` | Liga a lógica ao broker: subscreve, publica, reconecta sozinho e grava cada evento novo no histórico |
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

Opções: `--cam-offline 30` (segundos sem heartbeat até ao alerta), `--camaras 1` (IDs das câmaras a vigiar, separados por vírgulas) e `--bd smarttable.db` (base de dados do histórico). Ctrl+C para sair.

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

## Histórico (Fase 6)

As regras gravam cada evento novo (mudança de estado de uma mesa ou alerta da câmara) em `backend/smarttable.db` (SQLite, fora do Git). A API em FastAPI só lê. **Nenhuma imagem é guardada**: só hora, mesa ou câmara e o valor.

| Ficheiro | O que faz |
| --- | --- |
| `historico.py` | Base de dados: gravar eventos e consultas (estado atual, eventos, ocupações) |
| `api.py` | API HTTP só de leitura, porta 8000 |
| `tests/test_historico.py` | Testes da base de dados, sem broker nem servidor |

O estado republicado depois de uma reconexão ao broker **não** é gravado (não é um evento novo).

### Pedidos

| Pedido | Resposta |
| --- | --- |
| `GET /mesas` | Estado atual de cada mesa: `[{"mesa":1,"estado":"ocupada","desde":1731770000}]` |
| `GET /eventos?mesa=1&limite=50` | Últimos eventos, mais recentes primeiro (`mesa` opcional; `limite` de 1 a 1000, por defeito 50): `[{"id":5,"ts":...,"tipo":"estado","mesa":1,"cam":null,"valor":"livre"}]` |
| `GET /mesas/{id}/ocupacoes?limite=50` | Períodos em que a mesa esteve ocupada, mais recentes primeiro: `[{"inicio":...,"fim":...,"duracao_s":600}]`; o período em curso tem `"fim": null` e a duração até agora |

Erros: **404** se a mesa não tiver eventos; **422** se um parâmetro for inválido (mesa `0` ou `abc`, `limite` fora de 1..1000). Documentação interativa em `http://<IP_DO_PC>:8000/docs`.

O CORS está aberto a qualquer origem (só pedidos GET), para o dashboard poder chamar a API a partir do tablet.

### Firewall (uma vez, PowerShell como administrador)

Para o tablet chegar à API:

```powershell
New-NetFirewallRule -DisplayName "SmartTable API 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -RemoteAddress LocalSubnet -Action Allow -Profile Any
```

### Correr

Com o `.venv` ativo (as regras e a API podem correr ao mesmo tempo sobre a mesma base de dados):

```
cd backend
python api.py
```

Opções: `--porta 8000` e `--bd smarttable.db`. Ctrl+C para sair.

### Testar

Testes da base de dados (com os das regras):

```
cd backend
python -m unittest discover -s tests -v
```

Com o broker, as regras e a API a correr, enviar mensagens falsas como na secção "Regras" e abrir no browser `http://127.0.0.1:8000/mesas`, `/eventos` e `/mesas/1/ocupacoes`.

| # | Cenário | Esperado |
| --- | --- | --- |
| 1 | Mesa 1 ocupada, mesa 2 ocupada, mesa 1 livre | `/mesas`: mesa 1 livre, mesa 2 ocupada, com o `desde` certo |
| 2 | `/eventos?mesa=1` | Só os eventos da mesa 1, mais recentes primeiro |
| 3 | `/mesas/1/ocupacoes` | Um período fechado com a duração certa |
| 4 | `/mesas/2/ocupacoes` | Um período em curso (`fim: null`) |
| 5 | `/mesas/99/ocupacoes`, `/mesas/0/ocupacoes`, `/eventos?limite=5000` | 404, 422, 422 |
| 6 | Reiniciar o broker | As regras republicam o estado; o n.º de eventos em `/eventos` não aumenta |
| 7 | Parar e arrancar outra vez as regras e a API | `/mesas` e `/eventos` continuam iguais (os eventos persistem) |
| 8 | Depois do 7, a visão volta a mandar "mesa 2 ocupada" | O `desde` da mesa 2 e o início da ocupação não mudam |

### Limitações

- Se as regras estiverem paradas, os eventos desse período perdem-se (a visão publica sem retain).
- As durações usam a hora do PC onde corre a visão (o `ts` das mensagens).
- A pasta do projeto está no OneDrive: se aparecer `database is locked`, pausar a sincronização ou usar `--bd` com um caminho fora do OneDrive (o mesmo nas regras e na API).
