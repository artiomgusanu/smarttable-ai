# SmartTable AI — Auditoria Técnica e Plano do Projeto

O SmartTable AI é viável como protótipo de uma mesa, desde que os requisitos obrigatórios da cadeira (MQTT, Wi-Fi, WebServer, EEPROM) tenham prioridade sobre a visão por computador.

## Requisitos obrigatórios

Na arquitetura original, o ESP32-CAM só transmite imagens. Para cumprir o enunciado, passa a ter configuração persistente, servidor web próprio e comunicação MQTT.

| Requisito | Onde encaixa | Cuidados |
| --- | --- | --- |
| Wi-Fi | Ligação do ESP32-CAM à rede local | Antena integrada fraca; testar a distância real ao router |
| WebServer | No ESP32: página de configuração (SSID, broker, ID da câmara, resolução) e endpoint `/capture` | Sem autenticação por defeito; o exemplo CameraWebServer usa as portas 80 e 81 |
| MQTT | Heartbeat da câmara, estado das mesas, alertas e comandos de configuração | Não transportar imagens por MQTT: o PubSubClient tem buffer de 256 bytes por defeito |
| EEPROM | Credenciais Wi-Fi, IP do broker, ID da câmara, parâmetros | O ESP32 não tem EEPROM física: `EEPROM.h` emula-a na flash. Escrever só quando a configuração muda |

Tópicos MQTT propostos:

- `smarttable/cam/{id}/status`: heartbeat, RSSI, uptime, memória livre
- `smarttable/cam/{id}/config`: comandos para a câmara
- `smarttable/mesa/{id}/estado`: publicado pelo PC
- `smarttable/alertas`

## Viabilidade das funcionalidades

A ocupação de mesas é o núcleo viável; tudo o que depende de distinguir funcionários de clientes exige investigação.

| Funcionalidade | Classificação | Razão |
| --- | --- | --- |
| Mesa livre / ocupada | Viável com limitações | Pessoas detetadas na zona da mesa, confirmadas ao longo de vários frames; falha com oclusões e pouca luz |
| Tempo de ocupação | Viável | Deriva diretamente do estado da mesa |
| Situações que necessitam atenção | Viável | Regras sobre eventos (ex.: ocupada há X min sem atendimento) |
| Alertas no tablet | Viável | Problema de software, não de visão |
| Presença de funcionários | Necessita investigação | Distinguir funcionário de cliente sem biometria: cor da farda ou marcador ArUco no avental |
| Tempo até primeiro atendimento | Viável com limitações | Depende da linha anterior; alternativa fiável: botão físico "atendido" via MQTT |
| Interação de atendimento | Viável com limitações | Apenas aproximação: funcionário na zona da mesa durante mais de N segundos |
| Entrega de pedido | Não recomendada | Pratos pequenos, oclusões e baixa resolução da OV2640; no máximo "possível entrega" |

## Alterações à arquitetura

A arquitetura simplifica-se em torno de um broker MQTT; as imagens nunca passam pelo MQTT.

```mermaid
flowchart LR
    ESP["ESP32-CAM<br/>Wi-Fi, WebServer, EEPROM<br/>/capture e página config"]
    BROKER["Broker Mosquitto<br/>eventos e estados<br/>WebSockets para o tablet"]
    VISAO["Visão (PC)<br/>OpenCV + YOLO nano<br/>zonas e histerese"]
    BACK["Backend<br/>FastAPI + SQLite<br/>histórico e configuração"]
    DASH["Dashboard (tablet)<br/>estado das mesas e alertas"]

    ESP -- "imagens por HTTP (/capture), 1–2 por segundo" --> VISAO
    ESP -- "heartbeat (MQTT)" --> BROKER
    VISAO -- "estado da mesa (MQTT)" --> BROKER
    BROKER -- "eventos" --> BACK
    BROKER -- "tempo real (WebSockets)" --> DASH
    BACK -- "histórico" --> DASH
```

O ESP32-CAM concentra os quatro requisitos obrigatórios da cadeira.

