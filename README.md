# ruoyi-enterprise-qa（真实 ToB 企业级全栈系统自动化测试与性能定界工程）

基于真实开源企业全栈系统 **RuoYi-Vue（SpringBoot 4 + Vue 3 + MySQL 8.0 + Redis 7）** 独立构建的分层自动化测试、Docker Jenkins CI/CD 与全栈性能定界工程（**27 条全栈用例**：23 条高并发后端/安全/缓存/审计用例 + 4 条 Playwright Vue3 POM 端到端与混合提速用例）。

## 核心工程架构与亮点（六阶段完整落地）
- **核心封装与可观测基础设施（`core/`、`utils/`）**：
  - `core/api_client.py`：`RuoyiClient` 集成 Redis 自动读图形验证码拿 JWT、`urllib3.Retry(502/503/504)` 指数退避重试、结构化耗时日志与 Allure JSON/二进制报文自动挂载；
  - `core/mysql_client.py`：`PyMySQL` + `DictCursor` + `%s` 参数化防 SQL 注入 + 显式事务 `commit()`；
  - `core/redis_client.py`：直读 `captcha_codes:<uuid>`（`.strip('"')` 兼容 Java FastJson2 序列化）及在线会话/风控 Key 断言；
  - `utils/data_factory.py` & `utils/xlsx_parser.py`：`Faker` 动态数据工厂、零外部依赖标准库 `zipfile + xml` XLSX 二进制解析器与异步落库智能轮询器 `poll_until()`（零 `time.sleep`）。
- **ToB 权限中心与行级数据隔离（`testcases/test_rbac.py`、`testcases/test_role_datascope.py`）**：
  - 双维度静态越权：动态零角色账号触发 Spring Security `@PreAuthorize` `403` + 普通角色删超管保护 + MySQL 零篡改双断言；
  - 动态角色授权闭环：动态建只读角色（`menuIds=[100, 1000]`）→ 设 **`dataScope="5"`（仅本人行级隔离）** → 核验 MySQL `sys_role_menu` / `sys_user_role` 关联落库 → 断言列表只见本人、无新增按钮权限返 `403` → 停用角色后权限即时失效 → `cleanup_roles` 级联物理清理 3 表零残留。
- **Redis 会话安全与防爆破风控（`testcases/test_redis_session_security.py`）**：
  - `/logout` 注销销毁 Redis `login_tokens:<tokenId>` 且旧 JWT 返 `401`；
  - 管理员在线强退踢人（`DELETE /monitor/online/{tokenId}`）即时吊销目标会话；
  - 密码连续输错 5 次验证 Redis `pwd_err_cnt:<user>` 累加至 `"5"`，第 6 次输入正确密码仍触发 `帐户锁定10分钟` 风控拦截（`finally` 精准清理风控键）。
- **Excel 二进制导出与银行级异步审计日志（`testcases/test_excel_and_audit.py`）**：
  - `POST /system/user/export` 4 层校验：HTTP `200` + `spreadsheetml.sheet` 响应头 + ZIP/XLSX 魔数 `PK\x03\x04` + 解析单元格核验真实表头与刚创建的动态用户；
  - `poll_until()` 智能轮询核验 Spring AOP `@Log` 异步写入的 MySQL `sys_oper_log` 与 `sys_logininfor` 审计记录。
- **Redis + MySQL 双写缓存一致性（`testcases/test_cache_consistency.py`）**：
  - 接口修改字典后双层断言 MySQL `sys_dict_data` 与 Redis `sys_dict:*` 同步刷新；
  - 模拟 DBA 绕过后端直连 MySQL 热修制造脏缓存 → 证实查询接口命中旧缓存 → 调用 `DELETE /system/dict/type/refreshCache` 验证接口与 Redis 瞬间恢复一致（`cleanup_dicts` 级联清理库与缓存）。
- **Multipart 文件上传安全与数据驱动边界矩阵（`testcases/test_upload_and_boundaries.py`、`data/user_boundary_cases.json`）**：
  - 内存 PNG 头像上传验证 `imgUrl` 返回 + MySQL `sys_user.avatar` 真实落库；恶意 `evil_shell.jsp` 触发白名单后缀拦截；
  - JSON 数据驱动参数化覆盖空账号、31 位超长账号、非法邮箱、12 位超长手机号等 Spring `@Validated` 边界。
- **高并发 TOCTOU 真实缺陷固化（`testcases/test_concurrency_toctou.py`、[`docs/bug_report_toctou.md`](docs/bug_report_toctou.md)）**：
  - 通过 `ThreadPoolExecutor(5)` + `threading.Barrier(5)` 同毫秒并发创建同名账号，实锤复现若依 `sys_user.user_name` 缺失数据库 `UNIQUE` 索引导致的 **5 路全 200 写入 5 条同名账号**（登录即触发 MyBatis `selectOne()` 500 崩溃），以 `@pytest.mark.xfail(raises=AssertionError, strict=True)` 固化追踪。
- **RuoYi-Vue3 Playwright POM 端到端、Docker Jenkins Pipeline 与 Locust 三层性能定界**：
  - 封装 Element Plus 页面对象 `pages/user_page.py` 与多角色鉴权工厂 `authed_page_factory`（接入 **`context.tracing` Trace Viewer** 失败自动附截图 + `.zip` 录屏回放）：覆盖 Cookie 注入秒跳登录、API 造数 + UI 搜索、**UI 弹窗新增用户 → MySQL BCrypt(`$2a$`) 落库双断言**以及 **只读角色（`menuIds=[1, 100, 1000]`）进入页面验证 `v-hasPermi` 按钮级权限隐藏**；
  - Docker 部署 **Jenkins LTS + 声明式 `Jenkinsfile` + Allure 3.33**（修复 ARM64 缺 `libatomic1`）；
  - `perf/locustfile.py`（`catch_response=True` 防业务码 500 假绿）30 并发 20s 实测 **951 reqs / 0% 失败 / 53.70 RPS**，结合 MySQL `EXPLAIN`（`sys_user` `type=ALL`）与 Redis `INFO stats`（命中率 **90.82%**）输出正式性能报告 [`docs/perf_test_report.md`](docs/perf_test_report.md)。

## 快速运行
```bash
# 1. 启动 RuoYi 全栈靶场（MySQL 8 + Redis 7 + SpringBoot 4）与 Vue3 前端
docker compose -f env-ruoyi/docker-compose.yml up -d
cd ../RuoYi-Vue3 && npm run dev

# 2. 激活虚拟环境并 4 进程并发运行全量 27 条全栈用例（默认 FRONTEND_URL=http://localhost）
source .venv/bin/activate
pytest -n 4 -rx

# 3. 实测结果：26 passed, 1 xfailed in 3.28s（1 条 xfailed 为受控追踪的真实并发缺陷 RUOYI-BUG-001）
```
