# Ativação por voz

Diga **"Jarvis"** para acordar o aparelho, sem apertar botão. Ao ligar, a tela mostra `Diga "Jarvis" para me acordar.`

- A pronúncia do modelo é a do inglês: **djár-vis**.
- "Oi Jarvis" tende a funcionar porque contém "Jarvis", mas o modelo não foi treinado com "oi".
- Testado neste aparelho: acorda ao ouvir "Jarvis".

## Botões

| Ação | Efeito |
|---|---|
| 1 clique em BOOT | Começa ou interrompe a conversa |
| 2 cliques em BOOT | Liga ou desliga a interrupção por voz (segundo o manual) |
| Segurar BOOT | Entra na configuração do Wi-Fi |

## A fala era cortada sozinha

Com a interrupção por voz ligada (AEC no aparelho), o microfone continua enviando áudio enquanto ele fala, e o eco ou um ruído cortava a resposta. O [patch](../firmware/jarvis-v2.6.0.patch) faz o aparelho ligar com ela **desligada**: ele termina a frase antes de voltar a ouvir. O botão BOOT continua interrompendo; dizer "Jarvis" durante a fala também deve interromper, mas não foi testado. Para religar, dê 2 cliques em BOOT.

## Trocar a palavra

Compile de novo com outro valor em `--wake-word`, por exemplo `wn9_alexa` ou `wn9_hiesp`. Para ver as opções:

```powershell
python scripts/build.py --list-wake-words
```

## Idiomas

Funcionam pela [personalidade do agente](personalidade.md), não pelo firmware.

| Diga | Resposta |
|---|---|
| "modo inglês" / "English mode" | Só em inglês |
| "modo espanhol" | Só em espanhol |
| "modo português" | Volta ao padrão |

O sotaque depende da voz escolhida no console. Os modos ainda não foram testados.
