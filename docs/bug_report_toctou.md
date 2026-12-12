# RuoYi-Vue 真实并发缺陷报告（RUOYI-BUG-001）

| 字段 | 内容 |
| :--- | :--- |
| **缺陷编号** | `RUOYI-BUG-001` |
| **严重等级** | **P1（高危数据一致性缺陷）** |
| **缺陷类型** | 并发竞态漏洞（TOCTOU：Time-of-Check to Time-of-Use） |
| **影响模块** | `POST /system/user`（用户管理） & `POST /login`（认证登录） |
| **自动化回归用例** | `testcases/test_concurrency_toctou.py::test_concurrent_create_duplicate_username_toctou`（已以 `xfail(raises=AssertionError, strict=True)` 固化追踪） |

## 1. 缺陷现象
使用 5 路线程通过 `threading.Barrier(5)` 在同一毫秒并发请求 `POST /system/user` 创建相同 `userName` 时：
- **预期结果**：仅 1 路请求返回 `code: 200`，其余 4 路拦截返回“登录账号已存在”，MySQL `sys_user` 表中仅存在 **1 条** 记录。
- **实际结果**：**5 路请求全部返回 `code: 200 操作成功`**，MySQL `sys_user` 表被同时写入 **5 条同名账号**；此后该账号尝试登录时，MyBatis 抛出异常 `Expected one result (or null) to be returned by selectOne(), but found: 5`（返回 `500` 彻底无法登录）。

## 2. 根因分析
1. **代码层先查后插非原子**：Java 后端仅在 `SysUserController.add()` 中调用 `userService.checkUserNameUnique(user)` 先 `SELECT` 查重再 `INSERT` 落库，高并发下 5 个请求同时通过查重窗口。
2. **数据库层缺失唯一约束兜底**：MySQL `sys_user` 表未对 `user_name` 字段建立 `UNIQUE` 唯一索引，无法在存储层兜底拦截重复写入。

## 3. 修复建议
1. **数据库层兜底（必做）**：清理历史重名数据后，为 `sys_user(user_name, del_flag)` 或 `user_name` 建立唯一索引 `UNIQUE KEY uk_sys_user_name (user_name)`；
2. **应用层友好兜底**：捕获 `DuplicateKeyException` 并返回友好的业务提示（如“登录账号已存在”），必要时结合 Redis 分布式锁（`SETNX`）拦截并发重复提交。
