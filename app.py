"""
鲁公公众号管理工具 - 后端服务
FastAPI 应用，提供 RESTful API
"""
import json
import logging
import os
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

# ── 日志配置 ───────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(name)s: %(message)s")

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

# ── 路径常量 ───────────────────────────────────────────────
# PyInstaller 打包后 sys._MEIPASS 指向临时解压目录（含 static 等捆绑资源）
# 未打包时 fallback 到脚本所在目录
if getattr(sys, 'frozen', False):
    BUNDLE_DIR = Path(sys._MEIPASS)          # 捆绑资源目录
    BASE_DIR = Path(sys.executable).resolve().parent  # exe 所在目录（可写）
else:
    BUNDLE_DIR = Path(__file__).resolve().parent
    BASE_DIR = BUNDLE_DIR

CONFIG_PATH = BASE_DIR / "config.json"
STATE_PATH = BASE_DIR / "state.json"
STATIC_DIR = BUNDLE_DIR / "static"

# ── 配置与状态加载 ─────────────────────────────────────────
def load_config() -> dict:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"port": 8080}

def load_state() -> dict:
    if STATE_PATH.exists():
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"root_path": "", "new_manuscripts": []}

def save_state(state: dict):
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

config = load_config()
state = load_state()

# ── 非法字符校验 ───────────────────────────────────────────
ILLEGAL_CHARS = set('\\/:*?"<>|')

def validate_folder_name(name: str) -> str:
    """校验并清理文件夹名"""
    name = name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="稿件名称不能为空")
    if any(c in ILLEGAL_CHARS for c in name):
        raise HTTPException(status_code=400, detail=f"稿件名称包含非法字符: {''.join(ILLEGAL_CHARS)}")
    return name

def get_root() -> Path:
    """获取当前根目录，未设置则报错"""
    root_path = state.get("root_path", "")
    if not root_path or not Path(root_path).is_dir():
        raise HTTPException(status_code=400, detail="请先选择有效的根目录")
    return Path(root_path)

# ── 稿件扫描与 JSON 管理 ───────────────────────────────────
def scan_manuscripts(root: Path, auto_create: bool = True):
    """扫描根目录下所有一级子文件夹，返回稿件列表"""
    manuscripts = []
    newly_created = []

    if not root.is_dir():
        return manuscripts, newly_created

    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue

        json_path = entry / "manuscript.json"
        if json_path.exists():
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, IOError):
                data = {}
        elif auto_create:
            # 自动创建 manuscript.json
            created_time = datetime.fromtimestamp(entry.stat().st_ctime)
            data = {
                "created_date": created_time.strftime("%Y-%m-%d"),
                "main_status": "",
                "tags": ["review"],
                "notes": "",
                "planned_publish_date": "",
            }
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            newly_created.append(entry.name)
        else:
            continue

        # 规范化数据
        manuscript = {
            "name": entry.name,
            "created_date": data.get("created_date", ""),
            "main_status": data.get("main_status", ""),
            "tags": data.get("tags", []),
            "notes": data.get("notes", ""),
            "planned_publish_date": data.get("planned_publish_date", ""),
        }
        # 确保 tags 是列表
        if not isinstance(manuscript["tags"], list):
            manuscript["tags"] = []
        # 确保 main_status 合法（允许空字符串表示"处理中"）
        if manuscript["main_status"] not in ("", "draft", "published", "discarded"):
            manuscript["main_status"] = ""
        # 主状态与操作标签互斥
        if manuscript["main_status"] in ("draft", "published", "discarded"):
            manuscript["tags"] = []
        elif manuscript["tags"]:
            manuscript["main_status"] = ""

        # 判断是否为"新"稿件
        manuscript["is_new"] = entry.name in state.get("new_manuscripts", [])

        # 文件列表（排除 manuscript.json）
        file_list = []
        for f in sorted(entry.iterdir()):
            if f.is_file() and f.name != "manuscript.json":
                file_list.append(f.name)
        manuscript["files"] = file_list

        manuscripts.append(manuscript)

    return manuscripts, newly_created


