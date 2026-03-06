#!/usr/bin/env python3
"""
status_gateway_node.py — 机器人状态聚合网关节点（YAML 配置驱动）

所有监听话题、模块定义、QoS、回调类型均从外部 YAML 配置文件读取，
修改配置后重启节点即可生效，**无需重新编译**。

功能概览
--------
1. 模块心跳监控 — HEALTHY / STALE / ERROR / ACTIVE / IDLE / UNKNOWN
2. TF 位姿处理  — odom → base_link，支持位姿原点重置服务
3. 系统资源监控 — CPU / 内存 / 网卡速率 / GPU
4. 运动一致性   — cmd_vel 与 odom 速度偏差检测
5. 电池状态     — remain_percent 提取
6. 机械臂错误码 — 非零即报 ERROR

发布话题: /robot_status_json (std_msgs/String)   频率可配

Author : Forward Robotics Team
License: MIT
"""

# ───────────────────────── stdlib ─────────────────────────────────
import importlib
import json
import math
import os
import time
from typing import Any, Callable, Dict, List, Optional, Type

import yaml

# ─────────────────────── Third-party ──────────────────────────────
import psutil

# ───────────────────────── ROS 2 ──────────────────────────────────
import rclpy
from rclpy.node import Node
from rclpy.qos import (
    DurabilityPolicy,
    HistoryPolicy,
    QoSProfile,
    ReliabilityPolicy,
)

from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from sensor_msgs.msg import CompressedImage, Imu, JointState, LaserScan
from std_msgs.msg import Float32, Float64MultiArray, Header, String
from std_srvs.srv import Empty as EmptySrv

import tf2_ros
from tf2_ros import TransformException

# ─────────────────── GPU 可选后端 ─────────────────────────────────
_GPU_BACKEND: Optional[str] = None
try:
    from jtop import jtop
    _GPU_BACKEND = 'jtop'
except ImportError:
    pass
if _GPU_BACKEND is None:
    try:
        import pynvml
        pynvml.nvmlInit()
        _GPU_BACKEND = 'pynvml'
    except Exception:
        pass


# ═════════════════════════════════════════════════════════════════
#  消息类型注册表（短名称 → 类）
# ═════════════════════════════════════════════════════════════════
_BUILTIN_MSG_TYPES: Dict[str, Type] = {
    # std_msgs
    'String':             String,
    'Header':             Header,
    'Float32':            Float32,
    'Float64MultiArray':  Float64MultiArray,
    # geometry_msgs
    'Twist':              Twist,
    # nav_msgs
    'Odometry':           Odometry,
    # sensor_msgs
    'Imu':                Imu,
    'LaserScan':          LaserScan,
    'JointState':         JointState,
    'CompressedImage':    CompressedImage,
}


def _resolve_msg_type(type_str: str) -> Optional[Type]:
    """将消息类型字符串解析为 Python 类。

    支持两种写法:
      - 短名称: ``String``, ``Imu`` — 从内置注册表查找
      - 全路径: ``rm_ros_interfaces/Armcurrentstatus``
                → ``from rm_ros_interfaces.msg import Armcurrentstatus``

    解析成功后会缓存到 ``_BUILTIN_MSG_TYPES``，后续不再重复导入。
    """
    # 缓存命中
    if type_str in _BUILTIN_MSG_TYPES:
        return _BUILTIN_MSG_TYPES[type_str]

    # 全路径: "pkg_name/MsgClass"
    if '/' in type_str:
        pkg, cls_name = type_str.rsplit('/', 1)
        try:
            module = importlib.import_module(f'{pkg}.msg')
            cls = getattr(module, cls_name)
            _BUILTIN_MSG_TYPES[type_str] = cls    # 缓存
            return cls
        except (ImportError, AttributeError):
            return None

    return None


# ═════════════════════════════════════════════════════════════════
#  QoS 预定义
# ═════════════════════════════════════════════════════════════════
_QOS_MAP: Dict[str, QoSProfile] = {
    'sensor': QoSProfile(
        reliability=ReliabilityPolicy.BEST_EFFORT,
        history=HistoryPolicy.KEEP_LAST,
        depth=1,
        durability=DurabilityPolicy.VOLATILE,
    ),
    'reliable': QoSProfile(
        reliability=ReliabilityPolicy.RELIABLE,
        history=HistoryPolicy.KEEP_LAST,
        depth=1,
    ),
}


