# Frequency Studio 2.0

Estação desktop para produzir trilhas originais, vídeos ambientes e pacotes de publicação. A síntese, a composição procedural, a biblioteca e a fila funcionam localmente.

## Windows 10 e 11 x64

1. Extraia todo o ZIP para uma pasta gravável.
2. Instale [Python 3.12 x64](https://www.python.org/downloads/windows/) com o launcher `py`.
3. Use uma compilação Windows x64 de [FFmpeg e FFprobe](https://ffmpeg.org/download.html). Coloque os dois executáveis no PATH ou em `bin/`. Para H.264 por CPU, a compilação deve oferecer `libx264`.
4. Execute `INSTALAR_E_ABRIR.bat` para instalar as dependências e iniciar. Depois, use `ABRIR.bat`.

O ambiente virtual fica em `.venv/`. Configurações, SQLite, logs e checkpoints ficam no diretório de dados do usuário, acessível em **Configurações → Abrir diretório de dados**.

Para empacotar, forneça `bin/ffmpeg.exe`, `bin/ffprobe.exe` e os avisos originais da compilação em `bin/LICENSE-FFMPEG.txt`. Execute `CRIAR_EXE.bat` no Windows. O script produz uma pasta `dist/FrequencyStudio/` com PyInstaller em modo `onedir`. Mantenha a pasta inteira junta. Uma redistribuição precisa respeitar as licenças da compilação multimídia e das demais dependências, incluindo obrigações relativas a código-fonte quando aplicáveis. Este pacote contém o código-fonte e os scripts de empacotamento.

## Primeiro projeto

- No **Painel inicial**, use **Renderização rápida · 30 s** para criar um teste em 720p a 2 FPS. O projeto inicial completo tem 3 horas em 1080p a 30 FPS. Também há JSONs editáveis em `resources/presets/`.
- Em **Projetos**, edite duração, formato ou master. O formato JSON schema 2 preserva pistas, camadas, identidade, licenças, metadados e histórico. **Exportar com recursos** cria uma cópia com referências relativas e arquivos anexados. A abertura aceita JSON com os campos de configuração 1.0, que podem ser obtidos de `dataclasses.asdict(Config(...))` no motor legado. O 1.0 não tinha um schema de projeto salvo.
- No **Estúdio de áudio**, adicione pistas de síntese ou selecione **Gravação importada** para arquivos legíveis pelo FFmpeg. Duração de pista zero usa o tempo restante do projeto. O A4 é uma referência musical gravada no projeto. Mudar o A4 não altera valores em Hz já definidos nas pistas.
- Na **Biblioteca de frequências**, acrescente presets ao mixer e salve presets próprios. O demonstrativo separa os canais em 526 e 530 Hz. Adicione uma pista de tom puro a 528 Hz para que essa frequência também esteja presente. Use as categorias de sono, estudo ou meditação como rótulos editoriais.
- No **Estúdio visual**, adicione e reordene camadas. Os valores X/Y ancoram o zoom e permitem diferentes centros de movimento entre camadas. Use a prévia em movimento para ver até cinco segundos da composição com FFmpeg. A biblioteca em `resources/backgrounds/` aceita imagens próprias organizadas por frequência ou tema.
- No **Estúdio de miniaturas**, escolha um template editorial e ajuste texto, tipografia, posição, imagem e marca. Exporte PNG ou JPEG em 1280 × 720, 1920 × 1080 ou 3840 × 2160.
- Na **Biblioteca de recursos**, registre autoria, origem, licença e permissões. O SHA-256 é calculado no registro. A presença de um recurso no projeto não comprova o direito de publicar. Os sons ambientes procedurais são identificados como síntese.
- No **Estúdio de SEO**, gere metadados em PT-BR ou inglês, revise os valores e salve a versão revisada no projeto. Confirme a lista de faixas e os créditos se editar o mixer depois da revisão.
- Na **Fila de renderização**, enfileire um MP4, um lote de JSONs ou um pacote. As opções do pacote controlam MP4, thumbnail, WAV e metadados. Projeto, licenças e relatório acompanham o pacote. **Retomar** reutiliza os checkpoints de um trabalho cancelado, falho ou interrompido. Use **Detalhes** para localizar o log.
- No **Controle de qualidade**, consulte o relatório da renderização ou analise mídia própria. O espectro, o espectrograma e a forma de onda estéreo usam a prévia curta do Estúdio de áudio.

## Identidade e imagens externas

O arquivo `resources/branding.json` associa escolhas artísticas de cor e conceito a frequências. Um pacote local pode usar um manifesto JSON com `palettes`, `assets`, `visuals`, `presets` e `thumbnail`. Consulte `resources/branding-example.json`. Coloque imagens, fontes e marcas junto ao manifesto e use referências relativas.

Os prompts PT/EN podem ser copiados para qualquer editor. Para chamar um serviço pelo aplicativo, use um endpoint HTTPS no formato de geração de imagens compatível com `data[0].b64_json`. Configure `FREQUENCY_STUDIO_IMAGE_API_KEY` no ambiente antes da abertura. `FREQUENCY_STUDIO_IMAGE_API_URL` e `FREQUENCY_STUDIO_IMAGE_MODEL` são opcionais e preenchem os campos da janela. A integração envia o prompt exibido mediante confirmação do operador. Credenciais ficam fora dos projetos e dos logs de renderização. O serviço externo pode cobrar pela geração. O adaptador foi testado com resposta simulada.

## Motor e qualidade

- Ondas quadradas, triangulares e dente de serra usam síntese aditiva com truncamento abaixo de Nyquist. São usadas até 128 parciais nos osciladores aditivos. FM usa modulação de fase e mantém margem em torno da portadora.
- A mixagem usa blocos de ponto flutuante. Os checkpoints guardam a posição de amostra e os estados de filtros e geradores pseudoaleatórios. A exportação entrega WAV PCM 24 bits, FLAC ou AAC. WAV longo usa RF64 quando necessário.
- A análise do FFmpeg aplica medição de loudness e true peak baseada em BS.1770. O relatório inclui RMS, sample peak, DC por canal, correlação e clipping na entrada de masterização. O teto no MP4 usa atenuação global conforme o true peak medido e correção iterativa após a decodificação de AAC. A normalização LUFS é opcional. Os números em dBFS/dBTP são níveis digitais.
- O vídeo usa segmentos com validação de codec, dimensões, contagem de quadros e hash. A codificação AAC do MP4 usa uma única fase contínua sobre o PCM. O resultado é conferido por FFprobe.
- A pasta de cache contém PCM, cópias temporárias e segmentos. A estimativa de tamanho é indicativa, pois CRF depende da cena. Projetos longos podem exigir dezenas de GiB. Exclua o diretório de cache de um trabalho concluído se precisar recuperar espaço. Manter a pasta permite diagnóstico pelo log.
- Mudanças no projeto ou em recursos usados invalidam a retomada daquele trabalho. A fila preserva o snapshot de cada projeto. Destinos existentes são protegidos contra sobrescrita.

## Desenvolvimento

```sh
python -m venv .venv
python -m pip install -r requirements-dev.txt
python -m pytest -q
python main.py
```

Use o Python do ambiente virtual nos três últimos comandos. No Linux sem display, defina `QT_QPA_PLATFORM=offscreen` para os testes da interface. `ffmpeg` e `ffprobe` devem estar acessíveis nos testes. A FFT usa Hann periódica em dois segundos, com bins de 0,5 Hz para os testes de portadora. Os testes de frequências selecionadas alinham o sinal aos bins e verificam a separação de canais. Importação com crossfade usa tolerância de 12 Hz devido às bandas laterais do loop de teste.

## Validação e limites

24 testes automatizados passaram. Validação realizada em Linux com Python 3.12.14, FFmpeg 7.1.5 e PySide6 6.8.3. O teste de 30 s produziu 60 quadros em 1280 × 720, H.264, AAC estéreo a 48 kHz, WAV PCM de 24 bits e os arquivos de publicação. Foram exercitados cancelamento, retomada de PCM bit a bit, reutilização de segmento de vídeo, fallback injetado para CPU, imagem/vídeo em camadas, caminhos acentuados, formatos de áudio e abertura da interface. Os testes com nomes do Windows foram executados em Linux. Os testes de disponibilidade retornaram CPU utilizável e NVENC, AMF e QSV indisponíveis neste host.

Windows 10/11, empacotamento do EXE, reprodução física de áudio, aceleração por hardware e exportações de várias horas exigem validação no ambiente alvo. O master da versão atual usa atenuação global por true peak. O editor visual oferece composição por camadas e movimento procedural simples. Os pacotes de identidade são importados a partir de um diretório com manifesto JSON.

## Referências

- [Filtros FFmpeg](https://ffmpeg.org/ffmpeg-filters.html)
- [Formatos FFmpeg](https://ffmpeg.org/ffmpeg-formats.html)
- [ITU-R BS.1770](https://www.itu.int/rec/R-REC-BS.1770)
- [Configurações de codificação do YouTube](https://support.google.com/youtube/answer/1722171)
- [Políticas de monetização do YouTube](https://support.google.com/youtube/answer/1311392)
- [PyInstaller](https://www.pyinstaller.org/en/stable/usage.html)