1. Imagens por captura periódica HTTP (1–2 por segundo) em vez de MJPEG contínuo: as mesas mudam devagar e é mais estável.
2. Broker Mosquitto no PC como centro de comunicação; o dashboard subscreve MQTT por WebSockets, sem sistema de tempo real próprio.
3. SQLite em vez de servidor de base de dados.
4. FastAPI apenas para histórico e configuração.
5. Sem tracking na primeira versão: contar pessoas por zona com suavização temporal; ByteTrack só se for preciso distinguir funcionários.
6. Uma câmara cobre realisticamente 1–2 mesas; o protótipo começa com uma. Atualização (2026-12-07): a visão passa a suportar várias mesas por câmara, cada uma com ID e histerese própria; o critério de acerto continua a ser medido numa mesa.

## Hardware necessário

- ESP32-CAM (AI-Thinker) com base USB ESP32-CAM-MB (micro-USB), câmara OV2640, PSRAM confirmada.
- Fonte de 5 V e pelo menos 2 A: alimentação fraca causa brownouts, a causa nº 1 de reinícios aleatórios.
- Suporte elevado (tripé ou fixação), com a mesa vista de cima e de lado.
- PC para broker, visão e backend: um CPU normal chega para YOLO nano a 1–2 fps.
- Botão físico "atendido", barato e fiável, que reforça a componente IoT.

## Tecnologias recomendadas

| Camada | Tecnologias |
| --- | --- |
| ESP32 | Arduino IDE ou PlatformIO, core arduino-esp32, `esp32-camera`, `WiFi.h`, `WebServer.h`, `PubSubClient`, `EEPROM.h` |
| Comunicação | Mosquitto (com listener WebSockets e autenticação) |
| Visão | Python 3, OpenCV, Ultralytics YOLO nano (classe pessoa) |
| Backend | FastAPI, paho-mqtt, SQLite |
| Frontend | HTML e JavaScript simples, MQTT.js |

## Riscos principais

O maior risco é o âmbito: a IA pode consumir o tempo e deixar mal feitos os requisitos avaliados.

| Risco | Impacto | Mitigação |
| --- | --- | --- |
| Âmbito excessivo | Requisitos obrigatórios incompletos | Fases 1–2 primeiro; uma mesa só |
| Estabilidade do ESP32-CAM (calor, brownout, Wi-Fi, memória) | Câmara reinicia ou desliga-se | Fonte de 2 A, reconexão automática, heartbeat MQTT |
| Visão em condições reais | Falsos positivos e negativos | Histerese temporal, testes com iluminação variada |
| Código do Trabalho, art. 20.º | Proíbe videovigilância para controlar o desempenho dos trabalhadores | Métricas por mesa, não por funcionário; validar com o professor ou a CNPD |
| RGPD | Monitorização sistemática pode exigir Avaliação de Impacto (art. 35.º) | Processar só em memória, não gravar imagens, guardar só eventos |
| Segurança | WebServer e MQTT sem autenticação por defeito | Autenticação no Mosquitto, rede isolada |

Num protótipo de laboratório, com os membros do grupo como atores, as questões legais não bloqueiam; numa instalação real, sim.

## Plano por fases e resultados esperados

Cada fase termina com um resultado verificável; só se avança quando o critério de conclusão estiver cumprido e documentado. As fases 0 a 2 cobrem os requisitos obrigatórios, por isso o trabalho fica avaliável mesmo que a visão não fique completa. As metas numéricas são propostas, a ajustar pelo grupo.

