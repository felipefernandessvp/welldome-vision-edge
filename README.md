# Welldome Vision Edge

Agente que roda **dentro da oficina** (na mesma rede da câmera), lê as placas dos carros que entram e saem e envia ao
Welldome só **eventos pequenos** (placa, horário, sentido e uma foto recortada da placa). O vídeo nunca sai da oficina.

- Visão computacional **gratuita e local** (fast-alpr: detector de placa YOLOv9 + OCR, ONNX, licença MIT). Sem Claude Vision, sem nuvem de terceiros.
- Multi-tenant: cada oficina tem seu agente, com token próprio. O servidor só guarda cadastro e eventos.
- Funciona sem GPU. Um mini PC comum (4 núcleos) atende 1 a 2 câmeras.

## Instalação na oficina

### Windows (recomendado, sem Docker)

1. No Welldome: **Central da Oficina > Câmera de entrada > Conectar**. Aparece um código de 8 letras (vale 15 minutos, uso único) e o botão para baixar o instalador.
2. No computador da oficina, dê dois cliques em **WelldomeVision-Setup.exe**, avance e digite o código. O instalador confere o código na hora: se estiver errado ele avisa e você digita de novo, sem instalar nada pela metade.
3. Pronto. O programa inicia sozinho com o computador e o computador aparece como **online** no painel.

Instalação silenciosa (para quem instala em várias máquinas): `WelldomeVision-Setup.exe /VERYSILENT /CODE=ABCD1234`.
Sem administrador: acrescente `/CURRENTUSER` (inicia quando o usuário entra no Windows). Dados em outra pasta: `/DATADIR=D:\WelldomeVision`.

- Instala em `C:\Program Files\WelldomeVision`; token e logs em `C:\ProgramData\WelldomeVision` (menu Iniciar > Welldome Vision > Ver registro).
- Se o código expirou ou o computador foi trocado: menu Iniciar > Welldome Vision > **Conectar ao Welldome**.
- Para remover: Configurações > Aplicativos > Welldome Vision > Desinstalar.
- O Windows pode mostrar "Windows protegeu seu computador" (SmartScreen) enquanto o instalador não tiver assinatura digital: clique em **Mais informações > Executar assim mesmo**. Veja "Assinatura digital" abaixo.

### Docker (Linux, NAS, Raspberry ou quem preferir)

```
docker run -d --name welldome-vision --restart=always -e PAIR_CODE=CODIGO8 -v welldome-vision:/data ghcr.io/felipefernandessvp/welldome-vision-edge:latest
```

Ou com `docker-compose.yml` desta pasta: `PAIR_CODE=CODIGO8 docker compose up -d`. A imagem é publicada para amd64 e arm64.

## Publicar uma nova versão (mantenedor)

O repositório tem um fluxo automático (`.github/workflows/release.yml`). Para lançar a versão 1.2.0:

```
git tag v1.2.0
git push origin v1.2.0
```

Ele roda os testes, publica a imagem Docker no GitHub Container Registry (`:1.2.0` e `:latest`) e anexa o instalador à Release
(`WelldomeVision-Setup.exe`, com nome fixo, e `WelldomeVision-Setup-1.2.0.exe`). Computadores já instalados não se atualizam sozinhos:
baixe e rode o instalador novo por cima (ele preserva o pareamento).

Para montar o instalador na própria máquina: `installer\build-bundle.ps1 -SmokeTest` e depois
`ISCC.exe /DVISION_VERSION=1.2.0 installer\welldome-vision.iss` (Inno Setup 6.3+).

## Assinatura digital (recomendado antes de distribuir em escala)

Sem assinatura, o SmartScreen avisa na primeira execução e alguns antivírus podem implicar. Opções: certificado de assinatura
de código (OV/EV) ou o programa gratuito para projetos abertos da SignPath Foundation. Depois de ter o certificado, o passo de
assinatura entra no workflow logo após o `ISCC`.

## Câmera Intelbras Mibo iM3

- Endereço: `rtsp://admin:CHAVE@IP:554/cam/realmonitor?channel=1&subtype=0` (`subtype=1` = imagem menor).
- Usuário `admin`; senha = **chave de acesso** criada no app Mibo Cam. Reserve um **IP fixo** no roteador.
- Teste no VLC (Mídia > Abrir transmissão de rede) antes de cadastrar.
- Lente de 2,8 mm / 112°: para ler placa, o carro deve passar ou parar a **até 3 m** da câmera, na altura do para-brisa,
  de frente para a placa. Evite contraluz. Com proteção de vidro/acrílico, desligue o infravermelho e ilumine o local.

## Como o sentido (entrada/saída) é decidido

Em **"Quando o carro está ENTRANDO..."** (cadastro da câmera) você escolhe o movimento que significa entrada
(aproximar, afastar, esquerda->direita...). O agente compara o início e o fim do trajeto da placa na imagem.
Se o carro quase não se mexe, o sentido fica "passou" (indefinido) e nenhum alerta de saída é gerado.

## O que o servidor faz com a placa

- Corrige o OCR pelo formato brasileiro (LLL N A NN: `O`/`0`, `I`/`1`, `B`/`8`...) e casa **só com os carros da própria oficina**
  (aceita 1 caractere trocado quando há um único carro parecido).
- Saída de um carro cuja etapa não é `entrega` gera **alerta "saiu sem entrega registrada"** (a câmera nunca muda a etapa sozinha).
- Fotos e eventos expiram em 30 dias (`VISION_EVENT_RETENTION_DAYS`).

## Testes (sem câmera)

```
docker build -t welldome-vision-edge .
docker run --rm welldome-vision-edge sh -c "pip install -q pytest && python -m pytest -q tests"
docker run --rm welldome-vision-edge python -m tools.selftest                 # video sintetico -> placa + sentido
docker run --rm -v C:\fotos:/f welldome-vision-edge python -m tools.selftest --image /f/placa.jpg   # sua foto
```

## Variáveis de ambiente

| Variável | Padrão | Para quê |
|---|---|---|
| `PAIR_CODE` | (vazio) | código do painel; só na primeira execução |
| `WELLDOME_API` | `https://api.welldome.pro` | endereço do servidor |
| `DATA_DIR` | `/data` | token do agente e fila de eventos (volume) |
| `LOG_LEVEL` | `INFO` | `DEBUG` para investigar |

## Resiliência

- Sem internet: os eventos ficam numa fila em disco (SQLite) e são reenviados depois, sem duplicar (idempotente).
- Câmera cai: o agente reconecta sozinho (2 s, 4 s ... até 60 s) e informa o erro no painel.
- Agente removido no painel: o token deixa de valer na hora e o agente pede novo pareamento.

## Escala (centenas/milhares de oficinas)

- O processamento pesado fica no cliente; o servidor recebe ~1 consulta de configuração (quase sempre 304) e 1 heartbeat por minuto por oficina, mais um evento por carro.
- Limites por oficina: `VISION_MAX_CAMERAS` (4) e `VISION_MAX_AGENTS` (3), ajustáveis no `.env` do backend.
- Próximo passo previsto: câmera do alto (`role = patio`) rastreando os carros e espelhando a posição na planta 3D. O cadastro já aceita esse papel.
