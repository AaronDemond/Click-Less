"""Windows application discovery and non-blocking keyboard observation.

Shortcut search captures keys only while its field has focus in the foreground window.
"""
from __future__ import annotations
import ctypes
from ctypes import wintypes as W
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import threading
import time
from .storage import Application, REFERENCE_PREFIX
from .trainer import Foreground, Trainer, same_executable
from .interception import PracticeInterception
from .usage import UsageMatcher

MODIFIERS = {16:16,160:16,161:16,17:17,162:17,163:17,18:18,164:18,165:18,91:91,92:91}
KEY_NAMES = {8:"Backspace",9:"Tab",13:"Enter",16:"Shift",17:"Ctrl",18:"Alt",19:"Pause",20:"Caps Lock",
             27:"Esc",32:"Space",33:"PgUp",34:"PgDn",35:"End",36:"Home",37:"Left",38:"Up",39:"Right",40:"Down",
             45:"Insert",46:"Delete",91:"Win",106:"Num *",107:"Num +",109:"Num -",110:"Num .",111:"Num /",
             186:";",187:"=",188:",",189:"-",190:".",191:"/",192:"`",219:"[",220:"\\",221:"]",222:"'"}
KEY_NAMES.update({v:chr(v) for v in range(48,91) if v <=57 or v>=65})
KEY_NAMES.update({v:f"F{v-111}" for v in range(112,136)})
KEY_NAMES.update({v:f"Num {v-96}" for v in range(96,106)})
KEY_NAMES.update({44:"Print Screen", 93:"Menu", 144:"Num Lock", 145:"Scroll Lock",
                  166:"Browser Back", 167:"Browser Forward", 173:"Volume Mute",
                  174:"Volume Down", 175:"Volume Up", 176:"Next Track",
                  177:"Previous Track", 178:"Media Stop", 179:"Play/Pause"})


def key_labels(keys):
    if keys and keys[0] == REFERENCE_PREFIX:
        return ["".join(map(chr, keys[1:])) or "Unspecified"]
    if keys and keys[0] == -1:
        return [chr(k) for k in keys[1:]]
    order = {17:0,18:1,16:2,91:3}
    return [KEY_NAMES.get(k, f"Key {k}") for k in sorted(keys,key=lambda k:order.get(k,100+k))]


def app_from_path(path, name=None, icon_path=None):
    path = os.path.normpath(os.path.expandvars(path.strip('" ')))
    digest = hashlib.sha256(os.path.normcase(path).encode()).hexdigest()[:24]
    return Application(digest, name or Path(path).stem, path, icon_path or path)


def _version_data(path):
    """Read the fixed file version, without loading or launching the executable."""
    if os.name != "nt" or not path or not os.path.isabs(path):
        return ""
    api = ctypes.windll.version
    size = api.GetFileVersionInfoSizeW(path, None)
    if not 0 < size <= 4 * 1024 * 1024:
        return ""
    data = ctypes.create_string_buffer(size)
    return data if api.GetFileVersionInfoW(path, 0, size, data) else None


def executable_version(path):
    data = _version_data(path)
    block = ctypes.POINTER(W.DWORD)()
    length = W.UINT()
    if (data and ctypes.windll.version.VerQueryValueW(data, "\\", ctypes.byref(block), ctypes.byref(length))
            and length.value >= 16 and block[0] == 0xFEEF04BD):
        return ".".join(str(n) for v in block[2:4] for n in (v >> 16, v & 65535))
    return ""


