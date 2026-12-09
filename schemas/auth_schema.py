# 登录接口响应契约：必须有 code(整数)、msg(字符串)、token(非空字符串)
LOGIN_SCHEMA = {
    "type": "object",
    "required": ["code", "msg", "token"],
    "properties": {
        "code": {"type": "integer", "const": 200},
        "msg": {"type": "string"},
        "token": {"type": "string", "minLength": 10},
    },
}

# 获取当前用户信息接口契约：必须包含 roles 数组、permissions 数组和 user.userName
GET_INFO_SCHEMA = {
    "type": "object",
    "required": ["code", "msg", "roles", "permissions", "user"],
    "properties": {
        "code": {"type": "integer", "const": 200},
        "roles": {"type": "array", "items": {"type": "string"}},
        "permissions": {"type": "array", "items": {"type": "string"}},
        "user": {
            "type": "object",
            "required": ["userId", "userName", "nickName"],
            "properties": {
                "userId": {"type": "integer"},
                "userName": {"type": "string"},
                "nickName": {"type": "string"},
            },
        },
    },
}
