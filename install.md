# 环境安装指南

本文档负责所有前置软件的安装。安装完成后，请前往 [部署指南](deploy.md) 进行项目配置与启动。

---

## 目录

1. [安装 Claude Code](#1-安装-claude-code)
2. [安装 VSCode](#2-安装-vscode)
3. [安装 Miniconda](#3-安装-miniconda)
4. [安装 MySQL](#4-安装-mysql)

---

## 1. 安装 Claude Code

> **为什么要先装 Claude Code？**
> 因为一旦装好，后续遇到的绝大多数问题都可以直接在终端输入 `claude`，让 AI 帮你解决。

官方文档：https://code.claude.com/docs/zh-CN/quickstart（国内网络可能无法直接访问，下面给出替代方式）。

### 1.1 前置要求

#### Node.js（版本 >= 18）

打开终端（Windows: `Win + R` 输入 `cmd`；Mac: 打开「终端」应用），运行：

```bash
node --version
npm --version
```

![node版本检查](deploy_im/im_1.png)

能正常输出版本号即可。若未安装，参考：https://blog.csdn.net/xhmico/article/details/159132633

#### Git

```bash
git --version
```

![git版本检查](deploy_im/im_2.png)

若未安装，参考：https://blog.csdn.net/xhmico/article/details/144647520（按其中第四节操作）。

### 1.2 安装 Claude Code

```bash
npm install -g @anthropic-ai/claude-code
claude --version
```

第二条命令能输出版本号即为成功。

> **如果安装失败？** 检查网络/代理是否正常。也可以尝试用电脑上已有的 AI 编程工具（Codex、Trae、OpenCode 等）帮你排查。

### 1.3 CC Switch 安装与配置

CC Switch 用于将 Claude Code 连接到你的 API 中转站。

**下载**：进入 https://github.com/farion1231/cc-switch/releases ，在 Assets 列表中下载对应系统的安装包。



**配置**：安装后打开软件，点击右上角「+」号，填写以下必填项：


| 字段 | 说明 |
|------|------|
| API KEY | 你的中转站密钥 |
| Base URL | 你的中转站地址 |
| 模型映射 | 填写 key 和 url 后点「获取模型列表」选择，建议选 opus 4-6 或 opus 4-7 |

---

## 2. 安装 VSCode

### 2.1 下载与安装

官网下载即可：https://code.visualstudio.com/

### 2.2 推荐插件

在左侧栏找到「扩展」图标（四个方块的图标），搜索并安装以下插件：
- **Chinese (Simplified)** — 中文语言包
- **Claude Code** — 在 VSCode 中使用 Claude Code
- **Python** — Python 语言支持

![插件1](deploy_im/im_3.png) ![插件2](deploy_im/im_4.png) ![插件3](deploy_im/im_5.png)

### 2.3 在 VSCode 中使用 Claude Code

安装 Claude Code 插件后，左侧栏会出现 Claude 图标。点击后选择「Open Claude Code」即可开始使用。

> 如果看不到图标，尝试重启 VSCode，或检查当前打开的文件夹是否已标记为「信任」。

---

## 3. 安装 Miniconda

### 3.1 下载与安装

下载地址：https://repo.anaconda.com/miniconda/ ，选择 `Miniconda3-py310` 开头的版本。

安装时在 **Advanced Options** 界面中，**务必勾选**：

- [x] Add Miniconda3 to my PATH environment variable（添加到系统环境变量）


### 3.2 验证安装

重新打开终端，看到提示符前出现 `(base)` 即为成功：

```
(base) C:\Users\你的用户名>        # Windows
(base) xx@MacBook-Pro ~ %    # Mac
```

### 3.3 创建项目专属环境

```bash
conda create -n agent_env python=3.10 -y
conda activate agent_env
```

看到提示符变为 `(agent_env)` 即为成功。

---

## 4. 安装 MySQL

> **重要：安装过程中设置的数据库密码一定要记好！后续配置需要用到。**

如需可视化管理工具，安装时选择 Custom 模式，勾选 MySQL Workbench。

### Windows

参考：https://blog.csdn.net/zsh_1314520/article/details/161997135

### Mac

参考：https://blog.csdn.net/2301_76231061/article/details/145135066

视频教程：https://www.bilibili.com/video/BV1tS4y1T7sf/

---

> 所有软件安装完毕后，请前往 **[部署指南](deploy.md)** 进行项目配置与启动。
