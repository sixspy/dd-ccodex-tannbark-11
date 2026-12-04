# 鞣槽交接簿 · tannbark-11 专抄

> 接班工段长翻开鞣槽交接簿念道：**子班色牢度报告未出，却贴了正式等级签。**
> 本班按 TDD 复现事故、见红后改码、联改两端闸口并收束验证。本簿为事故专抄，
> 与应用内「工艺手册·交接簿」页的 `tb_f11` 专段同口径，禁止只改角标交差。

| 项 | 记录 |
| --- | --- |
| 工单号 | **tannbark-11** |
| 主链路 | **色牢度报告未出禁贴正式等级签** |
| 事故名 | **无报告却贴等级签**（子班在色牢度报告未出具时，于等级栏贴正式等级签） |
| 争用段 | 另起；争用键 **「报告贴签锁」** |
| 落库正确性口径 | **择甲（事务齐套闸），不与乙并用**（见「取舍段」，口径写死） |
| 等级签主键 | **必须等于已出报告号** `grade_labels.report_no PRIMARY KEY`，禁预贴、禁孤儿签 |
| 工号口令 | 按现网不动：工段长 `tanner / bark-demo`，只读 `viewer / bark-demo` |
| 库卷 | `data/tannbark.db` 现网数据与口令不动；仅经 `CREATE TABLE IF NOT EXISTS` 新增 f11 四表，测试一律用临时库 |
| 红证 | `evidence/tb_f11_red.log`（三个指定测试文件先红：8 failed + 14 errors，根因 `no such table: grade_labels` / 404 / 资产缺失） |

---

## 一、事故复现（先夹具，后见红）

夹具 **「无报告却贴等级签」** 落于 `tests/conftest.py::accident_scene`：

- 种子批次 `TAN-241120`（id=1）为「正式结批」，皮级提示等旧线索仍在；
- 对 `fastness_reports / fastness_items / grade_labels / named_mutex_locks` 清零；
- 断言现场前置：报告数 = 0、正式签数 = 0 —— 复刻子班事发状态。

先写三份红测与并发脚本，**未改一行实现即跑 pytest**，结果红（`evidence/tb_f11_red.log`）：

```
pytest tests/tb_f11_fastness.py tests/tb_f11_mirage_grade.py tests/tb_f11_race_grade.py
→ 8 failed, 2 passed, 14 errors（exit 1）
```

红因与三面事故一一对应（三面假绿分治，禁止单点救齐三红）：

1. **甲面 · 落库假绿**：`grade_labels` 表不存在、`POST /api/grade/labels` 404 ——
   对应事故现象「无报告仍增正式等级签」，由 `tests/tb_f11_fastness.py` 守；
2. **乙面 · 页面假绿**：`/api/grade/board` 与 `frontend/js/views/grade.js` 不存在 ——
   对应「等级页把无报告刷成可贴假绿」，由 `tests/tb_f11_mirage_grade.py` 守；
3. **争用面 · 双成假绿**：`mutex.LockBusyError` / `LABEL_LOCK_KEY` 不存在 ——
   对应「报告贴签锁双成」，由 `tests/tb_f11_race_grade.py` 与 `race_tb_f11_grade.py` 守。

见红之后才准改；改完同一批测试转绿（见末节证据）。

---

## 二、取舍段（落库正确性口径，择一不得混用）

本题提供两条口径，**本班择定甲，全线只走甲**；乙仅在本簿对照栏留口令，不写任何影子匣路由、不两路并用
（`tb_f11_mirage_grade.py::test_b08_chosen_path_a_forbids_shadow_box_write_routes` 以路由表 + 404 探针锁死）。

### 甲路径（本班采用）—— 报告齐套闸 × 正式等级签，同一数据库事务

- 报告端闸口 `backend/fastness_flow.py::issue_report`：色库六项必测项
  （耐摩擦干/湿 `CF-RUB-DRY/CF-RUB-WET`、耐水洗 `CF-WASH`、耐汗渍酸/碱
  `CF-PERSP-ACID/CF-PERSP-ALK`、耐光 `CF-LIGHT`）齐全且逐项达到达标线，
  报告才由「草稿」置「已出」，结论等级取六项最低评级。
