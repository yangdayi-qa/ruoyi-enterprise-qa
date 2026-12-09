import uuid
from typing import Any, Dict
from faker import Faker

fake = Faker("zh_CN")


def build_user_payload(prefix: str = "auto_qa_") -> Dict[str, Any]:
    """
    动态测试数据工厂：生成带固定前缀 + 随机唯一后缀的若依用户入参
    - 固定前缀 auto_qa_：方便识别自动化脏数据、支持批量兜底清理
    - uuid 短后缀：彻底解决多人共用测试环境与后续并发执行时的“账号已存在”冲突
    """
    unique_suffix = uuid.uuid4().hex[:8]
    return {
        "userName": f"{prefix}{unique_suffix}",
        "nickName": f"测试_{fake.name()}",
        "password": "Test@123456",
        "phonenumber": fake.phone_number(),
        "email": f"{prefix}{unique_suffix}@qa.example.com",
        "deptId": 105,
        "status": "0",
        "roleIds": [],
        "postIds": [],
    }
