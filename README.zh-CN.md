# MarkItDown WebUI 2 中文指南

[English](README.md) | [简体中文](README.zh-CN.md)

MarkItDown WebUI 2 是一个本机优先的“文件转 Markdown”工具，提供浏览器界面、图片 OCR，以及 Claude Code、Codex、Hermes Agent 的 MCP 接入。`Auto`、RapidOCR、Tesseract 均在本机处理；只有用户明确选择 MinerU Cloud 并确认上传时，文件才会发送到 MinerU。

网页默认显示简体中文，右上角可随时切换 English；OCR 状态、逐页进度、取消按钮和下载区会同步切换语言。

## v1.0 正式版功能

- 一次选择最多 20 个文件；逐个转换以控制 OCR 内存占用。
- 每个输入文件生成一个同名 `.md`，同名冲突自动添加 `(2)`。
- 一键下载全部 Markdown 的 ZIP；可选按输入顺序合并为 `combined.md`。
- SQLite 本机历史、失败重试、单个结果下载和任意两个结果的统一差异对比。
- OCR 后端已拆分为 RapidOCR、Tesseract 和 Unlimited-OCR 独立适配器。
- 纯网页版：浏览器打开 `http://localhost:5001` 即可，不再提供桌面 `.app` 或安装包。

历史记录默认保留 30 天，源文件、结果、ZIP 和数据库均只在本机。网页中临时填写的 MinerU Token 不进入历史数据库。

## 纯网页版（桌面应用已移除）

原来的 Tauri 桌面壳（`src-tauri/`）、PyInstaller Python sidecar、`desktop/`、
npm 构建工具和桌面发布工作流都已删除。那个「Mac 应用」本质上只是一个指向本机
网页的 WebView，现在直接用浏览器打开网页即可：

```bash
open http://localhost:5001
```

不再需要安装 `.app` / `.dmg`、不再有首次启动几十秒的解包等待，也不再需要
ad-hoc 签名与公证配置。发布与回滚说明见 [发布说明](docs/RELEASE.md)。