| Fase | Resultado esperado (entregável) | Critério de conclusão | Evidência a guardar |
| --- | --- | --- | --- |
| 0. Auditoria | Âmbito e decisões aprovados pelo grupo; tema aceite pelo professor | Decisões aprovadas, placa identificada, data de entrega conhecida | Este documento + confirmação do professor |
| 1. ESP32-CAM base | Firmware que captura e serve uma imagem | Imagem visível no browser pelo IP da câmara; 1 h sem reinício | Captura de ecrã + log série |
| 1b. Configuração persistente | Página `/config` no WebServer que grava SSID, broker e ID na EEPROM | Configuração mantém-se em 10 cortes de alimentação seguidos | Registo do teste |
| 2. Comunicação | Mosquitto no PC, heartbeat MQTT e script Python que lê `/capture` | Heartbeat a cada 10 s; pelo menos 95% das capturas a 1/s durante 10 min; reconexão em menos de 30 s após desligar o router | Logs do `mosquitto_sub` + contagem do script |
| 3. Visão offline | Script que deteta pessoas em imagens gravadas da mesa | Pelo menos 90% de deteções corretas num conjunto de imagens rotuladas pelo grupo | Tabela de resultados |
| 4. Ocupação | Zona da mesa + máquina de estados com histerese | Pelo menos 90% de acerto nos cenários encenados; mudança em 10 s ou menos; sem oscilações | Tabela de cenários |
| 5. Regras | Estado da mesa (livre, ocupada) e alerta de câmara offline publicados por MQTT | Cada regra dispara no cenário encenado e não dispara fora dele | Lista de testes com resultado |
| 6. Backend | FastAPI + SQLite que guarda eventos e devolve histórico | Eventos persistem após reinício; nenhuma imagem gravada em disco | Testes à API |
| 7. Dashboard | Página para tablet com mesas, estados e alertas | Atualiza em 2 s ou menos; legível no tablet | Demonstração gravada |
| 8. Integração | Sistema completo ponta a ponta | 1 h contínua; recupera sozinho de falha da câmara e do broker | Relatório de testes |
| 9. Demonstração | Montagem controlada + relatório final | Todos os critérios de sucesso cumpridos | Relatório final |

### Fechar a Fase 0

- [x] Confirmar se o tema foi submetido e aceite
- [ ] Saber a data de entrega e como o trabalho é avaliado (entrega no último dia; data exata por confirmar)
- [x] Aprovar (ou alterar) as decisões propostas na arquitetura
- [x] Escolher entre botão físico e deteção de funcionários pela farda: botão físico. **Revisto a 2026-12-09: o atendimento foi retirado do projeto** (sem botão e sem estados de atendimento)
- [x] Confirmar o tipo da segunda placa ESP32: não há segunda placa; o projeto usa só a ESP32-CAM

## Critérios de sucesso

| Critério | Meta |
| --- | --- |
| Persistência da configuração (EEPROM) | Mantém-se após cortar a alimentação |
| Estabilidade da câmara | 1 hora sem reinício; reconexão Wi-Fi e MQTT em menos de 30 s |
| Heartbeat MQTT | A cada 10 s |
| WebServer | Página de configuração acessível por browser |
| Acerto da ocupação (uma mesa) | Pelo menos 90% num conjunto de cenários definido |
| Latência do estado | Mudança detetada em 10 s ou menos |
| Dashboard | Atualiza em 2 s ou menos após cada evento |
| Privacidade | Nenhuma imagem gravada em disco |

## Registo do projeto

| Item | Estado |
| --- | --- |
| Fase atual | 1: ESP32-CAM. Próxima: Tarefa 1.3 (firmware próprio). Tarefa 1.2 (estabilidade, 1 h) adiada, a fazer já com o firmware próprio |
| Decisões aprovadas | Imagens por HTTP, MQTT para eventos, SQLite, sem tracking inicial, uma mesa, **sem atendimento** (2026-12-09: sem botão; estados da mesa só livre e ocupada; estado publicado com retain), rede do projeto: hotspot fixo em 2,4 GHz, sem stream MJPEG contínuo (satura o ESP32), orientação da câmara `vflip=1`, `hmirror=0` (na posição de teste); **várias mesas por câmara na visão** (2026-12-07), com o critério de acerto medido numa mesa |
| Tarefas concluídas | Placa programada com o exemplo CameraWebServer; PSRAM confirmada (captura UXGA); teste de rede aprovado sem stream: 0% perdas, média 20 ms, máximo 157 ms. Com stream: 4% perdas, média 290 ms. Orientação corrigida no código e confirmada após RST; qualidade VGA suficiente a ~2 m com luz |
| Pendente | Data exata de entrega |
| Riscos novos | Reflexos em espelhos e vidros são detetados como pessoas: evitar no enquadramento e testar que a zona da mesa os exclui. O hotspot pode dar outro IP ao PC: confirmar o IP do broker na câmara em cada sessão. Password do broker simples (protótipo): a proteção depende da password do hotspot e da firewall só para a rede local |

