# HR 招聘自动化系统 — 部署指南

> 本文档假设你已完成所有前置软件的安装。若尚未安装，请先阅读 [环境安装指南](install.md)。

---

## 目录

1. [项目配置与启动](#1-项目配置与启动)
2. [运行前配置（坐标、岗位、面试官）](#2-运行前配置)

---

## 1. 项目配置与启动

### 1.1 设置 pip 国内镜像（加速下载）

```bash
pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

### 1.2 后端依赖安装

用 VSCode 打开解压后的项目文件夹，点击底部终端栏打开终端。

#### Windows

```bash
conda activate agent_env
cd backend
pip install -e .
```

#### Mac

```bash
conda activate agent_env
cd backend
pip install -r requirements.txt
echo "$(pwd)" > $(python -c "import site; print(site.getsitepackages()[0])")/hr_agent.pth
```

安装完成后验证：

```bash
python -c "from src.utils.config_loader import load_config; print('ok')"
```

输出 `ok` 即为成功。

> **下载慢是正常的**，取决于网络。如果某一步卡很久不动（如编译 pypdfium、cryptography），请参考下面的「常见问题」。

### 1.3 后端依赖常见问题

#### pypdfium2 编译失败

![pypdfium2错误](deploy_im/im_6.png)

```bash
pip install pypdfium2==5.10.1 --only-binary=:all:
```

#### cryptography 编译卡住

![cryptography卡住](deploy_im/im_7.png)

```bash
pip install "cryptography>=36.0.0" --only-binary=:all:
```

#### PaddleOCR 相关问题

PaddleOCR 首次运行时会下载模型文件。若网络不通会报错，详见 [PaddleOCR 排错指南](paddleocr_troubleshooting.md)。

**版本要求**：本项目必须使用 PaddleOCR 2.x（`<3.0.0`），requirements.txt 中已锁定版本。

#### 其他编译时间过长

通用解决思路：先单独安装预编译版本：

```bash
pip install 包名 --only-binary=:all:
```

### 1.4 数据库初始化

```bash
mysql -u root -p'你的密码' < migrations/init_tables.sql
mysql -u root -p'你的密码' hr_agent < migrations/add_resume_intro.sql
mysql -u root -p'你的密码' hr_agent < migrations/add_interview_mode.sql
```

> 如果提示找不到 `mysql` 命令，说明 MySQL 未添加到系统 PATH。需要手动添加或使用完整路径。

### 1.5 密钥配置

```bash
cp .env.example .env
```

编辑 `.env` 文件，填写以下内容：

| 变量 | 说明 |
|------|------|
| `LLM_API_KEY` | 你的 API 中转站密钥 |
| `LLM_BASE_URL` | 你的 API 中转站地址 |
| `DB_PASSWORD` | MySQL 数据库密码 |
| `DINGTALK_SECRET` | 钉钉机器人加签密钥 |
| `DINGTALK_WEBHOOK_URL` | 钉钉机器人 Webhook URL |

**钉钉机器人配置**：在钉钉群内添加「自定义」Webhook 机器人，安全设置选择「加签」，复制密钥和 Webhook URL 填入上方对应字段。

### 1.6 创建数据目录

```bash
mkdir -p data/resumes data/reports data/screenshots/detect data/log data/chats
```

### 1.7 前端依赖安装

在 VSCode 终端中新建一个终端窗口（点击终端面板右侧的「+」号），输入：

```bash
cd frontend
npm install
```

### 1.8 启动项目

需要**同时运行**前端和后端（分别在两个终端窗口中）：

**前端终端**：

```bash
cd frontend
npm run dev
```

**后端终端**：

```bash
conda activate agent_env
cd backend
python -m src.main
```

---

## 2. 运行前配置

启动项目后，打开前端界面进行以下配置。

### 2.1 坐标测量

> **所有坐标必须自己测量一遍。坐标错误会导致整个系统操作失败。**

进入前端「设置」页面，选择对应操作系统，滑到底部点击「坐标测量」按钮，依次记录所有坐标点。

#### 缩放倍率（retina_scale）

| 系统 | 值 |
|------|-----|
| Mac | 2 |
| Windows | 1 |

![缩放倍率设置](deploy_im/im_8.png)

> **重要：修改缩放倍率后，必须先点「保存」再测量其他坐标！否则所有测量结果都会偏移。**

#### 需要测量的坐标点

| 序号 | 坐标点 | 说明 |
|------|--------|------|
| 1 | 全部 / 未读按钮 | 消息列表上方的筛选按钮 |

![全部/未读按钮位置](deploy_im/im_9.png)

![全部/未读按钮](deploy_im/im_10.png) 

| 序号 | 坐标点 | 说明 |
|------|--------|------|
| 2 | 输入框 | 聊天界面底部输入框 |
| 3 | 不合适按钮 | 候选人操作按钮 |
| 4 | 约面试按钮 | 候选人操作按钮 |

![按钮位置示意](deploy_im/im_11.png)

![输入框/不合适/约面试](deploy_im/im_12.png)


| 序号 | 坐标点 | 说明 |
|------|--------|------|
| 5 | 线上/线下面试单选框 | 约面试弹窗中的面试形式 |

![线下面试](deploy_im/im_13.png)

![线上面试](deploy_im/im_14.png) 

| 序号 | 坐标点 | 说明 |
|------|--------|------|
| 6 | 推荐页 Tab | 左侧导航「推荐」标签 |
| 7 | 消息页 Tab | 左侧导航「消息」标签 |

![下拉菜单位置](deploy_im/im_15.png)

![推荐页/消息页Tab](deploy_im/im_16.png)

| 序号 | 坐标点 | 说明 |
|------|--------|------|
| 8 | 关闭弹窗 (X) | 弹窗右上角关闭按钮 |

![关闭弹窗位置](deploy_im/im_17.png)

![关闭弹窗按钮](deploy_im/im_18.png)

| 序号 | 坐标点 | 说明 |
|------|--------|------|
| 9 | 刷新区域 | 见下方详细说明 |

#### 刷新区域说明

![刷新区域设置](deploy_im/im_19.png)

- **x1, y1**：框选区域的**左上角**坐标
- **x2, y2**：框选区域的**右下角**坐标

> **注意：刷新区域的下边界必须高于输入框，期下边界必须高出下边延一个刷新栏的的高度（具体见下图），否则刷新操作可能误触输入框导致失败。**

![刷新区域示意图](deploy_im/im_20.png)

- **dx**：右键菜单中「刷新」选项相对于右键点击位置的水平偏移
- **dy**：右键菜单中「刷新」选项相对于右键点击位置的垂直偏移

![dx和dy示意](deploy_im/im_21.png)

### 2.2 操作系统/模型配置

进入前端「系统设置」页面，选择对应的操作系统与系统使用的模型。

### 2.3 钉钉通知 @ 人配置

系统在发送钉钉通知时可以 @ 指定人员。需要在 `backend/config/settings.yaml` 中配置手机号：

```yaml
dingtalk:
  mentions:
    agent_error:
    - '18812345678'
    candidate_confirmed_manual:
    - '18812345678'
    interview_card_failed:
    - '18812345678'
    interview_confirmed:
    - '18812345678'
    no_available_slot:
    - '18812345678'
```

将 `your-mobile-number` 替换为需要被 @ 的人的**钉钉注册手机号**。每个事件可以配置多个手机号（每行一个，前面加 `- `）。

> **@ 生效的前提：**
> 1. 手机号必须是该人的钉钉注册手机号
> 2. 该人必须是钉钉群的群成员
> 3. 如果不需要 @ 人，留空即可（删掉手机号那一行）

### 2.4 面试官配置

进入前端「面试日历」页面，添加至少一位面试官。

> **名字可以随便填，但至少要有一个面试官。** 如果没有面试官，系统会认为无人可面试，导致约面试流程无法推进。

### 2.5 岗位设置

进入前端「岗位管理」页面，添加需要处理的岗位。注意以下要求：

> **关键规则：**
>
> 1. **岗位名称必须和 BOSS 直聘上显示的完全一致**（一字不差）
> 2. 以下字段必须填写：
>    - 必备技能、加分技能（简历评分依据）
>    - 负责 HR（**名字必须和面试官配置中的一致**，否则系统认为无可用面试官）
>    - 面试形式（线上/线下）
>    - 是否自动约面
>    - 是否自动拒绝低分简历
> 3. 若开启自动约面，还需设置面试时间段