def save_manuscript(root: Path, name: str, data: dict):
    """保存稿件元数据"""
    json_path = root / name / "manuscript.json"
    if not json_path.parent.is_dir():
        raise HTTPException(status_code=404, detail="稿件文件夹不存在")

    # 先读取现有数据，再合并更新
    existing = {}
    if json_path.exists():
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except (json.JSONDecodeError, IOError):
            pass

    # 合并：新数据覆盖已有数据
    existing.update({k: v for k, v in data.items() if v is not None})

    # 规范化 main_status（允许空字符串表示"处理中"）
    main_status = existing.get("main_status", "")
    if main_status not in ("", "draft", "published", "discarded"):
        main_status = ""
    existing["main_status"] = main_status

    # 规范化 tags
    tags = existing.get("tags", [])
    if not isinstance(tags, list):
        tags = []
    valid_tags = {"review", "image_editing", "layout"}
    tags = [t for t in tags if t in valid_tags]

    # 主状态与操作标签互斥：有主状态则清空标签，有标签则清空主状态
    if main_status in ("draft", "published", "discarded"):
        tags = []
    elif tags:
        main_status = ""
        existing["main_status"] = ""

    existing["tags"] = tags

    existing["notes"] = existing.get("notes", "")

    # planned_publish_date 仅在"待发"状态下保留
    if existing.get("main_status") in ("published", "discarded"):
        existing["planned_publish_date"] = ""
    else:
        existing["planned_publish_date"] = existing.get("planned_publish_date", "")

    logging.getLogger("save_manuscript").info(
        "Saving %s: main_status=%s tags=%s", name, existing["main_status"], existing["tags"]
    )

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)

    # 保存后移除"新"标记
    new_list = state.get("new_manuscripts", [])
    if name in new_list:
        new_list.remove(name)
        state["new_manuscripts"] = new_list
        save_state(state)


def get_manuscript_detail(root: Path, name: str):
    """获取单个稿件详情"""
    folder = root / name
    if not folder.is_dir():
        raise HTTPException(status_code=404, detail="稿件不存在")

    json_path = folder / "manuscript.json"
    if json_path.exists():
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}

    manuscript = {
        "name": name,
        "created_date": data.get("created_date", ""),
        "main_status": data.get("main_status", ""),
        "tags": data.get("tags", []),
        "notes": data.get("notes", ""),
        "planned_publish_date": data.get("planned_publish_date", ""),
    }
    if not isinstance(manuscript["tags"], list):
        manuscript["tags"] = []
    if manuscript["main_status"] not in ("", "draft", "published", "discarded"):
        manuscript["main_status"] = ""
    # 主状态与操作标签互斥
    if manuscript["main_status"] in ("draft", "published", "discarded"):
        manuscript["tags"] = []
    elif manuscript["tags"]:
        manuscript["main_status"] = ""

    manuscript["is_new"] = name in state.get("new_manuscripts", [])

    # 文件列表
    file_list = []
    for f in sorted(folder.iterdir()):
        if f.is_file() and f.name != "manuscript.json":
            file_list.append(f.name)
    manuscript["files"] = file_list

    # 查看详情时移除"新"标记
    new_list = state.get("new_manuscripts", [])
    if name in new_list:
        new_list.remove(name)
        state["new_manuscripts"] = new_list
        save_state(state)
        manuscript["is_new"] = False

    return manuscript


def open_folder_in_system(path: Path):
    """跨平台打开文件夹"""
    system = platform.system()
    try:
        if system == "Windows":
            os.startfile(str(path))
        elif system == "Darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except Exception:
        return False


# ── FastAPI 应用 ───────────────────────────────────────────
app = FastAPI(title="鲁公公众号管理工具", version="1.0.0")


# ── Pydantic 模型 ──────────────────────────────────────────
class SelectRootRequest(BaseModel):
    path: str

class CreateManuscriptRequest(BaseModel):
    name: str

class UpdateManuscriptRequest(BaseModel):
    created_date: Optional[str] = None
    main_status: Optional[str] = None
    tags: Optional[list] = None
    notes: Optional[str] = None
    planned_publish_date: Optional[str] = None

class RenameRequest(BaseModel):
    new_name: str


# ── API 路由 ───────────────────────────────────────────────

