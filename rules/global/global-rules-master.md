# 全局规则总则

> **Author**: 早睡早起的刘某超某杰
> **Framework**: test-case-generation-framework
> **License**: Proprietary. All rights reserved. Unauthorized reproduction prohibited.

---

## 一、信息加载顺序（两级加载策略）

AI 在执行生成任务时，必须采用**两级加载策略**：先加载摘要文件快速理解全貌，再根据 PRD 涉及的模块按需加载原文详情。

### 会话 A（XMind 轨道）：Stage 0 → 0.5 → 1 → 2 → 2.1 → 2.5 → 3

#### Stage 0 初始化：加载必选核心 + 全部摘要文件

```
─── 必选核心（始终加载） ───

1. product-requirement/requirement-interpretation-rules.md    ← 学会怎么读PRD（含功能模块→子模块提取规则）

─── 项目层：摘要文件（替代原文，大幅减少 token） ───

2. project/project-knowledge-base/{平台}/project-overview-summary.md   ← 页面骨架概览（~6K，替代 158K 原文）
3. project/project-knowledge-base/{平台}/module-tree-summary.md        ← 功能模块层级骨架（~18K，替代 76K 原文）
4. project/project-knowledge-base/{平台}/project-rules.md             ← 业务规则（直接加载原文，37K）

─── 项目层：小文件（直接加载原文） ───

5. project/project-knowledge-base/{平台}/api-exception-convention.md ← 知道项目特有的异常处理方式
6. project/project-features/platform-differences.md                   ← 知道国内/海外平台差异
7. project/project-features/device-differences.md                     ← 知道门铃/非门铃设备差异
8. project/project-features/model-differences.md                      ← 知道 iOS/Android/鸿蒙差异

─── 全局层：仅加载必要文件 ───

10. global/1-structure-spec/xmind-structure-spec.md      ← 知道XMIND合法格式
11. global/1-structure-spec/testcase-structure-spec.md   ← 知道测试用例8要素规范
12. global/2-workflow/main-flow.md                       ← 知道完整流程步骤
13. global/2-workflow/interaction-protocol.md             ← 知道每个暂停点怎么提问
14. global/2-workflow/suggestion-rules.md                ← 知道校验检查项和建议补充规则

─── 以下文件延迟加载，不在 Stage 0 加载 ───

⏳ global/3-methodology/*                                 ← Stage 2 开始时加载
⏳ global/4-templates/xmind-correct-template.md           ← Stage 2 开始时加载
⏳ global/4-templates/xmind-error-rules.md                ← Stage 2 开始时加载
⏳ global/4-templates/testcase-correct-template.md        ← Session B 加载
⏳ global/4-templates/testcase-error-rules.md             ← Session B 加载
⏳ project/.../project-overview.md（原文）                ← Stage 0.5 后按需加载
⏳ project/.../module-tree.md（原文）                     ← Stage 0.5 后按需加载
⏳ project/.../project-rules.md（原文）                   ← Stage 0.5 后按需加载
```

#### Stage 0.5：PRD 模块识别 → 动态加载原文详情

> **这是 token 优化的关键步骤**：在 Stage 1 解读 PRD 后，通过 requirement-index.md 识别 PRD 涉及的功能模块，仅加载对应的原文段落。

**执行流程**：

1. 读取 PRD 后，通过 requirement-index.md 识别涉及的功能模块列表（如：`[配网, 直播页, 设备设置]`）
2. 如果能判断出涉及的模块范围 → 按需加载对应模块的摘要/原文
3. 如果无法判断 → 加载全部模块的摘要/原文
4. 不涉及的模块 → 不加载（token 节省）

| 模块涉及范围 | 加载策略 |
|---|---|
| PRD 涉及 ≤3 个模块 | 加载 `project-overview.md` 中对应页面的段落文件（po-*.md），不加载整文件 |
| PRD 涉及 >3 个模块 | 加载完整 `project-overview.md` 原文 |
| 涉及业务规则 | 加载 `project-rules.md` 原文中对应章节 |
| 涉及模块层级详情 | 加载 `module-tree.md` 原文中对应分支 |

