# 测试用例生成框架

> Test Case Generation Framework — AI-driven XMIND & test case generation from PRD documents.

## 框架用途

本框架用于指导 AI 从需求文档自动生成 XMIND 和测试用例。它不依赖特定项目，通过 **全局规则（global）** + **项目规则（project）** + **需求输入（product-requirement）** 三层协作，实现测试用例的结构化生成和持续进化。

---

## 快速开始

1. **首次使用**：填写 `rules/project/project-knowledge-base/domestic/` 下的项目信息（项目概述、项目规则、接口异常约定）
2. **每次使用**：将需求文档放入 `product-requirement/requirements/`
3. **启动服务**：`uvicorn server.main:app --host 0.0.0.0 --port 8000`（可选，提供 Web UI）
4. **告诉 AI**：开始生成测试用例
5. **AI 执行**：读取需求 → 生成 XMIND → 建议补充 → 等待确认 → 生成测试用例 Excel → 建议补充 → 等待确认
6. **人工修改后**：AI 立即将差异记录到修正日志，同类修改累计 ≥ 3 次后可触发规则提炼

---

## 框架结构

```
测试用例生成框架/
│
├── README.md                              ← 本文件
├── .gitignore                             ← Git 忽略规则（临时文件、缓存、IDE配置）
├── .claudeignore                          ← Claude 上下文忽略规则（减少 token 消耗）
│
├── rules/                                 ← 规则层（AI 的"操作系统"）
│   │
│   ├── global/                            ← 全局规则（Global Rules）— 跨项目通用，定义方法论和语法
│   │   ├── global-rules-master.md          ← 全局规则总则：信息加载顺序、优先级、术语定义、AI行为准则
│   │   │
│   │   ├── 1-structure-spec/              ← 1-结构规范：XMIND和测试用例的语法格式约束
│   │   │   ├── xmind-structure-spec.md     ← XMIND结构规范：节点层级、合法标记、结构硬约束、冲突处理
│   │   │   └── testcase-structure-spec.md  ← 测试用例结构规范：四要素定义、命名规范、步骤与预期规范
│   │   │
│   │   ├── 2-workflow/                    ← 2-工作流：AI的操作步骤和用户交互协议
│   │   │   ├── main-flow.md                ← 主流程：12阶段完整流程、输入输出、暂停点
│   │   │   ├── interaction-protocol.md     ← 交互协议：提问模板、用户指令速查、修改审核子流程
│   │   │   ├── suggestion-rules.md         ← 建议补充规则：AI主动推荐补充内容的规则
│   │   │   ├── session-handoff-protocol.md ← 会话交接协议：跨会话任务状态传递规范
│   │   │   └── session-b-prompt.md         ← 会话B启动提示：新会话快速接续任务的引导词
│   │   │
│   │   ├── 3-methodology/                 ← 3-方法论：测试设计的思维策略
│   │   │   ├── method-selection-strategy.md ← 方法选择策略：根据功能点特征选择测试方法（决策树）
│   │   │   ├── scenario-design-strategy.md  ← 场景设计策略：6项检查清单（正常/边界/异常/权限/UI/流程）
│   │   │   ├── exception-library.md         ← 异常场景库：系统级异常通用预期（网络/数据/权限/操作/设备）
│   │   │   └── testcase-design-methods.md   ← 测试用例设计方法：5种经典方法的详细步骤
│   │   │
│   │   ├── 4-templates/                   ← 4-标准模板：正确和错误的示例
│   │   │   ├── xmind-correct-template.md   ← XMIND正确模板：完整XMIND正确示例
│   │   │   ├── xmind-error-rules.md        ← XMIND错误规则：XMIND禁止模式清单（从修正日志提炼）
│   │   │   ├── testcase-correct-template.md ← 测试用例正确模板：完整测试用例表格示例
│   │   │   └── testcase-error-rules.md     ← 测试用例错误规则：测试用例禁止模式清单（从修正日志提炼）
│   │   │
│   │   └── 5-feedback-evolution/          ← 5-反馈与进化：从人类修改中学习的闭环
│   │       ├── README.md                   ← 进化引擎原理说明（即时记录 + 事后提炼）
│   │       ├── xmind-correction-log.md     ← XMIND修正日志：每次XMIND修改的差异记录
│   │       ├── testcase-correction-log.md  ← 测试用例修正日志：每次用例修改的差异记录
│   │       ├── rule-extraction-strategy.md ← 规则提炼策略：提炼阈值（≥3次）、提炼流程
│   │       └── framework-change-proposal.md← 框架变更提案：AI提出的框架修改建议（需用户审批）
│   │
│   └── project/                           ← 项目规则（Project Rules）— 本项目特定，定义"测什么"
│       ├── project-rules-master.md         ← 项目规则总则：覆盖策略、知识库优先级、项目特性作用范围
│       │
│       ├── project-knowledge-base/         ← 项目知识库：让AI理解项目结构
│       │   ├── domestic/                   ← 🏠 国内 APP 知识库（当前主用）
│       │   │   ├── project-overview.md      ← 项目概述：模块-页面清单、页面布局、跳转关系
│       │   │   ├── project-overview-summary.md ← 项目概述摘要：关键信息速查版
│       │   │   ├── project-rules.md         ← 项目规则：业务规则、产品逻辑、数据规则
│       │   │   ├── api-exception-convention.md ← 接口异常约定：异常处理方式（Toast/弹窗/内联等）
│       │   │   ├── module-tree.md           ← 模块树：完整的功能模块层级关系
│       │   │   ├── module-tree-summary.md   ← 模块树摘要：模块结构速查版
│       │   │   └── requirement-index.md     ← 需求索引：需求→模块的映射索引
│       │   │
│       │   └── overseas/                   ← 🌍 海外 APP 知识库（待填充）
│       │       ├── project-overview.md
│       │       ├── project-rules.md
│       │       └── api-exception-convention.md
│       │
│       └── project-features/              ← 项目特性：设备/平台/机型的差异
│           ├── platform-differences.md     ← 平台差异：国内APP vs 海外APP 差异
│           ├── device-differences.md       ← 设备差异：WiFi/低功耗 × 单目/双目/三目 6种组合差异
│           └── model-differences.md        ← 机型差异：iOS / Android / 鸿蒙 HarmonyOS（暂不做区分）
│
├── product-requirement/                   ← 需求层（框架的"原料"）
│   ├── requirement-interpretation-rules.md ← 需求文档解读规则：从PRD提取结构化信息的规则
│   ├── requirements/                      ← 当前迭代的需求文档（放 .docx / .md / .txt）
│   └── archive/                           ← 历史需求归档
│
├── scripts/                               ← 脚本层（Scripts）— Python 自动化工具
│   ├── gen_xmind.py                        ← XMIND生成器：从结构化数据生成 .xmind 文件
│   ├── gen_testcases.py                    ← 测试用例生成器：从 XMIND 生成 8列格式 Excel
│   ├── validate_xmind.py                   ← XMIND校验器：对照规则自动校验 XMIND 合法性
│   ├── fix_case_data.py                    ← 用例数据修复工具
│   ├── gen_n62.py                          ← N62需求专用生成脚本
│   ├── gen_support_page.py                 ← 支撑页面需求专用生成脚本
│   ├── gen_add_device_btn.py               ← 添加设备按钮需求专用生成脚本
│   ├── gen_cloud_storage_prompt.py         ← 云存提示文案需求专用生成脚本
│   ├── gen_four_modules.py                 ← 四模块批量生成脚本
│   └── gen_testcases_support.py            ← 测试用例辅助生成脚本
│
├── server/                                ← 服务层（Server）— FastAPI Web 服务
│   ├── main.py                             ← 服务入口：REST API（项目管理、知识库管理、文件下载）
│   ├── models.py                           ← 数据模型：请求/响应模型、任务状态枚举、建议数据结构
│   ├── workflow_engine.py                  ← 工作流引擎：12阶段任务编排与状态机
│   ├── context_manager.py                  ← 上下文管理器：规则文件加载、上下文构建
│   ├── task_store.py                       ← 任务存储：任务状态的持久化与查询
│   └── requirements.txt                    ← Python 依赖清单
│
└── output/                                ← 产出物目录（Output）— AI自动创建
    └── {需求名称}/
        ├── xminds/                        ← XMIND 文件
        │   └── {需求名}.xmind
        └── testcases/                     ← 测试用例 Excel 文件
            └── {需求名}.xlsx
```