- 等级签端闸口 `backend/grade_flow.py::attach_official_label`：
  先取争用键「报告贴签锁」，随后在 **`with conn:` 同一事务** 内
  `fastness_flow.require_gate(...)`（报告必须已出且齐套）→ 查重 →
  `INSERT INTO grade_labels`。任何闸失败/重复贴/异常都回滚，
  **失败则正式区不增行**。
- 落库边界可断言（测试直接数表 + 查 `PRAGMA table_info` + 外键）：
  - 无报告号 / 草稿 / 未齐套 / 连发失败后，`SELECT COUNT(*) FROM grade_labels` 恒为 0；
  - `grade_labels` 主键唯一列为 `report_no`，且外键指向 `fastness_reports.report_no`，
    孤儿签插入被 `IntegrityError` 拒绝；
  - 正路贴签后恰好 1 行且 `report_no == 报告号`，重复贴被拒仍 1 行。

### 乙路径（对照留档，本班未启用）—— 影子等级匣 + 服务端原子迁入

- 口径原文：先写入**影子等级匣**，正式等级栏升正前保持原样，随后服务端原子迁入。
- 本班未建影子表、未注册 `/api/grade/shadow*` 等写入口；其口令 `GRADE_SHADOW_BOX`
  仅在对照栏与应用内交接簿数据中登记，供后续班次如需换路时另立工单、另写红测。

> 为什么择甲：主链路要的是「报告未出 → 正式区物理上不可能有签」的可断言边界；
> 甲把闸与写捆进一个事务，失败即回滚，边界直接落在 `grade_labels` 行数与主键上，
> 最符合本题「落库边界必须可断言」。乙的影子匣会在正式区之外制造第二套等级状态，
> 与「择一不得混用」冲突，故只分栏对照、不接线。

---

## 三、争用段（另起）：争用键「报告贴签锁」

- 锁服务：`backend/mutex.py` 新增具名锁原语 `acquire_key / release_key / list_key_locks`
  与 `LockBusyError`（属 `policy.RuleError` → HTTP 400）；常量
  `LABEL_LOCK_KEY = "报告贴签锁"`；新表 `named_mutex_locks(lock_key PRIMARY KEY, holder, acquired_at)`。
- 贴签关键区：每次尝试用 `工号#随机hex` 作 holder（同工号并发不误判重入），
  `finally` 释放；锁与 `grade_labels.report_no` 主键/唯一约束构成双保险。
- 三面分治中的争用面断言：
  - `test_r02` 两连接争同一键，第二个必抛 `LockBusyError`，释放后可取；
  - `test_r03` 服务层两线程 + `Barrier(2)` + 各自独立连接并发贴同一报告：
    **恰 1 成 1 败，正式区仅 1 行**；双成则测试红；
  - `test_r04` HTTP 层两线程经 TestClient 并发双请求：恰好一个 200，
    败方状态 ∈ {400, 409}；
  - 脚本 `race_tb_f11_grade.py` 以屏障双发真实 HTTP 请求，输出 `success_count`，
    `success_count != 1` 即退出码 1 判红，并把裁决写入
    `evidence/race_tb_f11_grade.result.json`。

---

## 四、对照栏 · 口令补记（报告齐套闸 / 正式等级 / 影子等级匣）

| 口令 | 所属路径 | 含义 | 落点 |
| --- | --- | --- | --- |
| `FASTNESS_GATE` | 甲·报告端 | 报告齐套闸：六项必测项齐套且逐项达标，报告才签发为「已出」 | `POST /api/fastness/reports/{report_no}/issue`；`backend/fastness_flow.py::issue_report`；口径数据 `backend/colorlib_flow.py::evaluate` |
| `LABEL_OFFICIAL` | 甲·等级签端 | 正式等级签：闸通过后与闸检查同事务写入，主键＝已出报告号 | `POST /api/grade/labels`；`backend/grade_flow.py::attach_official_label` |
| `GRADE_SHADOW_BOX` | 乙·影子等级匣（**仅对照留档，未启用**） | 先写影子匣、正式栏升正前保持原样、服务端原子迁入 | 本班不接线；`tb_f11_mirage_grade.py::test_b08` 禁止其路由存在 |
| `报告贴签锁` | 争用段 | 贴签并发争用键，具名锁互斥，双请求恰一成 | `backend/mutex.py::acquire_key`；`race_tb_f11_grade.py` |
| 工号口令（现网不动） | 登录 | `tanner/bark-demo`（工段长，可写）、`viewer/bark-demo`（只读，贴签 401） | `fixtures/seed.json`、`backend/identity.py` |

