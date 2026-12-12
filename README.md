# ruoyi-enterprise-qa（真实 ToB 企业级全栈系统自动化测试与性能定界工程）

基于真实开源企业全栈系统 **RuoYi-Vue（SpringBoot 4 + Vue 3 + MySQL 8.0 + Redis 7）** 独立构建的分层自动化测试、Docker Jenkins CI/CD 与全栈性能定界工程（18 条全栈用例：16 条高并发后端/安全/审计用例 + 2 条 Playwright UI/API 混合提速用例）。

## 核心工程架构与亮点（五阶段完整落地）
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
- **高并发 TOCTOU 真实缺陷固化（`testcases/test_concurrency_toctou.py`、[`docs/bug_report_toctou.md`](docs/bug_report_toctou.md)）**：
  - 通过 `ThreadPoolExecutor(5)` + `threading.Barrier(5)` 同毫秒并发创建同名账号，实锤复现若依 `sys_user.user_name` 缺失数据库 `UNIQUE` 索引导致的 **5 路全 200 写入 5 条同名账号**（登录即触发 MyBatis `selectOne()` 500 崩溃），以 `@pytest.mark.xfail(raises=AssertionError, strict=True)` 固化追踪。
- **Playwright UI + API 混合提速、Docker Jenkins Pipeline 与 Locust 三层性能定界**：
  - 注入 `Admin-Token` Cookie 跳过前端登录与验证码（`2 passed in 3.50s`）；
  - Docker 部署 **Jenkins LTS + 声明式 `Jenkinsfile` + Allure 3.33**（修复 ARM64 缺 `libatomic1`）；
  - `perf/locustfile.py`（`catch_response=True` 防业务码 500 假绿）30 并发 20s 实测 **951 reqs / 0% 失败 / 53.70 RPS**，结合 MySQL `EXPLAIN`（`sys_user` `type=ALL`）与 Redis `INFO stats`（命中率 **90.82%**）输出正式性能报告 [`docs/perf_test_report.md`](docs/perf_test_report.md)。

## 快速运行
```bash
# 1. 启动 RuoYi 全栈靶场（MySQL 8 + Redis 7 + SpringBoot 4）
docker compose -f env-ruoyi/docker-compose.yml up -d

# 2. 激活虚拟环境并 4 进程并发运行全量 16 条后端全栈用例
source .venv/bin/activate
pytest -m "not ui" -n 4 -rx

# 3. 实测结果：15 passed, 1 xfailed in 1.64s（1 条 xfailed 为受控追踪的真实并发缺陷 RUOYI-BUG-001）
```
