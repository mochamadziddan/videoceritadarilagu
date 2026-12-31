import asyncio
import json
import os
import subprocess
import textwrap
import urllib.parse
import edge_tts
import requests
from PIL import Image

VOICE = "id-ID-ArdiNeural"
RATE = "-6%"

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

def download_image(prompt, out_path, seed):
    encoded = urllib.parse.quote(prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=720&height=1280&nologo=true&seed={seed}"
    headers = {"User-Agent": "Mozilla/5.0"}
    for _ in range(3):
        try:
            r = requests.get(url, headers=headers, timeout=60)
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

def make_srt(text, duration, out_path):
    words = text.split()
    mid = len(words) // 2
    if len(words) > 12:
        chunks = [" ".join(words[:mid]), " ".join(words[mid:])]
    else:
        chunks = [text]
    part_dur = duration / len(chunks)
    with open(out_path, "w", encoding="utf-8") as f:
        for idx, chunk in enumerate(chunks):
            start = format_time(idx * part_dur)
            end = format_time((idx + 1) * part_dur)
            wrapped = textwrap.fill(chunk, width=32)
            f.write(f"{idx+1}\n{start} --> {end}\n{wrapped}\n\n")

async def main():
    with open("cerita.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    os.makedirs("temp", exist_ok=True)
    clip_list = []

    for i, scene in enumerate(data["adegan"]):
        print(f"Memproses adegan {i+1}...")
        audio_path = f"temp/audio_{i}.mp3"
        img_path = f"temp/img_{i}.jpg"
        srt_path = f"temp/sub_{i}.srt"
        clip_path = f"temp/clip_{i}.mp4"

        await make_audio(scene["teks"], audio_path)
        dur = get_duration(audio_path)
        total_dur = dur + 0.7

        download_image(scene["gambar"], img_path, seed=100 + i)
        make_srt(scene["teks"], dur, srt_path)

        frames = int(total_dur * 25)
        style = "FontName=DejaVu Sans,FontSize=15,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=45"
        vf = (
            f"scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,"
            f"zoompan=z='min(zoom+0.0008,1.15)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=720x1280:fps=25,"
            f"subtitles={srt_path}:force_style='{style}'"
        )

        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", img_path, "-i", audio_path,
            "-vf", vf, "-af", "apad=pad_dur=0.7", "-t", str(total_dur),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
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
    print("Selesai! Video tersimpan di hasil_video.mp4")

if __name__ == "__main__":
    asyncio.run(main())