甲/乙症状**分栏**（不混在同一断言里救齐三红）：

| 分栏 | 事故症状 | 守卫测试 | 断言口径 |
| --- | --- | --- | --- |
| 甲栏 | 无报告仍增正式等级签（落库） | `tests/tb_f11_fastness.py`（a02–a10） | 拒绝 + `grade_labels` 行数恒 0 + 主键=报告号 + FK |
| 乙栏 | 等级页把无报告刷成可贴假绿（页面/读模型） | `tests/tb_f11_mirage_grade.py`（b01–b07） | `/api/grade/board` 的 `can_label=False`、`gate_reason` 含「色牢度报告未出」；`grade.js` 按钮 `:disabled` 绑 `can_label` 且不引用 `grade_hint` |
| 争用栏 | 报告贴签锁双成 | `tests/tb_f11_race_grade.py`（r01–r05）+ `race_tb_f11_grade.py` | 并发后恰一成、正式区一行、脚本退出码 0 |

---

## 五、通读与改动清单（按钦定序）

改前逐文件通读（含既有约定）：色牢度报告服务（新建前通读了同仓 `gauge_flow.py`、
`tan_batch_flow.py` 的闸口/锁/审计范式）→ 等级签服务（同范式）→ 锁争用服务
`backend/mutex.py` → 工序总览服务（`store.stats` + `frontend/js/views/dashboard.js`）
→ 报告页、等级页（通读 `frontend/js/views/gauge.js`、`handbook.js` 与壳 `app.js/api.js/index.html`）
→ 三个指定测试文件由本班按题面新建并先红。五页齐备：

1. **报告页** `frontend/js/views/fastness.js`（页序起手：报告台账、新建、六项录项、齐套明细、签发）；
2. **等级页** `frontend/js/views/grade.js`（看板闸口真值、贴签按钮、正式区台账）；
3. **色库页** `frontend/js/views/colorlib.js`（六项标准/评级带/色卡）；
4. **总览页** `frontend/js/views/dashboard.js`（f11 闸口卡片 + 无报告红面计数）；
5. **登录页** `frontend/js/app.js` 登录盒（工号口令不变）。

后端联改两端闸口：

- `backend/store.py`：新增四表 + 连接 `busy_timeout=5000`；
- `backend/colorlib_flow.py`：色库与齐套评定（新）；
- `backend/fastness_flow.py`：色牢度报告服务（新，报告端闸）；
- `backend/grade_flow.py`：等级签服务（新，甲事务闸 + 看板防假绿）；
- `backend/mutex.py`：具名「报告贴签锁」；
- `backend/overview_flow.py`：工序总览聚合（新）；
- `backend/domain_ref.py`：手册 `tb_f11` 交接专段（甲乙对照 + 口令）；
- `app.py`：`/api/colorlib`、`/api/fastness/*`、`/api/grade/board|labels` 路由，
  `/api/dashboard` 改走总览服务，`/api/meta` 补第三条不变量；f11 写路由每请求独立连接；
- 前端：`api.js` 增客户端；`index.html` 挂三页脚本；`app.js` 注册组件并按
  报告(step6) → 等级(step7) → 色库(step8) 排序导航与模板分支；`dashboard.js`、
  `handbook.js`、`css/tannbark.css` 联改；
- 测试与脚本：`tests/conftest.py`、`tests/tb_f11_fastness.py`、
  `tests/tb_f11_mirage_grade.py`、`tests/tb_f11_race_grade.py`、
  `race_tb_f11_grade.py`、`pytest.ini`（收集 `tb_f11_*.py`）；
- 本簿 `HANDOVER_tb_f11.md`。

**本班独核收束**：tannbark-11 的「色牢度报告未出禁贴正」全部由本工单自有夹具
（`accident_scene` + 自有临时库）与自有三份测试断言，未借邻题（如厚度检/封存/发运）
夹具代过；`tests/test_smoke.py` 原有用例保持全绿。

