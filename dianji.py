import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import pyautogui
import time
import threading
from pynput import keyboard, mouse
import json
import os
from datetime import datetime

# 设置 PyAutoGUI 的安全机制，鼠标移动到屏幕左上角可强制终止
pyautogui.FAILSAFE = True

# 快捷键配置文件路径
HOTKEYS_CONFIG = "hotkeys.json"

# 默认快捷键配置
DEFAULT_HOTKEYS = {
    "capture_coord": "f8",
    "start": "f10",
    "stop": "f9",
    "start_record": "f7",
    "stop_record": "f6"
}


def load_hotkeys():
    """加载保存的快捷键配置"""
    if os.path.exists(HOTKEYS_CONFIG):
        try:
            with open(HOTKEYS_CONFIG, 'r') as f:
                return json.load(f)
        except:
            return DEFAULT_HOTKEYS
    return DEFAULT_HOTKEYS


def save_hotkeys(config):
    """保存快捷键配置"""
    try:
        with open(HOTKEYS_CONFIG, 'w') as f:
            json.dump(config, f)
        return True
    except:
        return False


class AutoClickerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Python 智能鼠标自动点击助手（带录制功能）")
        self.root.geometry("850x600")

        # 加载快捷键配置
        self.hotkeys = load_hotkeys()

        # 数据存储
        self.steps = []  # 存储步骤字典
        self.is_running = False
        self.current_mouse_x = 0
        self.current_mouse_y = 0
        self.listening_for_hotkey = None  # 用于记录正在监听的快捷键类型
        self.capturing_action_key = False  # 专门用于捕获动作按键的状态（区别于快捷键设置）

        # 录制相关变量
        self.is_recording = False  # 是否正在录制
        self.recorded_actions = []  # 录制的动作列表
        self.last_action_time = None  # 上一个动作的时间戳
        self.mouse_listener = None  # 鼠标监听器
        self.keyboard_listener = None  # 键盘监听器

        # 初始化监听器（快捷键监听）
        self.global_keyboard_listener = keyboard.Listener(on_press=self.on_key_press, on_release=self.on_key_release)
        self.global_keyboard_listener.start()

        self.setup_ui()

    def setup_ui(self):
        # --- 顶部：录制控制区 ---
        record_frame = tk.LabelFrame(self.root, text="录制控制", padx=10, pady=10)
        record_frame.pack(fill="x", padx=10, pady=5)

        self.record_status_var = tk.StringVar(value="未录制")
        self.record_status_label = tk.Label(record_frame, textvariable=self.record_status_var, fg="red",
                                            font=("Arial", 10, "bold"))
        self.record_status_label.pack(side="left", padx=10)

        self.record_count_var = tk.StringVar(value="录制动作数: 0")
        tk.Label(record_frame, textvariable=self.record_count_var).pack(side="left", padx=20)

        self.btn_start_record = tk.Button(record_frame, text=f"开始录制 ({self.hotkeys['start_record'].upper()})",
                                          command=self.start_recording, bg="#fff3e0", font=("Arial", 10, "bold"))
        self.btn_start_record.pack(side="left", padx=10)

        self.btn_stop_record = tk.Button(record_frame, text=f"停止录制 ({self.hotkeys['stop_record'].upper()})",
                                         command=self.stop_recording, bg="#ffebee", state="disabled",
                                         font=("Arial", 10, "bold"))
        self.btn_stop_record.pack(side="left", padx=10)

        self.btn_add_record = tk.Button(record_frame, text="添加录制到步骤", command=self.add_recorded_to_steps,
                                        bg="#e8f5e8", state="disabled")
        self.btn_add_record.pack(side="left", padx=10)

        tk.Label(record_frame, text="录制说明: 开始后操作鼠标/键盘，停止后可添加到步骤", fg="gray").pack(side="left",
                                                                                                        padx=20)

        # --- 顶部：输入区 ---
        input_frame = tk.LabelFrame(self.root, text="添加新动作", padx=10, pady=10)
        input_frame.pack(fill="x", padx=10, pady=5)

        # 动作类型选择
        tk.Label(input_frame, text="动作类型:").grid(row=0, column=0, sticky="e")
        self.action_type = tk.StringVar(value="鼠标点击")
        action_types = ttk.Combobox(input_frame, textvariable=self.action_type, values=["鼠标点击", "键盘按键"],
                                    width=10)
        action_types.grid(row=0, column=1, padx=5, pady=5)
        action_types.bind("<<ComboboxSelected>>", self.update_action_inputs)

        # 坐标显示与获取（鼠标点击时显示）
        self.coord_frame = tk.Frame(input_frame)
        tk.Label(self.coord_frame, text="目标坐标(X,Y):").grid(row=0, column=0, sticky="e")
        self.coord_var = tk.StringVar(value=f"请按 {self.hotkeys['capture_coord'].upper()} 获取")
        self.coord_entry = tk.Entry(self.coord_frame, textvariable=self.coord_var, width=15, state="readonly")
        self.coord_entry.grid(row=0, column=1, padx=5)
        self.coord_frame.grid(row=1, column=0, columnspan=2, sticky="w", pady=5)

        # 键盘按键选择（键盘按键时显示）
        self.key_frame = tk.Frame(input_frame)
        tk.Label(self.key_frame, text="目标按键:").grid(row=0, column=0, sticky="e")
        self.key_var = tk.StringVar(value="请选择按键")
        self.key_entry = tk.Entry(self.key_frame, textvariable=self.key_var, width=15)
        self.key_entry.grid(row=0, column=1, padx=5)
        tk.Button(self.key_frame, text="捕获按键", command=self.capture_key).grid(row=0, column=2, padx=5)
        # 默认隐藏
        self.key_frame.grid(row=1, column=0, columnspan=2, sticky="w", pady=5)
        self.key_frame.grid_remove()

        # 点击/按键设置
        tk.Label(input_frame, text="操作次数:").grid(row=0, column=2, sticky="e", pady=5)
        self.action_count_var = tk.IntVar(value=1)
        tk.Entry(input_frame, textvariable=self.action_count_var, width=10).grid(row=0, column=3, padx=5)

        tk.Label(input_frame, text="每次操作间隔(秒):").grid(row=1, column=2, sticky="e", pady=5)
        self.interval_var = tk.DoubleVar(value=0.5)
        tk.Entry(input_frame, textvariable=self.interval_var, width=10).grid(row=1, column=3, padx=5)

        # 步骤重复设置
        tk.Label(input_frame, text="该动作重复轮数:").grid(row=0, column=4, sticky="e", pady=5)
        self.repeat_step_var = tk.IntVar(value=1)
        tk.Entry(input_frame, textvariable=self.repeat_step_var, width=10).grid(row=0, column=5, padx=5)

        # 添加按钮
        btn_add = tk.Button(input_frame, text="添加此步骤", command=self.add_step, bg="#e1f5fe")
        btn_add.grid(row=1, column=5, padx=5, sticky="ew")

        # 快捷键设置按钮
        btn_hotkeys = tk.Button(input_frame, text="设置快捷键", command=self.setup_hotkeys)
        btn_hotkeys.grid(row=0, column=6, padx=10, sticky="ew")

        # --- 中部：列表显示区 ---
        list_frame = tk.Frame(self.root)
        list_frame.pack(fill="both", expand=True, padx=10, pady=5)

        columns = ("id", "type", "target", "count", "interval", "repeats")
        self.tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=8)

        self.tree.heading("id", text="序号")
        self.tree.heading("type", text="动作类型")
        self.tree.heading("target", text="目标")
        self.tree.heading("count", text="操作次数")
        self.tree.heading("interval", text="间隔(秒)")
        self.tree.heading("repeats", text="重复轮数")

        self.tree.column("id", width=40, anchor="center")
        self.tree.column("type", width=100, anchor="center")
        self.tree.column("target", width=180, anchor="center")
        self.tree.column("count", width=80, anchor="center")
        self.tree.column("interval", width=80, anchor="center")
        self.tree.column("repeats", width=80, anchor="center")

        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)

        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # 删除按钮
        btn_del = tk.Button(self.root, text="删除选中步骤", command=self.delete_step)
        btn_del.pack(anchor="e", padx=10)

        # --- 底部：全局控制区 ---
        control_frame = tk.LabelFrame(self.root, text="运行控制", padx=10, pady=10)
        control_frame.pack(fill="x", padx=10, pady=10)

        tk.Label(control_frame, text="全局循环次数 (0为无限):").pack(side="left")
        self.global_loop_var = tk.IntVar(value=1)
        tk.Entry(control_frame, textvariable=self.global_loop_var, width=8).pack(side="left", padx=5)

        self.btn_start = tk.Button(control_frame, text=f"开始运行 ({self.hotkeys['start'].upper()})",
                                   command=self.start_thread, bg="#c8e6c9", font=("Arial", 10, "bold"))
        self.btn_start.pack(side="left", padx=20)

        self.btn_stop = tk.Button(control_frame, text=f"停止运行 ({self.hotkeys['stop'].upper()})",
                                  command=self.stop_running, bg="#ffcdd2", state="disabled",
                                  font=("Arial", 10, "bold"))
        self.btn_stop.pack(side="left")

        self.status_label = tk.Label(self.root,
                                     text=f"就绪 - 按 {self.hotkeys['start_record'].upper()} 开始录制，按 {self.hotkeys['capture_coord'].upper()} 获取坐标",
                                     bd=1, relief=tk.SUNKEN, anchor="w")
        self.status_label.pack(side="bottom", fill="x")

    def update_action_inputs(self, event=None):
        """根据选择的动作类型显示不同的输入框"""
        if self.action_type.get() == "鼠标点击":
            self.coord_frame.grid()
            self.key_frame.grid_remove()
        else:
            self.coord_frame.grid_remove()
            self.key_frame.grid()

    def capture_key(self):
        """捕获用户按下的动作按键（如 ESC、A、F1 等）"""
        self.capturing_action_key = True
        self.status_label.config(text="🔍 请按下任意按键（包括 ESC），松开后将捕获该按键...")
        self.root.update()

    def setup_hotkeys(self):
        """设置快捷键对话框"""
        dialog = tk.Toplevel(self.root)
        dialog.title("设置快捷键")
        dialog.geometry("350x250")
        dialog.transient(self.root)
        dialog.grab_set()

        hotkey_types = [
            ("获取坐标", "capture_coord"),
            ("开始运行", "start"),
            ("停止运行", "stop"),
            ("开始录制", "start_record"),
            ("停止录制", "stop_record")
        ]

        for i, (label, key) in enumerate(hotkey_types):
            frame = tk.Frame(dialog)
            frame.pack(fill="x", padx=10, pady=5)

            tk.Label(frame, text=f"{label}:", width=12).pack(side="left")
            current_key = tk.StringVar(value=self.hotkeys[key].upper())
            key_label = tk.Label(frame, textvariable=current_key, width=10, relief="sunken")
            key_label.pack(side="left", padx=5)

            def make_setter(key_type, var, label_text):
                def setter():
                    self.status_label.config(text=f"🔍 请按下 {label_text} 的快捷键...")
                    self.listening_for_hotkey = key_type
                    dialog.update()
                    self.root.update()

                    # 等待快捷键设置
                    def check_set():
                        if self.listening_for_hotkey != key_type:
                            var.set(self.hotkeys[key_type].upper())
                            return
                        dialog.after(100, check_set)

                    check_set()

                return setter

            tk.Button(frame, text="设置", command=make_setter(key, current_key, label)).pack(side="left")

        def save_settings():
            # 更新按钮文本和状态文本
            self.btn_start.config(text=f"开始运行 ({self.hotkeys['start'].upper()})")
            self.btn_stop.config(text=f"停止运行 ({self.hotkeys['stop'].upper()})")
            self.btn_start_record.config(text=f"开始录制 ({self.hotkeys['start_record'].upper()})")
            self.btn_stop_record.config(text=f"停止录制 ({self.hotkeys['stop_record'].upper()})")
            self.coord_var.set(f"请按 {self.hotkeys['capture_coord'].upper()} 获取")
            self.status_label.config(
                text=f"就绪 - 按 {self.hotkeys['start_record'].upper()} 开始录制，按 {self.hotkeys['capture_coord'].upper()} 获取坐标"
            )
            save_hotkeys(self.hotkeys)
            dialog.destroy()

        tk.Button(dialog, text="保存设置", command=save_settings).pack(pady=10)

    def on_key_press(self, key):
        """键盘按下时的回调（主要用于捕获动作按键和录制键盘动作）"""
        try:
            # 优先处理动作按键捕获（如 ESC 等）
            if self.capturing_action_key:
                key_str = self.get_key_string(key)
                if key_str:
                    self.root.after(0, lambda: self.key_var.set(key_str.upper()))
                    self.root.after(0, lambda: self.status_label.config(
                        text=f"✅ 已捕获按键: {key_str.upper()} - 按 {self.hotkeys['start_record'].upper()} 开始录制"
                    ))
                    self.capturing_action_key = False
                return

            # 录制键盘按键（只记录按下事件，避免重复）
            if self.is_recording:
                current_time = time.time()
                key_str = self.get_key_string(key)

                # 记录动作（去重：避免长按按键重复记录）
                if not self.recorded_actions or (self.recorded_actions[-1]['type'] != 'keyboard' or
                                                 self.recorded_actions[-1]['key'] != key_str):
                    action = {
                        'type': 'keyboard',
                        'key': key_str,
                        'timestamp': current_time
                    }
                    self.recorded_actions.append(action)

                    # 更新录制计数
                    self.root.after(0, lambda: self.record_count_var.set(f"录制动作数: {len(self.recorded_actions)}"))

        except Exception as e:
            print(f"Key press error: {e}")
            if self.capturing_action_key:
                self.capturing_action_key = False
                self.status_label.config(text=f"❌ 按键捕获失败，请重试")

    def on_key_release(self, key):
        """键盘释放时的回调（用于快捷键处理）"""
        try:
            # 如果正在捕获动作按键或录制，不处理快捷键
            if self.capturing_action_key or self.is_recording:
                return

            # 处理正在监听的快捷键设置
            if self.listening_for_hotkey:
                key_str = self.get_key_string(key)
                if key_str:
                    self.hotkeys[self.listening_for_hotkey] = key_str
                    self.listening_for_hotkey = None
                    self.status_label.config(
                        text=f"就绪 - 按 {self.hotkeys['start_record'].upper()} 开始录制，按 {self.hotkeys['capture_coord'].upper()} 获取坐标"
                    )
                return

            # 处理快捷键
            key_str = self.get_key_string(key)
            if key_str == self.hotkeys["capture_coord"]:
                # 获取坐标
                x, y = pyautogui.position()
                self.current_mouse_x = x
                self.current_mouse_y = y
                self.root.after(0, lambda: self.coord_var.set(f"{x}, {y}"))
                self.root.after(0, lambda: self.status_label.config(text=f"✅ 已捕获坐标: {x}, {y}"))

            elif key_str == self.hotkeys["stop"] and self.is_running:
                # 停止运行
                self.stop_running()

            elif key_str == self.hotkeys["start"] and not self.is_running:
                # 开始运行
                self.root.after(0, self.start_thread)

            elif key_str == self.hotkeys["start_record"] and not self.is_recording:
                # 开始录制
                self.start_recording()

            elif key_str == self.hotkeys["stop_record"] and self.is_recording:
                # 停止录制
                self.stop_recording()

        except Exception as e:
            print(f"Key release error: {e}")

    def on_mouse_click(self, x, y, button, pressed):
        """鼠标点击回调（用于录制鼠标动作）"""
        try:
            if not self.is_recording or not pressed:
                return  # 只记录按下事件，避免重复

            current_time = time.time()
            button_str = self.get_mouse_button_string(button)

            # 记录鼠标点击动作
            action = {
                'type': 'mouse',
                'button': button_str,
                'x': x,
                'y': y,
                'timestamp': current_time
            }
            self.recorded_actions.append(action)

            # 更新录制计数
            self.root.after(0, lambda: self.record_count_var.set(f"录制动作数: {len(self.recorded_actions)}"))

        except Exception as e:
            print(f"Mouse click error: {e}")

    def get_key_string(self, key):
        """将按键转换为字符串表示，优化 ESC 等特殊按键的识别"""
        try:
            if hasattr(key, 'char') and key.char is not None:
                return key.char.lower()
            elif hasattr(key, 'name'):
                return key.name.lower()
            elif isinstance(key, keyboard.Key):
                return key.name.lower()
            elif isinstance(keyboard.KeyCode):
                if key.char:
                    return key.char.lower()
                else:
                    return key.name.lower() if key.name else str(key)
            else:
                return str(key).lower()
        except:
            return str(key).lower().replace("key.", "")

    def get_mouse_button_string(self, button):
        """将鼠标按钮转换为字符串表示"""
        if button == mouse.Button.left:
            return 'left'
        elif button == mouse.Button.right:
            return 'right'
        elif button == mouse.Button.middle:
            return 'middle'
        else:
            return str(button).lower().replace("button.", "")

    def start_recording(self):
        """开始录制操作"""
        if self.is_running:
            messagebox.showwarning("提示", "正在运行自动化，请先停止运行再录制")
            return

        # 重置录制状态
        self.is_recording = True
        self.recorded_actions = []
        self.last_action_time = time.time()

        # 更新界面状态
        self.record_status_var.set("正在录制...")
        self.record_status_label.config(fg="orange")
        self.record_count_var.set("录制动作数: 0")
        self.btn_start_record.config(state="disabled")
        self.btn_stop_record.config(state="normal")
        self.btn_add_record.config(state="disabled")
        self.status_label.config(text="🎥 正在录制：操作鼠标左键/右键或键盘按键...")

        # 启动鼠标和键盘监听器
        self.mouse_listener = mouse.Listener(on_click=self.on_mouse_click)
        self.mouse_listener.start()

    def stop_recording(self):
        """停止录制操作"""
        self.is_recording = False

        # 停止监听器
        if self.mouse_listener:
            self.mouse_listener.stop()
            self.mouse_listener = None

        # 更新界面状态
        self.record_status_var.set("录制完成")
        self.record_status_label.config(fg="green")
        self.btn_start_record.config(state="normal")
        self.btn_stop_record.config(state="disabled")

        # 如果有录制的动作，启用添加按钮
        if len(self.recorded_actions) > 0:
            self.btn_add_record.config(state="normal")
            self.status_label.config(text=f"✅ 录制完成！共录制 {len(self.recorded_actions)} 个动作，可添加到步骤")
        else:
            self.btn_add_record.config(state="disabled")
            self.status_label.config(text="❌ 未录制到任何动作，请重试")

    def add_recorded_to_steps(self):
        """将录制的动作添加到步骤列表"""
        if not self.recorded_actions:
            messagebox.showwarning("提示", "没有录制到任何动作")
            return

        # 计算每个动作之间的间隔时间
        for i, action in enumerate(self.recorded_actions):
            if i == 0:
                # 第一个动作与录制开始的间隔
                interval = action['timestamp'] - self.last_action_time
            else:
                # 与上一个动作的间隔
                interval = action['timestamp'] - self.recorded_actions[i - 1]['timestamp']

            # 确保间隔时间为正数，最小0.01秒
            interval = max(0.01, round(interval, 2))

            # 创建步骤
            step = {
                "count": 1,
                "interval": interval,
                "repeats": 1
            }

            if action['type'] == 'mouse':
                # 鼠标动作
                step["type"] = "鼠标点击"
                step["x"] = action['x']
                step["y"] = action['y']
                target = f"{action['button']}键 ({action['x']}, {action['y']})"
            else:
                # 键盘动作
                step["type"] = "键盘按键"
                step["key"] = action['key']
                target = action['key'].upper()

            # 添加到步骤列表
            self.steps.append(step)
            idx = len(self.steps)
            self.tree.insert("", "end", values=(
                idx, step['type'], target, step['count'], step['interval'], step['repeats']))

        # 刷新序号
        self.refresh_list_indices()

        messagebox.showinfo("成功", f"已将 {len(self.recorded_actions)} 个录制动作添加到步骤列表")
        self.status_label.config(text=f"✅ 已添加录制动作 - 按 {self.hotkeys['start'].upper()} 开始运行")

    def add_step(self):
        """添加步骤到列表"""
        try:
            action_type = self.action_type.get()
            step = {
                "type": action_type,
                "count": self.action_count_var.get(),
                "interval": self.interval_var.get(),
                "repeats": self.repeat_step_var.get()
            }

            if action_type == "鼠标点击":
                coords_str = self.coord_var.get()
                if self.hotkeys['capture_coord'].upper() in coords_str:
                    messagebox.showwarning("提示", f"请先移动鼠标并按 {self.hotkeys['capture_coord'].upper()} 获取坐标")
                    return
                step["x"] = self.current_mouse_x
                step["y"] = self.current_mouse_y
                target = f"左键 ({step['x']}, {step['y']})"  # 默认左键
            else:  # 键盘按键
                key = self.key_var.get().strip()
                if not key or key == "请选择按键":
                    messagebox.showwarning("提示", "请输入或捕获一个按键")
                    return
                step["key"] = key.lower()
                target = key.upper()

            self.steps.append(step)
            idx = len(self.steps)
            self.tree.insert("", "end", values=(
                idx, action_type, target, step['count'], step['interval'], step['repeats']))

            # 重置输入框以便输入下一个
            if action_type == "鼠标点击":
                self.coord_var.set(f"请按 {self.hotkeys['capture_coord'].upper()} 获取")
            else:
                self.key_var.set("请选择按键")

        except ValueError:
            messagebox.showerror("错误", "请输入有效的数字")

    def delete_step(self):
        """删除选中的步骤"""
        selected = self.tree.selection()
        if not selected:
            return
        for item in selected:
            self.tree.delete(item)

        # 重建数据列表
        new_steps = []
        for child in self.tree.get_children():
            vals = self.tree.item(child)["values"]
            step = {
                "type": vals[1],
                "count": int(vals[3]),
                "interval": float(vals[4]),
                "repeats": int(vals[5])
            }

            if vals[1] == "鼠标点击":
                coord_split = str(vals[2]).split(" ")
                coords = coord_split[-1].strip("()").split(",")
                step["x"] = int(coords[0].strip())
                step["y"] = int(coords[1].strip())
                # 提取鼠标按键类型
                if "右键" in vals[2]:
                    step["button"] = "right"
                else:
                    step["button"] = "left"
            else:
                step["key"] = vals[2].lower()

            new_steps.append(step)

        self.steps = new_steps
        self.refresh_list_indices()

    def refresh_list_indices(self):
        for i, child in enumerate(self.tree.get_children()):
            current_values = list(self.tree.item(child)["values"])
            current_values[0] = i + 1
            self.tree.item(child, values=current_values)

    def start_thread(self):
        if not self.steps:
            messagebox.showwarning("提示", "请先添加至少一个步骤")
            return

        self.is_running = True
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")
        self.btn_start_record.config(state="disabled")  # 运行时禁止录制
        self.status_label.config(text="正在运行... 按停止快捷键停止")

        t = threading.Thread(target=self.run_automation)
        t.daemon = True
        t.start()

    def stop_running(self):
        self.is_running = False
        self.status_label.config(text="正在停止...")

    def run_automation(self):
        global_loops = self.global_loop_var.get()
        current_loop = 0

        while self.is_running:
            if global_loops > 0 and current_loop >= global_loops:
                break

            # 遍历所有步骤
            for i, step in enumerate(self.steps):
                if not self.is_running: break

                # 执行该步骤定义的重复次数
                for r in range(step['repeats']):
                    if not self.is_running: break

                    self.root.after(0, lambda i=i, r=r: self.status_label.config(
                        text=f"执行中: 步骤 {i + 1} (第 {r + 1}/{step['repeats']} 次)"))

                    if step['type'] == "鼠标点击":
                        # 移动到目标坐标
                        pyautogui.moveTo(step['x'], step['y'], duration=0.1)

                        # 执行点击（支持左键/右键）
                        button = step.get('button', 'left')
                        for c in range(step['count']):
                            if not self.is_running: break
                            if button == 'right':
                                pyautogui.rightClick()
                            else:
                                pyautogui.click()
                            time.sleep(0.05)
                    else:
                        # 执行键盘按键
                        for c in range(step['count']):
                            if not self.is_running: break
                            key = step['key']
                            try:
                                if key in ['esc', 'escape']:
                                    pyautogui.press('esc')
                                elif key in ['enter', 'return']:
                                    pyautogui.press('enter')
                                elif key in ['space', 'spacebar']:
                                    pyautogui.press('space')
                                else:
                                    pyautogui.press(key)
                            except:
                                pyautogui.press(key)
                            time.sleep(0.05)

                    # 步骤间隔
                    time.sleep(step['interval'])

            current_loop += 1

        self.is_running = False
        self.root.after(0, self.reset_ui_state)

    def reset_ui_state(self):
        self.btn_start.config(state="normal")
        self.btn_stop.config(state="disabled")
        self.btn_start_record.config(state="normal")  # 恢复录制按钮
        self.status_label.config(
            text=f"运行结束/已停止 - 按 {self.hotkeys['start_record'].upper()} 开始录制，按 {self.hotkeys['start'].upper()} 开始运行"
        )
        messagebox.showinfo("完成", "自动化流程已结束")


if __name__ == "__main__":
    root = tk.Tk()
    app = AutoClickerApp(root)
    root.mainloop()