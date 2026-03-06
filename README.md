# Status Gateway

ROS 2 机器人状态聚合网关节点 — 整合模块心跳、TF 位姿、系统资源、运动一致性等信息，以 JSON 格式发布到 `/robot_status_json`，供 MQTT 网关转发至云端后端。

## 功能

| 功能 | 说明 |
|------|------|
| 模块心跳监控 | 订阅各模块关键话题，判定 `HEALTHY` / `STALE` / `ERROR` / `ACTIVE` / `IDLE` / `UNKNOWN` |
| TF 位姿处理 | `odom → base_link` 变换，输出 x/y/z/yaw(°)，支持位姿原点重置 |
| 系统资源监控 | CPU / 内存 / 网卡实时速率 (KB/s) / GPU (可选 jtop/pynvml) |
| 运动一致性 | `/cmd_vel` 与 `/odom` 速度偏差检测 |
| 电池状态 | 提取 `remain_percent` 电量百分比 |
| 机械臂错误码 | 关节错误码非零即报 `ERROR` |

## 架构

```
status_gateway_config.yaml    ← 所有话题 / 模块 / 参数配置（修改后重启即可，无需编译）
        │
        ▼
┌─────────────────────┐      1 Hz       ┌──────────────────────┐
│ status_gateway_node │ ──────────────▶ │ /robot_status_json   │
│  (YAML 配置驱动)     │   JSON String   │ (std_msgs/String)    │
└─────────────────────┘                 └──────────┬───────────┘
        ▲                                           │
 订阅 N 个话题                                       ▼
 (动态按 YAML 创建)                            MQTT / 终端仪表盘
```

## 目录结构

```
status_gateway/
├── config/
│   └── status_gateway_config.yaml   # 话题/模块/参数配置（核心）
├── launch/
│   └── status_gateway.launch.py     # Launch 文件
├── status_gateway/
│   ├── __init__.py
│   ├── status_gateway_node.py       # 状态聚合主节点
│   └── status_monitor.py            # 终端调试仪表盘
├── web_backend/                     # Web 可视化前端
│   ├── server.py                    # Flask + SocketIO 后端服务器
│   ├── templates/
│   │   └── index.html               # 前端页面
│   ├── static/
│   │   ├── css/
│   │   │   └── style.css            # 样式文件
│   │   └── js/
│   │       └── app.js               # JavaScript 逻辑
│   ├── requirements.txt             # Python 依赖
│   └── start_web.sh                 # 启动脚本
├── resource/
│   └── status_gateway               # ament 包标记
├── package.xml
├── setup.py
├── setup.cfg
└── README.md
```

## 快速开始

### 编译

```bash
cd ~/Desktop/realman_ros/realman-ros2-ws
colcon build --packages-select status_gateway --symlink-install
source install/setup.bash
```

> 使用 `--symlink-install` 后，修改源文件和 YAML 配置后无需重新编译。

### 运行

```bash
# 方式 1: Launch 启动（推荐）
ros2 launch status_gateway status_gateway.launch.py nic:=eth0

# 方式 2: 直接运行
ros2 run status_gateway status_gateway --ros-args -p network_interface:=eth0

# 自定义配置文件
ros2 launch status_gateway status_gateway.launch.py config:=/path/to/custom.yaml
```

### 调试仪表盘

```bash
# 在另一终端启动
ros2 run status_gateway status_monitor
```

实时彩色终端显示所有模块状态、位姿、运动、系统资源。

### 查看输出

```bash
# 订阅原始 JSON
ros2 topic echo /robot_status_json --field data
```

## JSON 输出格式

