import os
import sys
import time
import json
import subprocess
import yt_dlp
import re
import threading
import requests
import ffmpeg
import random

class YoutubeManager:
    def __init__(self, download_path="./downloads"):
        self.download_path = download_path
        self.gpu_type = None
        
        # Tạo thư mục downloads
        if not os.path.exists(download_path):
            os.makedirs(download_path)

        self.download_opts_1080 = {
            'format': 'bestvideo[width<=1100]+bestaudio[ext=mp4]/best[width<=1100]',
            'outtmpl': os.path.join(self.download_path, '%(title)s_%(id)s.%(ext)s'),
            'quiet': True,
            'no_warnings': True,
            'extract_flat': False,
            'writethumbnail': False,
            'writeinfojson': False,
            'writedescription': False,
            'writesubtitles': False,
            'writeautomaticsub': False,
            'ignoreerrors': True,
            'retries': 1,  # giảm xuống 1
            'fragment_retries': 1,  # giảm xuống 1
            'skip_unavailable_fragments': True,
            'keep_fragments': False,
            'concurrent_fragment_downloads': 6, 
            'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            # 'cookiefile': 'cookies.txt',  # nếu cần đăng nhập, xuất cookie từ trình duyệt
        }
        
        # Pre-configured options
        self.download_opts_720 = {
            'format': 'bestvideo[width<=750]+bestaudio[ext=mp4]/best[width<=750]',
            'outtmpl': os.path.join(self.download_path, '%(title)s_%(id)s.%(ext)s'),
            'quiet': True,
            'no_warnings': True,
            'extract_flat': False,
            'writethumbnail': False,
            'writeinfojson': False,
            'writedescription': False,
            'writesubtitles': False,
            'writeautomaticsub': False,
            'ignoreerrors': True,
            'retries': 1,  # giảm xuống 1
            'fragment_retries': 1,  # giảm xuống 1
            'skip_unavailable_fragments': True,
            'keep_fragments': False,
            'concurrent_fragment_downloads': 6, 
            'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            # 'cookiefile': 'cookies.txt',  # nếu cần đăng nhập, xuất cookie từ trình duyệt
        }

        self.download_opts_360 = {
            'format': 'bestvideo[width<=400]+bestaudio[ext=mp4]/best[width<=400]',
            'outtmpl': os.path.join(self.download_path, '%(title)s_%(id)s.%(ext)s'),
            'quiet': True,
            'no_warnings': True,
            'extract_flat': False,
            'writethumbnail': False,
            'writeinfojson': False,
            'writedescription': False,
            'writesubtitles': False,
            'writeautomaticsub': False,
            'ignoreerrors': True,
            'retries': 1,  # giảm xuống 1
            'fragment_retries': 1,  # giảm xuống 1
            'skip_unavailable_fragments': True,
            'keep_fragments': False,
            'concurrent_fragment_downloads': 6, 
            'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            # 'cookiefile': 'cookies.txt',  # nếu cần đăng nhập, xuất cookie từ trình duyệt
        }

    def warmup(self):
        """Warmup yt-dlp"""
        self.device_type = self.check_gpu_support()
        sample_url = "https://www.youtube.com/shorts/e-Q_XCgEYm4"
        self.download_video(sample_url)

    def clean_filename(self, filename):
        """Loại bỏ _looped_Nx và _id (11 ký tự) khỏi tên file"""
        import re
        # Remove _looped_Nx pattern (N có thể là bất kỳ số nào)
        cleaned = re.sub(r'_looped_\d+x', '', filename)
        # Remove _[id] (11 ký tự) trước .mp4
        cleaned = re.sub(r'_[A-Za-z0-9_-]{11}(?=\.mp4$)', '', cleaned)
        return cleaned
    
    def check_gpu_support(self):
        """Kiểm tra GPU support cho FFmpeg - Optimized từ demo_tool_new.py"""
        if self.gpu_type is not None:
            return self.gpu_type
            
        # Kiểm tra MPS trên macOS trước (Apple Silicon)
        if sys.platform == 'darwin':  # macOS
            try:
                result = subprocess.run([
                    'ffmpeg', '-hide_banner', '-encoders'
                ], capture_output=True, text=True, timeout=10)
                
                if result.returncode == 0 and 'h264_videotoolbox' in result.stdout:
                    print("✅ Apple Silicon GPU (VideoToolbox) detected")
                    self.gpu_type = 'mps'
                    return 'mps'
            except:
                pass
        
        # Kiểm tra NVIDIA GPU
        try:
            result = subprocess.run(['nvidia-smi'], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                print("✅ NVIDIA GPU detected")
                self.gpu_type = 'nvidia'
                return 'nvidia'
        except:
            pass
        
        # Kiểm tra AMD GPU  
        try:
            result = subprocess.run(['rocm-smi'], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                print("✅ AMD GPU detected")
                self.gpu_type = 'amd'
                return 'amd'
        except:
            pass
        
        print("⚠️ No GPU detected, using CPU")
        self.gpu_type = 'cpu'
        return 'cpu'
    
    def _build_atempo_chain(self, speed_factor):
        """
        Build atempo filter chain để support speed < 0.5x
        FFmpeg atempo chỉ support 0.5x-100x, nên ta chain multiple filters để đạt speed thấp hơn
        
        Args:
            speed_factor (float): Target speed factor
            
        Returns:
            str: Audio filter string cho FFmpeg
        """
        if speed_factor >= 0.5:
            # Normal case - single atempo filter
            return f'atempo={speed_factor:.6f}'
        
        # Speed < 0.5x - cần chain multiple atempo filters
        print(f"🔗 Speed {speed_factor:.3f}x < 0.5x, building atempo chain...")
        
        # Chain approach: decompose speed_factor thành multiple factors >= 0.5x
        factors = []
        remaining_speed = speed_factor
        
        while remaining_speed < 0.5:
            # Use 0.5 as each step
            factors.append(0.5)
            remaining_speed = remaining_speed / 0.5
        
        # Add final factor
        if remaining_speed != 1.0:
            factors.append(remaining_speed)
        
        # Build filter chain
        if len(factors) == 1:
            filter_chain = f'atempo={factors[0]:.6f}'
        else:
            # Chain multiple atempo filters: atempo=0.5,atempo=0.58
            filter_parts = [f'atempo={factor:.6f}' for factor in factors]
            filter_chain = ','.join(filter_parts)
        
        print(f"✅ Audio filter chain: {filter_chain}")
        print(f"📊 Factors: {factors} (product: {speed_factor:.6f})")
        
        return filter_chain
    
    def trim_video(self, video_path, target_duration):
        """
        Cắt video về đúng thời lượng mong muốn
        
        Args:
            video_path (str): Đường dẫn video gốc
            target_duration (float): Thời lượng mong muốn (giây)
            
        Returns:
            str: Đường dẫn video đã cắt
        """
        print(f"✂️ Trimming video to {target_duration}s...")
        start_time = time.time()
        
        try:
            # Output path
            output_path = video_path.replace('.mp4', f'_trimmed_{int(target_duration)}s.mp4')
            
            # FFmpeg command để cắt video
            cmd = [
                'ffmpeg', '-y',
                '-i', video_path,
                '-t', str(target_duration),  # Duration to keep
                '-c', 'copy',  # Copy streams without re-encoding
                '-avoid_negative_ts', 'make_zero',
                output_path
            ]
            
            print(f"🚀 Trimming with FFmpeg...")
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)
            
            if result.returncode == 0:
                # Verify new duration
                probe_cmd = [
                    'ffprobe', '-v', 'quiet', '-print_format', 'json',
                    '-show_format', '-show_streams', output_path
                ]
                
                new_result = subprocess.run(probe_cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
                if new_result.returncode == 0 and new_result.stdout:
                    try:
                        new_info = json.loads(new_result.stdout)
                        new_duration = float(new_info['format']['duration'])
                        print(f"✅ Trimmed duration: {new_duration:.2f}s")
                    except Exception as e:
                        print(f"⚠️ Could not verify trimmed duration: {e}")
                
                elapsed = time.time() - start_time
                print(f"⏱️ Trimming time: {elapsed:.2f}s")
                
                return output_path
            else:
                print(f"❌ FFmpeg trim error: {result.stderr}")
                if os.path.exists(output_path):
                    os.remove(output_path)
                return video_path
                
        except subprocess.TimeoutExpired:
            print("❌ Trimming timeout")
            if os.path.exists(output_path):
                os.remove(output_path)
            return video_path
        except Exception as e:
            print(f"❌ Trimming error: {e}")
            return video_path

    def loop_video(self, video_path, loop_count):
        """
        Loop video nhiều lần để tăng thời lượng
        
        Args:
            video_path (str): Đường dẫn video gốc
            loop_count (int): Số lần loop (2, 3, 4)
            
        Returns:
            str: Đường dẫn video đã loop
        """
        print(f"🔄 Looping video {loop_count} times...")
        start_time = time.time()
        
        try:
            # Output path
            output_path = video_path.replace('.mp4', f'_looped_{loop_count}x.mp4')
            
            # FFmpeg command để loop video
            # Sử dụng concat demuxer để loop video
            cmd = [
                'ffmpeg', '-y',
                '-stream_loop', str(loop_count - 1),  # Loop count - 1 (vì stream_loop=0 = no loop)
                '-i', video_path,
                '-c', 'copy',  # Copy streams without re-encoding
                '-avoid_negative_ts', 'make_zero',
                '-fflags', '+genpts',
                output_path
            ]
            
            print(f"🚀 Looping with FFmpeg...")
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)
            
            if result.returncode == 0:
                # Verify new duration
                probe_cmd = [
                    'ffprobe', '-v', 'quiet', '-print_format', 'json',
                    '-show_format', '-show_streams', output_path
                ]
                
                new_result = subprocess.run(probe_cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
                if new_result.returncode == 0 and new_result.stdout:
                    try:
                        new_info = json.loads(new_result.stdout)
                        new_duration = float(new_info['format']['duration'])
                        print(f"✅ Looped duration: {new_duration:.2f}s")
                    except Exception as e:
                        print(f"⚠️ Could not verify looped duration: {e}")
                
                elapsed = time.time() - start_time
                print(f"⏱️ Looping time: {elapsed:.2f}s")
                
                return output_path
            else:
                print(f"❌ FFmpeg loop error: {result.stderr}")
                if os.path.exists(output_path):
                    os.remove(output_path)
                return video_path
                
        except subprocess.TimeoutExpired:
            print("❌ Looping timeout")
            if os.path.exists(output_path):
                os.remove(output_path)
            return video_path
        except Exception as e:
            print(f"❌ Looping error: {e}")
            return video_path
        
    def get_duration_with_ffprobe(self, file_path):
        """Lấy duration video bằng ffprobe (nhanh hơn extract_info)"""
        cmd = [
            'ffprobe', '-v', 'error', '-show_entries',
            'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', file_path
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=20)
            if result.returncode == 0:
                return float(result.stdout.strip())
        except Exception as e:
            print(f"⚠️ ffprobe error: {e}")
        return 0
    
    def get_video_info(self, file_path):
        """Lấy bitrate và resolution video bằng ffprobe"""
        cmd = [
            'ffprobe', '-v', 'error',
            '-select_streams', 'v:0',
            '-show_entries', 'stream=width,height,bit_rate',
            '-of', 'json',
            file_path
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=20)
            if result.returncode == 0:
                info = json.loads(result.stdout)
                stream = info['streams'][0]
                width = stream.get('width')
                height = stream.get('height')
                bitrate = stream.get('bit_rate')
                return width, height, bitrate
        except Exception as e:
            print(f"⚠️ ffprobe info error: {e}")
        return None, None, None
    
    
    def delete_video(self, video_path):
        """Xóa video"""
        if os.path.exists(video_path):
            os.remove(video_path)
            print(f"✅ Đã xóa video: {video_path}")
        else:
            print(f"❌ Video không tồn tại: {video_path}")
    
    def download_video(self, video_url, resolution=720):
        """Download video từ YouTube"""
        print(f"⬇️ Downloading: {video_url}")
        start_time = time.time()
        import re
        max_retries = 3
        for attempt in range(1, max_retries + 1):
            try:
                # Clean URL logic giữ nguyên
                if 'youtube.com' in video_url:
                    if 'watch?v=' in video_url:
                        video_id_match = re.search(r'[?&]v=([^&]+)', video_url)
                        if video_id_match:
                            video_id = video_id_match.group(1)
                            clean_url = f"https://www.youtube.com/watch?v={video_id}"
                            print(f"🧹 Cleaned regular video URL: {clean_url}")
                            video_url = clean_url
                    elif '/shorts/' in video_url:
                        video_id_match = re.search(r'/shorts/([^/?&]+)', video_url)
                        if video_id_match:
                            video_id = video_id_match.group(1)
                            clean_url = f"https://www.youtube.com/watch?v={video_id}"
                            print(f"🧹 Cleaned Shorts URL: {clean_url}")
                            video_url = clean_url
                elif 'youtu.be/' in video_url:
                    video_id_match = re.search(r'youtu\.be/([^/?&]+)', video_url)
                    if video_id_match:
                        video_id = video_id_match.group(1)
                        clean_url = f"https://www.youtube.com/watch?v={video_id}"
                        print(f"🧹 Cleaned youtu.be URL: {clean_url}")
                        video_url = clean_url

                print(f"📥 Downloading video with yt-dlp... (Attempt {attempt}/{max_retries})")

                # Sử dụng pre-warmed instance
                if resolution == 720:
                    with yt_dlp.YoutubeDL(self.download_opts_720.copy()) as ydl:
                        ydl.download([video_url])
                elif resolution == 360 or resolution == 365:
                    with yt_dlp.YoutubeDL(self.download_opts_360.copy()) as ydl:
                        ydl.download([video_url])
                elif resolution == 1080:
                    with yt_dlp.YoutubeDL(self.download_opts_1080.copy()) as ydl:
                        ydl.download([video_url])
                else:
                    print(f"❌ Invalid resolution: {resolution}")
                    return None, f"❌ Invalid resolution: {resolution}"

                # Tìm file đã tải
                print("🔍 Searching for downloaded file...")
                downloaded_file = None
                video_id = None
                video_id_match = re.search(r'v=([^&]+)', video_url)
                if video_id_match:
                    video_id = video_id_match.group(1)
                for file in os.listdir(self.download_path):
                    if file.endswith('.mp4') and (video_id is None or video_id in file):
                        downloaded_file = file
                        break
                if not downloaded_file:
                    print("❌ Downloaded file not found")
                    files = os.listdir(self.download_path)
                    print(f"📁 Files in download dir: {files}")
                    raise FileNotFoundError("Downloaded file not found, will retry.")
                video_path = os.path.join(self.download_path, downloaded_file)

                # In thông tin video gốc
                width, height, bitrate = self.get_video_info(video_path)
                print(f"📊 Original video info: {width}x{height}, bitrate: {bitrate}")

                # Dùng ffprobe để lấy duration
                duration = self.get_duration_with_ffprobe(video_path)
                print(f"⏳ Duration (ffprobe): {duration}s ({duration/60:.1f}min)")

                # Filter video theo thời lượng
                if duration > 120:
                    print("❌ Video too long (>2min), deleting...")
                    os.remove(video_path)
                    return None, "❌ Video quá dài (>2 phút), đã xóa"
                if duration < 5:
                    print("❌ Video quá ngắn (<5s), deleting...")
                    os.remove(video_path)
                    return None, "❌ Video quá ngắn (<5s), đã xóa"

                elapsed = time.time() - start_time
                print(f"✅ Downloaded: {os.path.basename(video_path)} ({elapsed:.2f}s)")
                return video_path, None

            except Exception as e:
                print(f"❌ Download failed (Attempt {attempt}/{max_retries}): {e}")
                if attempt < max_retries:
                    time.sleep(1.5)
                else:
                    elapsed = time.time() - start_time
                    print(f"❌ Download error ({elapsed:.2f}s): {e}")
                    print(f"🔍 Error type: {type(e).__name__}")
                    return None, f"❌ Download error ({elapsed:.2f}s): {e}"
        
    def get_video_info(self, file_path):
        """Lấy bitrate và resolution video bằng ffprobe"""
        cmd = [
            'ffprobe', '-v', 'error',
            '-select_streams', 'v:0',
            '-show_entries', 'stream=width,height,bit_rate',
            '-of', 'json',
            file_path
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=20)
            if result.returncode == 0:
                info = json.loads(result.stdout)
                stream = info['streams'][0]
                width = stream.get('width')
                height = stream.get('height')
                bitrate = stream.get('bit_rate')
                return width, height, bitrate
        except Exception as e:
            print(f"⚠️ ffprobe info error: {e}")
        return None, None, None
    

    def process_video(self, video_path, speed_param=None, is_auto=True, target_duration=62):
        """Xử lý video với GPU acceleration - Optimized từ demo_tool_new.py"""
        print(f"🎞️ Processing video: {os.path.basename(video_path)}")
        start_time = time.time()
        try:
            # Probe video info
            probe_cmd = [
                'ffprobe', '-v', 'quiet', '-print_format', 'json',
                '-show_format', '-show_streams', video_path
            ]
            result = subprocess.run(probe_cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
            if result.returncode != 0 or not result.stdout:
                print("❌ Cannot probe video info")
                return video_path
            try:
                info = json.loads(result.stdout)
            except Exception as e:
                print(f"❌ JSON decode error: {e}")
                print(f"🔎 ffprobe output: {result.stdout[:500]}")
                return video_path
            duration = float(info['format']['duration'])
            print(f"📏 Original duration: {duration:.2f}s")
            # Calculate speed factor
            if is_auto:
                if 60 <= duration <= 120:
                    print("✅ Video duration OK (60-120s), no processing needed")
                    return video_path
                elif duration < 60:
                    speed_factor = duration / target_duration
                    print(f"🐌 Slowing down video to {target_duration}s (auto): {speed_factor:.3f}x")
                else:
                    print("⚠️ Video too long, skipping processing")
                    return video_path
            else:
                if speed_param is None:
                    print("❌ speed_param required when is_auto=False")
                    return video_path
                speed_factor = float(speed_param)
                print(f"🎚️ Manual speed adjustment: {speed_factor}x")
            # Output path
            output_path = video_path.replace('.mp4', '_processed.mp4')
            # GPU encoder selection - Optimized từ demo_tool_new.py
            gpu_type = self.check_gpu_support()
            # Build audio filter chain for atempo (support speed < 0.5x)
            audio_filter = self._build_atempo_chain(speed_factor)
            # FFmpeg command với GPU acceleration
            # Chỉ giữ lại nhánh NVIDIA GPU
            # Nếu là 360p thì encode nhẹ hơn
            if '360' in video_path or '400' in video_path:
                cmd = [
                    'ffmpeg', '-y',
                    '-hwaccel', 'cuda',
                    '-hwaccel_output_format', 'cuda',
                    '-i', video_path,
                    '-c:v', 'h264_nvenc',
                    '-preset', 'fast',
                    '-crf', '28',  # CRF cao hơn cho 360p
                    '-b:v', '700k',  # bitrate tối đa
                    '-maxrate', '800k',
                    '-bufsize', '1200k',
                    '-rc', 'vbr',
                    '-filter:v', f'setpts={1/speed_factor}*PTS',
                    '-filter:a', audio_filter,
                    '-movflags', '+faststart',
                    '-f', 'mp4',
                    output_path
                ]
            else:
                cmd = [
                    'ffmpeg', '-y',
                    '-hwaccel', 'cuda',
                    '-hwaccel_output_format', 'cuda',
                    '-i', video_path,
                    '-c:v', 'h264_nvenc',
                    '-preset', 'fast',
                    '-crf', '26',
                    '-b:v', '700k',  # bitrate tối đa
                    '-maxrate', '800k',
                    '-bufsize', '1200k',
                    '-rc', 'vbr',
                    '-filter:v', f'setpts={1/speed_factor}*PTS',
                    '-filter:a', audio_filter,
                    '-movflags', '+faststart',
                    '-f', 'mp4',
                    output_path
                ]
            print(f"🚀 Processing with NVIDIA GPU (NVENC)...")
            # Run FFmpeg với timeout
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)
            if result.returncode == 0:
                os.remove(video_path)
                os.rename(output_path, video_path)
                # In thông tin video sau edit
                width, height, bitrate = self.get_video_info(video_path)
                print(f"📊 Edited video info: {width}x{height}, bitrate: {bitrate}")
                
                # Clean filename để loại bỏ _looped_2x, _looped_3x
                cleaned_filename = self.clean_filename(os.path.basename(video_path))
                if cleaned_filename != os.path.basename(video_path):
                    cleaned_path = os.path.join(os.path.dirname(video_path), cleaned_filename)
                    os.rename(video_path, cleaned_path)
                    video_path = cleaned_path
                
                new_result = subprocess.run(probe_cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
                if new_result.returncode == 0 and new_result.stdout:
                    try:
                        new_info = json.loads(new_result.stdout)
                        new_duration = float(new_info['format']['duration'])
                        print(f"✅ New duration: {new_duration:.2f}s")
                    except Exception as e:
                        print(f"❌ JSON decode error (new): {e}")
                        print(f"🔎 ffprobe output: {new_result.stdout[:500]}")
                elapsed = time.time() - start_time
                print(f"⏱️ Processing time: {elapsed:.2f}s")
                return video_path
            else:
                print(f"❌ FFmpeg error: {result.stderr}")
                if os.path.exists(output_path):
                    os.remove(output_path)
                return video_path
        except subprocess.TimeoutExpired:
            print("❌ Processing timeout")
            if os.path.exists(output_path):
                os.remove(output_path)
            return video_path
        except Exception as e:
            print(f"❌ Processing error: {e}")
            return video_path
    
    def edit_video_to_target_duration(self, video_path, duration, target_duration=62, is_auto=True, speed_param=None):
        """
        Xử lý video: loop và chỉnh tốc độ để đạt target_duration (giây)
        """
        original_path = video_path
        # 1. Nếu quá ngắn, loop cho đủ gần target
        while duration < target_duration - 5:  # chênh lệch nhỏ để tránh loop quá nhiều
            loop_count = 2 if duration > 15 else 3
            video_path = self.loop_video(video_path, loop_count)
            if video_path != original_path and os.path.exists(original_path):
                try:
                    os.remove(original_path)
                except:
                    pass
            duration = self.get_duration_with_ffprobe(video_path)
            original_path = video_path

        # 2. Nếu vẫn chưa đủ, chỉnh tốc độ
        if duration < target_duration:
            speed_factor = duration / target_duration if is_auto else float(speed_param)
            video_path = self.process_video(video_path, speed_param=speed_factor, is_auto=False, target_duration=target_duration)
            duration = self.get_duration_with_ffprobe(video_path)

        # 3. Nếu quá dài, bỏ qua hoặc cắt (tùy yêu cầu)
        if duration > 120:
            print("❌ Video too long (>120s), skipping")
            return None

        # 4. Đổi tên file cho sạch
        cleaned_filename = self.clean_filename(os.path.basename(video_path))
        if cleaned_filename != os.path.basename(video_path):
            cleaned_path = os.path.join(os.path.dirname(video_path), cleaned_filename)
            os.rename(video_path, cleaned_path)
            video_path = cleaned_path

        return video_path

    def _clean_and_return(self, video_path):
        cleaned_filename = self.clean_filename(os.path.basename(video_path))
        if cleaned_filename != os.path.basename(video_path):
            cleaned_path = os.path.join(os.path.dirname(video_path), cleaned_filename)
            os.rename(video_path, cleaned_path)
            video_path = cleaned_path
        return video_path

    def process_single_video(self, video_path, duration):
        """
        Xử lý video theo logic mới:
        - dưới 15s: bỏ qua
        - 15s đổ về: loop 4 lần để đủ đúng 62s, thừa thì cắt về 62s  
        - 15-30s: loop 3x rồi edit thành 1p01 nếu chưa đủ, đủ rồi thì bỏ qua, thừa thì cần đưa về 1p01
        - 30-45s: loop 2x, thừa thì cắt đến đoạn 1p01
        - 45-60s: làm chậm đến 1p01s
        - 60s-120s: giữ nguyên
        - trên 120s: bỏ qua
        """
        target_duration = 62  # 1 phút 1 giây
        
        # Dưới 15s: bỏ qua
        if duration < 15:
            print(f"❌ Video too short (<15s), skipping")
            os.remove(video_path)
            return None, "❌ Video quá ngắn (<15s), đã xóa"

        # 15s đến dưới 30s: loop 4x
        elif duration < 30:
            print(f"🔄 15-30s: Looping video 4 times...")
            looped_path = self.loop_video(video_path, 4)
            if looped_path != video_path:
                try:
                    os.remove(video_path)
                except:
                    pass
                video_path = looped_path
            
            new_duration = self.get_duration_with_ffprobe(video_path)
            print(f"📏 Duration after looping: {new_duration:.2f}s")
            
            # Nếu chưa đủ 62s, làm chậm
            if new_duration < target_duration:
                print(f"🎚️ Making video slower to reach {target_duration}s...")
                processed_path = self.process_video(video_path, is_auto=True, target_duration=target_duration)
                return self._clean_and_return(processed_path), None
            # Nếu thừa, cắt về 62s
            elif new_duration > target_duration:
                print(f"✂️ Trimming video to {target_duration}s...")
                trimmed_path = self.trim_video(video_path, target_duration)
                if trimmed_path != video_path:
                    try:
                        os.remove(video_path)
                    except:
                        pass
                    video_path = trimmed_path
                return self._clean_and_return(video_path), None
            # Nếu đúng 62s, giữ nguyên
            else:
                print(f"✅ Duration perfect (~{target_duration}s), no additional processing needed")
                return self._clean_and_return(video_path), None

        # 30-45s: loop 2x, thừa thì cắt về 62s
        elif duration < 45:
            print(f"🔄 30-45s: Looping video 2 times...")
            looped_path = self.loop_video(video_path, 2)
            if looped_path != video_path:
                try:
                    os.remove(video_path)
                except:
                    pass
                video_path = looped_path
            
            new_duration = self.get_duration_with_ffprobe(video_path)
            print(f"📏 Duration after looping: {new_duration:.2f}s")
            
            # Nếu thừa 62s, cắt về 62s
            if new_duration > target_duration:
                print(f"✂️ Trimming video to {target_duration}s...")
                trimmed_path = self.trim_video(video_path, target_duration)
                if trimmed_path != video_path:
                    try:
                        os.remove(video_path)
                    except:
                        pass
                    video_path = trimmed_path
            
            return self._clean_and_return(video_path), None

        # 45-60s: làm chậm đến 62s
        elif duration < 60:
            print(f"🎚️ 45-60s: Slowing down video to reach {target_duration}s...")
            processed_path = self.process_video(video_path, is_auto=True, target_duration=target_duration)
            return self._clean_and_return(processed_path), None

        # 60-120s: giữ nguyên
        elif duration <= 120:
            print(f"✅ Video duration OK (60-120s), no processing needed")
            return self._clean_and_return(video_path), None

        # >120s: bỏ qua
        else:
            print(f"❌ Video too long (>120s), skipping")
            os.remove(video_path)
            return None, "❌ Video quá dài (>120s), đã xóa"

    def upscale_to_1080p_width(self, input_path):
        """
        Upscale video lên 1080p chiều rộng, giữ nguyên tỉ lệ khung hình.
        Kết quả sẽ ghi đè lên file gốc (không thêm hậu tố vào tên file).
        """
        info_before = self.get_video_info(input_path)
        width, height, _ = info_before
        if not width or not height:
            print("❌ Không lấy được thông tin video để upscale.")
            return input_path

        aspect_ratio = width / height
        output_width = 1080
        output_height = int(output_width / aspect_ratio)
        output_height = output_height + (output_height % 2)  # Đảm bảo số chẵn

        # Tạo file tạm
        temp_output = input_path.replace('.mp4', '_upscaled_1080p.mp4')

        start_time = time.time()
        try:
            # Ưu tiên GPU
            cmd = [
                "ffmpeg", "-y", "-vsync", "0",
                "-hwaccel", "cuda", "-hwaccel_output_format", "cuda",
                "-i", input_path,
                "-vf", f"scale_cuda={output_width}:{output_height}:interp_algo=0",
                "-c:v", "h264_nvenc", "-preset", "p1",
                "-crf", "28", "-b:v", "800k", "-maxrate", "900k", "-bufsize", "1200k",
                "-c:a", "copy",
                temp_output
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
            if result.returncode != 0:
                raise Exception("GPU upscale failed")
        except Exception as e:
            print("GPU acceleration failed; falling back to CPU.", e)
            cmd = [
                "ffmpeg", "-y", "-vsync", "0",
                "-i", input_path,
                "-vf", f"scale={output_width}:{output_height}:flags=neighbor",
                "-preset", "ultrafast",
                "-c:a", "copy",
                temp_output
            ]
            subprocess.run(cmd, check=True, encoding='utf-8', errors='replace')
        duration_convert = time.time() - start_time
        print(f"Upscale duration: {duration_convert:.2f} seconds")

        # Ghi đè file gốc bằng file upscaled
        try:
            os.remove(input_path)
        except Exception as e:
            print(f"⚠️ Không thể xóa file gốc: {e}")
        os.rename(temp_output, input_path)
        return input_path

    def download_and_edit(self, video_url, is_auto=True, speed_param=None, resolution=720):
        """
        Download và edit video: chỉ gọi process_single_video
        """
        print(f"🎬 STARTING VIDEO PROCESSING")
        print(f"📎 URL: {video_url}")
        print(f"🤖 Auto speed: {is_auto}")
        if not is_auto and speed_param:
            print(f"🎚️ Speed param: {speed_param}x")
        print("="*50)

        if 'watch?v=' in video_url or 'youtu.be/' in video_url or '/shorts/' in video_url:
            video_path, err = self.download_video(video_url, resolution)
            if not video_path:
                return None, err or "❌ Lỗi không xác định khi tải video"
            duration = self.get_duration_with_ffprobe(video_path)
            processed_path, err2 = self.process_single_video(video_path, duration)
            if not processed_path:
                return None, err2 or "❌ Lỗi không xác định khi xử lý video"
            # Nếu là 360p thì upscale lên 1080p
            if resolution == 360 and processed_path:
                upscaled_path = self.upscale_to_1080p_width(processed_path)
                if upscaled_path != processed_path and os.path.exists(processed_path):
                    try:
                        os.remove(processed_path)
                    except:
                        pass
                processed_path = upscaled_path
            processed_path = self._clean_and_return(processed_path)
            return [processed_path], None
        else:
            return None, "❌ Invalid URL. Please provide YouTube video"
        
    def get_channel_id_from_url(self, channel_url, apikey="AIzaSyC1EOQa2qAief4m6tWmWCygeqRDmdUKMUQ"):
        """Lấy channel ID từ URL sử dụng YouTube Data API v3 hoặc yt-dlp"""
        try:
            # Nếu là dạng channel ID
            if '/channel/' in channel_url:
                channel_id = channel_url.split('/channel/')[-1].split('/')[0].split('?')[0]
                return channel_id

            # Nếu là dạng /user/
            elif '/user/' in channel_url and apikey:
                username = channel_url.split('/user/')[-1].split('/')[0].split('?')[0]
                api_url = f"https://www.googleapis.com/youtube/v3/channels?part=id&forUsername={username}&key={apikey}"
                resp = requests.get(api_url)
                data = resp.json()
                if "items" in data and len(data["items"]) > 0:
                    return data["items"][0]["id"]
                else:
                    print(f"❌ Không tìm thấy channel cho user: {username}")
                    return None

            # Nếu là dạng /@ (handle)
            elif '/@' in channel_url and apikey:
                handle = channel_url.split('/@')[-1].split('/')[0].split('?')[0]
                print(f"🔍 Tìm channel cho handle: {handle}")
                # Thử dùng forHandle
                api_url = f"https://www.googleapis.com/youtube/v3/channels?part=id&forHandle={handle}&key={apikey}"
                resp = requests.get(api_url)
                if resp.status_code == 200:
                    data = resp.json()
                    if "items" in data and len(data["items"]) > 0:
                        return data["items"][0]["id"]
                
                # Nếu không tìm thấy, thử dùng search API
                print(f"🔍 Thử tìm kiếm bằng search API cho: {handle}")
                api_url = f"https://www.googleapis.com/youtube/v3/search?part=snippet&type=channel&q={handle}&key={apikey}"
                resp = requests.get(api_url)
                if resp.status_code == 200:
                    data = resp.json()
                    if "items" in data and len(data["items"]) > 0:
                        return data["items"][0]["snippet"]["channelId"]
                
                # Nếu vẫn không tìm thấy, dùng yt-dlp
                print(f"🔍 Thử dùng yt-dlp cho: {channel_url}")
                ydl_opts = {'quiet': True, 'extract_flat': True}
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(channel_url, download=False)
                    if 'channel_id' in info:
                        return info['channel_id']
                
                print(f"❌ Không tìm thấy channel cho handle: @{handle}")
                return None

            # Nếu là dạng /c/ (custom url)
            elif '/c/' in channel_url and apikey:
                custom = channel_url.split('/c/')[-1].split('/')[0].split('?')[0]
                api_url = f"https://www.googleapis.com/youtube/v3/search?part=snippet&type=channel&q={custom}&key={apikey}"
                resp = requests.get(api_url)
                if resp.status_code != 200:
                    print(f"❌ Lỗi API: {resp.status_code} - {resp.text}")
                    return None
                data = resp.json()
                if "items" in data and len(data["items"]) > 0:
                    return data["items"][0]["snippet"]["channelId"]
                else:
                    print(f"❌ Không tìm thấy channel cho custom url: {custom}")
                    return None

            print(f"❌ Không hỗ trợ định dạng URL: {channel_url}")
            return None

        except Exception as e:
            print(f"❌ Error getting channel ID: {e}")
            return None

    def test_api_key(self, apikey):
        """Test API key bằng cách gọi thử YouTube Data API v3"""
        try:
            test_channel = "UC-lHJZR3Gqxm24_Vd_AJ5Yw"  # PewDiePie
            api_url = f"https://www.googleapis.com/youtube/v3/channels?part=snippet&id={test_channel}&key={apikey}"
            resp = requests.get(api_url)
            data = resp.json()
            if "error" in data:
                print(f"❌ API key error: {data['error'].get('message', 'Unknown error')}")
                return False, data['error'].get('message', 'Unknown error')
            if "items" in data and len(data["items"]) > 0:
                print("✅ API key is valid.")
                return True, "API key is valid."
            print("❌ API key test failed: No items returned.")
            return False, "No items returned."
        except Exception as e:
            print(f"❌ Exception when testing API key: {e}")
            return False, str(e)