@app.post("/api/select-root")
def api_select_root(req: SelectRootRequest):
    """选择/切换根目录并扫描稿件"""
    root_path = req.path.strip()
    if not root_path:
        raise HTTPException(status_code=400, detail="根目录路径不能为空")

    root = Path(root_path)
    if not root.is_dir():
        raise HTTPException(status_code=400, detail="指定的目录不存在或不是文件夹")

    # 更新状态
    state["root_path"] = str(root.resolve())
    state["new_manuscripts"] = state.get("new_manuscripts", [])
    save_state(state)

    # 扫描
    manuscripts, newly_created = scan_manuscripts(root, auto_create=True)

    # 记录新创建的稿件
    for name in newly_created:
        if name not in state["new_manuscripts"]:
            state["new_manuscripts"].append(name)
    save_state(state)

    # 刷新 is_new 标记
    for m in manuscripts:
        m["is_new"] = m["name"] in state["new_manuscripts"]

    return {
        "root_path": str(root.resolve()),
        "manuscripts": manuscripts,
        "newly_created": newly_created,
        "total": len(manuscripts),
    }


@app.get("/api/manuscripts")
def api_get_manuscripts(
    keyword: Optional[str] = Query(None),
    status: Optional[str] = Query(None),       # 逗号分隔多选
    tag: Optional[str] = Query(None),           # 逗号分隔多选
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    sort_by: Optional[str] = Query("name"),
    sort_order: Optional[str] = Query("asc"),
):
    """获取稿件列表（支持搜索、过滤、排序）"""
    root = get_root()
    manuscripts, _ = scan_manuscripts(root, auto_create=False)

    # 关键词搜索
    if keyword:
        kw = keyword.lower()
        manuscripts = [
            m for m in manuscripts
            if kw in m["name"].lower() or kw in m["notes"].lower()
        ]

    # 主状态过滤
    if status:
        status_list = [s.strip() for s in status.split(",") if s.strip()]
        if status_list:
            manuscripts = [m for m in manuscripts if m["main_status"] in status_list]

    # 操作标签过滤
    if tag:
        tag_list = [t.strip() for t in tag.split(",") if t.strip()]
        if tag_list:
            manuscripts = [m for m in manuscripts if any(t in m["tags"] for t in tag_list)]

    # 日期区间过滤
    if date_from:
        manuscripts = [m for m in manuscripts if m["created_date"] >= date_from]
    if date_to:
        manuscripts = [m for m in manuscripts if m["created_date"] <= date_to]

    # 排序
    if sort_by == "name":
        manuscripts.sort(key=lambda m: m["name"], reverse=(sort_order == "desc"))
    elif sort_by == "date":
        manuscripts.sort(key=lambda m: m["created_date"], reverse=(sort_order == "desc"))

    return {
        "manuscripts": manuscripts,
        "total": len(manuscripts),
    }


@app.post("/api/create-manuscript")
def api_create_manuscript(req: CreateManuscriptRequest):
    """新建稿件"""
    name = validate_folder_name(req.name)
    root = get_root()

    new_folder = root / name
    if new_folder.exists():
        raise HTTPException(status_code=400, detail="该稿件名称已存在")

    # 创建文件夹
    new_folder.mkdir(parents=True, exist_ok=False)

    # 创建 manuscript.json
    data = {
        "created_date": datetime.now().strftime("%Y-%m-%d"),
        "main_status": "",
        "tags": ["review"],
        "notes": "",
        "planned_publish_date": "",
    }
    with open(new_folder / "manuscript.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    return {
        "success": True,
        "name": name,
        "manuscript": {
            "name": name,
            "created_date": data["created_date"],
            "main_status": data["main_status"],
            "tags": data["tags"],
            "notes": data["notes"],
            "planned_publish_date": data["planned_publish_date"],
            "is_new": False,
            "files": [],
        },
    }


@app.get("/api/manuscript/{name:path}")
def api_get_manuscript(name: str):
    """获取单个稿件详情"""
    root = get_root()
    return get_manuscript_detail(root, name)