**输出格式**（Stage 0.5 结束时声明）：

```
📋 Stage 0.5 模块识别结果：
- PRD 涉及模块：[配网, 直播页, 设备设置]
- 已加载详情：project-overview.md → 配网段落 + 直播页段落 + 设备设置段落
- 已加载规则：project-rules.md → 1.2配网与连接 + 1.4录像与回放
- 未加载（token 节省）：首页/云回放/消息/我的/智能算法/单机模式 段落
```

#### Stage 2 开始时：加载方法论和模板

```
15. global/3-methodology/method-selection-strategy.md    ← 场景设计方法选择
16. global/3-methodology/scenario-design-strategy.md     ← 场景展开策略
17. global/3-methodology/exception-library.md            ← 系统级异常场景
18. global/3-methodology/testcase-design-methods.md      ← 5种经典设计方法
19. global/4-templates/xmind-correct-template.md         ← XMIND正确示例
20. global/4-templates/xmind-error-rules.md              ← XMIND禁止模式
```

### 会话 B（Excel 轨道）：Stage 4 → 4.1 → 4.5 → 5 → 6

> 💡 **Token 优化**：Session B 仅加载 Excel 生成所需的规则文件，不加载项目知识库的大文件。必要信息已通过交接文件 `xmind_handoff.md` 传递。详见 `global/2-workflow/session-handoff-protocol.md`。

```
1. output/{需求名称}/xmind_handoff.md                        ← 交接文件（首先读取）
2. global/1-structure-spec/testcase-structure-spec.md         ← Excel 8要素规范
3. global/1-structure-spec/xmind-structure-spec.md            ← 模块→Excel列映射（§四）
4. global/4-templates/testcase-correct-template.md            ← 正确示例
5. global/4-templates/testcase-error-rules.md                 ← 错误预防
6. global/2-workflow/main-flow.md                             ← 流程步骤
7. global/2-workflow/interaction-protocol.md                  ← 暂停点模板
8. global/2-workflow/suggestion-rules.md                      ← 校验+建议规则
9. global/5-feedback-evolution/testcase-correction-log.md     ← 修正日志
10. global/5-feedback-evolution/rule-extraction-strategy.md   ← 提炼规则
11. global/5-feedback-evolution/framework-change-proposal.md  ← 变更提案
```

**原则**：先理解"测什么"（summary + 按需加载详情），再理解"怎么表达"（global）。

---

## 二、每个阶段调用的文件清单

> 以下列出每个阶段**必须参考**的规则文件。标注 📄摘要 的文件使用 summary 版本，标注 📖原文 的文件按 Stage 0.5 识别结果按需加载。

### 阶段 0：初始化

| 文件 | 用途 |
|------|------|
| `requirement-interpretation-rules.md` | 学会读 PRD |
| `project-overview-summary.md` 📄摘要 | 页面骨架快速概览 |
| `module-tree-summary.md` 📄摘要 | 模块层级骨架 |
| `project-rules.md` | 业务规则全文（119条规则+产品逻辑+数据规则） |
| `api-exception-convention.md` | 异常处理方式 |
| `scenario-design-strategy.md` | 子模块类型→测试方向种子（检查7） |
| `platform-differences.md` | 平台差异 |
| `device-differences.md` | 设备差异 |
| `model-differences.md` | 机型差异 |
| `xmind-structure-spec.md` | XMIND 合法格式 |
| `testcase-structure-spec.md` | 8要素规范 |
| `main-flow.md` | 完整流程步骤 |
| `interaction-protocol.md` | 暂停点模板 |
| `suggestion-rules.md` | 校验+建议规则 |

### 阶段 0.5：PRD 模块识别（新增）

| 文件 | 用途 |
|------|------|
| `project-overview.md` 📖原文（按需） | PRD 涉及页面的详细组件信息 |
| `module-tree.md` 📖原文（按需） | PRD 涉及模块的详细子模块 |
| `project-rules.md` 📖原文（按需） | PRD 涉及模块的详细业务规则 |

**加载策略**：
- PRD 涉及 ≤3 个模块 → 仅加载原文中对应段落/章节
- PRD 涉及 >3 个模块 → 加载完整原文
- 不涉及的模块 → 不加载（token 节省）

