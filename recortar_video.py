from __future__ import annotations

import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


def parse_time(value: str) -> int:
    parts = value.strip().split(":")
    if len(parts) not in (2, 3) or any(not re.fullmatch(r"[0-9]+", part) for part in parts):
        raise ValueError("Informe o horário como HH:MM ou HH:MM:SS.")
    hours, minutes = int(parts[0]), int(parts[1])
    seconds = int(parts[2]) if len(parts) == 3 else 0
    if minutes >= 60 or seconds >= 60:
        raise ValueError("Minutos e segundos devem estar entre 00 e 59.")
    return hours * 3600 + minutes * 60 + seconds


def format_time(seconds: int) -> str:
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def validate_range(start: int, end: int, duration: float | None = None) -> None:
    if start < 0 or end <= start:
        raise ValueError("O fim deve ser posterior ao início.")
    if duration is not None and end > duration:
        raise ValueError(f"O fim ultrapassa a duração do vídeo ({format_time(int(duration))}).")


def video_duration(source: Path) -> float:
    import imageio_ffmpeg

    reader = imageio_ffmpeg.read_frames(str(source))
    try:
        metadata = next(reader)
        duration = float(metadata["duration"])
    finally:
        reader.close()
    if duration <= 0:
        raise ValueError("Não foi possível identificar a duração deste vídeo.")
    return duration


def publish_output(temporary: Path, desired: Path) -> Path:
    index = 1
    destination = desired
    while True:
        try:
            descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(descriptor)
            break
        except FileExistsError:
            index += 1
            destination = desired.with_name(f"{desired.stem}_{index}{desired.suffix}")
    try:
        os.replace(temporary, destination)
    except OSError:
        destination.unlink(missing_ok=True)
        raise
    return destination


class CutCancelled(Exception):
    pass


def cut_video(source: Path, desired: Path, start: int, end: int,
              cancelled: threading.Event, on_progress) -> Path:
    import imageio_ffmpeg

    validate_range(start, end)
    desired.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(suffix=".mp4", prefix=".recorte_", dir=desired.parent)
    os.close(descriptor)
    temporary = Path(name)
    process = None
    try:
        if cancelled.is_set():
            raise CutCancelled()
        command = [
            imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error",
            "-nostdin", "-y", "-ss", str(start), "-i", str(source), "-t", str(end - start),
            "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "fast",
            "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", str(temporary),
        ]
        with tempfile.TemporaryFile() as errors:
            process = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=errors, text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

            def stop_when_cancelled():
                while process.poll() is None:
                    if cancelled.wait(0.2):
                        if process.poll() is None:
                            try:
                                process.terminate()
                            except OSError:
                                pass
                        return

            watcher = threading.Thread(target=stop_when_cancelled, daemon=True)
            watcher.start()
            try:
                for line in process.stdout:
                    key, separator, value = line.strip().partition("=")
                    if separator and key == "out_time_us":
                        try:
                            progress = int(value) / 1_000_000 / (end - start)
                            on_progress(max(0.0, min(progress, 1.0)))
                        except ValueError:
                            pass
                result = process.wait()
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait()
                process.stdout.close()
                watcher.join()
            if cancelled.is_set():
                raise CutCancelled()
            if result != 0:
                errors.seek(0)
                details = errors.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"Não foi possível recortar o vídeo.\n{details[-2500:]}")
        if temporary.stat().st_size == 0:
            raise RuntimeError("O FFmpeg gerou um arquivo vazio.")
        return publish_output(temporary, desired)
    finally:
        temporary.unlink(missing_ok=True)


def validate_filename(value: str) -> str:
    name = value.strip()
    if not name:
        return ""
    stem = name[:-4] if name.lower().endswith(".mp4") else name
    if (not stem or stem.endswith((".", " ")) or len(stem) > 180
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', stem)
            or re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³]",
                            stem.split(".")[0], re.IGNORECASE)):
        raise ValueError("Informe um nome de arquivo válido, sem pastas ou caracteres como / \\ : * ?.")
    return f"{stem}.mp4"


def application_directory() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


