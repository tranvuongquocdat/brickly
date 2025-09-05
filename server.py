"""
code một server để nhận subscribe từ app và request liên tục lên youtube API v3 để lấy danh sách video mới nhất
đây là một server, client có thể gửi request để cập nhật danh sách subscribe, danh sách bao gồm cách channel_ID cần lấy request
khi nhận được video mới, request đến local host port 5060 để thông báo video mới, server hiện tại là port 5090
để lấy danh sách video mới nhất, server sẽ request activity lên youtube API v3
server sẽ liên tục request lên youtube API v3 để lấy danh sách video mới nhất, 1s 1 kênh 1 lần, chạy song song nhiều các kênh trong sub_list
"""

import requests
import json
import time
import os
import socket
import threading

class YoutubeAPI:
    def __init__(self):
        self.sub_list = {}  # {profile_id: channel_id} - stores subscriptions from clients
        self.api_list = self.read_api_list()  # list of YouTube API keys
        self.last_video_ids = {}  # {channel_id: last_video_id} - to avoid duplicate notifications
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)  # TCP server socket
        self.server_socket.bind(('0.0.0.0', 5090))  # listen on all interfaces, port 5090
        self.server_socket.listen(5)  # allow up to 5 queued connections
        threading.Thread(target=self.accept_clients, daemon=True).start()  # start client acceptor thread
        threading.Thread(target=self.poll_channels, daemon=True).start()  # start polling thread for channels

    def read_api_list(self):
        # Read API keys from API.txt, one per line
        with open('API.txt', 'r') as file:
            return file.read().splitlines()

    def get_new_video(self, channel_id, api_index=0):
        # Try each API key in turn to fetch the latest video for a channel
        for _ in range(len(self.api_list)):  # try all API keys if needed
            api_key = self.api_list[api_index]
            url = f"https://www.googleapis.com/youtube/v3/activities?part=snippet,contentDetails&channelId={channel_id}&maxResults=1&key={api_key}"
            try:
                response = requests.get(url, timeout=5)
                if response.status_code == 200:
                    data = response.json()
                    item = data.get('items', [])[0]
                    snippet = item['snippet']
                    video_title = snippet['title']
                    published_at = snippet['publishedAt']
                    video_id = item['contentDetails']['upload']['videoId']
                    channel_id = snippet['channelId']
                    channel_name = snippet['channelTitle']
                    return video_id, video_title, channel_id, channel_name, published_at
                else:
                    print(f"API error for {channel_id}: {response.text}")
            except Exception as e:
                print(f"Error fetching video for {channel_id}: {e}")
            # Nếu lỗi, chuyển sang key tiếp theo (nội bộ luồng)
            api_index = (api_index + 1) % len(self.api_list)
        return None

    def notify_new_video(self, video_id, video_title, channel_id, channel_name, published_at):
        # Notify local service (on port 5060) about a new video
        data = {"video_id": video_id, "video_title": video_title, "channel_id": channel_id, "channel_name": channel_name, "published_at": published_at}
        try:
            requests.post("http://127.0.0.1:5060/youtube_callback", json=data, timeout=3)
        except Exception as e:
            print(f"Notify error: {e}")

    def poll_channels(self):
        # Main polling loop: check all subscribed channels every second
        while True:
            threads = []
            for profile_id, channel_id in list(self.sub_list.items()):
                t = threading.Thread(target=self.check_channel, args=(channel_id,))
                t.start()
                threads.append(t)
            for t in threads:
                t.join()
            time.sleep(1)  # wait 1 second before next poll

    def check_channel(self, channel_id):
        # Check for new video and notify if found
        import random
        api_index = random.randint(0, len(self.api_list) - 1)
        result = self.get_new_video(channel_id, api_index)
        if result:
            video_id, video_title, channel_id, channel_name, published_at = result
            last_id = self.last_video_ids.get(channel_id)
            if last_id != video_id and video_id not in self.last_video_ids.values():
                print(video_id, video_title, channel_id, channel_name, published_at)
                self.last_video_ids[channel_id] = video_id
                self.notify_new_video(video_id, video_title, channel_id, channel_name, published_at)

    def accept_clients(self):
        # Accept incoming client connections to update subscriptions
        print("Server listening on port 5090...")
        while True:
            client, addr = self.server_socket.accept()
            threading.Thread(target=self.handle_client, args=(client,), daemon=True).start()

    def handle_client(self, client):
        # Handle a single client connection
        try:
            data = client.recv(1024).decode()
            # Expecting: {"profile_id": "...", "channel_id": "..."}
            req = json.loads(data)
            profile_id = req.get("profile_id")
            channel_id = req.get("channel_id")
            if profile_id is not None:
                if channel_id:
                    self.sub_list[profile_id] = channel_id  # update subscription
                    client.send(b"OK\n")
                else:
                    # Nếu channel_id rỗng, xóa khỏi sub_list
                    if profile_id in self.sub_list:
                        del self.sub_list[profile_id]
                    client.send(b"OK\n")
            else:
                client.send(b"ERROR\n")
        except Exception as e:
            print(f"Client error: {e}")
            client.send(b"ERROR\n")
        finally:
            client.close()

if __name__ == "__main__":
    YoutubeAPI()  # start the server
    while True:
        time.sleep(100)  # keep main thread alive




