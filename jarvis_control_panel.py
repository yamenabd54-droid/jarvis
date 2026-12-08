#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# J.A.R.V.I.S control panel: writes C:\Users\yamen\Jarvis\config.json
# Flags can only RESTRICT a capability; the server keeps its confirm gate.
# requires: pip install customtkinter
import json, os
import customtkinter as ctk

CONFIG_PATH = r"C:\Users\yamen\Jarvis\config.json"   # same folder the server reads


def load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        return {
            "use_deepseek": True,
            "allow_remote_control": False,
            "allow_mouse_control": False,
            "allow_keyboard_control": False,
            "allow_script_execution": True
        }


def save_config(config):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=4, ensure_ascii=False)


config = load_config()

app = ctk.CTk()
app.title("J.A.R.V.I.S - Control Panel")
app.geometry("400x520")


def toggle_setting(key, switch_obj):
    config[key] = bool(switch_obj.get())
    save_config(config)


ctk.CTkLabel(app, text="لوحة صلاحيات جارفيس", font=("Arial", 20, "bold")).pack(pady=15)

switch_deepseek = ctk.CTkSwitch(app, text="استخدام ديب سيك (DeepSeek Engine)",
                                command=lambda: toggle_setting("use_deepseek", switch_deepseek))
if config.get("use_deepseek", True):
    switch_deepseek.select()
switch_deepseek.pack(pady=12, anchor="w", padx=25)

switch_remote = ctk.CTkSwitch(app, text="التحكم عن بعد (Remote Control / Telegram)",
                              command=lambda: toggle_setting("allow_remote_control", switch_remote))
if config.get("allow_remote_control", False):
    switch_remote.select()
switch_remote.pack(pady=12, anchor="w", padx=25)

switch_mouse = ctk.CTkSwitch(app, text="التحكم بالماوس (Mouse Control)",
                             command=lambda: toggle_setting("allow_mouse_control", switch_mouse))
if config.get("allow_mouse_control", False):
    switch_mouse.select()
switch_mouse.pack(pady=12, anchor="w", padx=25)

switch_kb = ctk.CTkSwitch(app, text="التحكم بالكيبورد (Keyboard Control)",
                          command=lambda: toggle_setting("allow_keyboard_control", switch_kb))
if config.get("allow_keyboard_control", False):
    switch_kb.select()
switch_kb.pack(pady=12, anchor="w", padx=25)

switch_scripts = ctk.CTkSwitch(app, text="تنفيذ السكربتات (Execute Scripts)",
                               command=lambda: toggle_setting("allow_script_execution", switch_scripts))
if config.get("allow_script_execution", True):
    switch_scripts.select()
switch_scripts.pack(pady=12, anchor="w", padx=25)

ctk.CTkLabel(app, text="ملاحظة: الأفعال الخطرة تبقى تطلب تأكيدك. المفتاح يطفّي القدرة فقط.",
             font=("Arial", 11), text_color="#9fb2cc", wraplength=350).pack(pady=14, padx=20)

app.mainloop()