**页序核验**：实际 HTTP/页面核验按 **报告页起手**（登录 → `/api/fastness/reports`
建报告/录项/签发 → 报告页资产）→ **再核等级页**（`/api/grade/board` 红态→可贴→贴签→
已贴）→ 色库页 → 总览页 → 登录页 的顺序留痕于 `evidence/`。

---

## 六、红→绿证据（本班实跑留痕）

- **先红**：`evidence/tb_f11_red.log` —— 未写实现前跑三个指定文件：
  `8 failed, 2 passed, 14 errors`（exit 1）。红因：`sqlite3.OperationalError: no such table: grade_labels`、
  `/api/grade/*` 404、`grade.js/fastness.js/colorlib.js` 资产 404、`mutex.LockBusyError` 缺失、本簿不存在。
- **转绿**：`evidence/tb_f11_green.log` —— 同一批三个文件 verbose 全量：
  **24 passed**（fastness 10 + mirage_grade 9 + race_grade 5），逐条 PASSED 留名。
- **全量回归**：`evidence/tb_f11_full_pytest.log` —— `pytest -q` 含原 `tests/test_smoke.py`：
  **30 passed**（venv 与系统 Python `python3 -m pytest` 各跑一遍均绿；争用文件连跑 10 轮每轮 5 passed，无抖动）。
- **并发双请求脚本**：`race_tb_f11_grade.py` 实跑（自起 127.0.0.1:13241 隔离服务 + 临时库）：
  `evidence/race_tb_f11_grade.log`、`evidence/race_tb_f11_grade.result.json` ——
  P1 已出报告双发 **success_count=1（恰一成，败方 400 重复贴/锁）**；
  P2 无报告双发 **success_count=0（双拒：锁占用 + 色牢度报告未出）**；
  落库边界 `grade_labels` 该报告恰好 1 行、`lock_key=报告贴签锁`；脚本退出码 0、裁决 PASS。
- **五页真实 HTTP 按序走查**：`evidence/tb_f11_page_walk.log` —— 真实 uvicorn(13242, 临时库) + curl，
  按 登录页 → 报告页（建报告/录六项/签发得 3-4 级）→ 等级页（贴前 can_label=true → 贴签 200、
  主键=报告号 → 重复贴 400 → 贴后 LABELLED 禁用 → 无报告 400 含「色牢度报告未出」）
  → 色库页（六项齐备）→ 总览页（计数/甲口径）→ viewer 401/meta 不变量，**39 项断言全 PASS、exit 0**。
- **前端真实渲染校验**（jsdom + Vue 3.5.13 全量构建）：
  `evidence/vue_views_mount_check.log` —— 13 个视图组件全部真实挂载成功、关键文案齐全
  （含 handbook 用真实 `tb_f11` 交接数据渲染甲乙两栏与四口令）；
  `evidence/vue_shell_mount_check.log` —— api.js+全部视图+app.js 整壳打包挂载，
  模拟登录后导航顺序为 `总览 → … → 6．色牢度报告 → 7．正式等级签 → 8．色库 → …`，
  逐页点击渲染正确、退出回登录，**console 关键运行时错误 0、SHELL_MOUNT_OK**；
  全部 JS 通过 `node --check`，脚本通过 `py_compile`。
- **库卷边界**：`data/tannbark.db` 全程未被测试/走查/脚本触碰（所有运行均用 `tmp_path`/`/tmp`/
  evidence 下临时库并注入 `TANNBARK_DB`）；事后核验现网库仍为原 18 张表、mtime 停在环境初始化时刻、
  `tanner` 口令与种子批次原样。f11 四表仅在应用启动 `bootstrap()` 时以 `CREATE TABLE IF NOT EXISTS` 迁移。

**收束结论**：tannbark-11 主链路「色牢度报告未出禁贴正式等级签」以**甲路径**落地，
落库边界可断言（失败正式区零行、主键=报告号、FK 禁孤儿）、争用键「报告贴签锁」双成被证伪、
等级页假绿被分栏测试与真实挂载钉死；交接簿已另抄事故「无报告却贴等级签」与争用键，
对照栏补齐 `FASTNESS_GATE` / `LABEL_OFFICIAL` / `GRADE_SHADOW_BOX` / `报告贴签锁` 口令，
甲乙症状分栏、页序报告起手再核等级，本班独核未借邻题夹具。
