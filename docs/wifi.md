# Falha ao conectar no Wi-Fi

## Sintomas neste aparelho

- Encontrava a rede com bom sinal (-54 a -63 dBm), mas não conectava. No log: `WiFi disconnected, reason: 2`, com a conexão parada em `auth`.
- A rede de configuração `Xiaozhi-XXXX` às vezes não aparecia.

## O que não resolveu

- Reiniciar.
- Apagar as configurações.
- Apagar toda a memória e regravar o firmware oficial.

## O que resolveu

Reduzir a potência de transmissão para **8,5 dBm**. A conexão passou na primeira tentativa.

**Pelo celular:** em `http://192.168.4.1`, nas opções avançadas, escolha o valor no campo de potência máxima (*Wi-Fi Max TX Power*).

**Pelo cabo** (depois de o Wi-Fi já ter sido configurado uma vez):

```powershell
python -m esptool --port COM3 read-flash 0x9000 0x4000 nvs.bin
python tools/nvs_ajustes.py nvs.bin nvs-novo.bin --potencia 34
python -m esptool --port COM3 write-flash 0x9000 nvs-novo.bin
```

O valor é em unidades de 0,25 dBm: `34` = 8,5 dBm.

## Causa

A suspeita é uma limitação de hardware (antena ou alimentação). **Não é um diagnóstico confirmado.**

## Cuidados

- Apagar a memória ou as configurações remove o ajuste, e a falha volta.
- Com menos potência o alcance é menor: use perto do roteador.
- A rede precisa ser de 2,4 GHz.