def product_version(app):
    """Identify packages by family, other programs by publisher/product or versioned path."""
    path = Path(app.executable)
    exe = path.name.casefold()
    installed = path.is_file()
    def rank(version):
        parts = tuple(int(v) for v in version.split(".")) if version else ()
        return installed, parts, app.id

    for directory in path.parents:
        package = re.fullmatch(r"(.+)_(\d+\.\d+\.\d+\.\d+)_[^_]+_[^_]*_([^_]+)",directory.name)
        if package and directory.parent.name.casefold() == "windowsapps":
            family, version, publisher = package.groups()
            return (exe, family.casefold(), publisher.casefold()), rank(version)

    version = executable_version(app.executable)
    folder = re.search(r"(?:^|[\\/ _-])(?:app-|v)?(\d+(?:\.\d+){1,4})(?=[\\/]|$)",
                       str(path.parent), re.I)
    if folder:
        root = str(path.parent).casefold()
        root = root[:folder.start(1)]+"*"+root[folder.end(1):]
        return (exe, root), rank(version or folder[1])
    data = _version_data(app.executable) if installed else None
    if data:
        query = ctypes.windll.version.VerQueryValueW
        lang = ctypes.POINTER(W.WORD)()
        length = W.UINT()
        if query(data,r"\VarFileInfo\Translation",ctypes.byref(lang),ctypes.byref(length)) and length.value >= 4:
            info = []
            for field in ("CompanyName","ProductName"):
                key = f"\\StringFileInfo\\{lang[0]:04x}{lang[1]:04x}\\{field}"
                value = ctypes.c_wchar_p()
                if query(data,key,ctypes.byref(value),ctypes.byref(length)) and value.value:
                    info.append(value.value.strip().casefold())
            if len(info)==2 and all(info):
                return (exe, *info), rank(version)
    return (exe, os.path.normcase(app.executable)), rank(version)


def discover_applications():
    """Read runnable App Paths, uninstall entries and Start Menu shortcuts."""
    if os.name != "nt":
        return []
    import winreg
    found = {}
    def add(path, name=None, icon=None):
        if path and Path(path).suffix.lower() == ".exe" and Path(path).is_file():
            if any(s in Path(path).stem.lower() for s in ("unins", "uninstall", "crash", "update", "setup", "redist", "webview", "packagemanagerserver")):
                return
            if name and name.casefold() in {"help", "readme", "release notes"}:
                return
            if "\\installer\\" in path.casefold() or "\\package cache\\" in path.casefold():
                return
            friendly = {"wt":"Windows Terminal", "pwsh":"PowerShell", "ms-teams":"Microsoft Teams",
                        "mspaint":"Paint", "olk":"Outlook", "snippingtool":"Snipping Tool",
                        "store":"Microsoft Store", "gvim":"Vim", "iexplore":"Internet Explorer"}
            name = friendly.get((name or Path(path).stem).casefold(),name)
            if Path(path).name.casefold()=="wt.exe" and Path(path).with_name("WindowsTerminal.exe").exists():
                path=str(Path(path).with_name("WindowsTerminal.exe"))
            app = app_from_path(path,name,icon)
            found[app.id] = app
    for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
            for base in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths",
                         r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"):
                try:
                    with winreg.OpenKey(hive,base,0,winreg.KEY_READ|view) as root:
                        for i in range(winreg.QueryInfoKey(root)[0]):
                            try:
                                with winreg.OpenKey(root,winreg.EnumKey(root,i)) as entry:
                                    if "App Paths" in base:
                                        path = winreg.QueryValue(entry,None).strip('"')
                                        add(path)
                                    else:
                                        name = winreg.QueryValueEx(entry,"DisplayName")[0]
                                        path = winreg.QueryValueEx(entry,"DisplayIcon")[0].split(",")[0].strip('"')
                                        add(path,name)
                            except (OSError,ValueError):
                                continue
                except OSError:
                    continue
    script = r'''
        $OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new()
        $shell = New-Object -ComObject WScript.Shell
        $roots = @([Environment]::GetFolderPath('CommonStartMenu'), [Environment]::GetFolderPath('StartMenu'))
        $result = foreach ($root in $roots) {
          Get-ChildItem -LiteralPath $root -Filter *.lnk -Recurse -ErrorAction SilentlyContinue | ForEach-Object {
            $link = $shell.CreateShortcut($_.FullName)
            if ($link.TargetPath -like '*.exe') {
              [pscustomobject]@{name=$_.BaseName; path=$link.TargetPath; icon=$_.FullName}
            }
          }
        }
        ConvertTo-Json -InputObject @($result) -Compress
    '''
    try:
        result = subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",script],
            capture_output=True,text=True,encoding="utf-8-sig",timeout=25,creationflags=subprocess.CREATE_NO_WINDOW)
        for entry in json.loads(result.stdout or "[]"):
            add(entry['path'],entry['name'],entry['icon'])
    except (OSError,ValueError,subprocess.TimeoutExpired):
        pass
    # These are shipped with Windows but often absent from Start Menu/App Paths.
    for name,relative in (("Notepad","notepad.exe"),("Windows Explorer","explorer.exe"),
                           ("Command Prompt",r"System32\cmd.exe"),("Windows PowerShell",r"System32\WindowsPowerShell\v1.0\powershell.exe")):
        path = str(Path(os.environ.get("WINDIR",r"C:\Windows")) / relative)
        app = app_from_path(path,name)
        if app.id not in found:
            add(path,name)
    return sorted(found.values(),key=lambda a:a.name.casefold())


