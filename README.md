# Video Trimmer

Select sections of a video and export them as separate MP4 files. The project has a **web version** that runs in the browser and a **desktop app** for Windows. The original file is never modified.

<p>
  <img src="docs/preview.png" alt="App preview" height="300">
</p>

**Live demo:** https://video-trimmer-self.vercel.app/

## Features

- Supports MP4, MKV, MOV, AVI, WebM and M4V videos.
- Start and end times in `HH:MM` or `HH:MM:SS` format.
- Queue several clips, each with an optional file name.
- Time fields reset to `00:00:00` after each clip is added.
- Export again without reprocessing completed clips.
- Progress tracking and cancellation.

## Web version

Built with HTML, CSS, JavaScript and [ffmpeg.wasm](https://ffmpegwasm.netlify.app/). Videos are processed on your own computer and are not uploaded to any server.

### Run locally

```bash
python -m http.server 8000 -d web
```

Then open http://localhost:8000. An internet connection is needed to download FFmpeg (about 30 MB).

### Usage

1. Choose a video file.
2. Enter the start and end times and, optionally, a file name.
3. Click **Add clip**. Repeat for each section.
4. Click **Export clips**.
5. Click **Download** next to each clip.

### Deploy to Vercel

Import the repository and set **Root Directory** to `web` before deploying.

### Limitations

- The default cut is fast because it does not re-encode, so clips may start or end slightly off the requested time.
- **Precise cut** re-encodes the video. It is accurate but much slower.
- Very large videos or long clips may exceed the browser's memory. Use the desktop app for those.

## Desktop app

The desktop interface is in Portuguese.

### Requirements

- Windows 10 or later.
- Python 3.10 or later to run from source or build the executable.

The `imageio-ffmpeg` package provides FFmpeg, so no separate installation is needed.

### Run from source

```powershell
python -m pip install -r requirements.txt
python recortar_video.py
```

### Build the Windows executable

Double-click `build_exe.bat` or run it from PowerShell:

```powershell
.\build_exe.bat
```

The script installs PyInstaller and the dependencies, then creates `dist/RecortadorDeVideos.exe`, which runs without a separate Python installation. To share it on GitHub, attach it to a Release; the build and distribution folders are ignored by Git.

### Usage

1. Select the source video and the destination folder. The `recortes` folder next to the app is used by default.
2. Enter the start and end times of the first section and, optionally, a file name.
3. Click **Adicionar trecho** (Add clip).
4. Repeat for each section.
5. Click **Exportar trechos** (Export clips).
6. Click **Abrir pasta** (Open folder) to see the files.

For example, `01:10:00` to `01:25:00` is a 15-minute clip. Times are validated before processing and cannot exceed the video's length.

### Processing and limitations

Clips are re-encoded to H.264 with AAC audio for precise cuts and broad compatibility. This can take a few minutes and cause a slight loss of quality. Videos without audio are accepted. Only the first video stream and first audio track are exported; subtitles and additional tracks are not copied.

Existing files are not overwritten: a numeric suffix is added to the new file. When you cancel, completed clips are kept and the partial file is removed. Check your free disk space before processing long videos.

## Tests

Tests cover the desktop app:

```powershell
python -m unittest -v test_recortar_video
```

## Project structure

| File or folder | Description |
| --- | --- |
| `web/` | Web version. |
| `recortar_video.py` | Desktop interface and trimming logic. |
| `test_recortar_video.py` | Automated tests. |
| `requirements.txt` | Desktop dependencies. |
| `build_exe.bat` | Builds the Windows executable. |
| `recortes/` | Default output folder for the desktop app. |

## Author

Developed by Andressa Engel: [LinkedIn](https://www.linkedin.com/in/andressa-engel/) · [GitHub](https://github.com/engelandressa) · [Website](https://andressaengel.com/)
