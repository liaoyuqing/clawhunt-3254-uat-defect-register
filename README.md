# UAT 缺陷登记模板与流转规则

会员空间平台 UAT 阶段使用的缺陷登记表与流转规则：一张十五列的登记表（Excel 与 Markdown 两种形态）、
一份逐状态写明进入条件与可操作角色的流转说明、一份十五字段的字段字典、五条虚构示例，
以及一个把三项验收标准变成可机器复跑的校验脚本与 36 条测试。

## 交付物清单

| 文件 | 说明 | 对应验收标准 |
| --- | --- | --- |
| `docs/uat/defect-template.xlsx` | 缺陷登记表：缺陷登记、状态流转、严重程度定义三页 | 1、2 |
| `docs/uat/defect-template.md` | 登记表的 Markdown 镜像，便于评审时直接看表 | 1 |
| `docs/uat/field-dictionary.md` | 十五个字段逐项写类型、必填、取值与校验规则 | 1 |
| `docs/uat/defect-workflow.md` | 六个状态的进入条件、可操作角色、出口与合法非法流转表 | 2 |
| `docs/uat/examples.md` | 五条虚构缺陷示例的完整字段 | 3 |
| `tools/fixtures/defects-5.json` | 五条示例的机器可读数据，登记表由它生成 | 3 |
| `tools/check_defects.py` | 校验脚本，把三项验收标准变成退出码 | 1、2、3 |
| `tests/test_template.py` | 36 条 pytest 测试，含每类断言的反向用例与可重复生成用例 | 1、2、3 |

## 目录结构

```
README.md                    本文件
requirements.txt             openpyxl 3.1.5、pytest 8.4.2
docs/uat/defect-template.xlsx
docs/uat/defect-template.md
docs/uat/defect-workflow.md
docs/uat/field-dictionary.md
docs/uat/examples.md
docs/checks/ac-evidence.log  五列证据表：AC 编号、检查项、期望、实测、证据文件
docs/checks/validate-all.log 校验脚本全量输出
docs/checks/pytest.log       pytest 输出
docs/checks/clean-run.log    全新目录与全新 venv 的复跑日志
tests/conftest.py            把 tools 目录加入模块搜索路径
tests/test_template.py
tools/uat_spec.py            十五字段、六状态、岗位白名单等规范常量
tools/build_template.py      由 fixtures 生成登记表与两份 Markdown 镜像
tools/check_defects.py       三项验收标准的机器校验
tools/normalize_log.py       把日志里的执行机路径归一化后再入库
tools/fixtures/defects-5.json
tools/reports/ac1-columns.txt
tools/reports/ac2-workflow.txt
tools/reports/ac3-examples.txt
```

## 运行环境

- Python 3.11 及以上，实测 3.11.9。
- 依赖仅 `openpyxl==3.1.5` 与 `pytest==8.4.2`，见 requirements.txt。
- 不需要数据库、外部接口、网络账号或任何密钥；本单无 mock 与接口桩，也不调用客户系统。

## 安装

Windows：

```
python -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
```

Linux 与 macOS：

```
python -m venv venv
venv/bin/python -m pip install -r requirements.txt
```

## 重新生成登记表

```
python tools/build_template.py
```

预期输出四行，末行给出字段数、示例数与状态数：

```
generated: docs/uat/defect-template.xlsx
generated: docs/uat/defect-template.md
generated: docs/uat/examples.md
fields: 15  records: 5  states: 6
```

登记表与两份 Markdown 镜像都由 `tools/fixtures/defects-5.json` 生成，改示例只改 fixtures，
避免 Excel、镜像与测试三处各写一份而对不上。

同一份 fixtures 连续生成两次得到的 xlsx 字节完全相同：`tools/build_template.py` 保存后用
`save_workbook` 重写一遍压缩包，把 `docProps/core.xml` 的修改时间和每个 zip 成员的时间戳
统一成同一个构建时间戳，抵消 openpyxl 每次保存都写当前时刻的行为。构建时间戳的取值走
`build_stamp()`：默认是固定值 2026-12-01 09:00:00，设了环境变量 `SOURCE_DATE_EPOCH`
（可复现构建的通用约定，秒级 Unix 时间）则按该时刻打戳。这样评审重跑生成脚本后
`git status` 不会出现差异，接 CI 时也能按流水线时间出包。

## 校验三项验收标准

```
python tools/check_defects.py --all
```

