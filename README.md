# SmartTable AI

Protótipo de monitorização de uma mesa de restaurante: uma ESP32-CAM captura imagens, o PC deteta a ocupação com visão por computador, e um dashboard no tablet mostra o estado da mesa e os alertas. A comunicação é feita por MQTT.

Requisitos obrigatórios da cadeira: **MQTT, Wi-Fi, WebServer e EEPROM**.

## Equipa

| Pessoa | Responsabilidade | Pastas |
| --- | --- | --- |
| A | Câmara, WebServer, EEPROM e dashboard | `firmware/`, `dashboard/` |
| B | MQTT, botão "atendido", regras e backend | `backend/` (e o MQTT no `firmware/`) |
| C | Visão: imagens de teste, YOLO e ocupação | `vision/` |

As tarefas de cada um estão em [`docs/PLANO.md`](docs/PLANO.md).

## Estrutura

```
smarttable-ai/
├── CLAUDE.md                  instruções para o Claude
├── README.md                  este ficheiro
├── .gitignore                 bloqueia passwords e imagens
├── .github/                   modelos de issue e de Pull Request
├── docs/
│   ├── PLANO.md               plano, tarefas por pessoa e registo de progresso
│   └── interfaces.md          tópicos MQTT e formatos de mensagem
├── firmware/
│   └── smarttable_cam/        sketch da ESP32-CAM (Pessoa A; MQTT pela Pessoa B)
├── tools/
│   └── teste_estabilidade.py  teste de capturas a partir do PC
├── vision/                    deteção de pessoas e ocupação (Pessoa C)
├── backend/                   regras e histórico (Pessoa B)
└── dashboard/                 página para o tablet (Pessoa A)
```

## Como começar

1. Clonar o repositório (GitHub Desktop: **File → Clone repository**).
2. Em `firmware/smarttable_cam/`, copiar `secrets.example.h` para `secrets.h` e preencher o nome e a password do hotspot. O `secrets.h` nunca vai para o GitHub.
3. Abrir `firmware/smarttable_cam/smarttable_cam.ino` no Arduino IDE, escolher a placa **AI Thinker ESP32-CAM** e carregar.
4. Ler `docs/PLANO.md` para ver a fase atual e as tarefas de cada um.

## Como trabalhar

1. **Antes de começar:** no GitHub Desktop, mudar para `main` e carregar em **Fetch / Pull origin**.
2. **Criar um ramo para a tarefa:** **Current branch → New branch**, com o nome `área/tarefa`:
   - `firmware/…` (ex.: `firmware/eeprom`)
   - `mqtt/…` (ex.: `mqtt/heartbeat`)
   - `vision/…` (ex.: `vision/yolo-teste`)
   - `backend/…`, `dashboard/…`, `docs/…`
3. **Fazer commits pequenos**, com mensagens claras (ex.: "Guardar SSID na EEPROM").
4. **Antes de cada commit:** confirmar que não aparecem `secrets.h` nem imagens na lista de alterações.
5. **Quando a tarefa cumprir o critério:** **Push origin** e depois **Create Pull Request**. Preencher o modelo e pedir revisão a outra pessoa.
6. **Depois de aprovado:** fazer merge para `main` e atualizar `docs/PLANO.md` (caixa e registo de progresso).

## Regras

- Ninguém faz commit diretamente em `main`.
- Nunca enviar passwords nem imagens de pessoas.
- Mudanças a tópicos ou mensagens MQTT só por Pull Request a `docs/interfaces.md`, com aviso às outras pessoas.
