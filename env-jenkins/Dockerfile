FROM jenkins/jenkins:lts

USER root

# 安装 Python 3 虚拟环境、curl 以及 libatomic1（Allure 3 内置 Node 运行时依赖 libatomic.so.1）
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv python3-pip curl libatomic1 \
    && rm -rf /var/lib/apt/lists/*

USER jenkins