也可以只跑一项：`--columns` 查十五列，`--workflow` 查六个状态的进入条件与角色，`--examples` 查五条示例。
实测输出 71 条断言（AC1 30 条、AC2 17 条、AC3 24 条），每条都打印期望与实测，末两行为：

```
不通过项: 0
结果: PASS
```

退出码 0 表示全部通过，1 表示有不通过项并逐条打印期望与实测，2 表示命令行用法错误。

## 运行测试

```
python -m pytest tests -q -p no:cacheprovider
```

实测输出末行（进度点号略去）：

```
36 passed in 5.24s
```

时间随机器不同会变，判定依据是用例数 36 与退出码 0。

## 十五个字段

| 序号 | 字段 | 必填 | 取值与格式 |
| --- | --- | --- | --- |
| 1 | 编号 | 是 | DEF-加四位数字，全局唯一且连续 |
| 2 | 端口 | 是 | 运营端、会员端 |
| 3 | 模块 | 是 | 会员档案、资源对接、知识库、权限与角色、消息通知、驾驶舱 |
| 4 | 标题 | 是 | 一句现象，不超过六十字 |
| 5 | 复现步骤 | 是 | 每行以序号开头，不少于三步 |
| 6 | 预期结果 | 是 | 一句可判定的结果 |
| 7 | 实际结果 | 是 | 与预期结果逐点对应的偏差，必须与预期不同 |
| 8 | 截图或录屏 | 是 | evidence 目录下的 png、jpg 或 mp4 文件名 |
| 9 | 严重程度 | 是 | 致命、严重、一般、轻微 |
| 10 | 优先级 | 是 | P0、P1、P2、P3 |
| 11 | 提交人 | 是 | 测试岗位代号 |
| 12 | 负责人 | 是 | 模块开发代号 |
| 13 | 状态 | 是 | 新建、已确认、修复中、待复验、已关闭、不修复 |
| 14 | 复验记录 | 是 | 未复验写无，待复验写待复验，关闭写通过加版本与人，不修复写不适用 |
| 15 | 发现版本/环境 | 是 | 形如 v0.9.3 联调环境 |

类型、取值枚举、示例与逐字段校验规则见 `docs/uat/field-dictionary.md`。

验收标准第一条原文要求十五个字段，需求原文的本单范围一句里列出十四项，于是第十五项就是验收标准
直接要求的那个字段，取名为发现版本/环境，固定排在最后一列，不改变原文十四项的语义与顺序。选择这个
字段的四条依据写在 `docs/uat/field-dictionary.md` 的第十五个字段的来源一节，三处同源常量都是十五项，
改动其一会被校验脚本与测试同时拦下。

## 六个状态

| 状态 | 进入条件摘要 | 可操作角色 | 允许流出 |
| --- | --- | --- | --- |
| 新建 | 测试执行人登记，十五字段完整，复现步骤不少于三步 | 测试执行人、缺陷管理员 | 已确认、不修复 |
| 已确认 | 缺陷管理员复现成功并定档严重程度与优先级，负责人已指派 | 缺陷管理员、模块开发、产品负责人 | 修复中、不修复 |
| 修复中 | 模块开发认领并记录修复分支或提交号 | 模块开发、缺陷管理员 | 待复验、不修复 |
| 待复验 | 模块开发登记修复版本与自测结论，修复已部署 | 测试执行人、缺陷管理员 | 已关闭、修复中 |
| 已关闭 | 复验记录以通过开头，写明复验版本与复验人 | 测试负责人、缺陷管理员 | 已确认（重开） |
| 不修复 | 产品负责人与缺陷管理员会签，写明理由与替代方案 | 缺陷管理员、产品负责人 | 已确认（变更后重开） |

逐状态的进入条件、可操作角色与出口、10 条合法流转与 6 条非法流转见 `docs/uat/defect-workflow.md`；
角色条目共 13 条，全部落在五个岗位白名单内（测试执行人、缺陷管理员、模块开发、测试负责人、产品负责人）。

## 五条虚构示例

| 编号 | 标题 | 端口 | 模块 | 严重程度 | 优先级 | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| DEF-0001 | 会员列表取消行业筛选后分页仍停在第二页 | 运营端 | 会员档案 | 一般 | P2 | 已关闭 |
| DEF-0002 | 会员端提交对接申请后运营端待办列表不出现记录 | 会员端 | 资源对接 | 严重 | P1 | 待复验 |
| DEF-0003 | 活动运营角色可见并点击财务导出按钮 | 运营端 | 权限与角色 | 致命 | P0 | 修复中 |
| DEF-0004 | 会籍到期提醒在会员端重复推送三次 | 会员端 | 消息通知 | 严重 | P1 | 已确认 |
| DEF-0005 | 驾驶舱本周新增商机数与明细页相差一天 | 运营端 | 驾驶舱 | 轻微 | P3 | 新建 |