@app.put("/api/manuscript/{name:path}")
def api_update_manuscript(name: str, req: UpdateManuscriptRequest):
    """更新稿件元数据"""
    root = get_root()
    folder = root / name
    if not folder.is_dir():
        raise HTTPException(status_code=404, detail="稿件不存在")

    data = {}
    if req.created_date is not None:
        data["created_date"] = req.created_date
    if req.main_status is not None:
        data["main_status"] = req.main_status
    if req.tags is not None:
        data["tags"] = req.tags
    if req.notes is not None:
        data["notes"] = req.notes
    if req.planned_publish_date is not None:
        data["planned_publish_date"] = req.planned_publish_date

    save_manuscript(root, name, data)

    # 返回更新后的详情
    return get_manuscript_detail(root, name)


@app.put("/api/rename-manuscript/{name:path}")
def api_rename_manuscript(name: str, req: RenameRequest):
    """重命名稿件"""
    new_name = validate_folder_name(req.new_name)
    root = get_root()

    old_folder = root / name
    new_folder = root / new_name

    if not old_folder.is_dir():
        raise HTTPException(status_code=404, detail="原稿件不存在")
    if new_folder.exists():
        raise HTTPException(status_code=400, detail="新名称已存在，请换一个名称")

    try:
        old_folder.rename(new_folder)
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"重命名失败: {e}")

    # 更新 new_manuscripts 中的名称
    new_list = state.get("new_manuscripts", [])
    if name in new_list:
        new_list.remove(name)
        new_list.append(new_name)
        state["new_manuscripts"] = new_list
        save_state(state)

    return {"success": True, "old_name": name, "new_name": new_name}


@app.get("/api/open-folder/{name:path}")
def api_open_folder(name: str):
    """打开稿件文件夹"""
    root = get_root()
    folder = root / name
    logging.info("[open-folder] root=%s name=%s folder=%s exists=%s is_dir=%s", root, name, folder, folder.exists(), folder.is_dir())
    if not folder.is_dir():
        raise HTTPException(status_code=404, detail=f"稿件不存在 (查找路径: {folder})")

    success = open_folder_in_system(folder)
    if not success:
        raise HTTPException(status_code=500, detail="无法打开文件夹，请手动打开")

    return {"success": True, "path": str(folder)}


@app.get("/api/state")
def api_get_state():
    """获取当前状态（根目录等）"""
    return {
        "root_path": state.get("root_path", ""),
        "has_root": bool(state.get("root_path", "") and Path(state["root_path"]).is_dir()),
    }


# ── 系统目录选择器 ─────────────────────────────────────────
def _pick_directory_windows() -> str:
    """Windows: 使用 tkinter 打开目录选择对话框"""
    import logging
    import traceback
    logger = logging.getLogger("directory_picker")

    # ── 方案 A: tkinter（优先，简单可靠）──
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        folder_path = filedialog.askdirectory(title="选择稿件根目录")
        root.destroy()
        if folder_path:
            logger.info("tkinter success: %s", folder_path)
            return str(Path(folder_path).resolve())
        logger.info("tkinter: user cancelled")
        return ""
    except Exception:
        logger.warning("tkinter failed: %s", traceback.format_exc())

    # ── 方案 B: ctypes Shell API 回退 ──
    try:
        import ctypes
        from ctypes import wintypes, Structure, byref, create_unicode_buffer

        ctypes.windll.ole32.CoInitialize(None)

        BIF_RETURNONLYFSDIRS = 0x0001
        BIF_NEWDIALOGSTYLE = 0x0040
        BIF_EDITBOX = 0x0010
        BIF_USENEWUI = BIF_NEWDIALOGSTYLE | BIF_EDITBOX

        class BROWSEINFO(Structure):
            _fields_ = [
                ("hwndOwner", wintypes.HWND),
                ("pidlRoot", wintypes.LPCVOID),
                ("pszDisplayName", wintypes.LPWSTR),
                ("lpszTitle", wintypes.LPCWSTR),
                ("ulFlags", wintypes.UINT),
                ("lpfn", wintypes.LPCVOID),
                ("lParam", wintypes.LPARAM),
                ("iImage", ctypes.c_int),
            ]

        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        shell32.SHBrowseForFolderW.argtypes = [ctypes.c_void_p]
        shell32.SHBrowseForFolderW.restype = ctypes.c_void_p
        shell32.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        shell32.SHGetPathFromIDListW.restype = wintypes.BOOL

        display_name = create_unicode_buffer(260)
        bi = BROWSEINFO()
        bi.hwndOwner = 0
        bi.pszDisplayName = ctypes.cast(display_name, wintypes.LPWSTR)
        bi.lpszTitle = "选择稿件根目录"
        bi.ulFlags = BIF_RETURNONLYFSDIRS | BIF_USENEWUI

        pidl = shell32.SHBrowseForFolderW(byref(bi))
        if pidl:
            path_buf = create_unicode_buffer(260)
            if shell32.SHGetPathFromIDListW(pidl, path_buf):
                p = path_buf.value
                if p:
                    logger.info("ctypes fallback success: %s", p)
                    ole32.CoTaskMemFree(pidl)
                    return str(Path(p).resolve())
            ole32.CoTaskMemFree(pidl)
        logger.info("ctypes fallback: user cancelled or failed")
    except Exception:
        logger.warning("ctypes fallback also failed: %s", traceback.format_exc())

    return ""