---

## 各层功能速查

### Global 层（全局规则 — 跨项目通用）

| 目录 | 中文名 | 职责 | 核心文件 |
|------|--------|------|---------|
| 1-structure-spec | 结构规范 | **输出格式约束**：定义XMIND和测试用例的合法语法 | xmind-structure-spec.md, testcase-structure-spec.md |
| 2-workflow | 工作流 | **流程与交互**：定义AI执行的步骤和与用户的协作方式 | main-flow.md, interaction-protocol.md, suggestion-rules.md |
| 3-methodology | 方法论 | **测试设计思维**：教AI如何根据功能点选择方法并展开场景 | method-selection-strategy.md, scenario-design-strategy.md, exception-library.md, testcase-design-methods.md |
| 4-templates | 标准模板 | **正反例库**：正确范例（Few-shot）和常见错误清单（禁止模式） | xmind-correct-template.md, xmind-error-rules.md, testcase-correct-template.md, testcase-error-rules.md |
| 5-feedback-evolution | 反馈与进化 | **自我进化引擎**：从人类修改中学习，提炼规则，持续进化 | README.md, 修正日志, rule-extraction-strategy.md, framework-change-proposal.md |

### Project 层（项目规则 — 本项目特定）

| 目录 | 中文名 | 职责 | 核心文件 |
|------|--------|------|---------|
| project-knowledge-base/domestic/ | 项目知识库/国内 | **产品结构建模**：页面清单、跳转关系、布局描述 | project-overview.md, module-tree.md |
| project-knowledge-base/domestic/ | 项目知识库/国内 | **产品规则建模**：业务规则、产品逻辑、数据约束 | project-rules.md |
| project-knowledge-base/domestic/ | 项目知识库/国内 | **异常处理约定**：接口异常时的统一处理方式 | api-exception-convention.md |
| project-knowledge-base/overseas/ | 项目知识库/海外 | 同上结构（海外版），待后续填充 | project-overview.md, project-rules.md, api-exception-convention.md |
| project-features/ | 项目特性 | **产品环境建模**：平台差异、设备差异、机型差异 | platform-differences.md, device-differences.md, model-differences.md |

