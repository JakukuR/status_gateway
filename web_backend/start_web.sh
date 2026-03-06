#!/bin/bash

# ROS 2 状态可视化前端启动脚本

echo "=========================================="
echo "ROS 2 状态可视化前端启动脚本"
echo "=========================================="

# 获取脚本所在目录
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

# 检查是否已设置 ROS 2 环境
if [ -z "$ROS_DISTRO" ]; then
    echo "错误: 未检测到 ROS 2 环境，请先 source setup.bash"
    echo "示例: source /opt/ros/humble/setup.bash"
    exit 1
fi

# 检查 Python 依赖
echo "检查 Python 依赖..."
python3 -c "import flask" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "安装 Flask..."
    pip3 install flask
fi

python3 -c "import flask_socketio" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "安装 Flask-SocketIO..."
    pip3 install flask-socketio
fi

echo "✓ Python 依赖检查完成"
echo ""

# 启动服务器
echo "启动状态可视化服务器..."
echo "访问地址: http://localhost:5000"
echo "按 Ctrl+C 停止服务器"
echo ""

cd "$SCRIPT_DIR"
python3 server.py
