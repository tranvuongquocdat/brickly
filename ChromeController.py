from GenloginManager import GenloginManager
import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
import re
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

class ChromeController:
    def __init__(self, profiles):
        self.upload_url = "https://www.tiktok.com/tiktokstudio/upload"
        self.login_status = False
        self.followers = None
        self.likes = None
        self.username = None
        self.profiles = profiles
        self.drivers = self.start_drivers(profiles)
        self.profiles_login_info = {}

    def start_drivers(self, profiles):
        # wsEndpoints = [self.genlogin_manager.genlogin.runProfile(profile["id"])["wsEndpoint"].replace("ws://","").split('/')[0] for profile in profiles]
        drivers = {}
        for profile in profiles:
            chrome_options = Options()
            print(f"Starting driver for {profile['id']}")
            wsEndpoint = profile["wsEndpoint"]
            # Extract host:port from wsEndpoint
            debugger_address = wsEndpoint.replace("ws://", "").split('/')[0]
            chrome_options.add_experimental_option("debuggerAddress", debugger_address)
            chrome_options.add_argument("--window-size=400,280")  # Kích thước cửa sổ
            # Không đặt position ở đây vì Selenium window_position phải đặt sau khi driver chạy

            service = Service(executable_path=ChromeDriverManager(driver_version="137.0.7151.120").install())
            driver = webdriver.Chrome(service=service, options=chrome_options)
            drivers[profile["id"]] = driver
        return drivers
    
    def close_drivers(self):
        for driver in self.drivers.values():
            driver.quit()

    def start_driver_for_profiles(self, wsEndpoints):
        drivers = []
        for wsEndpoint in wsEndpoints:
            self.start_driver(wsEndpoint)
            drivers.append(self.driver)
        return drivers
    
    def open_upload_page(self, profile_id):
        self.drivers[profile_id].get("https://www.youtube.com/")
        # time.sleep(30)  # Để quan sát, có thể đổi thành thao tác tự động

    def _check_single_profile_login_status(self, profile_id):
        """Check login status cho một profile cụ thể"""
        try:
            print(f"🔍 Đang check login status cho profile {profile_id}")
            self.drivers[profile_id].get("https://www.tiktok.com/profile")
            
            # Chờ thông tin followers hiện ra, tối đa 15s
            wait = WebDriverWait(self.drivers[profile_id], 15)
            try:
                wait.until(EC.presence_of_element_located((By.XPATH, "//strong[@data-e2e='followers-count']")))
            except:
                pass  # Nếu không tìm thấy trong 15s thì tiếp tục
            
            followers, likes, username = None, None, None
            try:
                followers_elem = self.drivers[profile_id].find_element(By.XPATH, "//strong[@data-e2e='followers-count']")
                likes_elem = self.drivers[profile_id].find_element(By.XPATH, "//strong[@data-e2e='likes-count']")
                followers = followers_elem.text.strip()
                likes = likes_elem.text.strip()
                
                # Lấy username từ URL hoặc selector
                current_url = self.drivers[profile_id].current_url
                username_match = re.search(r'/@([^/?]+)', current_url)
                if username_match:
                    username = f"@{username_match.group(1)}"
                else:
                    # Fallback: lấy từ element
                    try:
                        username_elem = self.drivers[profile_id].find_element(By.CSS_SELECTOR, "[data-e2e='user-title']")
                        username = username_elem.text.strip()
                        if not username.startswith("@"):
                            username = f"@{username}"
                    except:
                        username = None

                self.profiles_login_info[profile_id] = {
                    "status": "success",
                    "followers": followers,
                    "likes": likes,
                    "username": username
                }
                print(f"✅ Profile {profile_id} - Username: {username}, Followers: {followers}, Likes: {likes}")

                time.sleep(1)
                self.drivers[profile_id].get(self.upload_url)
                return True, profile_id, None
                
            except Exception as e:
                print(f"⚠️ Profile {profile_id} - Không lấy được followers/likes/username: {e}")
                self.profiles_login_info[profile_id] = {
                    "status": "failed",
                    "error": "Không lấy được followers/likes/username"
                }
                return False, profile_id, e
                
        except Exception as e:
            print(f"❌ Profile {profile_id} - Lỗi mở trang cá nhân: {e}")
            self.profiles_login_info[profile_id] = {
                "status": "failed",
                "error": "Lỗi mở trang cá nhân"
            }
            return False, profile_id, e
        
    def check_login_status(self):
        """Check login status cho tất cả profiles sử dụng đa luồng"""
        try:
            print(f"🚀 Bắt đầu check login status cho {len(self.drivers)} profiles...")
            
            # Sử dụng ThreadPoolExecutor để chạy đa luồng
            with ThreadPoolExecutor(max_workers=min(len(self.drivers), 5)) as executor:
                # Submit tất cả tasks
                future_to_profile = {
                    executor.submit(self._check_single_profile_login_status, profile_id): profile_id 
                    for profile_id in self.drivers.keys()
                }
                
                # Thu thập kết quả
                successful_profiles = []
                failed_profiles = []
                
                for future in as_completed(future_to_profile):
                    profile_id = future_to_profile[future]
                    try:
                        success, profile_id_result, error = future.result()
                        if success:
                            successful_profiles.append(profile_id_result)
                        else:
                            failed_profiles.append((profile_id_result, error))
                    except Exception as e:
                        print(f"❌ Profile {profile_id} - Lỗi không mong muốn: {e}")
                        failed_profiles.append((profile_id, e))
            
            # Tổng kết kết quả
            print(f"\n📊 Kết quả check login status:")
            print(f"✅ Thành công: {len(successful_profiles)} profiles")
            print(f"❌ Thất bại: {len(failed_profiles)} profiles")
            return successful_profiles, failed_profiles
                
        except Exception as e:
            print(f"❌ Lỗi trong quá trình check login status: {e}")
            return [], [e]
        
    def get_profiles_login_info(self):
        return self.profiles_login_info
    
    def get_successful_profiles(self):
        """Lấy danh sách các profiles đã đăng nhập thành công"""
        successful_profiles = []
        for profile_id, info in self.profiles_login_info.items():
            if info.get("status") == "success":
                successful_profiles.append({
                    "profile_id": profile_id,
                    "username": info.get("username"),
                    "followers": info.get("followers"),
                    "likes": info.get("likes")
                })
        return successful_profiles
    
    def _wait_for_upload_complete(self, driver, start_time):
        """Chờ upload hoàn tất bằng nhiều chỉ báo khác nhau"""
        print("🔍 Đang theo dõi upload status bằng nhiều chỉ báo...")
        max_attempts = 300  # 5 phút
        selectors_to_check = [
            "#root > div > div > div.css-fsbw52.ep9i2zp0 > div.css-86gjln.edss2sz5 > div > div > div > div.jsx-2808274669.card > div > div.jsx-1979214919.info-main > div.jsx-1979214919.info-status.success > span.px-icon > svg",
            "svg[data-icon='check-circle-fill']",
            "[data-icon='check-circle-fill']",
            ".info-status.success svg",
            ".upload-status-success"
        ]
        for attempt in range(max_attempts):
            try:
                if "upload" not in driver.current_url:
                    print(f"❌ Đã bị văng khỏi trang upload! (Current URL: {driver.current_url})")
                    return False
                for selector in selectors_to_check:
                    try:
                        elements = driver.find_elements(By.CSS_SELECTOR, selector)
                        for element in elements:
                            data_icon = element.get_attribute("data-icon")
                            if data_icon == "check-circle-fill":
                                print("✅ Upload hoàn tất! (detected via data-icon)")
                                print(f"🔍 Thời gian chờ video upload: {time.time() - start_time} giây")
                                return True
                    except:
                        continue
                # Kiểm tra text content success
                try:
                    success_texts = [
                        "Upload complete", "Uploaded successfully", "Ready to post", "上传完成", "アップロード完了", "アップロードが完了しました", "投稿の準備ができました"
                    ]
                    for text in success_texts:
                        if driver.find_elements(By.XPATH, f"//*[contains(text(), '{text}')]"):
                            print(f"✅ Upload hoàn tất! (detected via text: {text})")
                            print(f"🔍 Thời gian chờ video upload: {time.time() - start_time} giây")
                            return True
                except:
                    pass
                # Kiểm tra nút Post có enabled không
                try:
                    post_selectors = [
                        "button[type='submit']:not([disabled])",
                        "button:contains('Post'):not([disabled])",
                        ".Button__root--type-primary:not([disabled])"
                    ]
                    for selector in post_selectors:
                        post_buttons = driver.find_elements(By.CSS_SELECTOR, selector)
                        for btn in post_buttons:
                            if btn.is_enabled() and ("post" in btn.text.lower() or "đăng" in btn.text.lower()):
                                print("✅ Upload hoàn tất! (detected via enabled post button)")
                                return True
                except:
                    pass
                if attempt % 10 == 0 and attempt > 0:
                    print(f"⏳ Đang chờ upload hoàn tất... ({attempt}/{max_attempts})")
            except Exception as e:
                if attempt % 30 == 0:
                    print(f"⚠️ Error checking upload status: {e}")
            time.sleep(1)
        print("❌ Timeout: Không detect được upload hoàn tất sau 5 phút")
        return False

    def _click_post_button(self, driver, start_time):
        """Click nút Post với retry mechanism"""
        print("🎯 Bắt đầu process đăng video...")
        post_selectors = [
            "#root > div > div > div.css-fsbw52.ep9i2zp0 > div.css-86gjln.edss2sz5 > div > div > div > div.jsx-3335848873.footer > div > button.Button__root.Button__root--shape-default.Button__root--size-large.Button__root--type-primary.Button__root--loading-false",
            "button.Button__root--type-primary[type='submit']",
            "button:contains('Post')",
            "button:contains('Đăng')",
            "button:contains('投稿')",
            ".footer button[type='submit']",
            "button.TUXButton--primary"
        ]
        max_retries = 5
        for retry in range(max_retries):
            try:
                print(f"🔄 Thử click nút Post (lần {retry + 1}/{max_retries})")
                for selector in post_selectors:
                    try:
                        buttons = driver.find_elements(By.CSS_SELECTOR, selector)
                        for button in buttons:
                            if button.is_displayed() and button.is_enabled():
                                driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", button)
                                time.sleep(0.2)
                                driver.execute_script("arguments[0].click();", button)
                                print(f"✅ Đã click nút Post thành công (selector: {selector[:50]}...)")
                                print(f"🔍 Thời gian click nút Post: {time.time() - start_time} giây")
                                time.sleep(1)
                                return True
                    except Exception:
                        continue
                print(f"⚠️ Không tìm thấy nút Post khả dụng, thử lại sau 2 giây...")
                time.sleep(2)
            except Exception as e:
                print(f"⚠️ Lỗi khi click nút Post (lần {retry + 1}): {e}")
                time.sleep(1)
        print("❌ Không thể click nút Post sau 5 lần thử")
        return False

    def _verify_post_success(self, driver):
        """Xác minh thành công đăng bài bằng nhiều cách khác nhau"""
        print("🔍 Đang xác minh video đã đăng thành công...")
        max_wait = 20
        interval = 0.5
        waited = 0
        while waited < max_wait:
            try:
                current_url = driver.current_url
                print(f"🔍 [DEBUG] Current URL: {current_url}")
                if "upload" not in current_url:
                    print(f"✅ URL đã redirect: {current_url}")
                    success_indicators = [
                        "Successfully posted", "Video posted", "Published successfully", "Đăng thành công", "已发布"
                    ]
                    for indicator in success_indicators:
                        if driver.find_elements(By.XPATH, f"//*[contains(text(), '{indicator}')]"):
                            print(f"✅ Tìm thấy success message: {indicator}")
                            return True
                    if any(keyword in current_url for keyword in ["analytics", "manage", "creator", "dashboard"]):
                        print("✅ Đã redirect đến trang quản lý, xác nhận thành công!")
                        return True
                    try:
                        upload_forms = driver.find_elements(By.CSS_SELECTOR, "input[type='file']")
                        if not upload_forms:
                            print("✅ Không còn form upload, xác nhận đã đăng!")
                            return True
                    except:
                        pass
                    print(f"🔍 Đã redirect nhưng chưa xác nhận được success, tiếp tục chờ...")
                else:
                    try:
                        upload_forms = driver.find_elements(By.CSS_SELECTOR, "input[type='file']")
                        if not upload_forms:
                            print("✅ Không còn form upload trên trang upload, xác nhận đã đăng!")
                            return True
                    except:
                        pass
            except Exception as e:
                print(f"⚠️ Lỗi khi kiểm tra success: {e}")
            time.sleep(interval)
            waited += interval
        print("❌ Không thể xác nhận thành công trong thời gian cho phép")
        return False

    def _handle_confirmation_dialogs(self, driver):
        """Xử lý các dialog xác nhận có thể xuất hiện"""
        print("🔍 Kiểm tra các dialog xác nhận...")
        confirmation_selectors = [
            "button.TUXButton.TUXButton--default.TUXButton--medium.TUXButton--primary",
            "button:contains('Confirm')",
            "button:contains('确认')",
            "button:contains('Xác nhận')",
            ".modal button[type='submit']",
            ".dialog-confirm button"
        ]
        max_attempts = 10
        for attempt in range(max_attempts):
            try:
                for selector in confirmation_selectors:
                    try:
                        buttons = driver.find_elements(By.CSS_SELECTOR, selector)
                        for button in buttons:
                            if button.is_displayed() and button.is_enabled():
                                print(f"🔍 Tìm thấy dialog xác nhận, sẽ click...")
                                driver.execute_script("arguments[0].scrollIntoView(true);", button)
                                time.sleep(0.2)
                                button.click()
                                print("✅ Đã click nút xác nhận!")
                                time.sleep(1)
                                return True
                    except:
                        continue
                break
            except Exception as e:
                print(f"⚠️ Lỗi khi xử lý dialog: {e}")
            time.sleep(0.5)
        return False

    def upload_to_tiktok(self, profile_id, video_path):
        """Upload video lên TikTok với xác nhận đa chỉ báo"""
        print(f"📤 Đang upload video lên TikTok: {os.path.basename(video_path)} cho profile {profile_id}")
        if self.drivers[profile_id] is None:
            print(f"❌ Profile {profile_id} không tồn tại")
            return False
        driver = self.drivers[profile_id]
        try:
            # Đảm bảo ở trang upload
            if driver.current_url != self.upload_url:
                driver.get(self.upload_url)
                time.sleep(1)

            time.sleep(1)
            MAX_UPLOAD_RETRIES = 3
            for upload_attempt in range(MAX_UPLOAD_RETRIES):
                try:
                    if driver.current_url != self.upload_url:
                        driver.get(self.upload_url)
                        time.sleep(0.2)
                    wait = WebDriverWait(driver, 100)
                    file_input = wait.until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='file']"))
                    )
                    absolute_path = os.path.abspath(video_path)
                    file_input.send_keys(absolute_path)
                    print("✅ Đã chọn file video")
                    start_time = time.time()
                    print(f"🔍 Thời gian chọn file: {time.time() - start_time} giây")
                    print("🔄 Đang xử lý video...")
                    print("⏳ Chờ video upload lên server...")
                    print(f"🔍 Thời gian chờ video upload: {time.time() - start_time} giây")
                    if not self._wait_for_upload_complete(driver, start_time):
                        print(f"❌ Upload không hoàn tất trong thời gian cho phép hoặc bị văng khỏi trang upload (lần {upload_attempt+1}/{MAX_UPLOAD_RETRIES})")
                        if upload_attempt < MAX_UPLOAD_RETRIES - 1:
                            print("🔄 Thử lại upload...")
                            continue
                        else:
                            return False
                    print("✅ Upload hoàn tất, bắt đầu đăng video!")
                    time.sleep(1)
                    if not self._click_post_button(driver, start_time):
                        print("❌ Không thể click nút Post")
                        return False
                    self._handle_confirmation_dialogs(driver)
                    if self._verify_post_success(driver):
                        print("🎉 Video đã đăng thành công!")
                        finish_time = time.time()
                        print(f"🔍 Tổng thời gian upload: {finish_time - start_time:.2f} giây")
                        time.sleep(3)
                        driver.get(self.upload_url)
                        return True
                    else:
                        print("❌ Không thể xác nhận video đã đăng thành công")
                        driver.get(self.upload_url)
                        return False
                except Exception as e:
                    print(f"❌ Lỗi upload: {e}")
                    if upload_attempt < MAX_UPLOAD_RETRIES - 1:
                        print("🔄 Thử lại upload do lỗi exception...")
                        continue
                    else:
                        return False
        except Exception as e:
            print(f"❌ Lỗi upload: {e}")
            return False
    

if __name__ == "__main__":
    genlogin_manager = GenloginManager()
    profiles = genlogin_manager.start_profiles(10)
    chrome_controller = ChromeController(profiles)
    
    chrome_controller.upload_to_tiktok(23764580 , "downloads\When you plug your RTX 5090 In #rtx5090  #5090  #gaming  #pc  #pcbuild  #pcparts  #funny_0WrMM-vRAkE_looped_3x.mp4")
    