class SoloModifier:
    """A modifier is a tap only if no other key overlapped its press."""
    def __init__(self):
        self.candidate = None

    def press(self, vk, down):
        if vk not in down:
            self.candidate = vk if not down and vk in MODIFIERS else None

    def release(self, vk):
        if self.candidate == vk:
            self.candidate = None
            return (MODIFIERS[vk],)
        return None


def individual_key(vk, mods, char):
    if char and not char.isspace() and not (mods - {16}) and not 96 <= vk <= 111:
        return (-1, ord(char))
    return () if mods else (vk,)


class WindowsObserver:
    def __init__(self, on_chord, on_error):
        self.on_chord = on_chord
        self.on_error = on_error
        self.targets = frozenset()
        self.usage = UsageMatcher([], {})
        self.on_usage = None
        self.training = False
        self.recording = False
        self.skip_prompt = None
        self.on_find = None
        self.search_capture = None
        self.individual_recording = False
        self.sequence_listening = False
        self.interception = PracticeInterception()
        self.thread = None
        self.thread_id = 0
        self.ready = threading.Event()
        self.stopping = threading.Event()
        if os.name != "nt":
            return
        self.user = ctypes.WinDLL("user32",use_last_error=True)
        self.kernel = ctypes.WinDLL("kernel32",use_last_error=True)
        self.user.GetForegroundWindow.restype = W.HWND
        self.user.GetWindowThreadProcessId.argtypes = [W.HWND,ctypes.POINTER(W.DWORD)]
        self.kernel.OpenProcess.argtypes = [W.DWORD,W.BOOL,W.DWORD]
        self.kernel.OpenProcess.restype = W.HANDLE
        self.kernel.CloseHandle.argtypes = [W.HANDLE]
        self.kernel.QueryFullProcessImageNameW.argtypes = [W.HANDLE,W.DWORD,W.LPWSTR,ctypes.POINTER(W.DWORD)]
        self.kernel.GetTickCount64.restype = ctypes.c_ulonglong
        self.user.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self.user.GetAsyncKeyState.restype = ctypes.c_short
        self.user.GetKeyState.argtypes = [ctypes.c_int]
        self.user.GetKeyState.restype = ctypes.c_short
        self.user.GetKeyboardLayout.argtypes = [W.DWORD]
        self.user.GetKeyboardLayout.restype = W.HANDLE
        self.user.ToUnicodeEx.argtypes = [W.UINT, W.UINT, ctypes.POINTER(ctypes.c_ubyte),
                                         W.LPWSTR, ctypes.c_int, W.UINT, W.HANDLE]
        self.user.ToUnicodeEx.restype = ctypes.c_int
        self.user.PostThreadMessageW.argtypes = [W.DWORD,W.UINT,W.WPARAM,W.LPARAM]

    def foreground(self):
        if os.name != "nt":
            return None
        return self.window_process(self.user.GetForegroundWindow())

    def window_process(self, hwnd):
        if not hwnd:
            return None
        pid = W.DWORD()
        self.user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
        handle = self.kernel.OpenProcess(0x1000,False,pid.value)
        if not handle:
            return None
        try:
            size = W.DWORD(32768)
            name = ctypes.create_unicode_buffer(size.value)
            if not self.kernel.QueryFullProcessImageNameW(handle,0,name,ctypes.byref(size)):
                return None
            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [('cbSize',W.UINT),('dwTime',W.DWORD)]
            info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO),0)
            self.user.GetLastInputInfo(ctypes.byref(info))
            idle = ((self.kernel.GetTickCount64() & 0xffffffff) - info.dwTime) & 0xffffffff
            return Foreground(name.value,pid.value,idle/1000)
        finally:
            self.kernel.CloseHandle(handle)

    def typed_character(self, vk, scan_code, mods):
        # Translate with the foreground application's keyboard layout without
        # changing its dead-key state. Ctrl/Alt combinations aren't text unless
        # the right Alt key (AltGr) is held.
        altgr = bool(self.user.GetAsyncKeyState(165) & 0x8000)
        if 91 in mods or ((17 in mods or 18 in mods) and not altgr):
            return ""
        state = (ctypes.c_ubyte * 256)()
        for key in (16,17,18,160,161,162,163,164,165):
            if self.user.GetAsyncKeyState(key) & 0x8000:
                state[key] = 0x80
        state[0x14] = self.user.GetKeyState(0x14) & 1
        state[vk] = 0x80
        hwnd = self.user.GetForegroundWindow()
        tid = self.user.GetWindowThreadProcessId(hwnd, None)
        layout = self.user.GetKeyboardLayout(tid)
        buffer = ctypes.create_unicode_buffer(8)
        length = self.user.ToUnicodeEx(vk, scan_code, state, buffer, len(buffer), 4, layout)
        text = buffer.value if length > 0 else ""
        return text if len(text) == 1 and text.isprintable() else ""

    def foreground_layout(self):
        if os.name != "nt":
            return 0
        thread = self.user.GetWindowThreadProcessId(self.user.GetForegroundWindow(), None)
        return (self.user.GetKeyboardLayout(thread) or 0) & 0xffff

    def configure(self, shortcuts, applications):
        self.usage = UsageMatcher(shortcuts, applications)
        self.targets = frozenset(frozenset(s.keys) for s in shortcuts if Trainer.practice_candidate(s))

    def observe_usage(self, keys, foreground, blocked, read_char):
        if blocked or self.training or self.recording:
            self.usage.reset()
            return
        for sid in self.usage.match(keys, foreground, read_char):
            if self.on_usage:
                self.on_usage(sid)

    def start(self):
        if os.name != "nt":
            self.on_error("Foreground monitoring is supported on Windows only.")
            return
        self.thread = threading.Thread(target=self._listen,name="shortcut-observer",daemon=True)
        self.thread.start()

    def _listen(self):
        LRESULT = ctypes.c_ssize_t
        HOOKPROC = ctypes.WINFUNCTYPE(LRESULT,ctypes.c_int,W.WPARAM,W.LPARAM)
        class KBD(ctypes.Structure):
            _fields_ = [('vkCode',W.DWORD),('scanCode',W.DWORD),('flags',W.DWORD),
                        ('time',W.DWORD),('dwExtraInfo',ctypes.c_size_t)]
        self.user.SetWindowsHookExW.argtypes = [ctypes.c_int,HOOKPROC,W.HINSTANCE,W.DWORD]
        self.user.SetWindowsHookExW.restype = W.HANDLE
        self.user.CallNextHookEx.argtypes = [W.HANDLE,ctypes.c_int,W.WPARAM,W.LPARAM]
        self.user.CallNextHookEx.restype = LRESULT
        self.user.UnhookWindowsHookEx.argtypes = [W.HANDLE]
        self.kernel.GetModuleHandleW.argtypes = [W.LPCWSTR]
        self.kernel.GetModuleHandleW.restype = W.HMODULE
        down = set()
        suppressed = set()
        solo = SoloModifier()
        @HOOKPROC
        def callback(code,message,address):
            if code >= 0:
                event = ctypes.cast(address,ctypes.POINTER(KBD)).contents
                vk = event.vkCode
                if not event.flags & 0x10:  # Ignore injected keystrokes.
                    if message in (0x100,0x104):
                        repeat = vk in down
                        solo.press(vk, down)
                        down.add(vk)
                        if repeat and vk in suppressed:
                            return 1
                        if not repeat and vk not in MODIFIERS:
                            mods = {base for physical,base in MODIFIERS.items()
                                    if self.user.GetAsyncKeyState(physical) & 0x8000}
                            keys = frozenset(mods | {vk})
                            if self.on_find and keys == {16,17,18,83}:
                                self.usage.reset()
                                if finder_registered:
                                    return self.user.CallNextHookEx(None,code,message,address)
                                suppressed.add(vk)
                                hwnd = self.user.GetForegroundWindow()
                                self.on_find(self.window_process(hwnd), hwnd)
                                return 1
                            search = self.search_capture
                            if search and self.user.GetForegroundWindow() == search[0]:
                                self.usage.reset()
                                char = self.typed_character(vk,event.scanCode,mods)
                                search[1](tuple(sorted(keys)),char)
                                suppressed.add(vk)
                                return 1
                            observed=time.monotonic()
                            foreground=self.foreground()
                            prompt = self.skip_prompt
                            if (vk == 27 and not mods and prompt and not self.recording
                                    and prompt.shortcut.keys != (27,) and foreground
                                    and prompt.started <= observed < prompt.deadline
                                    and same_executable(prompt.executable, foreground.executable)):
                                suppressed.add(vk)
                                self.on_chord((27,), foreground, observed)
                                return 1
                            single = self.recording and self.individual_recording
                            char=(self.typed_character(vk,event.scanCode,mods)
                                  if single or self.sequence_listening or self.interception.needs_characters(observed) else "")
                            blocked=(not self.recording and self.interception.intercept(keys,char,foreground,observed))
                            self.observe_usage(keys, foreground, blocked,
                                               lambda: char or self.typed_character(vk,event.scanCode,mods))
                            if self.recording:
                                if foreground and foreground.pid == os.getpid():
                                    captured = individual_key(vk, mods, char) if single else tuple(sorted(keys))
                                    self.on_chord(captured,foreground,observed)
                                    blocked = True
                            elif self.sequence_listening:
                                # Negative sentinel encodes a translated character; an
                                # invalid key resets the pending sequence.
                                self.on_chord((-2-ord(char),) if char else (-2,),self.foreground(),time.monotonic())
                            elif keys in self.targets:
                                self.on_chord(tuple(sorted(keys)),foreground,observed)
                            if blocked:
                                suppressed.add(vk)
                                return 1
                    elif message in (0x101,0x105):
                        down.discard(vk)
                        key = solo.release(vk)
                        search = self.search_capture
                        if key and search and self.user.GetForegroundWindow() == search[0]:
                            search[1](key,"")
                        elif key:
                            foreground = self.foreground()
                            observed = time.monotonic()
                            blocked = not self.recording and self.interception.intercept(key,"",foreground,observed)
                            self.observe_usage(key, foreground, blocked, lambda: "")
                            if (self.recording and self.individual_recording) or (
                                    not self.recording and not self.sequence_listening
                                    and frozenset(key) in self.targets):
                                self.on_chord(key, foreground, observed)
                        if vk in suppressed:
                            suppressed.discard(vk)
                            return 1
            return self.user.CallNextHookEx(None,code,message,address)
        self.thread_id = self.kernel.GetCurrentThreadId()
        msg = W.MSG()
        self.user.PeekMessageW(ctypes.byref(msg),None,0,0,0)  # Create message queue for shutdown.
        hook = self.user.SetWindowsHookExW(13,callback,self.kernel.GetModuleHandleW(None),0)
        # A Windows hotkey gives the receiving process permission to take foreground.
        # Keep the hook fallback if another program has reserved the chord.
        finder_registered = hook and self.on_find and self.user.RegisterHotKey(
            None, 1, 0x4000 | 0x0007, ord("S"))  # NOREPEAT | SHIFT | CONTROL | ALT
        self.ready.set()
        if not hook:
            self.on_error(f"Keyboard listener could not start (Windows error {ctypes.get_last_error()}).")
            return
        try:
            while not self.stopping.is_set() and self.user.GetMessageW(ctypes.byref(msg),None,0,0) > 0:
                if finder_registered and msg.message == 0x0312 and msg.wParam == 1:  # WM_HOTKEY
                    hwnd = self.user.GetForegroundWindow()
                    self.on_find(self.window_process(hwnd), hwnd)
                    continue
                self.user.TranslateMessage(ctypes.byref(msg))
                self.user.DispatchMessageW(ctypes.byref(msg))
        finally:
            if finder_registered:
                self.user.UnregisterHotKey(None, 1)
            self.user.UnhookWindowsHookEx(hook)

    def stop(self):
        self.stopping.set()
        if self.thread:
            self.ready.wait(1)
            if self.thread_id:
                self.user.PostThreadMessageW(self.thread_id,0x12,0,0)
            self.thread.join(timeout=2)
