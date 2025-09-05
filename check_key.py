import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import requests
import threading
import queue
import time

class YouTubeKeyChecker:
    def __init__(self, root):
        self.root = root
        self.root.title("YouTube API Key Checker")
        self.root.geometry("900x600")
        
        # Queue để nhận kết quả từ các thread
        self.result_queue = queue.Queue()
        
        # Biến lưu trữ
        self.api_keys = []
        self.checking = False
        
        self.setup_ui()
        
    def setup_ui(self):
        # Frame chính
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Cấu hình grid
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(2, weight=1)
        
        # File selection
        ttk.Label(main_frame, text="Chọn file chứa API keys:").grid(row=0, column=0, sticky=tk.W, pady=(0, 5))
        
        file_frame = ttk.Frame(main_frame)
        file_frame.grid(row=0, column=1, sticky=(tk.W, tk.E), pady=(0, 5))
        file_frame.columnconfigure(0, weight=1)
        
        self.file_path_var = tk.StringVar()
        self.file_entry = ttk.Entry(file_frame, textvariable=self.file_path_var, state="readonly")
        self.file_entry.grid(row=0, column=0, sticky=(tk.W, tk.E), padx=(0, 5))
        
        self.browse_btn = ttk.Button(file_frame, text="Browse", command=self.browse_file)
        self.browse_btn.grid(row=0, column=1)
        
        # Control buttons
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=1, column=0, columnspan=2, pady=10)
        
        self.check_btn = ttk.Button(button_frame, text="Check All Keys", command=self.start_checking)
        self.check_btn.pack(side=tk.LEFT, padx=(0, 5))
        
        self.clear_btn = ttk.Button(button_frame, text="Clear Results", command=self.clear_results)
        self.clear_btn.pack(side=tk.LEFT, padx=(0, 5))
        
        # Progress bar
        self.progress_var = tk.StringVar(value="Sẵn sàng")
        self.progress_label = ttk.Label(button_frame, textvariable=self.progress_var)
        self.progress_label.pack(side=tk.LEFT, padx=(10, 0))
        
        # Results table
        table_frame = ttk.Frame(main_frame)
        table_frame.grid(row=2, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(10, 0))
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        
        # Treeview với scrollbar
        self.tree = ttk.Treeview(table_frame, columns=("key", "status", "reason"), show="headings", height=15)
        
        # Định nghĩa cột
        self.tree.heading("key", text="API Key")
        self.tree.heading("status", text="Trạng thái")
        self.tree.heading("reason", text="Nguyên nhân")
        
        # Cấu hình độ rộng cột
        self.tree.column("key", width=300, minwidth=200)
        self.tree.column("status", width=100, minwidth=80)
        self.tree.column("reason", width=250, minwidth=150)
        
        # Scrollbar
        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        # Grid layout
        self.tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        
        # Tags cho màu sắc
        self.tree.tag_configure("success", background="#d4edda", foreground="#155724")
        self.tree.tag_configure("failed", background="#f8d7da", foreground="#721c24")
        self.tree.tag_configure("checking", background="#fff3cd", foreground="#856404")
        
    def browse_file(self):
        file_path = filedialog.askopenfilename(
            title="Chọn file chứa API keys",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if file_path:
            self.file_path_var.set(file_path)
            self.load_keys(file_path)
    
    def load_keys(self, file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                keys = [line.strip() for line in file.readlines() if line.strip()]
            
            self.api_keys = keys
            messagebox.showinfo("Thành công", f"Đã load {len(keys)} API keys")
            
            # Hiển thị keys trong bảng
            self.clear_results()
            for key in keys:
                # Hiển thị key rút gọn (chỉ 20 ký tự đầu + ...)
                display_key = key[:20] + "..." if len(key) > 20 else key
                self.tree.insert("", "end", values=(display_key, "Chưa check", ""), tags=("",))
                
        except Exception as e:
            messagebox.showerror("Lỗi", f"Không thể đọc file: {str(e)}")
    
    def clear_results(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
    
    def start_checking(self):
        if not self.api_keys:
            messagebox.showwarning("Cảnh báo", "Vui lòng chọn file chứa API keys trước")
            return
        
        if self.checking:
            messagebox.showinfo("Thông báo", "Đang check, vui lòng đợi...")
            return
        
        self.checking = True
        self.check_btn.config(state="disabled")
        self.progress_var.set("Đang check...")
        
        # Clear và tạo lại bảng
        self.clear_results()
        for i, key in enumerate(self.api_keys):
            display_key = key[:20] + "..." if len(key) > 20 else key
            item_id = self.tree.insert("", "end", values=(display_key, "Đang check...", ""), tags=("checking",))
            
            # Start thread để check key này
            thread = threading.Thread(target=self.check_single_key, args=(key, i, item_id))
            thread.daemon = True
            thread.start()
        
        # Start thread để cập nhật UI
        self.root.after(100, self.update_ui)
    
    def check_single_key(self, api_key, index, item_id):
        """Check một key API và gửi kết quả vào queue"""
        try:
            # Test request đến YouTube API
            url = f"https://www.googleapis.com/youtube/v3/channels?part=snippet&id=UCuAXFkgsw1L7xaCfnd5JJOw&key={api_key}"
            
            response = requests.get(url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if 'items' in data:
                    status = "Success"
                    reason = "Key hoạt động bình thường"
                    tag = "success"
                else:
                    status = "Failed"
                    reason = "Không có dữ liệu trả về"
                    tag = "failed"
            elif response.status_code == 403:
                status = "Failed"
                error_data = response.json()
                error_reason = error_data.get('error', {}).get('message', '')
                
                if 'quota' in error_reason.lower():
                    reason = "Hết quota (tạm thời)"
                elif 'disabled' in error_reason.lower():
                    reason = "API bị vô hiệu hóa"
                elif 'invalid' in error_reason.lower():
                    reason = "Key không hợp lệ"
                else:
                    reason = f"Lỗi 403: {error_reason}"
                tag = "failed"
                
            elif response.status_code == 400:
                status = "Failed"
                reason = "Key không hợp lệ (400 Bad Request)"
                tag = "failed"
                
            else:
                status = "Failed"
                reason = f"HTTP {response.status_code}: {response.text[:100]}"
                tag = "failed"
                
        except requests.exceptions.Timeout:
            status = "Failed"
            reason = "Timeout (mạng chậm)"
            tag = "failed"
        except requests.exceptions.ConnectionError:
            status = "Failed"
            reason = "Lỗi kết nối mạng"
            tag = "failed"
        except Exception as e:
            status = "Failed"
            reason = f"Lỗi không xác định: {str(e)}"
            tag = "failed"
        
        # Gửi kết quả vào queue
        self.result_queue.put((item_id, status, reason, tag))
    
    def update_ui(self):
        """Cập nhật UI từ queue results"""
        updated = False
        
        # Xử lý tất cả kết quả trong queue
        while not self.result_queue.empty():
            try:
                item_id, status, reason, tag = self.result_queue.get_nowait()
                
                # Cập nhật item trong tree
                current_values = self.tree.item(item_id)['values']
                new_values = (current_values[0], status, reason)
                self.tree.item(item_id, values=new_values, tags=(tag,))
                
                updated = True
            except queue.Empty:
                break
        
        # Kiểm tra xem còn item nào đang check không
        still_checking = False
        for item in self.tree.get_children():
            if self.tree.item(item)['values'][1] == "Đang check...":
                still_checking = True
                break
        
        if still_checking:
            # Vẫn còn đang check, tiếp tục cập nhật UI
            self.root.after(100, self.update_ui)
        else:
            # Hoàn thành
            self.checking = False
            self.check_btn.config(state="normal")
            
            # Thống kê kết quả
            total = len(self.api_keys)
            success_count = 0
            failed_count = 0
            
            for item in self.tree.get_children():
                status = self.tree.item(item)['values'][1]
                if status == "Success":
                    success_count += 1
                else:
                    failed_count += 1
            
            self.progress_var.set(f"Hoàn thành: {success_count} thành công, {failed_count} lỗi")

if __name__ == "__main__":
    root = tk.Tk()
    app = YouTubeKeyChecker(root)
    root.mainloop()