```json
{
  "timestamp": 1772597014.549,
  "module_labels": {
    "chassis": "底盘驱动",
    "left_arm": "左机械臂",
    "..."
  },
  "modules": {
    "chassis": "HEALTHY",
    "left_arm": "ERROR",
    "left_arm_errors": [0, 0, 256, 0, 0, 0, 0],
    "body_imu": "STALE",
    "gamepad": "IDLE",
    "battery": {
      "status": "HEALTHY",
      "percentage": 85.0
    }
  },
  "pose": {
    "x": 1.2345,
    "y": -0.5678,
    "z": 0.0,
    "yaw": 45.12
  },
  "motion": {
    "cmd_linear": 0.3,
    "cmd_angular": 0.0,
    "odom_linear": 0.28,
    "odom_angular": 0.01,
    "consistent": true
  },
  "system": {
    "cpu": 35.2,
    "mem": 42.1,
    "net_up_kbps": 15.23,
    "net_down_kbps": 120.45,
    "gpu": null
  }
}
```

## YAML 配置说明

配置文件 `config/status_gateway_config.yaml` 包含三个部分：

### settings — 基本参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `heartbeat_timeout` | float | `2.0` | 连续模块心跳超时（秒），超时标记 `STALE` |
| `idle_timeout` | float | `10.0` | 按需模块空闲超时（秒），超时标记 `IDLE` |
| `publish_rate` | float | `1.0` | JSON 发布频率（Hz） |
| `odom_frame` | string | `odom` | TF 参考坐标系 |
| `base_frame` | string | `base_link` | TF 目标坐标系 |
| `motion_deviation_threshold` | float | `0.3` | 运动偏差阈值（m/s 或 rad/s） |
| `network_interface` | string | `eth0` | 监控的网卡名称 |
| `enable_gpu` | bool | `false` | 是否启用 GPU 监控 |

### modules — 模块定义

每个模块的结构：

```yaml
module_name:            # 模块唯一标识（英文）
  label: 中文名称        # 显示名称，会出现在 JSON 的 module_labels 中
  type: continuous       # continuous（连续推送）或 on_demand（按需触发）
  topics:                # 关联的话题列表（任一话题活跃即判定模块存活）
    - topic: /topic_name
      msg_type: String   # 消息类型（短名称或全路径）
      callback: heartbeat  # 回调类型（可选，默认 heartbeat）
      qos: sensor          # QoS 策略（可选，默认 sensor）
```

#### 消息类型写法

| 写法 | 示例 | 说明 |
|------|------|------|
| 短名称 | `String`, `Imu`, `Twist`, `Odometry` | 内置常用类型，直接使用 |
| 全路径 | `rm_ros_interfaces/Armcurrentstatus` | 自动 `importlib` 加载，不可用时跳过 |

内置短名称：`String`, `Float32`, `Float64MultiArray`, `Twist`, `Odometry`, `Imu`, `LaserScan`, `JointState`, `CompressedImage`

#### 回调类型

| 回调 | 说明 |
|------|------|
| `heartbeat` | **默认** — 仅记录时间戳，开销最低 |
| `odom` | 记录心跳 + 提取线速度/角速度（运动一致性用） |
| `battery` | 记录心跳 + 提取 `remain_percent` 或 `percentage` |
| `left_arm_error` | 记录心跳 + 提取左臂 `joint_error` 数组 |
| `right_arm_error` | 记录心跳 + 提取右臂 `joint_error` 数组 |

#### QoS 策略

| 名称 | 可靠性 | 深度 | 适用场景 |
|------|--------|------|----------|
| `sensor` | BEST_EFFORT | 1 | **默认** — 高频传感器（IMU、相机、雷达） |
| `reliable` | RELIABLE | 1 | 低频状态话题（心跳、状态上报） |

#### 模块类型与状态判定

| 模块类型 | 状态 | 条件 |
|----------|------|------|
| `continuous` | `UNKNOWN` | 从未收到消息 |
| `continuous` | `HEALTHY` | 最近消息 < `heartbeat_timeout` |
| `continuous` | `STALE` | 最近消息 ≥ `heartbeat_timeout` |
| `continuous` | `ERROR` | 机械臂关节错误码非零 |
| `on_demand` | `UNKNOWN` | 从未收到消息 |
| `on_demand` | `ACTIVE` | 最近消息 < `idle_timeout` |
| `on_demand` | `IDLE` | 最近消息 ≥ `idle_timeout`（非异常） |

### motion — 运动一致性

```yaml
motion:
  cmd_vel_topic: /cmd_vel
  cmd_vel_msg_type: Twist
```

