import { FFmpeg } from "./ffmpeg/index.js";

const CORE = "https://cdn.jsdelivr.net/npm/@ffmpeg/core@0.12.10/dist/esm";
const $ = (id) => document.getElementById(id);
const clips = [];
let ffmpeg = null, busy = false, cancelled = false;

function parseTime(value) {
  const m = value.trim().match(/^(\d+):([0-5]\d)(?::([0-5]\d))?$/);
  if (!m) throw new Error("Use HH:MM or HH:MM:SS.");
  return +m[1] * 3600 + +m[2] * 60 + +(m[3] || 0);
}

function fileName(value, start, end) {
  const clean = value.trim().replace(/\.mp4$/i, "").replace(/[<>:"/\\|?*]/g, "-");
  const base = clean || `clip_${start}-to-${end}`.replace(/:/g, "-");
  let name = `${base}.mp4`;
  for (let i = 2; clips.some((c) => c.name === name); i++) name = `${base}_${i}.mp4`;
  return name;
}

function render() {
  $("list").replaceChildren(...clips.map((clip) => {
    const li = document.createElement("li");
    const text = document.createElement("span");
    text.textContent = `${clip.name} (${clip.from} → ${clip.to})`;
    li.append(text);
    if (clip.url) {
      const a = Object.assign(document.createElement("a"), { href: clip.url, download: clip.name, textContent: "Download" });
      li.append(a);
    } else {
      const b = Object.assign(document.createElement("button"), { textContent: "Remove", disabled: busy });
      b.onclick = () => { clips.splice(clips.indexOf(clip), 1); render(); };
      li.append(b);
    }
    return li;
  }));
}

function setBusy(value) {
  busy = value;
  for (const el of document.querySelectorAll("#file, #form button, #export, #precise")) el.disabled = value;
  $("cancel").hidden = !value;
  render();
}

$("file").onchange = () => {
  clips.forEach((c) => c.url && URL.revokeObjectURL(c.url));
  clips.length = 0;
  $("status").textContent = "";
  render();
};

$("form").onsubmit = (event) => {
  event.preventDefault();
  try {
    const from = $("start").value.trim(), to = $("end").value.trim();
    const start = parseTime(from), end = parseTime(to);
    if (end <= start) throw new Error("The end must be after the start.");
    clips.push({ start, end, from, to, name: fileName($("name").value, from, to) });
    $("start").value = $("end").value = "00:00:00";
    $("name").value = $("status").textContent = "";
    render();
  } catch (e) {
    $("status").textContent = e.message;
  }
};

function videoDuration(file) {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    const url = URL.createObjectURL(file);
    const done = (d) => { URL.revokeObjectURL(url); resolve(d); };
    video.onloadedmetadata = () => done(video.duration);
    video.onerror = () => done(Infinity); // format the browser can't preview
    video.src = url;
  });
}

async function loadFFmpeg() {
  const blob = async (path, type) => {
    const res = await fetch(`${CORE}/${path}`);
    if (!res.ok) throw new Error("Could not download FFmpeg.");
    return URL.createObjectURL(new Blob([await res.arrayBuffer()], { type }));
  };
  const instance = new FFmpeg();
  await instance.load({
    coreURL: await blob("ffmpeg-core.js", "text/javascript"),
    wasmURL: await blob("ffmpeg-core.wasm", "application/wasm"),
  });
  return instance;
}

$("export").onclick = async () => {
  const file = $("file").files[0];
  const pending = clips.filter((c) => !c.url);
  if (!file) return ($("status").textContent = "Choose a video first.");
  if (!pending.length) return ($("status").textContent = "Add a clip first.");

  cancelled = false;
  setBusy(true);
  try {
    const duration = await videoDuration(file);
    if (pending.some((c) => c.end > duration + 1)) throw new Error("A clip ends after the video does.");
    if (!ffmpeg) {
      $("status").textContent = "Loading FFmpeg (about 30 MB, first time only)...";
      ffmpeg = await loadFFmpeg();
    }
    if (cancelled) throw new Error("Cancelled.");
    // Reads the file straight from disk instead of copying it all into memory
    await ffmpeg.createDir("/input");
    await ffmpeg.mount("WORKERFS", { blobs: [{ name: "source", data: file }] }, "/input");

    const codec = $("precise").checked
      ? ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"]
      : ["-c", "copy", "-avoid_negative_ts", "make_zero"];

    for (const [i, clip] of pending.entries()) {
      $("status").textContent = `Exporting ${i + 1} of ${pending.length}...`;
      const code = await ffmpeg.exec(["-ss", String(clip.start), "-i", "/input/source", "-t", String(clip.end - clip.start),
        "-map", "0:v:0", "-map", "0:a:0?", ...codec, "-movflags", "+faststart", "output.mp4"]);
      if (code !== 0) throw new Error("Could not cut this video. Try Precise cut.");
      const data = await ffmpeg.readFile("output.mp4");
      clip.url = URL.createObjectURL(new Blob([data], { type: "video/mp4" }));
      await ffmpeg.deleteFile("output.mp4");
      render();
    }
    $("status").textContent = "Done! Download your clips above.";
  } catch (e) {
    $("status").textContent = cancelled ? "Cancelled." : e.message || String(e);
  } finally {
    // A fresh instance next time avoids leftovers from errors or cancellation
    ffmpeg?.terminate();
    ffmpeg = null;
    setBusy(false);
  }
};

$("cancel").onclick = () => {
  cancelled = true;
  ffmpeg?.terminate();
};
