# PaddleOCR 部署排错指南

## 版本要求

```
paddleocr>=2.7.0,<3.0.0
paddlepaddle>=2.5.0,<3.0.0
```

PaddleOCR 3.x 有破坏性 API 变更（移除 `cls` 参数、PIR 推理引擎兼容问题），本项目必须使用 2.x。

## 安装命令

```bash
pip install "paddleocr>=2.7.0,<3.0.0" "paddlepaddle>=2.5.0,<3.0.0"
```

如已误装 3.x，先卸载再重装：
```bash
pip uninstall paddleocr paddlepaddle -y
pip install "paddleocr>=2.7.0,<3.0.0" "paddlepaddle>=2.5.0,<3.0.0"
```

## 常见错误

### 1. No available model hosting platforms detected

```
No model hoster is available! Please check your network connection...
No available model hosting platforms detected. Please check your network connection.
```

**原因**：首次运行需联网下载 OCR 模型，网络不通。

**解决**：
- 确认终端代理已生效：`echo $https_proxy`
- 或设置国内源后重试：`export PADDLE_MODEL_SOURCE=modelscope`
- 模型下载一次后会缓存到 `~/.paddleocr/`，后续不再需要联网

### 2. Unknown argument: use_gpu

```
首轮扫描异常: Unknown argument: use_gpu
```

**原因**：误装了 PaddleOCR 3.x（3.x 移除了 `use_gpu` 参数）。

**解决**：降级到 2.x（见上方安装命令）。

### 3. PaddleOCR.predict() got an unexpected keyword argument 'cls'

```
ocr_failed: PaddleOCR.predict() got an unexpected keyword argument 'cls'
```

**原因**：同上，PaddleOCR 3.x 的 `ocr()` 方法不再接受 `cls` 参数。

**解决**：降级到 2.x。

### 4. PIR strides 类型错误

```
(InvalidArgument) Type of attribute: strides is not right.
Expected attributes.at("strides").dyn_cast<pir::ArrayAttribute>()...
```

**原因**：PaddlePaddle 3.0 的 PIR 推理引擎与 OCR 模型不兼容。

**解决**：降级到 2.x。如临时需要在 3.x 上运行可尝试 `export FLAGS_enable_pir_api=0`，但不保证稳定。

### 5. M 系列 Mac 芯片兼容性

Apple Silicon (M1/M2/M3) 使用 PaddlePaddle CPU 版即可正常运行，无需额外配置。安装时会自动选择对应 arm64 wheel。