五条覆盖四档严重程度（致命 1、严重 2、一般 1、轻微 1）与五个状态，编号 DEF-0001 至 DEF-0005 连续，
十五字段 75 个取值全部非空，复现步骤每步都以序号开头（共 20 行），预期结果与实际结果 5/5 不同。
完整字段见 `docs/uat/examples.md`。

## 校验覆盖的断言

- 登记表：表头 15 列且逐字一致、示例 5 行、75/75 字段非空、编号格式与连续性、端口 2 值、模块 6 值、
  严重程度 4 档、优先级 4 档、状态 6 值、复验记录前缀与状态匹配、版本格式、步数不少于 3、预期不等于实际、
  截图路径形态、无手机号、无邮箱、状态流转页 6 行、严重程度定义页 4 行、Markdown 镜像与字段字典同步。
- 流转规则：6 个状态小节逐字一致、每节都有进入条件、可操作角色与出口、角色条目 13 条且全在白名单、
  合法边 10 条、非法边 6 条、合法与非法不冲突、除初始状态外每个状态都有合法入边、拒绝任何人可改状态。
- 示例：恰 5 条、每条键集合与十五字段一致、四档严重程度全覆盖、至少覆盖四个状态、
  说明文件里五条编号全部出现。
- 反向用例：在登记表副本上多写一列、改列名、加第七个状态、删一个状态小节、把角色改成任何人、
  加一条与非法边冲突的合法边、删一条示例、示例写第七种状态、复现步骤只写两步、预期与实际写成一样、
  提交人填手机号，十一类破坏都会让校验脚本以退出码 1 失败。

## 证据文件

| 文件 | 内容 |
| --- | --- |
| `docs/checks/ac-evidence.log` | 五列证据表：AC 编号、检查项、期望、实测、证据文件 |
| `docs/checks/validate-all.log` | `python tools/check_defects.py --all` 的完整输出 |
| `docs/checks/pytest.log` | pytest 输出，36 passed |
| `docs/checks/clean-run.log` | 全新目录加全新 venv 的安装与复跑全过程 |
| `tools/reports/ac1-columns.txt` | 只跑 `--columns` 的输出 |
| `tools/reports/ac2-workflow.txt` | 只跑 `--workflow` 的输出 |
| `tools/reports/ac3-examples.txt` | 只跑 `--examples` 的输出 |

日志入库前都过一遍 `python tools/normalize_log.py`，把执行机绝对路径归一化为 `<repo>`、`<venv>`、`<abs>`，
并用同一脚本检查残留，保证仓库里看不到任何执行机目录。

## 对接点

- 本单不调用任何客户系统接口，没有 mock 与接口桩。
- 与缺陷管理系统的对接方式：按登记表的十五列顺序导出 CSV，列名与 `docs/uat/field-dictionary.md` 逐字一致；
  导入方按第 13 列状态、第 9 列严重程度做统计即可。
- 登记表的端口、模块、严重程度、优先级、状态五列带下拉数据验证，取值只能从枚举里选，避免手工打字产生新取值。

## 数据与保密

- 五条示例全部虚构：人名用测试甲、测试乙、测试丙与开发甲、开发乙、开发丙代号，会员编号为 M-0001 形态，
  截图与录屏字段只是文件名示意，仓库不附带真实截图。
- 不含任何真实个人信息、真实企业信息、客户名称、账号、密钥或内网地址。
- 校验脚本专门断言无手机号形态与无邮箱形态字符串，防止后续补示例时把真实联系方式带进来。

## 已知限制

- Excel 的下拉数据验证只铺到第 200 行（B、C、I、J、M 五列）；超过 200 行需要重新拉一遍验证区域。
- 校验脚本按 Markdown 标题层级解析流转规则，若把状态小节从二级标题改成三级标题，需要同步改解析逻辑。
- 截图字段只校验文件名形态（evidence 目录下的 png、jpg 或 mp4），不校验文件是否真实存在，仓库不附带截图。
- 登记表是模板，不含缺陷的自动去重、趋势统计与看板；这些属于缺陷管理系统的职责，不在本单范围。
