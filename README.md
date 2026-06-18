# 鲁公公众号管理工具

一款轻量级桌面应用，用于管理微信公众号稿件的全流程状态。每个稿件对应一个文件夹，程序提供可视化界面来浏览、搜索、筛选和编辑稿件的进度与元数据。

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![License](https://img.shields.io/badge/License-MIT-green)

## 功能特性

- **文件夹即稿件** — 每个稿件是一个独立文件夹，内含 `manuscript.json` 元数据文件和正文/素材，直观且易于管理
- **六阶段工作流** — 审稿 → P图 → 排版 → 待发 → 已发 → 归档，覆盖稿件从创建到发布的全生命周期
- **智能扫描** — 选择根目录后自动识别所有稿件文件夹，缺少元数据文件的文件夹会自动初始化
- **搜索与筛选** — 支持关键词搜索、状态/标签过滤、日期区间筛选、多维排序
- **原生桌面体验** — 基于 pywebview 的原生窗口，无需浏览器，双击即用
- **一键打包** — PyInstaller 打包为单个 `.exe`，分发零依赖

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端 | Python / FastAPI / Uvicorn |
| 前端 | Vue 3 / Element Plus（单文件 SPA） |
| 桌面壳 | pywebview（原生窗口） |
| 打包 | PyInstaller |

## 快速开始

### 环境要求

- Python 3.10+
- Windows（pywebview 原生窗口目前仅支持 Windows）

### 安装与运行

```bash
# 克隆仓库
git clone https://github.com/ChineseRyan/wechat-manuscript-manager.git
cd wechat-manuscript-manager

# 安装依赖
pip install -r requirements.txt

# 启动应用（桌面窗口模式）
pythonw launch.pyw

# 或者以 Web 模式启动（浏览器访问）
python app.py
# 然后打开 http://localhost:8080
```

### 打包为独立可执行文件

```bash
pip install pyinstaller
pyinstaller build.spec
```

打包完成后，可执行文件位于 `dist/鲁公公众号管理工具.exe`。

## 项目结构

```
├── app.py              # FastAPI 后端服务
├── launch.pyw          # 桌面应用启动器（pywebview 窗口）
├── build.spec          # PyInstaller 打包配置
├── requirements.txt    # Python 依赖
├── app_icon.ico        # 应用图标
├── config.json         # 运行时配置（端口等，可选）
├── state.json          # 持久化状态（运行时自动生成）
└── static/
    ├── index.html      # 前端单页应用（Vue 3 + Element Plus）
    ├── vue.global.prod.js
    ├── element-plus.full.min.js
    └── element-plus.css
```

## 稿件元数据格式

每个稿件文件夹下的 `manuscript.json`：

```json
{
  "created_date": "2026-06-12",
  "main_status": "",
  "tags": ["review"],
  "notes": "待编辑备注"
}
```

| 字段 | 说明 |
|------|------|
| `created_date` | 建档日期（YYYY-MM-DD） |
| `main_status` | 主状态：`draft`（待发）/ `published`（已发）/ `discarded`（归档）/ 空（处理中） |
| `tags` | 操作标签：`review`（审稿）/ `image_editing`（P图）/ `layout`（排版） |
| `notes` | 自由文本备注 |

主状态与操作标签互斥：设置主状态（待发/已发/归档）时自动清空标签，设置标签时主状态归为"处理中"。

## 配置

程序同级目录下的 `config.json`（可选，不存在时使用默认值）：

```json
{
  "port": 8080
}
```

默认端口 8080，若被占用会自动寻找下一个可用端口。

## 许可证

MIT License

## 联系方式

- GitHub: [@ChineseRyan](https://github.com/ChineseRyan)
- Email: lu390943225@gmail.com
