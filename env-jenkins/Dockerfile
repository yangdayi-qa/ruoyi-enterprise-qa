FROM jenkins/jenkins:lts

USER root

# 安装 Python 3 虚拟环境工具与 curl（单层合并清理，避免镜像臃肿）
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv python3-pip curl \
    && rm -rf /var/lib/apt/lists/*

USER jenkins