def _pick_directory_macos() -> str:
    """macOS: 优先使用 tkinter，回退到 osascript"""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        folder_path = filedialog.askdirectory(title="选择稿件根目录")
        root.destroy()
        if folder_path:
            return str(Path(folder_path).resolve())
    except Exception:
        pass

    try:
        result = subprocess.run(
            ["osascript", "-e",
             'set theFolder to choose folder with prompt "选择稿件根目录"\nreturn POSIX path of theFolder'],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode == 0:
            path = result.stdout.strip()
            if path:
                return str(Path(path).resolve())
    except Exception:
        pass
    return ""


def _pick_directory_linux() -> str:
    """Linux: 优先使用 tkinter，回退到 zenity"""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        folder_path = filedialog.askdirectory(title="选择稿件根目录")
        root.destroy()
        if folder_path:
            return str(Path(folder_path).resolve())
    except Exception:
        pass

    try:
        result = subprocess.run(
            ["zenity", "--file-selection", "--directory", "--title=选择稿件根目录"],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode == 0:
            path = result.stdout.strip()
            if path:
                return str(Path(path).resolve())
    except Exception:
        pass
    return ""


@app.get("/api/pick-directory")
def api_pick_directory():
    """调起系统原生目录选择对话框，返回所选路径"""
    system = platform.system()
    path = ""
    error_msg = ""
    try:
        if system == "Windows":
            path = _pick_directory_windows()
        elif system == "Darwin":
            path = _pick_directory_macos()
        else:
            path = _pick_directory_linux()
    except Exception as e:
        error_msg = str(e)

    if path:
        return {"path": path}
    # 返回空路径时附带提示信息，前端可以据此给出更友好的引导
    return {"path": "", "detail": "未能调起系统目录选择器，请尝试在输入框中手动输入路径", "error": error_msg}


# ── 静态文件服务 ───────────────────────────────────────────
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def serve_frontend():
    """提供前端页面"""
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


# ── 启动入口 ───────────────────────────────────────────────
def is_port_available(port: int) -> bool:
    import socket
    # Windows 允许不同 IP 分别绑定同一端口（如 127.0.0.1:8080 和 0.0.0.0:8080），
    # 因此必须同时检测 localhost 和 0.0.0.0，否则用户访问 localhost 时可能落到其他进程。
    for host in ("127.0.0.1", "0.0.0.0"):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
            except OSError:
                return False
    return True


def find_available_port(start_port: int, max_attempts: int = 100) -> int:
    for offset in range(max_attempts):
        port = start_port + offset
        if is_port_available(port):
            return port
    raise RuntimeError(f"无法找到可用端口（已尝试 {start_port} ~ {start_port + max_attempts - 1}）")


if __name__ == "__main__":
    import uvicorn
    config_port = config.get("port", 8080)
    port = config_port

    if not is_port_available(port):
        try:
            port = find_available_port(port + 1)
            print(f"[鲁公公众号管理工具] 端口 {config_port} 已被占用，自动切换至 {port}")
        except RuntimeError as e:
            print(f"[鲁公公众号管理工具] 错误: {e}")
            sys.exit(1)

    print(f"[鲁公公众号管理工具] 启动中...")
    print(f"访问地址: http://localhost:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)
