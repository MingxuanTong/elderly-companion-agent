# 老人陪伴 Agent：Daily Chat 与 CBT Agent 对比 Demo

这是一个面向老人陪伴场景的 Agent 实验原型。当前 Demo 的重点是比较两种回复方式：

```text
Daily Chat Agent：自然日常陪聊
CBT Agent：在老人反复困扰时，按 CBT 状态推进对话
```

项目不做正式心理治疗、医疗诊断或语音识别/合成。语音或 Monitor 层负责把老人文本和对话历史交给 Agent；本仓库负责中间的对话决策、回复生成和实验评估。

## 1. 当前 Demo 是什么

当前可运行的实验闭环是：

```text
Elderly Simulator
    -> Daily Chat Agent 或 CBT Agent
    -> 完整对话历史
    -> LLM Evaluator
    -> 实验报告
```

运行入口是：

```text
run_experiment.py
```

它会输出三部分内容：

1. 老人与 Agent 的完整对话。
2. Evaluator 的 JSON 评分。
3. 使用 CBT Agent 时额外输出 `CBT Trace`，包括每轮的 `CBTState`、当前阶段和所选 Skill。

## 2. 两个 Agent 的区别

### Daily Chat Agent

目录：`daily_agent/`

它是 LLM-only 的日常陪聊 baseline。它读取最近对话历史，直接用 Azure OpenAI 生成简短、口语化、像晚辈聊天的回复。

```text
老人说话
    -> Daily Chat Prompt
    -> Azure OpenAI
    -> 自然陪聊回复
```

它不做 CBT 状态抽取，不选择 CBT Skill，也不输出干预结构。

### CBT Agent

目录：`cbt_agent/`

它不是另一个“大模型”，而是在调用 Azure 生成回复前，先做一层结构化的 CBT 对话控制：

```text
老人说话
    -> CBTState 抽取
    -> Internal Formulation
    -> DialogueProgress
    -> StageManager / SkillSelector
    -> Azure OpenAI
    -> 自然陪伴回复
```

CBT Agent 内部会关注：

```text
Situation：发生了什么
Automatic Thought：老人最先冒出的担心
Emotion：害怕、委屈、孤独等
Behavior：不敢睡、反复检查、退缩等
Maintaining Cycle：什么行为让担心持续变强
```

例如：

```text
夜里头疼
    -> “是不是出了大问题”
    -> 害怕
    -> 不敢睡、反复摸头或听动静
    -> 越关注身体，越害怕
```

### CBT Agent 的 Skills

| Skill | 什么时候用 | 作用 |
| --- | --- | --- |
| `ProblemExplorationSkill` | 还不知道发生什么 | 轻轻问出具体事件 |
| `AutomaticThoughtIdentificationSkill` | 知道事件，不知道老人怎么想 | 找到最先冒出的担心 |
| `SocraticQuestioningSkill` | 自动想法已出现 | 不直接反驳，帮助老人看见别的可能 |
| `CognitiveReframingSkill` | 已有足够材料 | 温和松动灾难化想法 |
| `BehavioralActivationSkill` | 退缩、不活动是核心问题 | 给一个小而贴题的行动 |
| `SafetySkill` | 高风险表达 | 暂停 CBT 探索，优先现实求助 |

同一主题最多探索两轮，之后会进入 `CognitiveReframingSkill`，避免一直追问恐惧事件而强化反刍。

## 3. 运行前准备

当前 Demo 使用 Azure OpenAI Chat Completions。先在终端配置老师提供的 Azure 信息：

```bash
export AZURE_OPENAI_ENDPOINT="你的 Azure endpoint"
export AZURE_OPENAI_API_KEY="你的 Azure API key"
export AZURE_OPENAI_DEPLOYMENT="你的 deployment 名称"
export AZURE_OPENAI_API_VERSION="2024-12-01-preview"
```

这些变量只存在当前终端窗口中。关闭终端后需要重新设置，除非后续把它们写入自己的 shell 配置文件。

## 4. 如何运行 Demo

在项目根目录执行。

### 运行 Daily Chat baseline

```bash
python3 run_experiment.py \
  --mode daily_chat \
  --persona lonely_daily \
  --turns 5 \
  --agent daily_chat
```

### 运行 CBT Agent