## Divisão do trabalho

Cada pessoa é dona de uma camada do sistema, do início ao fim; as três trabalham em paralelo desde já e juntam-se na integração. A carga é equivalente: cada um tem uma parte embebida ou de baixo nível e uma parte de aplicação.

| | Pessoa A: Câmara e interface | Pessoa B: Comunicação e lógica | Pessoa C: Visão |
| --- | --- | --- | --- |
| Requisitos da cadeira | WebServer, EEPROM | MQTT | (apoia Wi-Fi nos testes) |
| Fases | 1 (estabilidade, firmware, EEPROM, página de configuração) e 7 (dashboard) | 2 (broker, MQTT no ESP32), 5 (regras) e 6 (backend) | 3 (imagens de teste, YOLO) e 4 (zonas, ocupação, histerese) |
| Entregáveis | `firmware/` (base, EEPROM, `/config`) e `dashboard/` | Broker configurado, código MQTT no firmware, `backend/` | `vision/` e conjunto de teste com resultados |
| Critérios de sucesso | Configuração persiste; câmara 1 h estável; dashboard atualiza em ≤ 2 s | Heartbeat a cada 10 s; regras disparam nos cenários; eventos persistem | ≥ 90% de acerto na ocupação; mudança em ≤ 10 s |

Partilhado pelos três: as interfaces (abaixo), a integração (Fase 8), a demonstração (Fase 9) e o relatório final, onde cada um escreve a sua parte. Todos devem saber explicar os quatro requisitos obrigatórios, porque o professor pode perguntar a qualquer um.

### Interfaces a combinar na primeira semana

São o "contrato" entre as partes: com elas definidas, cada pessoa trabalha sem esperar pelas outras. Ficam em `docs/interfaces.md`.

| Interface | Quem publica | Quem consome | Exemplo de mensagem |
| --- | --- | --- | --- |
| `smarttable/cam/1/status` | A + B (firmware) | B, A (dashboard) | `{"uptime_s":120,"rssi":-55}` |
| `smarttable/mesa/1/ocupacao` | C (visão) | B (regras) | `{"pessoas":2,"ocupada":true}` |
| `smarttable/mesa/1/estado` | B (regras) | A (dashboard) | `{"estado":"ocupada","desde":1731770000}` |
| `smarttable/alertas` | B (regras) | A (dashboard) | `{"tipo":"camara_offline","cam":1}` |
| `GET /capture` | A (firmware) | C (visão) | Imagem JPEG 640x480 |

### Hardware: uma placa

O grupo trabalha só com uma ESP32-CAM (confirmado a 2026-12-09; não há segunda placa).

- A Pessoa A é responsável pela placa e pelo firmware.
- O MQTT (Pessoa B) entra no mesmo firmware, por Pull Request.
- A Pessoa C usa a mesma câmara, pelo `/capture`.

## GitHub

Um repositório privado, com uma pasta por camada para minimizar conflitos.

```
smarttable-ai/
├── CLAUDE.md                  (instruções para o Claude)
├── README.md
├── .gitignore
├── .github/                   (modelos de issue e de Pull Request)
├── docs/
│   ├── PLANO.md               (este ficheiro)
│   └── interfaces.md          (todos)
├── firmware/smarttable_cam/   (A; B acrescenta o MQTT)
├── tools/                     (scripts de teste)
├── vision/                    (C)
├── backend/                   (B)
└── dashboard/                 (A)
```

### Regras do repositório

- `main` só recebe código que funciona; cada tarefa é feita num ramo próprio, com o nome `área/tarefa` (ex.: `firmware/eeprom`, `mqtt/heartbeat`, `vision/yolo-teste`).
- Cada ramo entra em `main` por Pull Request, revisto por outro membro.
- Uma issue por tarefa do plano, atribuída ao responsável.
- Nunca enviar passwords: o firmware lê o Wi-Fi de `secrets.h`, que está no `.gitignore`; no repositório fica só `secrets.example.h`.
- Nunca enviar imagens de pessoas (RGPD): as imagens de teste ficam fora do repositório (`vision/dados/` no `.gitignore`); só os resultados e as contagens entram.
- Para quem nunca usou Git, o GitHub Desktop é o caminho mais simples no Windows.

