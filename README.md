# 陪伴对话与 CBT 数字课程平台

这是一个用于课堂研究的 FastAPI 实验平台。学生可以使用 Daily Chat 进行老人角色扮演，也可以以学习者身份进入 8 课 CBT 数字课程。研究人员可在管理员后台查看加密保存的消息、课程进度、运行审计和导出数据。

```text
Daily Chat：用日常陪聊 Prompt 生成回复
CBT 数字课程：按结构化课程状态机学习，不调用 LLM
```

原 `LLMCBTAgent` 与命令行 A/B 实验仍保留，供历史实验和兼容测试使用。项目不提供正式心理治疗、医疗诊断或紧急救援服务。

## 网页实验平台

FastAPI 网页允许学生使用独立匿名邀请码登录，选择 Daily Chat 或 CBT 数字课程。CBT 入口会展示 8 课目录：

- 第 1 课“认知行为三角”已开放。
- 第 2—8 课已建立稳定的课次 ID、名称和占位状态，内容接入后即可逐课开放。
- 第 5 课预留“行为激活 / 行为暴露”二选一；第 7 课预留“睡眠 / 放松训练”二选一。

第 1 课依据 `CBT数字干预课精卫合作版-第一节23-10-18.xmind` 整理为一条可恢复流程：课程导入与心境检查 → 个人案例的情境、想法、情绪、行为 → 个人认知行为模型 → 四要素概念练习 → 学习目标和课后练习。课程回答、测验结果与当前步骤均加密保存，中途返回后可以继续。

网页会加密保存完整消息、课程状态、旧语境快照、运行标记、模型元数据、耗时、错误和安全事件，并提供管理员查看及 JSON/CSV 导出。课程的模式值仍为 `cbt`，但实现标记为 `structured_cbt_course`，不会调用 Azure OpenAI。旧版语境卡与 `LLMCBTAgent` 仅用于历史会话兼容，语境卡文本仍绝不会发送给 Agent。

数据库内部使用带时区的绝对时间进行持久化、排序和超时判断；学生端、管理员端、API、完整 JSON/CSV 导出及备份文件名中的时间统一使用东八区（`Asia/Shanghai`），ISO 时间包含 `+08:00` 偏移。

每个会话创建时会冻结实现版本和定义 SHA-256 指纹。结构化课程、旧 LLM CBT 与 Daily Chat 分别使用 `CBT_COURSE_VERSION`、`CBT_AGENT_VERSION` 和 `DAILY_CHAT_AGENT_VERSION`。修改相应流程、Prompt 或实现逻辑时，应递增对应环境变量。后台可以按模式和版本筛选，详情、完整 JSON 和 CSV 会展示版本与定义指纹。

管理员选择一个模式及实现版本后，可以批量导出该组合下全部已结束记录。结构化课程的精简键使用课次，例如 `history_dialogue_lesson-1`；旧 CBT 使用语境主题，Daily Chat 使用 `history_dialogue_daily_chat`。

JSON 导出格式：

```json
[
  {"role": "agent", "content": "你好，欢迎来到 CBT 数字练习课程……"},
  {"role": "learner", "content": "已看完，继续"},
  {"role": "agent", "content": "开始之前，先大致看看你上周过得怎么样……"}
]
```

### 本地启动网页

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

将 `.env` 中的 `APP_ENV` 改为 `development`、`COOKIE_SECURE` 改为 `false`。如需使用 Daily Chat 或命令行 Agent，再配置 Azure OpenAI；结构化 CBT 课程本身不调用模型。数据库升级后执行：

```bash
.venv/bin/alembic upgrade head
.venv/bin/uvicorn webapp.main:app --reload
```

打开 `http://127.0.0.1:8000`。默认模板中的测试邀请码和管理员密码仅适用于本地开发，部署前必须更换。

部署文档：

- [Vercel + Supabase 部署手册](docs/VERCEL_SUPABASE_DEPLOYMENT.md)
- [阿里云 ECS 部署手册](docs/ECS_DEPLOYMENT.md)

## 1. 保留的命令行实验闭环

```text
Elderly Simulator
    -> Daily Chat Agent 或 LLM CBT Agent
    -> 完整对话历史
    -> LLM Evaluator
    -> 实验报告
```

命令行入口是 `run_experiment.py`，输出完整对话和 Evaluator 的 JSON 评分。

## 2. 命令行 Agent

### Daily Chat Agent

目录：`daily_agent/`

它读取最近 12 条对话，用日常陪聊 Prompt 调用一次 Azure OpenAI，生成简短、口语化的回复。

```text
老人说话
    -> Daily Chat Prompt
    -> Azure OpenAI
    -> 自然陪聊回复
```

### LLM CBT Agent

目录：`llm_cbt/`

它读取最近 8 条对话，用一个完整的 CBT System Prompt 调用一次 Azure OpenAI：

```text
老人说话与最近对话
    -> LLM CBT System Prompt
    -> Azure OpenAI
    -> 自然陪伴回复
```