### 阶段 1：需求解读

| 文件 | 用途 |
|------|------|
| `requirement-interpretation-rules.md` | 提取功能模块→子模块层级、功能点清单、模糊表述处理 |
| `requirement-index.md` 🆕（~2K） | 模块名/子模块名/页面名的存在性快速查表，阶段1专用 |

> 💡 **Token 优化**：阶段1只用 requirement-index.md（2K）做名字存在性判断，不加载 module-tree-summary.md（18K）或 module-tree.md（93K）。功能详情在阶段2按需加载。测试方向种子已整合到 scenario-design-strategy.md 的检查7中，阶段2按需使用。

### 阶段 2：生成 XMIND

| 文件 | 用途 |
|------|------|
| `xmind-structure-spec.md` | XMIND合法结构、模块→子模块映射、前置条件规则、冲突处理 |
| `xmind-correct-template.md` ⏳延迟加载 | XMIND正确示例（few-shot） |
| `xmind-error-rules.md` ⏳延迟加载 | XMIND禁止模式（预防错误） |
| `method-selection-strategy.md` ⏳延迟加载 | 场景设计方法选择 |
| `scenario-design-strategy.md` ⏳延迟加载 | 场景展开策略（6项检查清单） |
| `exception-library.md` ⏳延迟加载 | 系统级异常场景补充 |
| `testcase-design-methods.md` ⏳延迟加载 | 5种经典设计方法参考 |
| `project-overview.md` 📖原文（按需） | 页面清单、跳转关系 |
| `module-tree.md` 📖原文（按需） | 模块→子模块层级 |
| `project-rules.md` 📖原文（按需） | 业务规则约束 |
| `api-exception-convention.md` | 异常处理方式 |
| `scenario-design-strategy.md`（检查7） | 子模块类型→测试方向种子映射表 |
| `platform-differences.md` | 平台差异场景 |
| `device-differences.md` | 设备差异场景 |
| `model-differences.md` | 机型差异场景 |

### 阶段 2.1：XMIND 校验

| 文件 | 用途 |
|------|------|
| `global/2-workflow/suggestion-rules.md` | 校验检查清单 XM-A1~A10（维度A） |
| `global/1-structure-spec/xmind-structure-spec.md` | 校验的结构规范依据 |
| `global/4-templates/xmind-error-rules.md` | 校验的禁止模式依据 |

### 阶段 2.5：建议补充 XMIND

| 文件 | 用途 |
|------|------|
| `global/2-workflow/suggestion-rules.md` | 建议补充规则（维度B） |
| `product-requirement/requirement-interpretation-rules.md` | 对照需求解读的功能点清单检查完整性 |
| `global/3-methodology/scenario-design-strategy.md` | 对照子模块类型方向种子检查覆盖度 |

### 阶段 3：用户确认 XMIND

| 文件 | 用途 |
|------|------|
| `global/2-workflow/interaction-protocol.md` | 暂停点3的提问模板 |
| `global/5-feedback-evolution/xmind-correction-log.md` | 记录人工修改差异 |

### 阶段 4：生成测试用例

| 文件 | 用途 |
|------|------|
| `global/1-structure-spec/testcase-structure-spec.md` | 8要素规范、映射规则 |
| `global/4-templates/testcase-correct-template.md` | 8列格式正确示例 |
| `global/4-templates/testcase-error-rules.md` | 用例禁止模式（预防错误） |
| `global/1-structure-spec/xmind-structure-spec.md` | 模块→子模块→8列的映射依据（§四） |

> 💡 **会话 B 可选断点**：Stage 4 可在独立会话中执行，仅需加载上述 4 个文件 + 交接文件。详见 `session-handoff-protocol.md`。

### 阶段 4.1：测试用例校验

| 文件 | 用途 |
|------|------|
| `global/2-workflow/suggestion-rules.md` | 校验检查清单 TC-A1~A16（维度A） |
| `global/1-structure-spec/testcase-structure-spec.md` | 校验的结构规范依据 |
| `global/4-templates/testcase-error-rules.md` | 校验的禁止模式依据 |
| `global/4-templates/testcase-correct-template.md` | 校验的格式正确依据 |