### 需求层（product-requirement — Product Requirement）

| 文件/目录 | 中文名 | 职责 |
|----------|--------|------|
| requirement-interpretation-rules.md | 需求文档解读规则 | 定义AI如何从PRD提取结构化信息（功能点、页面、角色、业务规则） |
| requirements/ | 需求文档存放 | 当前迭代的需求文档存放位置 |
| archive/ | 历史归档 | 已完成的历史需求归档 |

### 脚本层（scripts — Automation Scripts）

| 文件 | 中文名 | 职责 |
|------|--------|------|
| gen_xmind.py | XMIND生成器 | 从结构化数据生成 .xmind 文件 |
| gen_testcases.py | 测试用例生成器 | 从 XMIND 解析并生成 8列格式 Excel |
| validate_xmind.py | XMIND校验器 | 对照规则自动校验 XMIND 合法性并输出报告 |
| fix_case_data.py | 用例数据修复 | 修复测试用例数据中的格式/内容问题 |
| gen_*.py | 各需求专用脚本 | 针对特定需求文档的批量生成脚本 |

### 服务层（server — Web Service）

| 文件 | 中文名 | 职责 |
|------|--------|------|
| main.py | 服务入口 | FastAPI 应用，提供 REST API：上传文档、一键生成、查询状态、下载文件、知识库管理 |
| models.py | 数据模型 | Pydantic 模型定义：请求/响应结构、任务阶段枚举 |
| workflow_engine.py | 工作流引擎 | 12阶段任务编排，状态机驱动 AI 调用链 |
| context_manager.py | 上下文管理器 | 规则文件加载、上下文拼接、token 预算管理 |
| task_store.py | 任务存储 | JSON 文件持久化，任务状态 CRUD |
| requirements.txt | 依赖清单 | Python 包依赖（FastAPI, openpyxl, openai 等） |

---

## 完整工作流（12 阶段）

