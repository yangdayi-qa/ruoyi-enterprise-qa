pipeline {
    agent any

    // 通过环境变量把容器内请求指向宿主机的若依后端 / MySQL / Redis（12-Factor 配置解耦）
    environment {
        BASE_URL       = 'http://host.docker.internal:8080'
        MYSQL_HOST     = 'host.docker.internal'
        REDIS_HOST     = 'host.docker.internal'
        PIP_INDEX_URL  = 'https://pypi.tuna.tsinghua.edu.cn/simple'
    }

    stages {
        stage('1. 准备 Python 虚拟环境') {
            steps {
                sh '''
                    python3 -m venv .venv
                    .venv/bin/pip install --upgrade pip
                    .venv/bin/pip install -r requirements.txt
                '''
            }
        }

        stage('2. 冒烟准入门禁 (Smoke)') {
            steps {
                // TODO 1: 把下面的 echo 换成运行冒烟用例的命令：.venv/bin/pytest -m smoke
                sh '.venv/bin/pytest -m smoke'
            }
        }

        stage('3. 全量并发接口回归 + Allure 数据采集') {
            steps {
                // TODO 2: 替换为全量并发接口回归命令（跳过 ui 用例、4进程并发、失败重跑2次、输出 allure-results）：
                // .venv/bin/pytest -m "not ui" -n 4 --reruns 2 --reruns-delay 1 --clean-alluredir --alluredir=allure-results
                sh '.venv/bin/pytest -m "not ui" -n 4 -rx --reruns 2 --reruns-delay 1 --clean-alluredir --alluredir=allure-results'
            }
        }
    }

    post {
        always {
            // 无论成败都生成 Allure 报告（需在 Jenkins 插件管理安装 Allure 插件并配置 Allure Commandline）
            allure([
                includeProperties: false,
                jdk: '',
                results: [[path: 'allure-results']]
            ])
        }
        failure {
            echo "❌ 构建失败！可在 Jenkins Credentials 配置 feishu-webhook 发送飞书告警"
        }
        success {
            echo "✅ 冒烟与全量并发接口回归全部通过！"
        }
    }
}