### Primeira semana

- [x] Todos: criar o repositório privado, convidar os outros dois e combinar `docs/interfaces.md`
- [x] A: Tarefa 1.3 (firmware próprio) e enviá-la para `firmware/`
- [x] B: instalar o Mosquitto no PC e testar publicar e subscrever com `mosquitto_pub` e `mosquitto_sub`
- [x] C: instalar Python e Ultralytics, montar a mesa de teste e correr o YOLO sobre as primeiras imagens do `/capture`

## Tarefas por pessoa

Cada pessoa marca as suas caixas quando a tarefa cumprir o critério e acrescenta uma linha ao registo de progresso, com a evidência.

### Pessoa A: Câmara e interface

Fase 1: ESP32-CAM (requisitos WebServer e EEPROM)

- [x] 1.3 Firmware próprio com `/`, `/capture` e `/status`. Critério: as três páginas respondem; teste de 2 min com ≥ 95% de sucesso.
- [x] Passar a password do Wi-Fi para `secrets.h` (fora do repositório).
- [ ] 1.2 Teste de estabilidade de 1 h com o firmware próprio. Critério: ≥ 95% de capturas, 0 reinícios, RSSI acima de -70 dBm, heap estável.
- [x] 1.4 EEPROM: guardar SSID, password, IP do broker, ID da câmara e orientação (`vflip`/`hmirror`), com um valor de controlo para detetar EEPROM vazia. Critério: configuração mantém-se em 10 cortes de alimentação.
- [ ] 1.5 Página `/config` no WebServer: formulário que grava na EEPROM (incluindo a orientação `vflip`/`hmirror`) e reinicia a placa. Se não ligar ao Wi-Fi em 30 s, cria uma rede própria para se poder configurar. Critério: mudar de rede só pela página, sem reprogramar.

Fase 7: Dashboard

- [ ] Página HTML/JS que subscreve o MQTT por WebSockets e mostra a mesa com cor por estado, tempo de ocupação, alertas e estado da câmara. Critério: atualiza em ≤ 2 s após cada evento.
- [ ] Testar no tablet: legível e utilizável com o dedo.

Relatório: secções sobre WebServer, EEPROM e dashboard.

### Pessoa B: Comunicação e lógica

Fase 2: MQTT (requisito MQTT)

- [x] Instalar o Mosquitto no PC e testar publicar e subscrever entre duas janelas.
- [x] Configurar autenticação (utilizador e password) e o listener de WebSockets para o dashboard.
- [x] Abrir as portas do Mosquitto na firewall do Windows e confirmar acesso a partir de outro dispositivo do hotspot.
- [ ] MQTT no firmware da câmara (PubSubClient), num ramo próprio: heartbeat a cada 10 s em `smarttable/cam/1/status` e reconexão automática. Entra no firmware da A por Pull Request. Critério: heartbeat chega; reconecta em menos de 30 s após reiniciar o broker.
- ~~Botão "atendido"~~: retirado a 2026-12-09 (sem atendimento no projeto).

Fase 5: Regras

- [x] Programa em Python (paho-mqtt) com o estado de cada mesa (livre, ocupada, publicado com retain) e o alerta `camara_offline`/`camara_online` (30 s sem heartbeat). Ver `backend/README.md`.
- [x] Testar as regras com mensagens falsas enviadas por `mosquitto_pub`, sem depender da visão. Critério: cada regra dispara no cenário certo e não dispara fora dele.

Fase 6: Backend

- [x] FastAPI + SQLite: guardar os eventos e devolver o histórico por API. Critério: os eventos persistem após reiniciar; nenhuma imagem gravada.

Relatório: secções sobre MQTT, regras e backend.

### Pessoa C: Visão

Fase 3: Deteção de pessoas