class VideoCutter(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Recortador de vídeos")
        self.geometry("860x640")
        self.minsize(700, 580)
        app_directory = application_directory()
        self.source = tk.StringVar()
        self.output = tk.StringVar(value=str(app_directory / "recortes"))
        self.start_time = tk.StringVar(value="00:00:00")
        self.end_time = tk.StringVar(value="00:10:00")
        self.file_name = tk.StringVar()
        self.status = tk.StringVar(value="Pronto")
        self.events = queue.Queue()
        self.cancelled = threading.Event()
        self.running = False
        self.closing = False
        self.clips = {}
        self.controls = []
        self.build_interface()
        videos = sorted(app_directory.glob("*.mp4"))
        if videos:
            self.source.set(str(videos[0]))
        self.protocol("WM_DELETE_WINDOW", self.close_window)
        self.after(100, self.handle_events)

    def build_interface(self):
        style = ttk.Style(self)
        style.theme_use("vista" if "vista" in style.theme_names() else "clam")
        style.configure("Treeview", rowheight=28)
        self.option_add("*Font", "{Segoe UI} 10")
        panel = ttk.Frame(self, padding=20)
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(5, weight=1)
        for row, label, variable, command in (
            (0, "Vídeo original", self.source, self.choose_video),
            (1, "Pasta de saída", self.output, self.choose_output),
        ):
            frame = ttk.Frame(panel)
            frame.grid(row=row, column=0, sticky="ew", pady=(0, 12))
            frame.columnconfigure(0, weight=1)
            ttk.Label(frame, text=label).grid(row=0, column=0, sticky="w")
            entry = ttk.Entry(frame, textvariable=variable)
            entry.grid(row=1, column=0, sticky="ew", padx=(0, 8))
            button = ttk.Button(frame, text="Escolher…", command=command)
            button.grid(row=1, column=1)
            self.controls.extend([entry, button])
        time_frame = ttk.Frame(panel)
        time_frame.grid(row=2, column=0, sticky="ew", pady=(0, 14))
        for column, label, variable in (
            (0, "Início (HH:MM:SS)", self.start_time),
            (1, "Fim (HH:MM:SS)", self.end_time),
        ):
            frame = ttk.Frame(time_frame)
            frame.grid(row=0, column=column, padx=(0, 20), sticky="w")
            ttk.Label(frame, text=label).pack(anchor="w")
            entry = ttk.Entry(frame, textvariable=variable, width=18)
            entry.pack()
            self.controls.append(entry)
        add = ttk.Button(time_frame, text="Adicionar trecho", command=self.add_clip)
        add.grid(row=0, column=2, sticky="s")
        self.controls.append(add)
        name_frame = ttk.Frame(time_frame)
        name_frame.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(12, 0))
        ttk.Label(name_frame, text="Nome do arquivo (opcional)").pack(anchor="w")
        name_entry = ttk.Entry(name_frame, textvariable=self.file_name)
        name_entry.pack(fill="x")
        self.controls.append(name_entry)
        ttk.Label(panel, text="Trechos").grid(row=3, column=0, sticky="w")
        remove = ttk.Button(panel, text="Remover selecionados", command=self.remove_clips)
        remove.grid(row=4, column=0, sticky="e", pady=(0, 6))
        self.controls.append(remove)
        table_frame = ttk.Frame(panel)
        table_frame.grid(row=5, column=0, sticky="nsew")
        self.table = ttk.Treeview(table_frame, columns=("name", "start", "end", "duration", "status"),
                                  show="headings", selectmode="extended")
        for name, label, width in (
            ("name", "Arquivo", 220), ("start", "Início", 90), ("end", "Fim", 90),
            ("duration", "Duração", 90), ("status", "Situação", 140),
        ):
            self.table.heading(name, text=label)
            self.table.column(name, width=width, minwidth=80)
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.progress = ttk.Progressbar(panel, maximum=100)
        self.progress.grid(row=6, column=0, sticky="ew", pady=(16, 6))
        ttk.Label(panel, textvariable=self.status, wraplength=640).grid(row=7, column=0, sticky="w")
        actions = ttk.Frame(panel)
        actions.grid(row=8, column=0, sticky="e", pady=(12, 0))
        self.export_button = ttk.Button(actions, text="Exportar trechos", command=self.export)
        self.export_button.pack(side="left", padx=(0, 8))
        self.controls.append(self.export_button)
        self.cancel_button = ttk.Button(actions, text="Cancelar", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="left")
        ttk.Button(actions, text="Abrir pasta", command=self.open_output).pack(side="left", padx=(8, 0))

    def choose_video(self):
        path = filedialog.askopenfilename(filetypes=[
            ("Vídeos", "*.mp4 *.mkv *.mov *.avi *.webm *.m4v"), ("Todos os arquivos", "*.*")])
        if path:
            self.source.set(path)

    def choose_output(self):
        path = filedialog.askdirectory()
        if path:
            self.output.set(path)

    def add_clip(self):
        try:
            start, end = parse_time(self.start_time.get()), parse_time(self.end_time.get())
            validate_range(start, end)
            name = validate_filename(self.file_name.get())
        except ValueError as error:
            messagebox.showerror("Dados inválidos", str(error))
            return
        item = self.table.insert("", "end", values=(
            name or "Automático", format_time(start), format_time(end), format_time(end - start), "Na fila"))
        self.clips[item] = (start, end, name)
        self.file_name.set("")
        self.start_time.set("00:00:00")
        self.end_time.set("00:00:00")

    def remove_clips(self):
        if not self.running:
            for item in self.table.selection():
                self.table.delete(item)
                del self.clips[item]

    def export(self):
        clips = [(item, clip) for item, clip in self.clips.items()
                 if self.table.set(item, "status") != "Concluído"]
        if not clips:
            messagebox.showinfo("Exportação", "Não há trechos pendentes para exportar.")
            return
        if not Path(self.source.get()).is_file() or not self.output.get().strip():
            messagebox.showerror("Dados incompletos", "Escolha um vídeo, uma pasta e adicione pelo menos um trecho.")
            return
        self.running = True
        self.cancelled.clear()
        self.progress["value"] = 0
        self.status.set("Verificando a duração do vídeo…")
        for control in self.controls:
            control.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        for item, _ in clips:
            self.table.set(item, "status", "Na fila")
        threading.Thread(target=self.export_worker, args=(
            Path(self.source.get()), Path(self.output.get()), clips), daemon=True).start()

    def export_worker(self, source, output, clips):
        completed = 0
        current = None
        try:
            duration = video_duration(source)
            for item, (start, end, name) in clips:
                current = item
                validate_range(start, end, duration)
            for index, (item, (start, end, name)) in enumerate(clips):
                current = item
                if self.cancelled.is_set():
                    raise CutCancelled()
                self.events.put(("clip", item, "Recortando…"))
                self.events.put(("status", f"Recortando trecho {index + 1} de {len(clips)}"))
                name = name or (f"{source.stem}_trecho_{index + 1:02d}_"
                        f"{format_time(start).replace(':', '-')}_a_{format_time(end).replace(':', '-')}.mp4")
                destination = cut_video(source, output / name, start, end, self.cancelled,
                    lambda fraction: self.events.put(("progress", (index + fraction) / len(clips) * 100)))
                completed += 1
                self.events.put(("clip", item, "Concluído"))
            self.events.put(("done", "Concluído", f"{completed} trecho(s) salvo(s) em:\n{output}"))
        except CutCancelled:
            if current is not None:
                self.events.put(("clip", current, "Cancelado"))
            self.events.put(("done", "Cancelado", f"{completed} trecho(s) concluído(s) foram preservados."))
        except Exception as error:
            if current is not None:
                self.events.put(("clip", current, "Erro"))
            self.events.put(("error", str(error)))

    def handle_events(self):
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "clip":
                    self.table.set(event[1], "status", event[2])
                elif event[0] == "status":
                    self.status.set(event[1])
                elif event[0] == "progress":
                    self.progress["value"] = event[1]
                elif event[0] in ("done", "error"):
                    self.running = False
                    for control in self.controls:
                        control.configure(state="normal")
                    self.cancel_button.configure(state="disabled")
                    self.status.set(event[1] if event[0] == "done" else "Falha na exportação")
                    if self.closing:
                        self.destroy()
                        return
                    if event[0] == "error":
                        messagebox.showerror("Erro", event[1])
                    else:
                        if event[1] == "Concluído":
                            self.progress["value"] = 100
                        messagebox.showinfo(event[1], event[2])
        except queue.Empty:
            pass
        self.after(100, self.handle_events)

    def cancel(self):
        self.cancelled.set()
        self.cancel_button.configure(state="disabled")
        self.status.set("Cancelando…")

    def close_window(self):
        if self.running:
            if messagebox.askyesno("Fechar", "Cancelar a exportação e fechar?"):
                self.closing = True
                self.cancel()
        else:
            self.destroy()

    def open_output(self):
        path = Path(self.output.get())
        if path.is_dir():
            os.startfile(str(path.resolve()))
        else:
            messagebox.showinfo("Pasta de saída", "A pasta será criada na primeira exportação.")


def main():
    try:
        import imageio_ffmpeg
        imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError) as error:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Dependência necessária",
            f"Instale a dependência com:\npython -m pip install -r requirements.txt\n\n{error}")
        root.destroy()
        return
    VideoCutter().mainloop()


if __name__ == "__main__":
    main()