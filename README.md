# F1-Video-Generator

Gera clipes verticais (9:16, 1080×1920) no estilo "F1 game + música chill + filtro vintage" para TikTok / Reels / Shorts.

Pipeline: busca uma gameplay no YouTube (ou usa um arquivo local) → baixa **só o trecho** necessário → enquadra em 9:16 → aplica filtro vintage (curvas quentes, saturação reduzida, leve desfoque, granulação, vinheta) → coloca uma música aleatória da pasta `music/` com fade in/out → exporta MP4 H.264 + AAC.

## Requisitos

- Python 3.10+
- FFmpeg (com `ffprobe`)
- `deno` ou `node` (o yt-dlp precisa deles para resolver o desafio JS do YouTube)
- Opcional: GPU NVIDIA → encode via NVENC (detectado automaticamente)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Músicas

Coloque arquivos de áudio (`.mp3`, `.m4a`, `.wav`, `.flac`, `.ogg`, `.opus`) em `music/`. Uma faixa aleatória é escolhida a cada vídeo, começando de um ponto aleatório.

Use músicas royalty-free / com licença para redes sociais (ex.: YouTube Audio Library, Pixabay Music, artistas que liberam uso). Músicas com copyright costumam ser silenciadas ou derrubadas pelas plataformas. Download do Spotify não é suportado (conteúdo com DRM).

## Fontes aprovadas (`sources.txt`)

Em vez de depender da busca, mantenha uma lista de vídeos que você já conferiu (sem facecam, HUD limpo, licença ok). Quando `sources.txt` tem entradas, o gerador sorteia dela por padrão.

Formato, um vídeo por linha:

```
URL  [INÍCIO-FIM ...]  [| legenda]  [# comentário]

https://www.youtube.com/watch?v=abc123  2:10-5:30  8:00-9:15  | Suzuka, 1997  # sem facecam
https://www.youtube.com/watch?v=def456                                         # vídeo todo serve
```

- **Janelas** (`2:10-5:30`, `1:02:00-1:04:30`, `90-150`) limitam de onde o trecho é tirado, para pular menus, replays ou partes com facecam. As janelas mais longas são sorteadas com mais frequência. Sem janelas, vale o vídeo todo (menos os 10% do início e do fim).
- **Legenda** depois de `|` é usada quando `--caption` não é passado.

Para adicionar, use o comando abaixo. Ele confere a licença e a duração, avisa sobre janelas inválidas, evita duplicatas e grava o título e o canal como comentário:

```bash
.venv/bin/python -m f1gen --add-source "https://www.youtube.com/watch?v=..." --windows "2:10-5:30, 8:00-9:15" --caption "Suzuka, 1997"
```

## Uso

```bash
# Sorteia de sources.txt (ou, se estiver vazio, busca no YouTube só vídeos Creative Commons)
.venv/bin/python -m f1gen

# Ignora sources.txt e faz uma busca aleatória
.venv/bin/python -m f1gen --search

# Busca específica, 30 s, com legenda
.venv/bin/python -m f1gen --query "F1 25 Monaco onboard" --length 30 --caption "Monaco, 1995"

# Vídeo específico do YouTube a partir de 2:15
.venv/bin/python -m f1gen --url "https://www.youtube.com/watch?v=..." --start 135

# Sua própria gravação do jogo
.venv/bin/python -m f1gen --input minha_volta.mp4 --framing blur

# Mantém o som do motor baixinho por trás da música
.venv/bin/python -m f1gen --game-volume 0.15
```

| Opção | Descrição |
|---|---|
| `--input` / `--url` / `--query` / `--search` | Fonte: arquivo local, URL do YouTube, termo de busca ou busca aleatória (padrão: `sources.txt`) |
| `--sources` | Arquivo de fontes aprovadas (padrão `sources.txt`) |
| `--add-source URL` + `--windows` | Adiciona um vídeo à lista e sai |
| `--any-license` | Não restringe a busca a vídeos Creative Commons |
| `--music` / `--music-dir` | Música específica ou pasta de músicas (padrão `music/`) |
| `--length` | Duração do clipe em segundos (padrão 20) |
| `--start` | Início do trecho na fonte (padrão: aleatório, evitando início/fim) |
| `--framing` | `crop` (preenche 9:16) ou `blur` (quadro inteiro sobre fundo desfocado) |
| `--game-volume` | Volume do áudio original (0 = só música) |
| `--caption` | Texto sobreposto |
| `--encoder` | `auto`, `nvenc` ou `x264` |
| `--seed` | Semente para escolhas reproduzíveis |

Saída em `output/f1_<timestamp>.mp4`, junto com `*.credits.txt` com título, canal, URL e licença da gameplay e o nome da música. **Licenças CC BY exigem atribuição**: coloque esses créditos na legenda do post.

## Ajustando o visual

O filtro fica em `VINTAGE` em `f1gen/render.py`, uma cadeia de filtros do FFmpeg:

- `curves=preset=vintage`: tons quentes e desbotados
- `eq=saturation=…:contrast=…`: saturação e contraste
- `unsharp=5:5:-0.4`: leve suavização (valor negativo = blur)
- `noise=alls=14:allf=t`: granulação temporal (aumente para mais "filme")
- `vignette=angle=…`: escurecimento das bordas
