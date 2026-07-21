# Troubleshooting / 常见故障排查

## OCR 显示"可用"但转换图片返回空 Markdown

**现象**：`GET /health` 返回 `rapidocr_available: true`，但上传图片转换后报 `Conversion returned empty Markdown`。

**根因**：`_rapidocr_available()` 使用 `importlib.util.find_spec()` 仅检查包元数据是否存在于磁盘，不验证能否真正 import。当系统中存在另一个 Python 虚拟环境（如 Hermes Agent 自带的 venv）且其 Pillow 的 `_imaging` C 扩展损坏时，`from rapidocr import RapidOCR` 会在运行时崩溃，但因为 `find_spec` 返回 True，健康检查报告"可用"，实际静默失败。

**修复**（已在 v0.1.6+ 中修正）：

1. `local_ocr.py` — `_rapidocr_available()` 改为实际尝试 `from rapidocr import RapidOCR`，失败时返回 False。
2. `serve.py` / `app.py` / `mcp_server.py` — 启动时将项目自身的 `.venv/site-packages` 插入 `sys.path` 最前面，隔离父级 venv 污染。

**手动验证**：

```powershell
& "$env:LOCALAPPDATA\MarkItDownWebUI2\runtime\.venv\Scripts\python.exe" -c "from local_ocr import _rapidocr_available; print(_rapidocr_available())"
```

应输出 `True`。如果是 `False`，重新运行 `install.ps1`。

---

## install.ps1 在无 NVIDIA 机器上报错中断

**现象**：

```
uv.exe : Using Python 3.12.10 environment at: ...
    + CategoryInfo          : NotSpecified: ...
    + FullyQualifiedErrorId : NativeCommandError
```

**根因**：安装脚本在 CPU fallback 路径中执行 `uv pip uninstall onnxruntime-gpu`，当该包未安装时 `uv pip uninstall` 返回非零退出码，配合脚本开头的 `$ErrorActionPreference = 'Stop'` 导致整个安装中断。

**修复**（已在 v0.1.6+ 中修正）：将 `uninstall` 步骤包裹在 `try { ... } catch {}` 中。

**手动绕过**：设置环境变量跳过 OCR 安装后重试，或直接运行：

```powershell
& "$env:LOCALAPPDATA\MarkItDownWebUI2\runtime\.venv\Scripts\python.exe" -m pip install rapidocr onnxruntime
```

---

## Codex 桌面版 MCP 配置

Codex 桌面客户端**不支持**通过直接编辑 `~/.codex/config.toml` 添加 MCP 服务器——手动修改可能导致 Codex 无法启动。

正确方法：使用 Codex 自带的 CLI：

```powershell
# 路径可能因版本不同而变化，用以下命令查找：
$CodexCli = (Get-ChildItem "$env:LOCALAPPDATA\OpenAI\Codex\bin" -Recurse -Filter codex.exe | Select-Object -First 1).FullName

# 注册 MCP 服务器
& $CodexCli mcp add markitdown-webui2 `
  --env "MARKITDOWN_APP_DIR=$env:LOCALAPPDATA\MarkItDownWebUI2\runtime" `
  -- "$env:LOCALAPPDATA\MarkItDownWebUI2\runtime\.venv\Scripts\python.exe" `
     "$env:LOCALAPPDATA\MarkItDownWebUI2\runtime\mcp_server.py"

# 查看已注册的 MCP 服务器
& $CodexCli mcp list

# 移除
& $CodexCli mcp remove markitdown-webui2
```

注册后**重启 Codex 客户端**生效。

---

## 网络问题：无法从 GitHub 下载安装脚本

如果 `irm https://raw.githubusercontent.com/...` 失败，可以先 clone 仓库再本地安装：

```powershell
git clone https://github.com/nfeuism/markitdown-webui2.git
cd markitdown-webui2
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

如需更新已安装的版本，重新运行 `install.ps1` 即可（它使用 robocopy 增量同步文件）。

---

## 端口被占用

```powershell
# 查看 5001 端口占用
netstat -ano | findstr :5001

# 使用其他端口安装
$env:PORT='5055'
& "$env:LOCALAPPDATA\MarkItDownWebUI2\runtime\install.ps1"
```
