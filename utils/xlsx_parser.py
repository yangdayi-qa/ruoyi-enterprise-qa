"""零外部依赖的 XLSX 二进制内容解析器 + 异步落库智能轮询器（替代硬编码 time.sleep）"""

import io
import time
import xml.etree.ElementTree as ET
import zipfile
from typing import Callable, List, Optional, TypeVar

T = TypeVar("T")


def extract_xlsx_cells(xlsx_bytes: bytes) -> List[str]:
    """
    利用 Python 标准库 zipfile + xml 解析 .xlsx 二进制字节流，提取所有单元格文本。
    原理：.xlsx 本质是 ZIP 压缩包，字符串表与单元格数据存放在 xl/sharedStrings.xml 与 xl/worksheets/*.xml。
    """
    texts: List[str] = []
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
        for name in zf.namelist():
            if name.endswith(".xml") and ("sharedStrings" in name or "worksheets/sheet" in name):
                root = ET.fromstring(zf.read(name))
                for elem in root.iter():
                    if elem.text and elem.text.strip():
                        texts.append(elem.text.strip())
    return texts


def poll_until(
    fn: Callable[[], Optional[T]],
    timeout: float = 3.0,
    interval: float = 0.1,
) -> Optional[T]:
    """
    异步落库智能轮询（如 Spring AsyncManager 写审计日志 / MQ 异步消费）：
    每隔 interval 秒执行一次 fn()，一旦拿到非空结果立即返回，超时才返回 None，彻底告别死等 time.sleep！
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = fn()
        if result is not None:
            return result
        time.sleep(interval)
    return fn()
