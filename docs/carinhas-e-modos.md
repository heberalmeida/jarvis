# Carinhas, LED e modos

Recursos próprios deste projeto, incluídos pelo patch [`firmware/jarvis-v2.6.0.patch`](../firmware/jarvis-v2.6.0.patch). São comandos de voz: diga "Jarvis" e peça com as suas palavras.

> ✅ A troca entre desenho, robô e gato foi conferida no aparelho pelo log. LED, modos e o estilo clássico **ainda não foram testados**.

## Estilos de carinha

![Estilos robô, desenho e gato](imagens/carinhas.png)

Desenhos originais deste projeto, gerados por [`tools/carinhas.py`](../tools/carinhas.py): 21 emoções animadas por estilo.

| Diga | Estilo |
|---|---|
| "usa a carinha de robô" | Robô neon |
| "usa a carinha de desenho" | Desenho engraçado |
| "vira um gato" | Gato |
| "volta pra carinha clássica" | Original |

O padrão de fábrica é o desenho. A escolha continua valendo depois de desligar.

## LED

| Diga | Efeito |
|---|---|
| "acende a luz azul" (ou outra cor) | LED fica na cor enquanto o aparelho está em repouso |
| "apaga a luz" | Apaga |

Durante a conversa o LED volta a indicar o estado (vermelho ouvindo, verde falando).

## Modos

| Diga | Tela | Volume |
|---|---|---|
| "modo foco" | 30% | 40 |
| "boa noite" | 5%, LED apagado | 30 |
| "modo normal" | como estava antes | como estava antes |

## De fábrica

O patch também grava, só se ainda não houver valor salvo:

- potência do Wi-Fi em 8,5 dBm, que evita a [falha de conexão](wifi.md) mesmo depois de um reset;
- tema escuro.

Também começa com a **interrupção por voz desligada** (veja [Ativação por voz](ativacao-por-voz.md#a-fala-era-cortada-sozinha)).

## E "Oi Jarvis"?

O modelo detecta a palavra "Jarvis", então "Oi Jarvis" deve acordar o aparelho sem mudança no firmware. Uma frase personalizada usaria o MultiNet, que só tem modelos em chinês e inglês.