> 想要更精简的版本？参见独立的 Rust 单二进制重写版
> [nfeuism/markitdown-rs](https://github.com/nfeuism/markitdown-rs)：约 4 MB、无需 Python、
> 直接使用 macOS 内置 Apple Vision 做中文 OCR，并可选接入 PaddleOCR-VL-1.6 高精度引擎。

## 支持的平台与 OCR

| 平台 | 首选 OCR | 自动备用 | 适合场景 |
|---|---|---|---|
| Windows + NVIDIA | RapidOCR PP-OCRv6 Small + ONNX Runtime CUDA | 同一小模型切换 CPU；可选 Tesseract | 中文/英文截图、扫描件，优先速度 |
| Windows 纯 CPU | RapidOCR PP-OCRv6 Small + ONNX Runtime CPU | 可选 Tesseract | 无独显、CUDA 不可用或显存不足 |
| Apple 芯片 Mac | RapidOCR PP-OCRv6 Small + ONNX Runtime CPU | Tesseract | 中文/英文截图、扫描件和长 PDF |
| 可选云端 | MinerU VLM API | 无 | 复杂版面、表格、公式，单文件不超过 200 MB／200 页 |

RapidOCR 已同时接入 macOS 和 Windows，使用中文/英文 PP-OCRv6 Small 检测、方向和识别模型。Unlimited-OCR 因长文档可能出现重复生成，仅保留为手动选择的实验选项，不再进入 `Auto`。

## Windows 一键安装

要求：Windows 10/11 x64、PowerShell 5.1 或 PowerShell 7、可访问 GitHub 和 Python 软件源。NVIDIA 用户建议先安装最新显卡驱动；没有 NVIDIA 显卡也能正常安装 CPU 版。

打开 PowerShell，粘贴这一条命令：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/nfeuism/markitdown-webui2/main/scripts/bootstrap.ps1 | iex"
```

安装器会自动完成：

1. 下载或更新 WebUI 源码；
2. 安装 `uv` 并创建隔离的 Python 3.12 环境；
3. 安装 MarkItDown、WebUI、MCP 和 RapidOCR；
4. 检测 `nvidia-smi`，优先安装 ONNX Runtime CUDA，失败则安装 CPU 版；
5. 启动 `http://localhost:5001`，并加入当前 Windows 用户的“启动”目录；
6. 自动注册电脑上已经找到的 Claude Code、Codex 和 Hermes Agent CLI。

安装成功后打开：

```powershell
Start-Process http://localhost:5001
```

命令可重复执行，用于升级或修复。若希望先审阅脚本：

```powershell
git clone https://github.com/nfeuism/markitdown-webui2.git
cd markitdown-webui2
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

## WebUI 操作

1. 打开 `http://localhost:5001`；
2. 拖入 1—20 个 PDF、Office 文件、网页、文本、数据文件或图片；
3. 图片识别时把“OCR engine”保持为 `Auto`；
4. 按需勾选“合并为一个 Markdown”，点击“开始转换”；
5. 下载单个 Markdown、合并文档或 ZIP，在本机历史中可重试和对比。

Windows 上的 `Auto` 顺序是：

```text
RapidOCR NVIDIA CUDA → RapidOCR CPU → Tesseract（若另外安装）
```

Apple 芯片 Mac 上的 `Auto` 顺序是：

```text
RapidOCR CPU → Tesseract
```

如果 CUDA 初始化失败、驱动不兼容、显存不足或 GPU 推理报错，本次请求会自动改用 CPU。也可在 WebUI 中手动选择：

- `RapidOCR Small · NVIDIA CUDA`：强制使用 NVIDIA；
- `RapidOCR Small · CPU`：强制使用 CPU，最稳定；
- `Tesseract · CPU fallback`：仅在系统已安装 Tesseract 时出现。
- `MinerU Cloud · VLM`：需填写自己的 Token 并确认云端上传；
- `Unlimited-OCR · experimental`：仅供实验，不进入自动回退链。

MinerU Token 可直接填在网页密码输入框中，仅用于本次任务，任务提交后输入框会清空。也可以保存到本机凭据文件：

Token 申请／管理入口：[MinerU API 管理](https://mineru.net/apiManage/token)。

```bash
mkdir -p "$HOME/Library/Application Support/MarkItDownWebUI2"
printf '%s\n' '你的 MinerU Token' > "$HOME/Library/Application Support/MarkItDownWebUI2/mineru-token"
chmod 600 "$HOME/Library/Application Support/MarkItDownWebUI2/mineru-token"
```

凭据文件位于仓库外，不会提交到 GitHub。

支持的图片包括 JPG、PNG、WebP、BMP 和 TIFF。其他输入包括 PDF、Word、PowerPoint、Excel、HTML、CSV、JSON、XML、TXT 和 Markdown。

转换会在本机后台任务中运行。扫描 PDF 会显示“当前页／总页数”和已经运行的
时间；点击“Cancel conversion”后，会在当前 OCR 页面结束时停止并清理临时
图片。普通文档正在由 MarkItDown 解析时无法从中间强制终止，取消请求会在该
阶段返回后生效。

## MCP 接入 Claude Code、Codex、Hermes Agent

安装器会查找 `claude`、`codex`、`hermes` 命令，并注册用户级 stdio MCP 服务 `markitdown-webui2`。安装后请重启已经打开的 Agent 会话。

之后可以直接说：

```text
使用 markitdown-webui2 识别 C:\Users\me\Desktop\receipt.png，
并把 Markdown 保存在原图片旁边。
```

MCP 提供三个工具：

| 工具 | 作用 |
|---|---|
| `ocr_status` | 查看 CUDA、CPU、Tesseract 和模型状态 |
| `convert_file` | 把支持的本地文件转换成 Markdown |
| `ocr_image` | 指定 Auto、RapidOCR GPU/CPU、Unlimited-OCR 或 Tesseract 识别图片 |

需要重新注册时运行：

```powershell
& "$env:LOCALAPPDATA\MarkItDownWebUI2\runtime\install-mcp.ps1"
```

## Windows 状态与控制

```powershell
$Runtime = Join-Path $env:LOCALAPPDATA 'MarkItDownWebUI2\runtime'
& "$Runtime\status.ps1"
& "$Runtime\restart.ps1"
& "$Runtime\stop.ps1"
& "$Runtime\start.ps1"
```

检查接口：

```powershell
Invoke-RestMethod http://localhost:5001/health | ConvertTo-Json -Depth 5
Invoke-RestMethod http://localhost:5001/api/ocr-capabilities | ConvertTo-Json -Depth 5
```

卸载启动项和 MCP 注册：

```powershell
& "$Runtime\uninstall.ps1"
```

卸载脚本会保留运行环境和 OCR 模型，便于恢复。确定不再需要后，可手动删除 `%LOCALAPPDATA%\MarkItDownWebUI2`。

## Windows 安装选项

在执行 `install.ps1` 前设置环境变量：

```powershell
# 修改端口和文件上限
$env:PORT='5055'
$env:MAX_FILE_SIZE_MB='250'
.\install.ps1

# 跳过 MCP 注册
$env:INSTALL_MCP='0'
.\install.ps1

# 不安装图片 OCR，仅使用文档转换
$env:INSTALL_LOCAL_OCR='0'
.\install.ps1
```

## Windows 常见问题

### 只显示 CPU，没有 NVIDIA CUDA

先确认系统能看到显卡：

```powershell
nvidia-smi
```

然后重新运行一键安装，并检查：

```powershell
& "$env:LOCALAPPDATA\MarkItDownWebUI2\runtime\.venv\Scripts\python.exe" -c "import onnxruntime as o; print(o.get_available_providers())"
```

输出包含 `CUDAExecutionProvider` 才表示 CUDA 后端已经可用。ONNX Runtime GPU 需要兼容的 NVIDIA 驱动；安装器会一并安装所需 CUDA/cuDNN Python 运行库。如果仍不可用，CPU OCR 不受影响。

### NVIDIA 识别时报错或显存不足

保持 `Auto` 会自动切到 CPU，也可以在 WebUI 中选择 `RapidOCR Small · CPU`。PP-OCRv6 Small 本身很轻量，通常不需要大显存。

### PowerShell 提示禁止运行脚本

使用文档中的完整命令，它只为本次进程添加 `-ExecutionPolicy Bypass`，不会修改系统的永久执行策略。

### WebUI 无法打开

```powershell
$Runtime = Join-Path $env:LOCALAPPDATA 'MarkItDownWebUI2\runtime'
& "$Runtime\status.ps1"
Get-Content "$Runtime\logs\webui.err.log" -Tail 100
& "$Runtime\restart.ps1"
```

如果 5001 端口被占用，设置 `$env:PORT='5055'` 后重新执行 `install.ps1`。

### OCR 可用但转换失败 / Codex MCP 配置 / install.ps1 报错

详见 [TROUBLESHOOTING.md](TROUBLESHOOTING.md)。

## macOS 一键安装

Apple 芯片 Mac 默认使用 RapidOCR PP-OCRv6，Tesseract 作为多语言备用；Unlimited-OCR 只保留为实验选项：

```bash
curl -fsSL https://raw.githubusercontent.com/nfeuism/markitdown-webui2/main/scripts/bootstrap.sh | bash
open http://localhost:5001
```

安装器同时通过 Homebrew 安装完整的 Tesseract 语言与文字系统模型。WebUI
中的“Tesseract language”可选择常用组合，例如简体中文＋英文、繁体中文＋
英文、日语＋英文，也可选择任意已经安装的单语言或文字系统模型。扫描 PDF
和图片使用相同的语言选择。

MCP 的 `convert_file`、`ocr_image` 也接受 `tesseract_languages`，不同模型用
`+` 连接，例如：

```text
chi_sim+eng
chi_tra+eng
jpn+eng
```

macOS 的详细控制命令、环境变量和开发安装方法请查看 [英文 README](README.md)。

## 存储与隐私

Windows 默认目录：

- 源码：`%LOCALAPPDATA%\MarkItDownWebUI2\source`
- 运行环境：`%LOCALAPPDATA%\MarkItDownWebUI2\runtime`
- 日志：`%LOCALAPPDATA%\MarkItDownWebUI2\runtime\logs`
- 临时上传：`%LOCALAPPDATA%\MarkItDownWebUI2\runtime\uploads`
- 批量历史：`%LOCALAPPDATA%\MarkItDownWebUI2\runtime\uploads\batches`
- 历史数据库：`%LOCALAPPDATA%\MarkItDownWebUI2\runtime\uploads\data\history.sqlite3`

默认文件转换和 OCR 都在本机完成。只有用户主动选择 MinerU、填写或配置自己的 Token，并勾选云端上传确认后，待处理文件才会发送给 MinerU。网页输入的 Token 不写入仓库；本机凭据文件权限应保持为 `600`。

## 致谢与许可

项目基于 [Microsoft MarkItDown](https://github.com/microsoft/markitdown)、[RapidOCR](https://github.com/RapidAI/RapidOCR)、[Baidu Unlimited-OCR](https://huggingface.co/baidu/Unlimited-OCR)、MLX、ONNX Runtime 和 Tesseract。项目使用 MIT 许可，详见 [LICENSE](LICENSE)。