# ═════════════════════════════════════════════════════════════════
#  StatusGatewayNode
# ═════════════════════════════════════════════════════════════════
class StatusGatewayNode(Node):
    """YAML 配置驱动的机器人状态聚合节点。"""

    def __init__(self):
        super().__init__('status_gateway')

        # ── 唯一 ROS 参数: 配置文件路径 & 网卡覆盖 ──────────────
        self.declare_parameter('config_file', '')
        self.declare_parameter('network_interface', '')

        # ── 加载配置 ─────────────────────────────────────────────
        self._cfg = self._load_config()
        settings = self._cfg.get('settings', {})

        self._hb_timeout: float = settings.get('heartbeat_timeout', 2.0)
        self._idle_timeout: float = settings.get('idle_timeout', 10.0)
        self._pub_rate: float = settings.get('publish_rate', 1.0)
        self._odom_frame: str = settings.get('odom_frame', 'odom')
        self._base_frame: str = settings.get('base_frame', 'base_link')
        self._motion_thresh: float = settings.get(
            'motion_deviation_threshold', 0.3)
        self._enable_gpu: bool = settings.get('enable_gpu', False)

        # 网卡: 命令行参数 > 配置文件
        nic_param = self.get_parameter('network_interface').value
        self._nic: str = (
            nic_param if nic_param
            else settings.get('network_interface', 'eth0')
        )

        # ── 模块配置缓存 ─────────────────────────────────────────
        # {module_name: {label, type, topic_keys: [key, ...]}}
        self._module_meta: Dict[str, Dict[str, Any]] = {}
        # {module_name: label} — 供 JSON 输出
        self._module_labels: Dict[str, str] = {}
        # 按需模块集合
        self._on_demand_modules: set = set()

        # ── 内部状态 ─────────────────────────────────────────────
        self._last_seen: Dict[str, float] = {}
        self._pose_offset = {'x': 0.0, 'y': 0.0, 'z': 0.0, 'yaw': 0.0}
        self._last_cmd = (0.0, 0.0)
        self._last_odom_vel = (0.0, 0.0)
        self._battery_pct: Optional[float] = None
        self._left_arm_errors: List[int] = []
        self._right_arm_errors: List[int] = []

        # ── psutil 预热 ──────────────────────────────────────────
        psutil.cpu_percent(interval=None)
        self._init_network_baseline()

        # ── GPU ──────────────────────────────────────────────────
        self._jtop_inst = None
        if self._enable_gpu and _GPU_BACKEND == 'jtop':
            try:
                self._jtop_inst = jtop()
                self._jtop_inst.start()
            except Exception as exc:
                self.get_logger().warn(f'jtop 初始化失败: {exc}')

        # ── TF2 ─────────────────────────────────────────────────
        self._tf_buf = tf2_ros.Buffer()
        self._tf_listener = tf2_ros.TransformListener(self._tf_buf, self)

        # ── 动态创建订阅 ─────────────────────────────────────────
        self._setup_subscriptions()

        # ── 发布者 ───────────────────────────────────────────────
        self._pub = self.create_publisher(
            String, '/robot_status_json', 10)

        # ── 位姿重置服务 ─────────────────────────────────────────
        self.create_service(
            EmptySrv, '~/reset_origin', self._srv_reset_origin)

        # ── 定时发布 ─────────────────────────────────────────────
        period = 1.0 / max(self._pub_rate, 0.1)
        self.create_timer(period, self._timer_publish)

        # ── 就绪日志 ─────────────────────────────────────────────
        n_modules = len(self._module_meta)
        n_topics = sum(
            len(m['topic_keys']) for m in self._module_meta.values())
        self.get_logger().info(
            f'StatusGateway 就绪 | '
            f'{n_modules} 模块 / {n_topics} 话题 | '
            f'{self._pub_rate} Hz | '
            f'超时 {self._hb_timeout}s | '
            f'网卡 {self._nic} | '
            f'GPU={_GPU_BACKEND or "无"}'
        )

    # ==============================================================
    #  配置加载
    # ==============================================================

    def _load_config(self) -> dict:
        """加载 YAML 配置文件。

        查找顺序:
        1. ROS 参数 ``config_file`` 指定的路径
        2. 包共享目录下的默认配置
        """
        config_path = self.get_parameter('config_file').value

        if not config_path:
            try:
                from ament_index_python.packages import (
                    get_package_share_directory,
                )
                pkg_dir = get_package_share_directory('status_gateway')
                config_path = os.path.join(
                    pkg_dir, 'config', 'status_gateway_config.yaml')
            except Exception:
                config_path = ''

        if not config_path or not os.path.isfile(config_path):
            self.get_logger().error(
                f'配置文件不存在: {config_path!r} — 使用空配置')
            return {}

        self.get_logger().info(f'加载配置: {config_path}')
        with open(config_path, 'r', encoding='utf-8') as fh:
            cfg = yaml.safe_load(fh) or {}
        return cfg

    # ==============================================================
    #  动态订阅创建
    # ==============================================================

    def _setup_subscriptions(self) -> None:
        """根据 YAML modules 和 motion 定义动态创建订阅。"""
        modules_cfg = self._cfg.get('modules', {})
        failed_types: List[str] = []

        for mod_name, mod_def in modules_cfg.items():
            label = mod_def.get('label', mod_name)
            mod_type = mod_def.get('type', 'continuous')
            topics = mod_def.get('topics', [])

            self._module_labels[mod_name] = label
            if mod_type == 'on_demand':
                self._on_demand_modules.add(mod_name)

            topic_keys: List[str] = []

            for idx, t_def in enumerate(topics):
                topic = t_def.get('topic', '')
                type_str = t_def.get('msg_type', 'String')
                cb_role = t_def.get('callback', 'heartbeat')
                qos_name = t_def.get('qos', 'sensor')

                if not topic:
                    continue

                # 解析消息类型
                msg_cls = _resolve_msg_type(type_str)
                if msg_cls is None:
                    failed_types.append(
                        f'{mod_name}: {topic} ({type_str})')
                    continue

                qos = _QOS_MAP.get(qos_name, _QOS_MAP['sensor'])

                # 为每个话题生成唯一键
                key = f'{mod_name}_{idx}'
                topic_keys.append(key)

                # 创建订阅
                cb = self._make_callback(key, cb_role)
                self.create_subscription(msg_cls, topic, cb, qos)

            self._module_meta[mod_name] = {
                'label': label,
                'type': mod_type,
                'topic_keys': topic_keys,
            }

        # ── 运动指令话题（独立于模块） ───────────────────────────
        motion_cfg = self._cfg.get('motion', {})
        cmd_topic = motion_cfg.get('cmd_vel_topic', '/cmd_vel')
        cmd_type_str = motion_cfg.get('cmd_vel_msg_type', 'Twist')
        cmd_cls = _resolve_msg_type(cmd_type_str)
        if cmd_cls is not None:
            self.create_subscription(
                cmd_cls, cmd_topic,
                self._cb_cmd_vel, _QOS_MAP['reliable'])
        else:
            failed_types.append(
                f'motion.cmd_vel: {cmd_topic} ({cmd_type_str})')

        # 汇总失败的类型
        if failed_types:
            self.get_logger().warn(
                '以下话题因消息类型不可用而跳过:\n  '
                + '\n  '.join(failed_types))

    def _make_callback(self, key: str, role: str) -> Callable:
        """根据 callback 角色生成对应回调。

        Parameters
        ----------
        key : str
            话题在 ``_last_seen`` 中的唯一键。
        role : str
            回调角色: heartbeat / odom / battery / left_arm_error / right_arm_error
        """
        if role == 'odom':
            def cb(msg, k=key):
                self._last_seen[k] = time.monotonic()
                self._last_odom_vel = (
                    msg.twist.twist.linear.x,
                    msg.twist.twist.angular.z,
                )
            return cb

        if role == 'battery':
            def cb(msg, k=key):
                self._last_seen[k] = time.monotonic()
                if hasattr(msg, 'remain_percent'):
                    self._battery_pct = float(msg.remain_percent)
                elif hasattr(msg, 'percentage'):
                    self._battery_pct = float(msg.percentage)
            return cb

        if role == 'left_arm_error':
            def cb(msg, k=key):
                self._last_seen[k] = time.monotonic()
                if hasattr(msg, 'joint_error'):
                    self._left_arm_errors = list(msg.joint_error)
            return cb

        if role == 'right_arm_error':
            def cb(msg, k=key):
                self._last_seen[k] = time.monotonic()
                if hasattr(msg, 'joint_error'):
                    self._right_arm_errors = list(msg.joint_error)
            return cb

        # 默认: heartbeat — 仅记录时间戳
        def cb(_msg, k=key):
            self._last_seen[k] = time.monotonic()
        return cb

    # ==============================================================
    #  cmd_vel 回调
    # ==============================================================

    def _cb_cmd_vel(self, msg) -> None:
        """速度指令回调。"""
        self._last_seen['_cmd_vel'] = time.monotonic()
        self._last_cmd = (msg.linear.x, msg.angular.z)

    # ==============================================================
    #  服务: 位姿原点重置
    # ==============================================================

    def _srv_reset_origin(self, request, response):
        """将当前 TF 位姿记录为原点偏移。"""
        pose = self._get_raw_pose()
        if pose is not None:
            self._pose_offset = pose.copy()
            x, y, z = pose['x'], pose['y'], pose['z']
            yaw = pose['yaw']
            self.get_logger().info(
                f'位姿原点已重置: '
                f'x={x:.3f} y={y:.3f} z={z:.3f} yaw={yaw:.1f}°')
        else:
            self.get_logger().warn('无法获取当前位姿，原点未重置')
        return response

    # ==============================================================
    #  TF 位姿
    # ==============================================================

    def _get_raw_pose(self) -> Optional[Dict[str, float]]:
        """查询 odom → base_link 变换。"""
        try:
            t = self._tf_buf.lookup_transform(
                self._odom_frame, self._base_frame,
                rclpy.time.Time(),
                timeout=rclpy.duration.Duration(seconds=0.2))
            tr = t.transform.translation
            q = t.transform.rotation
            siny = 2.0 * (q.w * q.z + q.x * q.y)
            cosy = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
            return {
                'x': tr.x, 'y': tr.y, 'z': tr.z,
                'yaw': math.degrees(math.atan2(siny, cosy)),
            }
        except TransformException:
            return None

    # ==============================================================
    #  系统资源
    # ==============================================================

    def _init_network_baseline(self) -> None:
        """初始化网络流量基线。"""
        net = psutil.net_io_counters(pernic=True)
        if self._nic in net:
            c = net[self._nic]
            self._prev_net = (c.bytes_sent, c.bytes_recv, time.monotonic())
        else:
            self._prev_net = (0, 0, time.monotonic())
            avail = ', '.join(sorted(net.keys()))
            self.get_logger().warn(
                f'网卡 "{self._nic}" 不存在，可用: {avail}')

    def _get_system_info(self) -> Dict[str, Any]:
        """采集 CPU / 内存 / 网络 / GPU。"""
        info: Dict[str, Any] = {
            'cpu': round(psutil.cpu_percent(interval=None), 1),
            'mem': round(psutil.virtual_memory().percent, 1),
        }
        try:
            net = psutil.net_io_counters(pernic=True)
            if self._nic in net:
                c = net[self._nic]
                now = time.monotonic()
                dt = now - self._prev_net[2]
                if dt > 0:
                    info['net_up_kbps'] = round(
                        (c.bytes_sent - self._prev_net[0]) / dt / 1024, 2)
                    info['net_down_kbps'] = round(
                        (c.bytes_recv - self._prev_net[1]) / dt / 1024, 2)
                else:
                    info['net_up_kbps'] = 0.0
                    info['net_down_kbps'] = 0.0
                self._prev_net = (c.bytes_sent, c.bytes_recv, now)
            else:
                info['net_up_kbps'] = None
                info['net_down_kbps'] = None
        except Exception:
            info['net_up_kbps'] = None
            info['net_down_kbps'] = None
        info['gpu'] = self._get_gpu() if self._enable_gpu else None
        return info

    def _get_gpu(self) -> Optional[float]:
        """GPU 利用率（%）。"""
        if _GPU_BACKEND == 'jtop' and self._jtop_inst is not None:
            try:
                if self._jtop_inst.ok():
                    gpu = self._jtop_inst.stats.get('GPU', 0)
                    if isinstance(gpu, (int, float)):
                        return round(float(gpu), 1)
            except Exception:
                pass
        if _GPU_BACKEND == 'pynvml':
            try:
                handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                util = pynvml.nvmlDeviceGetUtilizationRates(handle)
                return round(float(util.gpu), 1)
            except Exception:
                pass
        return None

    # ==============================================================
    #  模块状态判定
    # ==============================================================

    def _module_status(self, mod_name: str) -> str:
        """综合判定模块健康状态。

        连续模块 (continuous):
            UNKNOWN → 从未收到 | HEALTHY → 活跃 | STALE → 超时 | ERROR → 错误码非零
        按需模块 (on_demand):
            UNKNOWN → 从未收到 | ACTIVE → 近期活跃 | IDLE → 空闲
        """
        meta = self._module_meta.get(mod_name)
        if meta is None:
            return 'UNKNOWN'

        is_demand = mod_name in self._on_demand_modules

        latest = 0.0
        for k in meta['topic_keys']:
            ts = self._last_seen.get(k, 0.0)
            if ts > latest:
                latest = ts

        if latest == 0.0:
            return 'UNKNOWN'

        elapsed = time.monotonic() - latest

        if is_demand:
            return 'ACTIVE' if elapsed < self._idle_timeout else 'IDLE'

        if mod_name == 'left_arm' and self._left_arm_errors:
            if any(e != 0 for e in self._left_arm_errors):
                return 'ERROR'
        if mod_name == 'right_arm' and self._right_arm_errors:
            if any(e != 0 for e in self._right_arm_errors):
                return 'ERROR'

        return 'HEALTHY' if elapsed < self._hb_timeout else 'STALE'

    # ==============================================================
    #  定时发布
    # ==============================================================

    def _timer_publish(self) -> None:
        """聚合所有状态并发布 JSON。"""
        now_ts = self.get_clock().now().nanoseconds / 1e9

        # 模块状态
        modules: Dict[str, Any] = {}
        for mod_name in self._module_meta:
            modules[mod_name] = self._module_status(mod_name)

        # 电池: 追加百分比
        battery_status = modules.get('battery', 'UNKNOWN')
        battery_entry: Dict[str, Any] = {'status': battery_status}
        if self._battery_pct is not None:
            battery_entry['percentage'] = round(self._battery_pct, 1)
        modules['battery'] = battery_entry

        # 机械臂错误码
        if self._left_arm_errors:
            modules['left_arm_errors'] = self._left_arm_errors
        if self._right_arm_errors:
            modules['right_arm_errors'] = self._right_arm_errors

        # 位姿
        raw = self._get_raw_pose()
        if raw is not None:
            pose = {
                'x':   round(raw['x'] - self._pose_offset['x'], 4),
                'y':   round(raw['y'] - self._pose_offset['y'], 4),
                'z':   round(raw['z'] - self._pose_offset['z'], 4),
                'yaw': round(raw['yaw'] - self._pose_offset['yaw'], 2),
            }
        else:
            pose = None

        # 运动一致性
        consistent = True
        cmd_ts = self._last_seen.get('_cmd_vel', 0.0)
        odom_ts = 0.0
        loc_meta = self._module_meta.get('localization')
        if loc_meta:
            for k in loc_meta['topic_keys']:
                t = self._last_seen.get(k, 0.0)
                if t > odom_ts:
                    odom_ts = t
        now_mono = time.monotonic()
        if (cmd_ts > 0
                and odom_ts > 0
                and (now_mono - cmd_ts) < self._hb_timeout
                and (now_mono - odom_ts) < self._hb_timeout):
            lin_err = abs(self._last_cmd[0] - self._last_odom_vel[0])
            ang_err = abs(self._last_cmd[1] - self._last_odom_vel[1])
            consistent = (
                lin_err < self._motion_thresh
                and ang_err < self._motion_thresh
            )

        # 系统资源
        system = self._get_system_info()

        # JSON 组装
        payload = {
            'timestamp': round(now_ts, 3),
            'module_labels': self._module_labels,
            'modules': modules,
            'pose': pose,
            'motion': {
                'cmd_linear':   round(self._last_cmd[0], 3),
                'cmd_angular':  round(self._last_cmd[1], 3),
                'odom_linear':  round(self._last_odom_vel[0], 3),
                'odom_angular': round(self._last_odom_vel[1], 3),
                'consistent':   consistent,
            },
            'system': system,
        }

        msg = String()
        msg.data = json.dumps(
            payload, separators=(',', ':'), ensure_ascii=False)
        self._pub.publish(msg)

    # ==============================================================
    #  清理
    # ==============================================================

    def destroy_node(self) -> None:
        if self._jtop_inst is not None:
            try:
                self._jtop_inst.close()
            except Exception:
                pass
        if _GPU_BACKEND == 'pynvml':
            try:
                pynvml.nvmlShutdown()
            except Exception:
                pass
        super().destroy_node()


# ═════════════════════════════════════════════════════════════════
#  入口
# ═════════════════════════════════════════════════════════════════

def main(args=None):
    rclpy.init(args=args)
    node = StatusGatewayNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
