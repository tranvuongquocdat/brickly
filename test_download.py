import os
from YoutubeManager import YoutubeManager
import sys
import subprocess
import json
import shutil

def get_video_stats(file_path):
    cmd = [
        'ffprobe', '-v', 'error',
        '-select_streams', 'v:0',
        '-show_entries', 'stream=width,height,bit_rate,avg_frame_rate',
        '-show_format',
        '-of', 'json',
        file_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if result.returncode != 0:
        print("❌ ffprobe error")
        return None
    info = json.loads(result.stdout)
    stream = info['streams'][0]
    format_info = info['format']
    width = stream.get('width')
    height = stream.get('height')
    bitrate = stream.get('bit_rate')
    duration = float(format_info.get('duration', 0))
    file_size = int(format_info.get('size', 0))
    avg_frame_rate = stream.get('avg_frame_rate', '0/0')
    try:
        num, denom = avg_frame_rate.split('/')
        fps = float(num) / float(denom) if float(denom) != 0 else 0
    except:
        fps = 0
    return {
        'duration': duration,
        'bitrate': bitrate,
        'file_size': file_size,
        'width': width,
        'height': height,
        'fps': fps
    }

if __name__ == "__main__":
    if len(sys.argv) > 1:
        url = sys.argv[1]
    else:
        url = "https://www.youtube.com/shorts/eG6m0jq5xM0"

    yt = YoutubeManager(download_path="./downloads")
    print("=== Download and Edit Test ===")
    print(f"URL: {url}")

    # Download video (chỉ download, không edit)
    video_path, err = yt.download_video(url, resolution=720)
    if not video_path:
        print(f"Error: {err}")
        sys.exit(1)

    # Copy file gốc để giữ lại thông tin trước khi edit
    original_path = video_path + ".original.mp4"
    shutil.copy(video_path, original_path)

    # Lấy thông tin trước khi edit
    print("\n--- Video Info BEFORE Edit ---")
    stats_before = get_video_stats(original_path)
    if stats_before:
        print(f"Duration: {stats_before['duration']:.2f} s")
        print(f"Bitrate: {stats_before['bitrate']} bps")
        print(f"Resolution: {stats_before['width']}x{stats_before['height']}")
        print(f"File size: {stats_before['file_size']/1024/1024:.2f} MB")
        print(f"FPS: {stats_before['fps']:.2f}")
    else:
        print("Không lấy được thông tin video.")

    # Edit video
    duration = stats_before['duration']
    processed_path, err2 = yt.process_single_video(video_path, duration)
    if not processed_path:
        print(f"Error: {err2}")
        sys.exit(1)

    # Lấy thông tin sau khi edit
    print("\n--- Video Info AFTER Edit ---")
    stats_after = get_video_stats(processed_path)
    if stats_after:
        print(f"Duration: {stats_after['duration']:.2f} s")
        print(f"Bitrate: {stats_after['bitrate']} bps")
        print(f"Resolution: {stats_after['width']}x{stats_after['height']}")
        print(f"File size: {stats_after['file_size']/1024/1024:.2f} MB")
        print(f"FPS: {stats_after['fps']:.2f}")
    else:
        print("Không lấy được thông tin video.")

    # Xóa file tạm nếu muốn
    if os.path.exists(original_path):
        os.remove(original_path)

    print(f"\n✅ Done. File after edit: {processed_path}")
