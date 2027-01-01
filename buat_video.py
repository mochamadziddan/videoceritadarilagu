import asyncio
import json
import os
import subprocess
import urllib.parse
import edge_tts
import requests
from PIL import Image

# Suara narator hangat & tempo lebih padat (tidak lamban)
VOICE = "id-ID-ArdiNeural"
RATE = "-2%"

# DNA Visual Opsi B: Anime hangat Ghibli + detail lokal Indonesia + ekspresi kuat
STYLE_DNA = (
    "Nostalgic hand-drawn 2D anime illustration, Studio Ghibli inspired, "
    "expressive anime character face, authentic Indonesian everyday setting, "
    "fine dark ink lineart, soft painterly watercolor gouache texture, "
    "warm amber golden light contrasting with cool moody blue shadows, "
    "cinematic storytelling frame, vertical 9:16, no text, no watermark"
)

def get_duration(file_path):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", file_path
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, text=True, check=True)
    return float(result.stdout.strip())

async def make_audio(text, out_path):
    communicate = edge_tts.Communicate(text, VOICE, rate=RATE)
    await communicate.save(out_path)

def get_scene_image(prompt, out_path, index):
    # Jika kamu upload gambar manual di folder gambar/1.jpg dst, pakai itu dulu
    for ext in ["jpg", "jpeg", "png", "webp"]:
        custom_path = f"gambar/{index + 1}.{ext}"
        if os.path.exists(custom_path):
            Image.open(custom_path).convert("RGB").save(out_path, "JPEG", quality=95)
            print(f"Memakai gambar manual: {custom_path}")
            return

    # Otomatis gambar dengan model Flux + Style DNA Opsi B
    full_prompt = f"{prompt}, {STYLE_DNA}"
    encoded = urllib.parse.quote(full_prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=768&height=1344&model=flux&nologo=true&seed={300 + index}"
    headers = {"User-Agent": "Mozilla/5.0"}
    for _ in range(3):
        try:
            r = requests.get(url, headers=headers, timeout=90)
            if r.status_code == 200 and len(r.content) > 5000:
                with open(out_path, "wb") as f:
                    f.write(r.content)
                return
        except Exception:
            pass
    Image.new("RGB", (720, 1280), color=(20, 24, 34)).save(out_path)

def format_time(seconds):
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    ms = int((seconds - int(seconds)) * 1000)
    return f"{hrs:02}:{mins:02}:{secs:02},{ms:03}"

def make_popup_srt(text, duration, out_path):
    # Pecah teks jadi 1-2 kata per tampil (gaya pop-up viral)
    words = text.split()
    chunks = []
    i = 0
    while i < len(words):
        if i + 1 < len(words) and len(words[i]) + len(words[i + 1]) <= 13:
            chunks.append(f"{words[i]} {words[i + 1]}")
            i += 2
        else:
            chunks.append(words[i])
            i += 1

    # Bagi durasi sesuai panjang huruf agar lebih sinkron dengan suara
    total_chars = sum(max(len(c), 3) for c in chunks)
    current_time = 0.0

    with open(out_path, "w", encoding="utf-8") as f:
        for idx, chunk in enumerate(chunks):
            weight = max(len(chunk), 3) / total_chars
            chunk_dur = duration * weight
            start = format_time(current_time)
            end = format_time(current_time + chunk_dur)
            f.write(f"{idx+1}\n{start} --> {end}\n{chunk.upper()}\n\n")
            current_time += chunk_dur

def get_camera_motion(index, frames):
    mode = index % 4
    if mode == 0:
        return f"zoompan=z='1+0.10*on/{frames}':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=720x1280:fps=25"
    elif mode == 1:
        return f"zoompan=z='1.10-0.10*on/{frames}':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=720x1280:fps=25"
    elif mode == 2:
        return f"zoompan=z='1.10':d={frames}:x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)':s=720x1280:fps=25"
    else:
        return f"zoompan=z='1.10':d={frames}:x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)':s=720x1280:fps=25"

async def main():
    with open("cerita.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    os.makedirs("temp", exist_ok=True)
    clip_list = []

    for i, scene in enumerate(data["adegan"]):
        print(f"Memproses adegan {i+1}/{len(data['adegan'])}...")
        audio_path = f"temp/audio_{i}.mp3"
        img_path = f"temp/img_{i}.jpg"
        srt_path = f"temp/sub_{i}.srt"
        clip_path = f"temp/clip_{i}.mp4"

        await make_audio(scene["teks"], audio_path)
        dur = get_duration(audio_path)

        # Zero dead air: default jeda cuma 0.15 detik, kecuali adegan klimaks/bridge
        jeda = float(scene.get("jeda", 0.15))
        total_dur = dur + jeda

        get_scene_image(scene["gambar"], img_path, i)
        make_popup_srt(scene["teks"], dur, srt_path)

        frames = max(1, int(total_dur * 25))
        motion = get_camera_motion(i, frames)
        fade_dur = 0.35 if jeda >= 0.6 else 0.15
        fade_out_start = max(0.05, total_dur - fade_dur)

        # Subtitle besar, tebal, outline hitam pekat, aman di atas tombol FB Pro/Shorts
        style = (
            "FontName=DejaVu Sans,FontSize=19,Bold=1,"
            "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
            "BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=85"
        )
        vf = (
            f"scale=1440:2560:force_original_aspect_ratio=increase,crop=1440:2560,"
            f"{motion},"
            f"vignette=PI/6,"
            f"fade=t=in:st=0:d={fade_dur},fade=t=out:st={fade_out_start:.2f}:d={fade_dur},"
            f"subtitles={srt_path}:force_style='{style}'"
        )
        af = f"apad=pad_dur={jeda}"

        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", img_path, "-i", audio_path,
            "-vf", vf, "-af", af, "-t", str(total_dur),
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
            clip_path
        ]
        subprocess.run(cmd, check=True)
        clip_list.append(f"file 'clip_{i}.mp4'\n")

    with open("temp/list.txt", "w", encoding="utf-8") as f:
        f.writelines(clip_list)

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "temp/list.txt",
        "-c", "copy", "hasil_video.mp4"
    ], check=True)
    print("Selesai! Video Opsi B tersimpan di hasil_video.mp4")

if __name__ == "__main__":
    asyncio.run(main())