```
阶段 0：初始化（Initialization）
  └→ 按序加载所有规则文件，构建上下文

阶段 0.5：模块识别（Module Identification）
  └→ 通过 requirement-index.md 识别 PRD 涉及的功能模块 → 按需加载原文

阶段 1：需求解读（Requirement Interpretation）
  └→ 解析PRD → 输出功能点清单（对话中展示）
  └→ 有模糊项？→ 停下来列出问题等待用户回答

阶段 2：生成 XMIND（Generate XMIND）
  └→ 功能点 + 规则 → XMIND 文件写入 output/{需求名}/xminds/
  └→ 对话中仅告知文件路径 + 统计摘要（不输出完整内容）

阶段 2.1：XMIND 校验（Validate XMIND）
  └→ 对照校验清单逐条校验 → 不通过项自动修复 → 重新校验直到通过

阶段 2.5：建议补充 XMIND（Suggest XMIND Improvements）
  └→ AI 主动检查约束规范性 + 需求完整性 → 列出建议补充项
  └→ 用户选择采纳/拒绝/调整 → 修改 XMIND → 进入阶段 3

阶段 3：用户确认 XMIND（Confirm XMIND）
  └→ 用户查看文件 → 无误则进入阶段 4
  └→ 用户要求修改 → AI 展示修改计划 → 审核通过 → 执行修改 → 立即记录修正日志

阶段 4：生成测试用例（Generate Test Cases）
  └→ 确认的 XMIND + 规则 → 测试用例 Excel 写入 output/{需求名}/testcases/
  └→ 对话中仅告知文件路径 + 统计摘要（不输出完整内容）

阶段 4.1：测试用例校验（Validate Test Cases）
  └→ 对照校验清单逐条校验 → 不通过项自动修复 → 重新校验直到通过

阶段 4.5：建议补充测试用例（Suggest Test Case Improvements）
  └→ AI 主动检查约束规范性 + 需求完整性 → 列出建议补充项
  └→ 用户选择采纳/拒绝/调整 → 修改用例 → 进入阶段 5

阶段 5：用户确认测试用例（Confirm Test Cases）
  └→ 用户查看文件 → 无误则流程完成
  └→ 用户要求修改 → AI 展示修改计划 → 审核通过 → 执行修改 → 立即记录修正日志

阶段 6：事后提炼（Post-Processing Rule Extraction）— 用户主动触发
  └→ 修正日志中同类修改 ≥ 3 次？→ 提炼为错误规则 → 必要时提出框架变更提案
```

---

## 暂停点速查

| 暂停点 | 阶段 | 等待什么 |
|-------|------|---------|
| 0.5 | 阶段 0.5 结束 | 用户确认模块识别结果和加载策略 |
| 1 | 阶段 1 结束 | 用户回答模糊问题 |
| 2 | 阶段 2 结束 | 告知文件路径，触发校验 |
| 2.1 | 阶段 2.1 结束 | 展示校验报告 |
| 2.5 | 阶段 2.5 结束 | 用户对补充建议的决策 |
| 3 | 阶段 3 | 用户确认 XMIND 或提出修改 |
| 3-修改 | 阶段 3 修改子流程 | 用户审核修改计划 |
| 4 | 阶段 4 结束 | 告知文件路径，触发校验 |
| 4.1 | 阶段 4.1 结束 | 展示校验报告 |
| 4.5 | 阶段 4.5 结束 | 用户对补充建议的决策 |
| 5 | 阶段 5 | 用户确认用例或提出修改 |
| 5-修改 | 阶段 5 修改子流程 | 用户审核修改计划 |
| 6 | 阶段 6 | 用户审批框架变更提案 |

---

## 核心原则

1. **一个文件回答一个问题**：每个文件职责单一，不跨职责写内容
2. **标记驱动，不靠位置猜**：AI 通过节点标记（🔧📄✅⚠️）识别角色，不依赖层级位置
3. **project > global**：project 层的规则优先级高于 global 层（字段级 merge，非整文件覆盖）
4. **先跑通再扩展**：框架是长出来的，不是一次性堆出来的
5. **修改前先展示**：对产出物内容的任何修改，先展示修改计划，用户审核通过后再执行
6. **即时记录 + 事后提炼**：每次用户修改立即记录到修正日志，累计 ≥ 3 次同类修改才提炼为规则

---

## 环境变量（Server 服务）

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `AI_API_KEY` | AI API 密钥（必需，兼容 OpenAI 协议的 API） | — |
| `AI_BASE_URL` | API 地址 | `https://api.deepseek.com` |
| `AI_MODEL` | 模型名称 | `deepseek-chat` |
| `ADMIN_TOKEN` | 知识库管理密码 | 自行设置 |

启动服务：
```bash
cd 项目根目录/
uvicorn server.main:app --host 0.0.0.0 --port 8000
```
