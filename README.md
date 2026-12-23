# Jarvis: assistente de voz com ESP32-S3 e câmera

Configuração de um aparelho XiaoZhi AI (placa `zhengchen-cam`) em português, ativado pela palavra **"Jarvis"**, com emojis animados e ferramentas MCP que rodam no PC.

| Frente | Verso |
|---|---|
| ![Frente da placa](docs/imagens/placa-frente.png) | ![Verso da placa](docs/imagens/placa-verso.png) |

Fotos da placa: material do fabricante (ZhengChen).

## Modelo e versões

| Item | Valor |
|---|---|
| Placa | ZhengChen AI Camera Wi-Fi (`zhengchen-cam`) |
| Chip | ESP32-S3 (rev. 0.2), 8 MB de PSRAM, 16 MB de flash |
| Tela / câmera | 320×240 / GC0308 |
| Firmware | [xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) **v2.6.0**, compilado com `pt-BR` e `wn9_jarvis_tts` |
| Compilador | ESP-IDF 6.1 |
| Servidor | Nuvem oficial [xiaozhi.me](https://xiaozhi.me), versão Open Source (uso não comercial) |
| Modelo de IA | DeepSeek V4 |
| Voz | Português, masculina; expressões de Campo Grande (MS) com moderação |

## Situação em 23/12/2026

| Recurso | Situação |
|---|---|
| Conectar no Wi-Fi e na nuvem | ✅ Funciona (com [potência reduzida](docs/wifi.md)) |
| Conversa por voz | ✅ Funciona (conferido pelo log, antes da troca para "Jarvis") |
| Avisos da tela em português | ✅ Conferido pelo log de inicialização |
| Ativação por "Jarvis" | ✅ Testado por voz |
| Emojis animados e tema escuro | ⚠️ Gravados; falta conferir na tela |
| Estilos de carinha, LED e modos por voz | ✅ Carinhas trocam por voz; ⚠️ LED e modos não testados |
| Modos de idioma (inglês e espanhol) | ⚠️ Configurados; não testados |
| Câmera, clima e música | ⚠️ Não testados |
| Ferramentas MCP (`mcp/`) com o agente atual | ⚠️ Não testadas; precisam do novo `MCP_ENDPOINT` |
| Reconhecimento de voz por pessoa | ❌ Não configurado |
| Clonagem de voz | ❌ Não configurada (serviço pago) |

## Documentação

- [Instalação passo a passo](docs/instalacao.md)
- [Ativação por voz e idiomas](docs/ativacao-por-voz.md)
- [Carinhas, LED e modos](docs/carinhas-e-modos.md)
- [Falha ao conectar no Wi-Fi](docs/wifi.md)
- [Personalidade do agente](docs/personalidade.md)

## Emojis

![Emojis animados](docs/imagens/emojis.png)

Arte do fabricante (um quadro de cada). Os GIFs **não estão no repositório**; use os que vieram com o seu aparelho ou os seus próprios.

## Pastas

| Pasta | Conteúdo |
|---|---|
| `tools/` | Desenho das carinhas, ajuste de potência Wi-Fi e tema, e pacote de emojis |
| `firmware/` | Mudanças sobre o xiaozhi-esp32 v2.6.0 |
| `mcp/` | Ferramentas MCP, API local e painel web |
| `docs/` | Documentação |

## Segredos

Nenhuma senha, token ou foto vai para o Git. Copie `mcp/.env.example` para `mcp/.env` e preencha com os seus dados. A senha do Wi-Fi é digitada só no próprio aparelho.

## Créditos

- Firmware: [78/xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) (MIT)
- Base das ferramentas MCP: [78/mcp-calculator](https://github.com/78/mcp-calculator) (MIT)
