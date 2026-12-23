# Instalação passo a passo

> ⚠️ Só para a placa `zhengchen-cam`. Firmware de outra placa pode danificar o aparelho.

Exemplos no Windows (PowerShell). Troque `COM3` pela porta do seu aparelho.

## 1. Preparar

```powershell
pip install -r tools/requirements.txt
```

Use um cabo USB de **dados**. Se a porta não aparecer, segure **BOOT** ao conectar.

## 2. Fazer backup (não pule)

```powershell
python -m esptool --port COM3 --baud 921600 read-flash 0 0x1000000 backup-completo.bin
```

O arquivo contém a senha do Wi-Fi. Guarde com você e não publique.

## 3. Compilar

Instale o [ESP-IDF 6.1](https://github.com/espressif/esp-idf) e rode, na pasta dele, `.\export.ps1`. Depois:

```powershell
git clone --branch v2.6.0 https://github.com/78/xiaozhi-esp32.git
cd xiaozhi-esp32
git apply CAMINHO/jarvis/firmware/jarvis-v2.6.0.patch
python scripts/build.py zhengchen/cam --name zhengchen-cam --language pt-BR --wake-word wn9_jarvis_tts
```

## 4. Gravar

Dentro de `xiaozhi-esp32/build`. A área de configurações (`0x9000`) não é apagada.

```powershell
python -m esptool --port COM3 --baud 921600 write-flash 0x0 bootloader/bootloader.bin 0x8000 partition_table/partition-table.bin 0xd000 ota_data_initial.bin 0x20000 xiaozhi.bin 0x800000 generated_assets.bin
```

## 5. Configurar o Wi-Fi

1. No celular, conecte na rede `Xiaozhi-XXXX` criada pelo aparelho.
2. Abra `http://192.168.4.1`.
3. Ajuste a potência, se precisar (veja [Wi-Fi](wifi.md)), escolha a sua rede e digite a senha.

## 6. Vincular

Entre em [xiaozhi.me](https://xiaozhi.me), clique em **Add Device** e digite o código de 6 dígitos da tela.
Depois, na lista de aparelhos, **desligue a chave OTA**: uma atualização automática substituiria a sua compilação.

## 7. Carinhas

Na pasta deste repositório:

```powershell
python tools/carinhas.py --saida carinhas
python tools/emojis.py --xiaozhi CAMINHO/xiaozhi-esp32 --carinhas carinhas
python -m esptool --port COM3 write-flash 0x800000 assets-emojis.bin
```

Para trocar também o estilo clássico por GIFs seus, acrescente `--gifs CAMINHO/dos/gifs` ao segundo comando.

Com o patch, o tema escuro e a potência do Wi-Fi já vêm de fábrica. Sem o patch, ajuste com `tools/nvs_ajustes.py`.

## 8. Ferramentas MCP (opcional)

```powershell
cd mcp
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\start.ps1
```

Preencha o `.env` antes de iniciar.

## Voltar atrás

```powershell
python -m esptool --port COM3 --baud 921600 write-flash 0 backup-completo.bin
```
