from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from recortar_video import (CutCancelled, VideoCutter, application_directory, cut_video,
                            format_time, parse_time, publish_output, validate_filename,
                            validate_range)


class TimeTests(unittest.TestCase):
    def test_hours_minutes_and_seconds(self):
        self.assertEqual(parse_time("02:15"), 8100)
        self.assertEqual(parse_time(" 02:15:30 "), 8130)
        self.assertEqual(format_time(8130), "02:15:30")
        self.assertEqual(parse_time("100:00:00"), 360000)

    def test_invalid_times(self):
        for value in ("", "10", "00:60", "01:00:60", "-1:00", "1:2:3:4", "a:00", "1: 2"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_time(value)

    def test_invalid_ranges(self):
        for start, end, duration in ((10, 10, None), (20, 10, None), (-1, 5, None), (0, 11, 10)):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                validate_range(start, end, duration)
        validate_range(7200, 8100, 9000)

    def test_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            desired = Path(directory) / "trecho.mp4"
            desired.write_bytes(b"original")
            temporary = Path(directory) / "temporary.mp4"
            temporary.write_bytes(b"new")
            result = publish_output(temporary, desired)
            self.assertEqual(desired.read_bytes(), b"original")
            self.assertEqual(result.read_bytes(), b"new")
            self.assertEqual(result.name, "trecho_2.mp4")

    def test_pre_cancelled_cut_leaves_no_files(self):
        try:
            import imageio_ffmpeg
        except ImportError:
            self.skipTest("Instale requirements.txt para testar o cancelamento.")
        with tempfile.TemporaryDirectory() as directory:
            cancelled = threading.Event()
            cancelled.set()
            with self.assertRaises(CutCancelled):
                cut_video(Path("source.mp4"), Path(directory) / "trecho.mp4", 0, 1, cancelled, lambda value: None)
            self.assertEqual(list(Path(directory).iterdir()), [])


class FileNameTests(unittest.TestCase):
    def test_optional_name_and_extension(self):
        self.assertEqual(validate_filename("  "), "")
        self.assertEqual(validate_filename(" Reunião - parte 1 "), "Reunião - parte 1.mp4")
        self.assertEqual(validate_filename("Parte 2.MP4"), "Parte 2.mp4")

    def test_invalid_windows_names(self):
        for name in ("../video", "pasta\\video", "C:video", "trecho?", "nome.",
                     "CON", "nul.mp4", "COM1", "LPT2.teste", ".mp4", "a\x00b", "a" * 181):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_filename(name)

    def test_queue_and_export_keep_individual_names(self):
        app = VideoCutter()
        app.withdraw()
        self.addCleanup(app.destroy)
        for index, name in enumerate(("Abertura", "Discussão.mp4", "")):
            app.start_time.set(format_time(index * 600))
            app.end_time.set(format_time((index + 1) * 600))
            app.file_name.set(name)
            app.add_clip()
            self.assertEqual(app.file_name.get(), "")
        items = list(app.clips.items())
        self.assertEqual(app.table.set(items[0][0], "name"), "Abertura.mp4")
        self.assertEqual(app.table.set(items[2][0], "name"), "Automático")
        with patch("recortar_video.video_duration", return_value=3600), patch("recortar_video.cut_video") as cut:
            app.export_worker(Path("original.mp4"), Path("recortes"), items)
        self.assertEqual(cut.call_count, 3)
        self.assertEqual(cut.call_args_list[0].args[1], Path("recortes/Abertura.mp4"))
        self.assertEqual(cut.call_args_list[1].args[1], Path("recortes/Discussão.mp4"))
        self.assertEqual(cut.call_args_list[2].args[1],
                         Path("recortes/original_trecho_03_00-20-00_a_00-30-00.mp4"))
        with patch("recortar_video.messagebox.showerror") as show_error:
            app.file_name.set("../inválido")
            app.add_clip()
            show_error.assert_called_once()
        self.assertEqual(len(app.clips), 3)

    def test_export_skips_completed_clips(self):
        app = VideoCutter()
        app.withdraw()
        self.addCleanup(app.destroy)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.mp4"
            source.touch()
            app.source.set(str(source))
            app.output.set(directory)
            app.add_clip()
            completed = app.table.get_children()[0]
            app.table.set(completed, "status", "Concluído")
            app.start_time.set("00:10:00")
            app.end_time.set("00:20:00")
            app.add_clip()
            pending = app.table.get_children()[1]

            with patch("recortar_video.threading.Thread") as worker:
                app.export()

        clips = worker.call_args.kwargs["args"][2]
        self.assertEqual(clips, [(pending, app.clips[pending])])
        self.assertEqual(app.table.set(completed, "status"), "Concluído")
        self.assertEqual(app.table.set(pending, "status"), "Na fila")

    def test_add_clip_resets_time_fields(self):
        app = VideoCutter()
        app.withdraw()
        self.addCleanup(app.destroy)

        app.add_clip()

        self.assertEqual(app.start_time.get(), "00:00:00")
        self.assertEqual(app.end_time.get(), "00:00:00")

    def test_application_directory_uses_executable_location(self):
        executable = Path(r"C:\Aplicativo\RecortadorDeVideos.exe")
        with patch("recortar_video.sys.frozen", True, create=True), patch(
                "recortar_video.sys.executable", str(executable)):
            self.assertEqual(application_directory(), executable.parent)


if __name__ == "__main__":
    unittest.main()