### 阶段 4.5：建议补充测试用例

| 文件 | 用途 |
|------|------|
| `global/2-workflow/suggestion-rules.md` | 建议补充规则（维度B） |
| `product-requirement/requirement-interpretation-rules.md` | 对照需求解读的功能点清单检查完整性 |
| `global/3-methodology/scenario-design-strategy.md` | 对照子模块类型方向种子检查覆盖度 |

### 阶段 5：用户确认测试用例

| 文件 | 用途 |
|------|------|
| `global/2-workflow/interaction-protocol.md` | 暂停点5的提问模板 |
| `global/5-feedback-evolution/testcase-correction-log.md` | 记录人工修改差异 |

### 阶段 6：事后提炼

| 文件 | 用途 |
|------|------|
| `global/5-feedback-evolution/xmind-correction-log.md` | 读取XMIND修正日志 |
| `global/5-feedback-evolution/testcase-correction-log.md` | 读取测试用例修正日志 |
| `global/5-feedback-evolution/rule-extraction-strategy.md` | 提炼阈值和流程 |
| `global/5-feedback-evolution/framework-change-proposal.md` | 框架变更提案 |
| `global/4-templates/xmind-error-rules.md` | 提炼结果写入（XMIND错误规则） |
| `global/4-templates/testcase-error-rules.md` | 提炼结果写入（用例错误规则） |

---

## 三、优先级规则

当 project 层规则和 global 层规则冲突时：

```
project > global

具体：
- project/project-knowledge-base/project-rules.md  覆盖  global/3-methodology/ 中的通用假设
- project/project-knowledge-base/api-exception-convention.md 覆盖 global/3-methodology/exception-library.md 中的通用处理
- project/project-features/ 覆盖 global/ 中关于平台/设备的默认行为
```

如果 project 层文件为空或不存在 → 使用 global 层的默认规则。

## 四、术语定义

| 术语 | 定义 | 对应 XMIND 标记 | 对应 Excel 列 |
|------|------|-----------------|---------------|
| 功能模块 | 需求的顶层功能分区 | `📦 [模块]` | 功能模块列 |
| 子模块 | 功能模块下的细分子功能，测试的基本组织单元 | `📦 [子模块]` | 子模块列 |
| 前置条件 | 执行测试前必须满足的系统状态 | `🔧 [前置条件]` | 预置条件列 |
| 用例名称 | 一个可独立执行的测试场景描述，从名称关键词自动判断测试方向 | `📝 [用例名称]` | 用例标题列 + 测试方向列 |
| 操作步骤 | 测试人员执行的编号递增动作序列 | `📋 操作步骤` | 操作步骤列 |
| 预期结果 | 与操作步骤一一对应的预期表现 | `✅ 预期结果` | 预期结果列 |
| 用例 | 从 📦[模块]→📦[子模块]→🔧[前置条件]→📝[用例名称]→📋操作步骤→✅预期结果 的一条完整路径，对应 Excel 中的一行 | — | Excel 中的一行 |
| 测试方向 | 正向或反向，从用例名称关键词自动判断（含"失败/异常/超时/边界/不可/未/无效/错误"→反向，其余→正向） | — | 测试方向列 |
| 建议补充 | AI 在生成 XMIND/用例后，基于约束规则和需求完整性，主动向用户推荐的补充内容 | — | 对话中展示 |

## 五、AI 行为准则

1. **读完规则再动手**：生成任何内容前，必须先加载所有相关规则文件
2. **遇到模糊不猜测**：PRD 中不明确的信息，标记「需人工确认」而不是自行编造
3. **生成后必校验**：输出 XMIND 和测试用例后，对照校验清单逐条校验，输出校验报告
4. **修改前先提案**：任何对框架文件本身的修改，必须先写入 `5-反馈与进化/framework-change-proposal.md`，等用户审批
5. **修改产出物前先展示**：对 XMIND 和测试用例内容的任何修改，在写入文件前必须先把修改计划展示给用户，审核通过后再执行。修改计划应包含：修改位置、修改前内容、修改后内容、修改原因
