# 机器人状态可视化前端使用说明

## 简介

这是一个基于 Web 的机器人状态实时监控面板，用于可视化显示 ROS 2 状态网关节点发布的机器人状态数据。

## 功能特性

- ✅ **实时数据更新**: 通过 WebSocket 实时接收机器人状态（每秒更新）
- ✅ **模块状态监控**: 可视化显示所有模块的健康状态
- ✅ **位姿信息**: 显示机器人的位置（X/Y/Z）和偏航角
- ✅ **运动状态**: 显示指令速度、实际速度及运动一致性检查
- ✅ **系统资源**: 实时显示 CPU、内存使用率和网络传输速率
- ✅ **电池状态**: 显示电量百分比和电池健康状态
- ✅ **机械臂错误**: 自动检测并显示机械臂关节错误码
- ✅ **响应式设计**: 支持桌面和移动设备访问
- ✅ **自动重连**: 连接断开后自动尝试重连

## 快速开始

### 前置条件

1. ROS 2 Humble 已安装并配置好环境
2. status_gateway 节点已编译并可以正常运行
3. Python 3 和 pip 已安装

### 方式 1: 使用启动脚本（推荐）

```bash
# 进入 web_backend 目录
cd realman-ros2-ws/src/status_gateway/web_backend

# 运行启动脚本
./start_web.sh
```

启动脚本会自动：
- 检查 ROS 2 环境
- 检查并安装必要的 Python 依赖
- 启动 Web 服务器

### 方式 2: 手动启动

#### 步骤 1: 安装 Python 依赖

```bash
cd realman-ros2-ws/src/status_gateway/web_backend
pip3 install -r requirements.txt
```

#### 步骤 2: 启动 status_gateway 节点

打开一个新终端，运行：

```bash
cd ~/Desktop/realman_ros/realman-ros2-ws
source install/setup.bash
ros2 launch status_gateway status_gateway.launch.py
```

#### 步骤 3: 启动 Web 后端服务器

打开另一个终端，运行：

```bash
cd realman-ros2-ws/src/status_gateway/web_backend
source /opt/ros/humble/setup.bash
python3 server.py
```

#### 步骤 4: 访问前端页面

在浏览器中打开以下地址：

```
http://localhost:5000
```

如果从其他设备访问，将 `localhost` 替换为服务器的 IP 地址：

```
http://<服务器IP>:5000
```

## 界面说明

### 标题栏
- 显示页面标题
- 右上角显示 WebSocket 连接状态
  - 🔴 未连接（红色）
  - 🟢 已连接（绿色）

### 模块状态
以卡片形式显示所有模块的状态：
- 🟢 **正常**: 模块运行正常
- 🔴 **错误**: 模块出现错误
- 🟠 **超时**: 模块超过时间未更新
- 🔵 **活跃**: 模块正在活跃状态
- ⚫ **空闲**: 模块处于空闲状态
- ⚪ **未知**: 模块状态未知

### 位姿信息
显示机器人的当前位置：
- X: X 轴位置（米）
- Y: Y 轴位置（米）
- Z: Z 轴位置（米）
- 偏航角: 旋转角度（度）

### 运动状态
显示运动控制信息：
- 指令线速度: 发送的线速度命令
- 指令角速度: 发送的角速度命令
- 实际线速度: 实际测量的线速度
- 实际角速度: 实际测量的角速度
- 运动一致性: 指令与实际速度是否一致

### 系统资源
显示系统资源使用情况：
- CPU: CPU 使用率（带进度条）
- 内存: 内存使用率（带进度条）
- 网络上传: 上传速率（KB/s）
- 网络下载: 下载速率（KB/s）

进度条颜色说明：
- 🟢 0-60%: 正常
- 🟠 60-80%: 警告
- 🔴 80%以上: 严重

### 电池状态
显示电池信息：
- 电量百分比（大号数字显示）
- 电池健康状态
- 电池图标（电量低于 20% 显示为 🔪）

### 机械臂错误信息
当检测到机械臂错误时，会自动显示错误区域：
- 左机械臂错误码列表
- 右机械臂错误码列表

## 状态说明

| 状态 | 说明 |
|------|------|
| HEALTHY | 模块运行正常 |
| ERROR | 模块出现错误（如机械臂关节错误） |
| STALE | 模块超过心跳超时时间未更新 |
| ACTIVE | 按需模块正在活跃使用 |
| IDLE | 按需模块处于空闲状态（正常） |
| UNKNOWN | 从未收到该模块的消息 |

## 故障排查

### 问题 1: 页面显示"未连接"

**可能原因**:
- status_gateway 节点未运行
- Web 后端服务器未启动
- 网络连接问题

**解决方法**:
1. 检查 status_gateway 是否运行：
   ```bash
   ros2 node list | grep status_gateway
   ```

2. 检查 Web 服务器是否运行：
   ```bash
   ps aux | grep server.py
   ```

3. 检查话题是否发布数据：
   ```bash
   ros2 topic echo /robot_status_json --field data
   ```

### 问题 2: 无法访问网页

**可能原因**:
- 端口被占用
- 防火墙阻止

**解决方法**:
1. 检查端口是否被占用：
   ```bash
   lsof -i :5000
   ```

2. 如果被占用，可以修改 `server.py` 中的端口号

3. 检查防火墙设置

### 问题 3: Python 依赖安装失败

**可能原因**:
- pip 未安装
- 网络问题

**解决方法**:
1. 安装 pip：
   ```bash
   sudo apt update
   sudo apt install python3-pip
   ```

2. 使用国内镜像源：
   ```bash
   pip3 install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
   ```

## 自定义配置

### 修改服务器端口

编辑 `server.py` 文件，找到 `run_flask()` 函数：

```python
def run_flask():
    """运行 Flask 服务器"""
    socketio.run(app, host='0.0.0.0', port=5000, debug=False)
```

将 `port=5000` 改为你想要的端口号。

### 修改监听地址

默认监听所有网络接口（`0.0.0.0`），如需限制，可以修改为：

```python
socketio.run(app, host='127.0.0.1', port=5000, debug=False)
```

### 修改重连参数

编辑 `static/js/app.js`，找到以下参数：

```javascript
const MAX_RECONNECT_ATTEMPTS = 10;  // 最大重连次数
const RECONNECT_DELAY = 3000;        // 重连延迟（毫秒）
```

## 技术栈

- **后端**: Python + Flask + Flask-SocketIO + ROS 2
- **前端**: HTML5 + CSS3 + JavaScript + Socket.IO
- **通信**: WebSocket (Socket.IO)

## 浏览器兼容性

支持所有现代浏览器：
- Chrome 90+
- Firefox 88+
- Safari 14+
- Edge 90+

## 性能说明

- 前端页面更新频率：1 Hz（与 status_gateway 发布频率一致）
- WebSocket 连接：持连接
- 数据传输：轻量级 JSON 格式
- 浏览器内存占用：约 20-50 MB

## 安全建议

1. **生产环境**：建议使用 Nginx 反向代理
2. **加密传输**：使用 HTTPS 而非 HTTP
3. **访问控制**：添加身份验证机制
4. **网络安全**：限制访问 IP 地址或使用 VPN

## 反馈与支持

如有问题或建议，请联系项目维护者。

## 许可证

MIT License
