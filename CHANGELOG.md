# Histórico

## 2.0.0

- Preservei os sete arquivos da entrega 1.0 em `legacy/` e implantei a 2.0 em diretório separado.
- Separei persistência, DSP, camadas visuais, biblioteca, metadados, cliente opcional de imagens, renderização e interface em módulos.
- Criei projetos schema 2, importação de configuração legada, presets, fila e catálogo SQLite com retomada.
- Integrei síntese de sinais e ambientes, importação com crossfade, mixer, análise estéreo, WAV 24 bits, FLAC, AAC e controle de true peak no MP4.
- Adicionei composição em camadas, prévia, identidade configurável, thumbnail e prompts em português e inglês.
- Adicionei exportação em lote e pacote de publicação com relatório e licenças.
- Migrei a interface de Tk para PySide6. A validação Linux identificou um crash com a série 6.12 do PySide6. A série 6.8.3 iniciou e passou nos testes.
- Acrescentei scripts Windows para instalação, abertura e empacotamento `onedir`. Validação no Windows e EXE permanecem pendentes.

## Auditoria da 1.0

| Origem | Comportamento encontrado | Integração na 2.0 |
|---|---|---|
| `legacy/engine.py` | Configuração imutável, cenas Pillow e síntese FFmpeg. FFprobe não participava da conclusão. O motor substituía o arquivo de destino após processamento. | Migração de campos, síntese em blocos, composição em camadas, checkpoints e validação pré-publicação. |
| `legacy/studio.py` | Tk/ttk em português, presets fixos, prévia de imagem, teste de 20 s, worker e fila de eventos em memória. | PySide6 com 11 áreas funcionais, teste de 30 s, prévias, projetos persistentes e fila SQLite. |
| `legacy/requirements.txt` | Pillow e imageio-ffmpeg. | NumPy, SciPy, Pillow, PySide6 e platformdirs. FFmpeg e FFprobe são encontrados em `bin/` ou no PATH. |
| `legacy/*.bat` | Criavam venv, abriam Tk e geravam um pacote PyInstaller `onedir`. | Scripts com Python 3.12, novo ponto de entrada e instruções para os binários e licenças. |
| `legacy/LEIA-ME.txt` | Orientação Windows e listagem dos testes históricos em Linux. | README de uso, empacotamento e cobertura de validação atual. |

O projeto antigo oferecia cenários estrelado, nebulosa e preto, imagens importadas, chuva e oceano sintéticos, ruídos rosa e marrom, bitrate AAC de 192 kb/s e saída H.264. Esses modos estão disponíveis na 2.0 e as composições antigas exatas continuam no motor legado. Os testes históricos do README original são registros do autor original.
