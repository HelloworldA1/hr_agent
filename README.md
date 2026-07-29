# HR 招聘自动化系统

基于 LLM Agent 的 BOSS 直聘智能招聘助手。通过感知-决策-执行（Perceive-Reason-Act）循环，系统自主完成候选人扫描、简历评估、智能沟通与面试邀约，实现端到端的招聘流程自动化。

## 功能

- **自动扫描** — 定时扫描 BOSS 直聘消息列表，识别新候选人
- **简历评估** — LLM 解析简历并按岗位要求评分
- **智能沟通** — 自动与候选人对话，了解意向与基本情况
- **自动约面** — 评分达标后自动发起面试邀约（支持线上/线下）
- **多岗位管理** — 前端界面配置岗位、面试官、评分规则
- **钉钉通知** — 关键操作实时推送到钉钉群

## 技术栈

| 层 | 技术 |
|---|------|
| Agent 框架 | LangGraph (状态机) · LangChain |
| 后端 | Python 3.10 · FastAPI |
| 前端 | Vue 3 · Vite |
| LLM | Claude (Anthropic) / OpenAI 兼容接口 |
| OCR | PaddleOCR 2.x |
| 数据库 | MySQL |
| 桌面操控 | PyAutoGUI · Quartz (macOS) · PyWin32 (Windows) |

## 快速开始

### 环境要求

- Python 3.10+（推荐 Miniconda）
- Node.js >= 18
- MySQL 8.0+
- macOS 或 Windows

> 以下为快速启动步骤，建议首次部署前完整阅读 **[环境安装指南](install.md)** 和 **[部署使用指南](deploy.md)**。

### 安装与启动

```bash
# 1. 创建 Python 环境
conda create -n agent_env python=3.10 -y
conda activate agent_env

# 2. 安装后端依赖
cd backend
pip install -r requirements.txt

# 3. 配置环境变量
cp .env.example .env
# 编辑 .env 填写 API 密钥、数据库密码等

# 4. 初始化数据库
mysql -u root -p < migrations/init_tables.sql

# 5. 安装前端依赖
cd ../frontend
npm install

# 6. 启动（需要两个终端窗口）
# 终端 1 - 前端
npm run dev

# 终端 2 - 后端
cd backend && python -m src.main
```

> 首次部署请阅读 **[环境安装指南](install.md)** + **[部署指南](deploy.md)**，包含详细的软件安装、环境配置、坐标测量、常见问题排查等。

## 项目结构

```
├── backend/
│   └── src/
│       ├── api/           # FastAPI 路由
│       ├── browser/       # 浏览器/客户端自动化
│       ├── db/            # 数据库操作
│       ├── graph/         # LangGraph 工作流
│       ├── interaction/   # 候选人交互逻辑
│       ├── llm/           # LLM 调用封装
│       ├── notify/        # 钉钉通知
│       ├── perception/    # 截图、OCR、坐标转换
│       ├── resume/        # 简历解析与评估
│       └── utils/         # 配置、日志等工具
├── frontend/              # Vue 3 前端
├── migrations/            # SQL 初始化脚本
├── install.md             # 环境安装指南（软件安装）
├── deploy.md              # 部署指南（项目配置与启动）
├── paddleocr_troubleshooting.md  # PaddleOCR 排错
└── migrations/            # SQL 初始化脚本
```

## 文档

- [环境安装指南](install.md) — Claude Code、VSCode、Miniconda、MySQL 的安装
- [部署使用指南](deploy.md) — 项目依赖安装、配置、启动与使用
- [PaddleOCR 排错](paddleocr_troubleshooting.md) — OCR 组件常见问题与解决方案