Prompt 要求模型在多轮对话中按顺序完成一个小循环：接住具体事件、理解最先出现的判断、探索更深担忧、寻找已说事实中的证据和例外、形成替代看法，最后再商量一个当天可做的小行动。

这是 Prompt-only 实现：不再包含 Python `CBTState`、formulation、阶段图、StageManager、SkillSelector 或跨轮 Agent 状态。管理员后台也不会显示结构化 CBT 阶段 Trace，只记录 `llm_prompt_only` 实现标记、模型元数据和安全事件。

高风险关键词仍会在调用模型前被服务端拦截，优先提示联系身边可信任的人或当地急救人员。

### 网页结构化 CBT 课程

目录：`webapp/courses.py`

网页课程使用服务器端状态机推进，不将个人答案发送给模型：

```text
学习者回答
    -> 加密保存消息与 pending 审计
    -> 课程步骤校验 / 量表解析 / 概念练习评分
    -> 加密保存新课程状态
    -> 课程引导回复与审计 Trace
```

新会话保存 `lesson_id`、`lesson_version` 和 `agent_state_encrypted`。高风险关键词会先被安全层拦截，且不会推进当前课程步骤。

## 3. Azure 配置

当前 Demo 使用 Azure OpenAI Chat Completions：

```bash
export AZURE_OPENAI_ENDPOINT="你的 Azure endpoint"
export AZURE_OPENAI_API_KEY="你的 Azure API key"
export AZURE_OPENAI_DEPLOYMENT="你的 deployment 名称"
export AZURE_OPENAI_API_VERSION="2024-12-01-preview"
```

真实密钥只应通过环境变量或本地 `.env` 注入，不要提交到 Git。

## 4. 命令行运行

### Daily Chat

```bash
python3 run_experiment.py \
  --mode daily_chat \
  --persona lonely_daily \
  --turns 5 \
  --agent daily_chat
```

### LLM CBT

```bash
python3 run_experiment.py \
  --mode cbt_support \
  --persona health_anxiety \
  --turns 5 \
  --agent llm_cbt
```

保存实验记录：

```bash
python3 run_experiment.py \
  --mode cbt_support \
  --persona health_anxiety \
  --turns 10 \
  --agent llm_cbt > experiment_result.txt
```

可用 persona：

```text
lonely_daily
loneliness
children_relationship
health_anxiety
```

## 5. 接入真实 Monitor

Monitor 维护同一位老人的 `dialogue_history`，再调用公开接口：

```python
from daily_agent import DailyChatAgent
from llm_cbt import LLMCBTAgent

agent = LLMCBTAgent()  # 或 DailyChatAgent()
reply = agent.reply(dialogue_history)
```

历史格式：

```python
[
    {"role": "elderly", "content": "孩子这周没来看我。"},
    {"role": "agent", "content": "……"},
]
```

`LLMCBTAgent` 本身无可变对话状态；只要传入历史即可恢复上下文。它用于命令行和旧版网页会话兼容，最多取最近 8 条发送给模型。新建的网页 CBT 课程不使用这个接口。

## 6. 主要文件

| 文件 | 作用 |
| --- | --- |
| `run_experiment.py` | 命令行实验入口。 |
| `daily_agent/daily_chat_agent.py` | 日常陪聊 baseline。 |
| `llm_cbt/llm_cbt_agent.py` | Prompt-only LLM CBT Agent、上下文转换和安全拦截。 |
| `llm_cbt/prompt.py` | LLM CBT System Prompt。 |
| `webapp/courses.py` | 8 课目录、第 1 课结构化流程、测验评分与进度载荷。 |
| `webapp/templates/courses.html` | 8 课可点击课程目录。 |
| `webapp/templates/course_lesson.html` | 第 1 课学习与进度页面。 |
| `elderly_simulator.py` | 用 Azure 扮演老人。 |
| `llm_evaluator.py` | 用 Azure 对完整对话评分。 |
| `azure_chat_client.py` | Azure OpenAI Chat Completions 客户端。 |
| `webapp/services.py` | 网页会话、Agent 调用、审计和导出。 |

## 7. 测试

```bash
.venv/bin/python -m unittest discover tests -v
```

测试覆盖 LLM CBT 兼容接口、Daily Chat、8 课目录、第 1 课完整 XMind 流程、加密课程状态、安全拦截、旧语境隔离、幂等、失败审计、页面路由、导出与删除。

## 8. 当前限制

- 没有 Mode Router，模式由学生或命令行参数明确选择。
- 当前只接入第 1 课；第 2—8 课已有目录和稳定 ID，但尚无课程内容与流程。
- 第 1 课的概念练习使用确定性关键词容错评分；后续如引入模型评分，必须继续先保存消息、加密 Trace 并保留可复现规则。
- 旧 LLM CBT 的推进仍完全依赖 Prompt 和最近 8 条对话，仅用于兼容。
- 没有长期跨 session Memory、ASR 或 TTS。
- Simulator 也是 LLM，严格可复现的 A/B 实验仍应使用固定老人脚本或固定输入。
