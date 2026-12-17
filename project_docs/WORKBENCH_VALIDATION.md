# 叙衡工作台验收记录

2026-12-17，在 733c4f18 上开发，使用 Windows 11、AMD64 Family 25 Model 97、Python 3.13.16、Node 24 和无头 Edge。测试使用隔离数据库。没有发送真实付费请求。

## 人物与示例

- F07 用 `python -m pytest tests/unit/application/audit/test_character_identity.py -q` 验证同名和共享别名转人工核对，跨书拒绝，关系、人物事实、记忆与伏笔关联迁移，冲突逐项选择，过期预览拒绝，重复提交、合并撤销和修改后拒绝撤销。旧导入档案通过原人物编号的哈希匹配，手动档案须确认导入。审校历史保留原快照。只更新结构化引用，正文及自由文本描述由作者修改。
- F13 在作品库选「体验审校示例」。首次创建三章、两名人物、一条关系和一条伏笔，进入第二章核对原文。单元测试覆盖重复导入保留编辑及标识冲突拒绝。浏览器用例 `zz-example.spec.ts` 验证进入报告、人物预览和确认改名。独立用例覆盖模型配置、模拟 AI 审校、用量及报告导出。无密钥可操作本地示例，配置提示见「第一次使用？从示例开始」。

## 索引和召回

- F08 复跑 [11 项索引检查](INDEX_VALIDATION.md)。词法索引按章增量发布，向量按作品、文本、模型指纹复用。模型代理由固定响应替代，未测试外部服务质量。
- F09 使用 `python scripts/validation/lexical_benchmark.py --output project_docs/RECALL_VALIDATION.json` 的默认规模及原始阈值。[原始结果](RECALL_VALIDATION.json)覆盖 300 章、1,213,003 字符，索引 20.74 秒。30 条精确线索全部进入前六，30 条原文定位正确，跨书或未来章节泄漏 0 次。热查询 P95 为 9.44 毫秒。专项测试另验摘要仅辅助排序，来源仍为已完成的前序正文。合成线索结果不代表开放式语义召回质量。

## 长章节与图谱

运行 `npm --prefix frontend run test:e2e -- f12-large`。固定 100,000 字符，计时从 Playwright 按键到命令返回，连续 20 次按键取排序第 19 次并校验最终长度。图谱模拟 2,000 人与 5,000 条边，首屏 100 人，从导航开始计时到控件与节点统计就绪。桌面及 390px 下均验证定位、展开一层、恢复概览，页面宽度未超过 390px。

| F12 检查 | 单独执行 | 全套执行 |
| --- | ---: | ---: |
| 一次填入整章并核对 | 23.93 秒 | 25.39 秒 |
| 单次输入 P95 | 59 毫秒 | 63 毫秒 |
| 图谱可操作 | 1.85 秒 | 2.38 秒 |
| 桌面筛选 | 97 毫秒 | 99 毫秒 |
| 窄屏筛选 | 64 毫秒 | 70 毫秒 |

一次性填入整章仍需等待。数据包含自动化开销，未测物理屏幕显示延迟。

## 任务与交付

F15 使用 `python -m pytest tests/unit/application/audit/test_operations.py tests/unit/engine/test_durable_aftermath.py -q`。审校任务原子登记，第二个管理器可观察活跃任务，45 秒心跳过期会停止自动重发，拒绝旧执行者覆盖已中断状态。两个独立进程竞争同一本书的章后任务，只有一个领取成功。托管执行器按作品使用操作系统互斥锁，进程退出后可再次获取。索引仍按作业标识、正文和向量批次令牌保护。跨调度器的统一租约和所有业务写入的迟到结果隔离尚未完整验证，F15 保持进行中。

F14 将叙衡版本统一为 0.10.0，上游基础为 PlotPilot 4.7.2。CI 增加版本校验。提交 `675cb646` 的 [GitHub Actions 双平台验收](https://github.com/pinhaofan1/xuheng/actions/runs/49988937508) 在 Windows 和 Ubuntu 均通过，包含安装依赖、版本检查、后端单元测试、离线评估、前端构建、20 个浏览器场景及交付包解压启动和恢复。F01 等待原未知用量核对，F05 等待独立人工标注，均未勾选。

## 本地交付检查

功能提交 `fc97236c`，后续调整 Windows 进程退出测试，按守护进程轮询方式等待操作系统释放文件锁。重复竞争时仍断言只有一个执行者。

- `python -m pytest tests/unit -q` 通过 1,852 项，跳过 7 项，45 条警告。
- `npm --prefix frontend run build` 通过，`npm --prefix frontend run test:e2e` 通过 20 个场景。
- `python scripts/evaluation/evaluate_xuheng.py --output .validation/offline-evaluation.json` 在固定规则样本中检出 24 条，误报 3 条，漏报 2 条，27 条证据均可定位。
- `python scripts/sync_release_version.py --check` 和 `python scripts/sync_progress.py --check` 通过。
- `python scripts/package_xuheng.py` 打包后，用 `python scripts/smoke_xuheng_package.py .release/Xuheng-browser-0.10.0.zip` 检查清单、解压启动、未配置模型的离线审校和隔离双库恢复，均通过。

## 冷启动复测

将长文编辑和大图谱拆成独立的浏览器场景。分开后裸导航曾耗时 3.48 至 4.15 秒。移除外部字体加载、跳过普通浏览器中的桌面 IPC 初始化、并行获取人物和知识数据并异步加载图表组件后，生产构建与本地 21 个浏览器场景通过。10 万字填入并核对耗时 26.11 秒，按键 P95 为 60 毫秒。

运行 `npm --prefix frontend run test:e2e -- f12-large --grep "navigate 2000" --repeat-each=3`。三次从新页面导航开始，到图谱筛选控件和节点统计就绪分别为 541、425、426 毫秒，到画布可见分别为 551、435、436 毫秒。数据来自本机 Playwright 拦截的固定人物与关系响应，未计入远程数据库或模型开销。