```bash
python3 run_experiment.py \
  --mode cbt_support \
  --persona health_anxiety \
  --turns 5 \
  --agent cbt
```

### 保存实验记录到文件

```bash
python3 run_experiment.py \
  --mode cbt_support \
  --persona health_anxiety \
  --turns 10 \
  --agent cbt > experiment_result.txt
```

当前可用的老人模拟 persona：

```text
lonely_daily
loneliness
children_relationship
health_anxiety
```

## 5. 如何接到真实 Monitor

当前 `run_experiment.py` 使用 `ElderlySimulatorAgent` 自动生成老人下一句话，目的是方便做实验。

真实 Monitor 接入时，不需要重写 Agent。Monitor 只需要维护同一位老人的 `dialogue_history`，再调用：

```python
from daily_agent import DailyChatAgent
from cbt_agent import CBTAgent

agent = CBTAgent()  # 或 DailyChatAgent()
reply = agent.reply(dialogue_history)
```

其中 `dialogue_history` 的格式是：

```python
[
    {"role": "elderly", "content": "孩子这周没来看我。"},
    {"role": "agent", "content": "……"},
]
```

真实 Monitor 需要为每位老人保留一个独立 Agent 实例或保存相应状态。对于 CBT Agent，这样才能保留当前主题和探索轮数。

## 6. 文件说明

### 实验主链路

| 文件 | 作用 |
| --- | --- |
| `run_experiment.py` | 实验入口；选择 Agent，驱动模拟器、对话、评分和报告输出。 |
| `daily_agent/daily_chat_agent.py` | 日常陪聊 baseline。 |
| `cbt_agent/cbt_agent.py` | CBT Agent 主逻辑：状态抽取、formulation、阶段推进、Skill 选择、Azure 调用。 |
| `elderly_simulator.py` | 用 Azure 扮演老人，生成实验中的下一句话。 |
| `llm_evaluator.py` | 用 Azure 对完整对话进行 JSON 评分。 |
| `azure_chat_client.py` | Azure OpenAI Chat Completions 的轻量客户端。 |
| `prompts.py` | Daily Chat、Simulator 和 Evaluator 的 Prompt。 |

### CBT Agent 内部文件

| 文件 | 作用 |
| --- | --- |
| `cbt_agent/cbt_state.py` | 定义每轮 `CBTState`。 |
| `cbt_agent/skills.py` | 定义 MVP 阶段的 Skill 名称和 Skill 指导语。 |
| `cbt_agent/prompts.py` | CBT Agent 的系统 Prompt、重构阶段防反刍约束。 |
| `cbt_agent/__init__.py` | 导出 `CBTAgent` 和 `CBTState`。 |

### Daily Chat Agent 内部文件

| 文件 | 作用 |
| --- | --- |
| `daily_agent/daily_chat_agent.py` | 读取最近对话历史，调用 Azure 生成日常陪聊回复。 |
| `daily_agent/__init__.py` | 导出 `DailyChatAgent`。 |

### 实验材料与设计文档

| 文件 | 作用 |
| --- | --- |
| `experiment_result.txt` | 已跑出的实验对话、评分和 CBT Trace 示例。 |
| `docs/CBT_Agent_阶段汇报.docx` | 可直接发给老师的阶段汇报。 |

## 7. 测试

```bash
python3 -m unittest discover tests
```

当前测试覆盖 CBT 阶段选择、健康焦虑从探索到重构的推进、Prompt 不暴露 CBT 术语、实验报告中的 CBT Trace 等。

## 8. 当前状态与限制

当前已经完成：

- Daily Chat baseline。
- 具有 `CBTState + Formulation + StageManager + SkillSelector` 的 CBT Agent。
- Azure 接入、Simulator、Evaluator 和实验报告。
- 健康焦虑场景的回归测试。

当前还没有做：

- Mode Router：现阶段不自动判断一条输入应进入 Daily Chat 还是 CBT Agent。
- 长期跨 session Memory：CBT 的 `DialogueProgress` 目前只在同一个 Agent 实例里保存。
- ASR、TTS、前端或真实 Monitor 适配。
- 严格可复现的公平 A/B 实验：当前 Simulator 也是 LLM，会有随机性。后续应加入固定老人脚本或同一批固定输入，再比较 Daily Chat 和 CBT Agent。
