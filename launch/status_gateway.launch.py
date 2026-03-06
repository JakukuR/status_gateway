"""
status_gateway.launch.py — StatusGateway 节点启动文件

用法:
    ros2 launch status_gateway status_gateway.launch.py
    ros2 launch status_gateway status_gateway.launch.py nic:=wlan0
    ros2 launch status_gateway status_gateway.launch.py config:=/path/to/custom.yaml

注意:
    需要 rm_robot_interfaces（电池 RobotPower 消息），该包位于
    /home/realman/workspace/rm_robot_ws。启动前请确保已 source 该工作空间，
    或由本 launch 文件自动追加其路径。
"""

import os
import sys
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, SetEnvironmentVariable
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


# ── 自动追加 rm_robot_ws 环境路径 ────────────────────────────────
_RM_ROBOT_WS = '/home/realman/workspace/rm_robot_ws/install'

def _prepend_env(var: str, prefix: str) -> str:
    """将 prefix 追加到环境变量（如果尚未包含）。"""
    current = os.environ.get(var, '')
    if prefix not in current.split(os.pathsep):
        return prefix + os.pathsep + current if current else prefix
    return current


def generate_launch_description():
    pkg_dir = get_package_share_directory('status_gateway')
    default_config = os.path.join(
        pkg_dir, 'config', 'status_gateway_config.yaml')

    # 需要追加的子路径（rm_robot_ws/install 下的各个包）
    rm_robot_prefix = os.path.join(_RM_ROBOT_WS, 'rm_robot_interfaces')

    return LaunchDescription([
        # ── 追加 rm_robot_ws 到 AMENT_PREFIX_PATH 和 PYTHONPATH ──
        SetEnvironmentVariable(
            'AMENT_PREFIX_PATH',
            _prepend_env('AMENT_PREFIX_PATH', rm_robot_prefix),
        ),
        SetEnvironmentVariable(
            'PYTHONPATH',
            _prepend_env(
                'PYTHONPATH',
                os.path.join(
                    rm_robot_prefix,
                    'lib', 'python3.10', 'site-packages'),
            ),
        ),

        # ── Launch 参数 ──────────────────────────────────────
        DeclareLaunchArgument(
            'config',
            default_value=default_config,
            description='YAML 配置文件路径',
        ),
        DeclareLaunchArgument(
            'nic',
            default_value='',
            description='网卡名称覆盖（留空使用配置文件值）',
        ),

        # ── 节点 ─────────────────────────────────────────────
        Node(
            package='status_gateway',
            executable='status_gateway',
            name='status_gateway',
            parameters=[{
                'config_file': LaunchConfiguration('config'),
                'network_interface': LaunchConfiguration('nic'),
            }],
            output='screen',
            emulate_tty=True,
        ),
    ])
