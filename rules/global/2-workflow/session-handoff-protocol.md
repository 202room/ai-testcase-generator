# 会话交接协议

> 本协议定义 XMind 轨道（Session A）与 Excel 轨道（Session B）之间的交接机制，用于大幅减少上下文 Token 消耗。
>
> **v2 更新**：Session A 现已采用两级加载策略（Stage 0 加载摘要 + Stage 0.5 按需加载原文），Session A 自身 token 也有显著下降。

---

## 一、为什么需要交接

当前框架采用两级加载策略后：
- **Session A Stage 0**：加载摘要文件 + 必选核心 ≈ **40-50K tokens**（原来 ~130K）
- **Session A Stage 0.5**：按需加载 PRD 涉及模块的原文 ≈ **10-60K tokens**（视 PRD 范围）
- **Session A Stage 2**：加载方法论 + 模板 ≈ **额外 25K tokens**
- **Session A 合计**：约 **75-135K tokens**（原来 ~185-215K，减少 30-60%）

Session B 保持不变，Stage 4-6 的上下文约 **37-70K tokens**。

整体 Pipeline 累计 Token 消耗从 ~220-285K 降至 ~112-205K，减少约 **30-50%**。

---

## 二、会话划分

```
Session A（XMind 轨道）：Stage 0 → 1 → 2 → 2.1 → 2.5 → 3
    ↓ 写入交接文件
Session B（Excel 轨道）：加载交接文件 + Excel 规则 → Stage 4 → 4.1 → 4.5 → 5 → 6
```

---

## 三、交接文件格式

交接文件路径：`output/{需求名称}/xmind_handoff.md`

AI 在 Stage 3 用户确认 XMind 后，**必须**按以下模板生成交接文件：

```markdown
# XMind → Excel 交接文件

## 元数据
- 需求名称：{需求名称}
- XMind 文件路径：output/{需求名称}/xminds/{需求名称}.xmind
- XMind 校验结果：PASSED（Stage 2.1）
- 建议补充状态：
  - 采纳：{列出 Stage 2.5 采纳的建议}
  - 拒绝：{列出 Stage 2.5 拒绝的建议}
- 用户修改（Stage 3）：{用户在确认环节提出的修改摘要，无修改则填"无"}

## 模块-子模块映射
| 模块 (📦) | 子模块 (📦) | 用例数（正向/反向） |
|-----------|------------|-------------------|
| {模块1} | {子模块1}, {子模块2} | 正向{N} / 反向{N} |
| {模块2} | {子模块3} | 正向{N} / 反向{N} |

## 适用业务规则
{从 project/project-knowledge-base/{平台}/project-rules.md 中，复制与本 PRD 涉及模块直接相关的业务规则。仅复制相关行，不要复制全部。格式保持原表格格式。}

## 适用异常约定
{从 project/project-knowledge-base/{平台}/api-exception-convention.md 中，复制与本 PRD 涉及模块直接相关的异常约定。仅复制相关行，不要复制全部。格式保持原表格格式。}

## Excel 生成注意事项
- {用户在 Stage 1-3 期间提出的特殊约束或决策}
- {已知的边界情况或偏离标准模式的说明}
- {其他 Session B 需要知道但无法从 XMind 文件中获取的上下文}
```

---

## 四、交接文件生成检查清单

AI 在写入交接文件前，**必须**逐项确认以下内容已包含：

- [ ] **元数据**：需求名称、XMind 文件路径、校验结果完整
- [ ] **模块-子模块映射**：覆盖 XMind 中所有 📦[模块] 和 📦[子模块] 节点，用例数统计准确
- [ ] **适用业务规则**：已从 project-rules.md 复制所有与本 PRD 模块相关的规则（不遗漏）
- [ ] **适用异常约定**：已从 api-exception-convention.md 复制所有与本 PRD 模块相关的约定
- [ ] **Excel 生成注意事项**：已记录用户在 Stage 1-3 期间的所有特殊决策和约束
- [ ] **建议补充状态**：已记录 Stage 2.5 每条建议的采纳/拒绝状态

---

## 五、Session B 文件加载清单

Session B 只加载以下文件，**不要加载项目知识库的大文件**：

```
1. output/{需求名称}/xmind_handoff.md                        ← 交接文件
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

**Session B 不加载的文件及原因**：

| 不加载的文件 | 原因 |
|---|---|
| project-overview-summary.md (~6K) | 页面骨架对 Excel 生成无意义 |
| project-overview.md (158K) | Excel 生成从磁盘读取 XMind XML，页面布局细节无关 |
| module-tree-summary.md (~18K) | 模块层级已在交接文件和 XMind XML 中 |
| module-tree.md (76K) | 模块-页面层级已在交接文件和 XMind XML 中 |
| project-rules-summary.md | 规则摘要对 Excel 生成精度不够 |
| project-rules.md (37K) | 相关子集已提取到交接文件 |
| 测试方向种子 | 种子方向匹配在 Stage 2 完成（已整合到 scenario-design-strategy.md 检查7） |
| xmind-correct-template.md (15K) | XMind 模板对 Excel 生成无意义 |
| api-exception-convention.md (12K) | 相关子集已提取到交接文件 |
| global-rules-master.md (10K) | Session B 不需要完整的加载顺序规则 |
| xmind-error-rules.md (6K) | XMind 校验已完成 |
| 4 个 methodology 文件 (~25K) | 场景设计方法在 Stage 2 已应用 |
| 3 个 feature 文件 (7K) | 差异已在 XMind 中体现 |
| product-requirement/interpretation-rules.md (9K) | PRD 解读在 Stage 1 完成 |
| project-rules-master.md (5K) | Session B 不需要项目层主控规则 |

**如果 Session B 在执行中需要上述文件的信息**，可以按需读取特定文件（Claude CLI 支持随时读取文件），但不要在初始化时预加载。

---

## 六、Session B 的按需回退机制

Session B 在生成 Excel 过程中，如果遇到交接文件未覆盖的场景，应：

1. **优先读取 XMind 文件**：从磁盘的 `.xmind` 文件中获取结构信息
2. **按需读取项目文件**：如果 XMind 文件中缺少上下文（如某个业务规则的详细定义），再读取对应的项目文件
3. **标记缺失**：如果按需读取后仍有信息缺失，在 Excel 输出中标记「⚠️ 需人工确认」

---

## 七、兼容性说明

- **单会话模式仍可用**：如果用户在同一个对话中要求从 Stage 0 执行到 Stage 6，框架仍然支持，不需要拆分会话
- **双会话模式是优化选项**：用户可以选择在 Stage 3 后断开，在新会话中继续 Stage 4，以节省 Token
- **交接文件是幂等的**：无论是否切换会话，交接文件都会在 Stage 3 后生成，作为 XMind 阶段的归档摘要
