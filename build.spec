# -*- mode: python ; coding: utf-8 -*-
"""
鲁公公众号管理工具 - PyInstaller 打包配置
用法: pyinstaller build.spec
"""

import os

block_cipher = None

# 项目根目录
# 注意：若路径含中文字符，SPECPATH 可能解析异常（路径被截断），
# 此时请改为绝对路径字符串，例如: PROJECT_DIR = r'D:\project\公众号文章管理'
PROJECT_DIR = r'D:\project\公众号文章管理'  # os.path.dirname(os.path.abspath(SPECPATH))

a = Analysis(
    [os.path.join(PROJECT_DIR, 'launch.pyw')],
    pathex=[PROJECT_DIR],
    binaries=[],
    datas=[
        # 前端静态文件
        (os.path.join(PROJECT_DIR, 'static'), 'static'),
    ],
    hiddenimports=[
        # FastAPI / uvicorn
        'fastapi',
        'uvicorn',
        'uvicorn.logging',
        'uvicorn.loops',
        'uvicorn.loops.auto',
        'uvicorn.protocols',
        'uvicorn.protocols.http',
        'uvicorn.protocols.http.auto',
        'uvicorn.protocols.websockets',
        'uvicorn.protocols.websockets.auto',
        'uvicorn.lifespan',
        'uvicorn.lifespan.on',
        'starlette',
        'starlette.middleware',
        'starlette.middleware.cors',
        'anyio',
        'anyio._backends',
        'anyio._backends._asyncio',
        'h11',
        'httptools',
        'websockets',
        'pydantic',
        # pywebview
        'webview',
        'webview.platforms',
        'webview.platforms.edgechromium',
        'webview.platforms.winforms',
        'clr_loader',
        'pythonnet',
        # 其他
        'bottle',
        'proxy_tools',
        'multipart',
        'python_multipart',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib',
        'numpy',
        'scipy',
        'pandas',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='鲁公公众号管理工具',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,            # 无控制台窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(PROJECT_DIR, 'app_icon.ico'),
)