## 扩展话题

在 YAML 中添加新模块或给已有模块追加话题，重启节点即可生效：

```yaml
modules:
  # 新增一个温度传感器模块
  temperature:
    label: 温度传感器
    type: continuous
    topics:
      - topic: /sensor/temperature
        msg_type: sensor_msgs/Temperature
        qos: sensor

  # 给底盘模块追加一个话题
  chassis:
    label: 底盘驱动
    type: continuous
    topics:
      - topic: /chassis/wheel_speed
        msg_type: Float64MultiArray
      - topic: /chassis/encoder_message
        msg_type: rm_robot_interfaces/Encoderstate
      - topic: /agv_linear_speed_cmd     # ← 新增
        msg_type: Float32
```

## 服务

| 服务名 | 类型 | 说明 |
|--------|------|------|
| `/status_gateway/reset_origin` | `std_srvs/srv/Empty` | 将当前 TF 位姿设为坐标原点 |

```bash
ros2 service call /status_gateway/reset_origin std_srvs/srv/Empty
```

## Web 可视化前端

### 功能特性

- **实时监控**: 通过 WebSocket 实时接收并显示机器人状态数据
- **模块状态**: 可视化显示所有模块的健康状态（正常/错误/超时/活跃/空闲）
- **位姿信息**: 显示机器人的 X/Y/Z 位置和偏航角
- **运动状态**: 显示指令速度和实际速度，以及运动一致性检查
- **系统资源**: 实时显示 CPU、内存使用率和网络传输速率
- **电池状态**: 显示电量百分比和电池健康状态
- **机械臂错误**: 自动检测并显示机械臂关节错误码
- **响应式设计**: 支持桌面和移动设备访问

### 快速启动

#### 方式 1: 使用启动脚本（推荐）

```bash
cd realman-ros2-ws/src/status_gateway/web_backend
./start_web.sh
```

#### 方式 2: 手动启动

1. 安装 Python 依赖：
```bash
cd realman-ros2-ws/src/status_gateway/web_backend
pip3 install -r requirements.txt
```

2. 启动 status_gateway 节点（在新终端）：
```bash
cd ~/Desktop/realman_ros/realman-ros2-ws
source install/setup.bash
ros2 launch status_gateway status_gateway.launch.py
```

3. 启动 Web 后端服务器：
```bash
cd realman-ros2-ws/src/status_gateway/web_backend
python3 server.py
```

4. 访问前端页面：
在浏览器中打开 `http://localhost:5000`

### 使用说明

- 前端页面会自动连接到 WebSocket 服务器
- 右上角显示连接状态（绿色 = 已连接，红色 = 未连接）
- 状态数据每秒更新一次（由 status_gateway 的 publish_rate 控制）
- 如果连接断开，前端会自动尝试重连（最多 10 次）

### 自定义配置

如需修改服务器端口，编辑 `server.py` 文件中的 `run_flask()` 函数：

```python
socketio.run(app, host='0.0.0.0', port=5000, debug=False)
```

将 `port=5000` 改为你想要的端口号。

## 依赖

### 必需
- ROS 2 Humble
- `rclpy`, `std_msgs`, `std_srvs`, `geometry_msgs`, `sensor_msgs`, `nav_msgs`, `tf2_ros`
- `psutil` (Python)
- `PyYAML` (Python, 通常已随 ROS 2 安装)

### Web 可视化前端依赖
- `flask` (Python)
- `flask-socketio` (Python)

### 可选（缺失不影响核心功能）
- `rm_ros_interfaces` — 机械臂状态/错误码监控
- `rm_robot_interfaces` — 电池状态、编码器监控
- `jtop` — Jetson 平台 GPU 监控
- `pynvml` — NVIDIA 桌面 GPU 监控

## MQTT 对接

MQTT 网关只需订阅 `/robot_status_json` 话题，将收到的 JSON 字符串直接转发即可：

```python
# 示例
self.create_subscription(String, '/robot_status_json', mqtt_publish_callback, 10)
```

## License

MIT