- [ ] Instalar Python, `ultralytics` e `opencv-python`; correr o YOLO nano numa imagem qualquer.
- [ ] Montar a mesa de teste: posição e altura da câmara. Fotografar a montagem, sem pessoas, para o relatório.
- [ ] Recolher imagens pelo `/capture` com um script: mesa vazia, 1, 2 e 3 pessoas, alguém de pé ao lado, alguém a passar, reflexo num espelho ou vidro, pouca luz. Cerca de 20 por cenário, só com membros do grupo e com o seu acordo. Guardar fora do repositório.
- [ ] Rotular as imagens numa tabela CSV: ficheiro, pessoas sentadas, cenário.
- [ ] Correr o YOLO (classe pessoa) e comparar com a tabela. Critério: ≥ 90% de deteções corretas.

Fase 4: Ocupação da mesa

- [ ] Definir a zona da mesa como polígono na imagem.
- [ ] Contar as pessoas cuja posição cai dentro da zona.
- [ ] Histerese: "ocupada" só após N capturas seguidas com pessoas; "livre" após M capturas sem.
- [ ] Publicar `smarttable/mesa/1/ocupacao` por MQTT, no formato de `docs/interfaces.md`.
- [ ] Testar com cenários encenados. Critério: ≥ 90% de acerto; mudança de estado em ≤ 10 s.

Relatório: secções sobre visão, resultados dos testes e privacidade.

### Todos

- [ ] Combinar e manter `docs/interfaces.md`.
- [ ] Rever os Pull Requests dos outros.
- [ ] Fase 8: integração e testes do sistema completo.
- [ ] Fase 9: demonstração e relatório final.

## Registo de progresso

Uma linha por avanço, a mais recente no fim.

| Data | Pessoa | O que foi feito | Evidência |
| --- | --- | --- | --- |
| 2026-11-09 | Grupo | Câmara a funcionar com o exemplo CameraWebServer; rede fixada em 2,4 GHz | Ping sem stream: 0% perdas, 20 ms de média |
| 2026-11-29 | Pessoa A | CameraWebServer em VGA, qualidade 12; orientação corrigida (`vflip=1`, `hmirror=0`), mantém-se após RST; qualidade suficiente a ~2 m com luz | Get Still com texto legível; pessoa nítida a ~2 m. Risco registado: reflexo no espelho aparece como segunda pessoa |
| 2026-11-29 | Pessoa A | Tarefa 1.3: firmware próprio com `/`, `/capture` e `/status`; orientação e `secrets.h` | 3 páginas OK; teste de 2 min: 92/92 (100%); mediana 226 ms, máx. 12,6 s (pausas isoladas por investigar); RSSI -26 dBm |
| 2026-12-07 | Pessoas A e C | Visão com várias mesas: IDs no `zonas.json`, histerese por mesa, atribuição pela base da caixa | Teste qualitativo com 2 mesas: 4/4 situações corretas (1–3 pessoas, mesas coladas, pessoa meio tapada) |
| 2026-12-08 | Pessoa A | Tarefa 1.4: configuração na EEPROM (Wi-Fi, broker, ID da câmara, orientação), comandos série e Wi-Fi com limite de 30 s | 10/10 cortes de alimentação mantêm cam_id=7; save sem alterações não escreve; vflip lido da EEPROM; recuperação de SSID errado pela série; arranque com carregador sem RST. Com a base USB ligada ao PC, o arranque precisa de RST (modo de programação) |
| 2026-12-09 | Pessoa B | Broker Mosquitto 2.1.4 com autenticação (sem acesso anónimo), portas 1883 (MQTT) e 9001 (WebSockets), firewall só para a rede local; configuração em `backend/mosquitto/` | Ligação anónima e password errada recusadas (`not authorised`); iPhone no hotspot recebeu as mensagens publicadas no PC pelas portas 1883 e 9001 |
| 2026-12-09 | Pessoa B | Regras: estado livre/ocupada com retain, alertas `camara_offline`/`camara_online`, republicação do estado após reinício do broker | 20/20 testes da lógica; 9/9 cenários com `mosquitto_pub`; reconexão ao broker em ~5 s |
| 2026-12-09 | Pessoa B | Histórico: as regras gravam os eventos em SQLite; API FastAPI só de leitura (`/mesas`, `/eventos`, `/mesas/{id}/ocupacoes`), porta 8000 aberta na firewall só para a rede local | 32/32 testes; 8/8 cenários; eventos persistem após reiniciar as regras e a API; republicação após reinício do broker não cria eventos; nenhuma imagem gravada |
