# RuoYi-Vue 真实全栈系统自动化与性能测试报告

> **测试日期**：2026-12-10  
> **被测系统**：`RuoYi-Vue` v3.9.2（SpringBoot 4 / Java 17 + Vue 3 + MySQL 8.0 + Redis 7）  
> **测试仓库**：`https://github.com/yangdayi-qa/ruoyi-enterprise-qa`  
> **测试负责人**：杨大亿  

---

## 一、自动化回归与 CI/CD 质量门禁总览

| 测试维度 | 技术方案 | 用例数 | 执行结果 | 核心验证点 |
| :--- | :--- | :---: | :---: | :--- |
| **认证与契约校验** | `Pytest` + `redis-py` + `jsonschema` | 3 | `3 passed` | Redis 直读验证码自动登录、`LOGIN_SCHEMA`/`GET_INFO_SCHEMA` 契约强校验、未鉴权 401 拦截 |
| **RBAC 权限越权** | `conftest.py` 多角色夹具 + `PyMySQL` | 3 | `3 passed` | 动态零角色账号 403 垂直越权 + 查库零落库；普通角色 `ry` 删超管 `checkUserAllowed` 保护 + `admin` 完好 |
| **动态造数与 CRUD 闭环** | `Faker("zh_CN")` + `auto_qa_` + `yield` | 2 | `2 passed` | 新增用户 → BCrypt(`$2a$`) 加密落库断言 → 停用查库 → `yield` 物理清理零残留；重复账号拦截 |
| **并发与 Flaky 治理** | `pytest-xdist`（`worker_id`）+ `rerunfailures` | 8（API） | `8 passed in 0.98s` | 复现并根治多进程并发打架（发现若依 `selectOne() found: 2` TOCTOU 竞态），4 进程零冲突 |
| **UI + API 混合提速** | `Playwright` + Cookie `Admin-Token` 注入 | 2（UI） | `2 passed in 3.50s` | 跳过前端登录页与验证码，API 极速造数 + UI 搜索智能等待断言（零 `time.sleep`）+ 删库清理 |
| **Jenkins 企业级流水线** | Docker `Jenkins LTS` + `Jenkinsfile` + `Allure 3.33` | 8（CI） | Build `#2` 全绿 | 12-Factor 环境变量解耦、`smoke` 准入门禁 + 4 进程全量并发回归 + Allure 3.33 趋势报告 |

---

## 二、Locust 全栈混合性能压测结果

### 1. 压测配置
- **并发模型**：`30` 并发虚拟用户，爬坡速率 `5 users/s`，持续 `20s`，思考时间 `0.2s ~ 0.8s`
- **业务权重**：`5 : 3 : 1`（字典 Redis 缓存查询 : 用户列表 MySQL 分页连表 : JWT 鉴权查信息），每用户上线经 `on_start` 走真实 `/captchaImage` + Redis 读码 + `POST /login`
- **业务级断言**：全程启用 `catch_response=True` 校验业务 `code == 200`，杜绝 HTTP 200 隐藏业务报错造成的「假 0% 失败率」

### 2. 分接口实测指标

| 接口 | 底层依赖特征 | 请求数 | 失败率 | Avg | P50 | P95 | P99 | Max | RPS |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `GET /system/dict/data/type` | **Redis 内存缓存** | 491 | `0.00%` | `4 ms` | `4 ms` | **`9 ms`** | **`10 ms`** | `33 ms` | `27.72` |
| `GET /getInfo` | JWT 鉴权 + 缓存 | 96 | `0.00%` | `4 ms` | `4 ms` | `12 ms` | `18 ms` | `18 ms` | `5.42` |
| `GET /system/user/list` | **MySQL 连表分页** | 304 | `0.00%` | `9 ms` | `8 ms` | `18 ms` | `24 ms` | `54 ms` | `17.16` |
| `GET /captchaImage` | Java AWT 绘图 + Redis | 30 | `0.00%` | `18 ms` | `14 ms` | `36 ms` | `39 ms` | `39 ms` | `1.69` |
| **`POST /login`** | **BCrypt（CPU 密集）** | **30** | **`0.00%`** | **`153 ms`** | **`150 ms`** | **`180 ms`** | **`180 ms`** | **`180 ms`** | `1.69` |
| **Aggregated（汇总）** | 混合全链路 | **951** | **`0.00%`** | **`11 ms`** | **`5 ms`** | **`23 ms`** | **`160 ms`** | **`180 ms`** | **`53.70`** |

---

## 三、全链路三层诊断定界（MySQL + Redis + SpringBoot 日志）

1. **登录接口长尾瓶颈定界（CPU 密集型）**：
   - `POST /login` 平均耗时 `153 ms`（P95 `180 ms`），较 Redis 缓存接口（`4 ms`）慢约 **38 倍**，直接将全局 `P98/P99` 从 `23 ms` 拉升至 `150 ms / 160 ms`。
   - **根因**：Spring Security `BCryptPasswordEncoder` 属于设计级 CPU 密集型哈希运算，登录高峰期会优先打满应用 CPU。
2. **MySQL `EXPLAIN` 执行计划分析**：
   - 对 `selectUserList` 分页连表 SQL 执行 `EXPLAIN`：
     - `sys_user u`：**`type = ALL`、`possible_keys = NULL`、`key = NULL`**（全表扫描）；
     - `sys_dept d`：**`type = eq_ref`、`key = PRIMARY`**（主键精准命中）。
   - **风险提示**：当前测试库仅 2 条用户记录故耗时 `9 ms`，若生产库用户达十万级，`WHERE del_flag = '0'` 全表扫描将触发慢 SQL。
3. **Redis 缓存命中率评估**：
   - `redis-cli INFO stats` 实测：`keyspace_hits = 2514`、`keyspace_misses = 254`，**真实缓存命中率达 `90.82%`**，有效承接了高频字典与 Token 鉴权流量。
4. **SpringBoot 后端日志核查与优化建议**：
   - 压测期间后端 **0 个未捕获异常/500 堆栈**，连接池与线程稳定；
   - **发现 2 项生产优化点**：
     1. PageHelper 每次分页会额外触发一条带冗余 `LEFT JOIN sys_dept` 的 `SELECT count(0)`，建议大表场景优化 count 语句去掉无过滤条件的左连接，并按查询条件评估联合索引；
     2. 后端当前开启了 `DEBUG` 级全量 SQL 打印日志（每次分页刷 6 行日志），生产环境应调至 `INFO/WARN` 降低磁盘与控制台 I/O 开销；
     3. 并发压测阶段外延发现 `sys_user.user_name` 缺少数据库 `UNIQUE` 唯一索引（仅靠应用层先查后插存在 TOCTOU 竞态），建议数据库层补建唯一约束防止并发脏写。
