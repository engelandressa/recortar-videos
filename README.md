# Recortador de Vídeos

Aplicação de desktop para Windows destinada à seleção e exportação de trechos de vídeo. O projeto oferece uma interface gráfica para organizar vários intervalos em uma fila e salvá-los como arquivos MP4 independentes. O arquivo original não é modificado.

## Funcionalidades

- Seleção de vídeos MP4, MKV, MOV, AVI, WebM e M4V.
- Definição de início e fim nos formatos `HH:MM` e `HH:MM:SS`.
- Organização de vários recortes por fila, com nome de arquivo opcional.
- Reinício dos campos de horário para `00:00:00` após cada inclusão.
- Continuação de exportações sem repetir recortes já concluídos.
- Acompanhamento de progresso e cancelamento do processamento.
- Preservação do vídeo original e prevenção de sobrescrita de arquivos existentes.

## Versão web

A pasta `web/` contém uma versão que roda no navegador com ffmpeg.wasm. O vídeo não é enviado para nenhum servidor.

Para testar: `python -m http.server 8000 -d web` e acesse http://localhost:8000.

Para publicar na Vercel, importe o repositório e defina **Root Directory** como `web`.

## Requisitos

- Windows 10 ou posterior.
- Python 3.10 ou posterior para executar a partir do código-fonte ou gerar o executável.

O pacote `imageio-ffmpeg` fornece o FFmpeg necessário. Não é preciso instalar o FFmpeg separadamente.

## Executar pelo código-fonte

Abra o PowerShell na pasta do projeto e execute:

```powershell
python -m pip install -r requirements.txt
python recortar_video.py
```

## Gerar o executável para Windows

Dê duplo clique em `build_exe.bat` ou execute-o pelo PowerShell:

```powershell
.\build_exe.bat
```

O script instala o PyInstaller e as dependências do aplicativo e gera `dist/RecortadorDeVideos.exe`. O executável pode ser iniciado com duplo clique e não exige uma instalação separada do Python na máquina de destino. Para disponibilizá-lo no GitHub, publique o arquivo como ativo de uma versão (Release); os diretórios de build e distribuição são ignorados pelo Git.

## Utilização

1. Selecione o vídeo original e a pasta de destino. A pasta `recortes`, ao lado do aplicativo, é usada inicialmente.
2. Informe os horários de início e fim do primeiro intervalo e, se desejar, o nome do arquivo.
3. Selecione **Adicionar trecho**. Os horários são zerados para que o próximo intervalo seja informado manualmente; o campo de nome também é limpo.
4. Repita a operação para cada intervalo. Ajuste os dois horários a cada inclusão.
5. Selecione **Exportar trechos**. Recortes concluídos em uma exportação anterior não são processados novamente.
6. Use **Abrir pasta** para acessar os arquivos gerados.

Horários são aceitos como `HH:MM` ou `HH:MM:SS`. Por exemplo, o intervalo de `01:10:00` a `01:25:00` tem duração de 15 minutos. Os limites são validados antes do processamento e não podem ultrapassar a duração do vídeo.

## Processamento e limitações

Os intervalos são reencodificados em H.264 com áudio AAC para oferecer cortes precisos e ampla compatibilidade. A reencodificação pode levar alguns minutos e causar pequena perda de qualidade. Vídeos sem áudio são aceitos. São exportados somente o primeiro fluxo de vídeo e a primeira faixa de áudio; legendas e faixas adicionais não são copiadas.

Arquivos de saída existentes não são sobrescritos: um sufixo numérico é acrescentado ao novo arquivo. Ao cancelar, os recortes concluídos são preservados e o arquivo parcial é removido. Recomenda-se verificar o espaço livre antes de processar vídeos longos.

## Testes

Execute a suíte automatizada com:

```powershell
python -m unittest -v test_recortar_video
```

## Estrutura do projeto

| Arquivo ou diretório | Descrição |
| --- | --- |
| `recortar_video.py` | Interface gráfica e lógica de recorte e exportação. |
| `test_recortar_video.py` | Testes automatizados. |
| `requirements.txt` | Dependências de execução. |
| `build_exe.bat` | Instala dependências de build e gera o executável Windows. |
| `recortes/` | Pasta padrão para os vídeos exportados. |

