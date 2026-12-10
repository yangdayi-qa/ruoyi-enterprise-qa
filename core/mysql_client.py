import os
from typing import Any, List, Optional, Tuple
import pymysql
from pymysql.cursors import DictCursor


class MySQLClient:
    """RuoYi-Vue 真实 MySQL 8 测试辅助客户端（用于落库断言与数据清理）"""

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
        database: Optional[str] = None,
        charset: str = "utf8mb4",
    ):
        self._config = {
            "host": host or os.getenv("MYSQL_HOST", "127.0.0.1"),
            "port": int(port or os.getenv("MYSQL_PORT", "3306")),
            "user": user or os.getenv("MYSQL_USER", "root"),
            "password": password or os.getenv("MYSQL_PASSWORD", "password"),
            "database": database or os.getenv("MYSQL_DATABASE", "ry-vue"),
            "charset": charset,
            "cursorclass": DictCursor,  # 查询结果直接返回字典，例如 {"user_id": 1, "user_name": "admin"}
        }

    def _get_conn(self) -> pymysql.connections.Connection:
        return pymysql.connect(**self._config)

    def query_one(
        self, sql: str, params: Optional[Tuple[Any, ...]] = None
    ) -> Optional[dict]:
        """查询单条记录（未查到返回 None）"""
        # TODO 1: 使用 with self._get_conn() as conn: 建立连接
        # TODO 2: 使用 with conn.cursor() as cursor: 创建游标
        # TODO 3: 调用 cursor.execute(sql, params) 执行参数化查询（防 SQL 注入！）
        # TODO 4: 返回 cursor.fetchone()
        with self._get_conn() as conn:
            with conn.cursor(DictCursor) as cursor:
                cursor.execute(sql,params)
                return cursor.fetchone()

    def query_all(
        self, sql: str, params: Optional[Tuple[Any, ...]] = None
    ) -> List[dict]:
        """查询多条记录（返回字典列表）"""
        # TODO 1: 参考 query_one，建立连接与游标并执行 cursor.execute(sql, params)
        # TODO 2: 返回 list(cursor.fetchall())
        with self._get_conn() as conn:
            with conn.cursor(DictCursor) as cursor:
                cursor.execute(sql,params)
                return list(cursor.fetchall())

    def execute(
        self, sql: str, params: Optional[Tuple[Any, ...]] = None
    ) -> int:
        """执行 INSERT / UPDATE / DELETE 语句，提交事务并返回受影响行数"""
        # TODO 1: 建立连接与游标，用 rows = cursor.execute(sql, params) 记录受影响行数
        # TODO 2: 调用 conn.commit() 提交事务（PyMySQL 默认关闭自动提交，不 commit 改动会丢失！）
        # TODO 3: 返回 rows
        with self._get_conn() as conn:
            with conn.cursor(DictCursor) as cursor:
                rows = cursor.execute(sql,params)
                conn.commit()
                return rows


if __name__ == "__main__":
    db = MySQLClient()
    # 自测 1：参数化查询 admin 账号（注意单元素元组必须加逗号！）
    admin = db.query_one(
        "SELECT user_id, user_name, nick_name, dept_id, del_flag FROM sys_user WHERE user_name = %s",
        ("admin",),
    )
    print("admin 记录:", admin)

    # 自测 2：查询系统内置的所有角色
    roles = db.query_all("SELECT role_id, role_name, role_key, data_scope FROM sys_role")
    print("角色列表:", roles)
