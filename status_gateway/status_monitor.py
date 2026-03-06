#!/usr/bin/env python3
"""
status_monitor.py — 终端实时状态仪表盘（调试用）

订阅 /robot_status_json，以 ANSI 彩色表格在终端刷新显示。

用法:
    ros2 run status_gateway status_monitor
"""

import json
import shutil
import sys
import time
from typing import Dict

import rclpy
from rclpy.node import Node
from std_msgs.msg import String


# ═══════════════════ ANSI 颜色 ═══════════════════════════════════
_RST = '\033[0m'
_BOLD = '\033[1m'
_DIM = '\033[2m'

_FG = {
    'green':   '\033[92m',
    'red':     '\033[91m',
    'yellow':  '\033[93m',
    'cyan':    '\033[96m',
    'white':   '\033[97m',
    'gray':    '\033[90m',
    'magenta': '\033[95m',
    'blue':    '\033[94m',
}

_STATUS_STYLE = {
    'HEALTHY': (_FG['green'],   '● HEALTHY '),
    'ACTIVE':  (_FG['green'],   '● ACTIVE  '),
    'STALE':   (_FG['red'],     '✖ STALE   '),
    'ERROR':   (_FG['red'],     '✖ ERROR   '),
    'IDLE':    (_FG['gray'],    '○ IDLE    '),
    'UNKNOWN': (_FG['yellow'],  '? UNKNOWN '),
}

# 模块中文名映射（后备，优先使用 JSON 中的 module_labels）
_MODULE_LABEL_FALLBACK: Dict[str, str] = {
    'chassis':      '底盘驱动',
    'left_arm':     '左机械臂',
    'right_arm':    '右机械臂',
    'body_imu':     '机身 IMU',
    'chassis_imu':  '底盘 IMU',
    'localization': '里程定位',
    'lidar':        '激光雷达',
    'head_camera':  '头部相机',
    'left_camera':  '左臂相机',
    'right_camera': '右臂相机',
    'joint_states': '关节状态',
    'battery':      '电池电源',
    'microphone':   '麦克风  ',
    'gamepad':      '手柄遥控',
    'live_header':  '推流(头)',
    'live_left':    '推流(左)',
    'live_right':   '推流(右)',
    'bag_recorder': '录包服务',
    'upload':       '上传服务',
}


def _colored(text: str, color: str) -> str:
    return f'{_FG.get(color, "")}{text}{_RST}'


def _status_str(status: str) -> str:
    style = _STATUS_STYLE.get(status, (_FG['white'], f'  {status:<8}'))
    return f'{style[0]}{_BOLD}{style[1]}{_RST}'


def _bar(pct: float, width: int = 20,
         fill_color: str = 'green', empty_color: str = 'gray') -> str:
    """生成百分比进度条。"""
    if pct is None:
        return _colored('N/A'.center(width), 'gray')
    filled = int(round(pct / 100 * width))
    filled = max(0, min(width, filled))
    # 根据使用率变色
    if pct > 80:
        fill_color = 'red'
    elif pct > 60:
        fill_color = 'yellow'
    bar_str = (
        _FG.get(fill_color, '') + '█' * filled +
        _FG.get(empty_color, '') + '░' * (width - filled) +
        _RST
    )
    return f'{bar_str} {pct:5.1f}%'


class StatusMonitor(Node):
    """终端仪表盘节点。"""

    def __init__(self):
        super().__init__('status_monitor')
        self._data = None
        self._msg_count = 0
        self._last_ts = 0.0

        self.create_subscription(
            String, '/robot_status_json',
            self._cb, 10)

        # 10 Hz 刷新终端（比数据源快，保证即时显示）
        self.create_timer(0.1, self._render)

        # 隐藏光标
        sys.stdout.write('\033[?25l')
        sys.stdout.flush()

    def _cb(self, msg: String) -> None:
        try:
            self._data = json.loads(msg.data)
            self._msg_count += 1
            self._last_ts = time.time()
        except json.JSONDecodeError:
            pass

    def _render(self) -> None:
        """刷新终端显示。"""
        cols, rows = shutil.get_terminal_size((100, 40))
        lines = []
        L = lines.append

        # ── 标题栏 ───────────────────────────────────────────
        header = ' 🤖 Robot Status Monitor '
        L(f'\n{_BOLD}{_FG["cyan"]}{"═" * cols}{_RST}')
        L(f'{_BOLD}{_FG["cyan"]}{header:^{cols}}{_RST}')
        L(f'{_BOLD}{_FG["cyan"]}{"═" * cols}{_RST}')

        if self._data is None:
            L('')
            L(_colored(
                '  ⏳ 等待 /robot_status_json 数据...'
                '（确保 status_gateway 节点正在运行）', 'yellow'))
            L('')
            self._output(lines)
            return

        d = self._data
        ts = d.get('timestamp', 0)
        age = time.time() - self._last_ts

        # 数据新鲜度指示
        freshness = (
            _colored('● LIVE', 'green') if age < 2
            else _colored('● STALE', 'red')
        )
        L(f'  {_DIM}Timestamp: {ts:.3f}  |  '
          f'Msgs: {self._msg_count}  |  '
          f'Age: {age:.1f}s{_RST}  {freshness}')
        L('')

        # ═══════════════ 模块状态 ═══════════════════════════
        L(f'  {_BOLD}{_FG["white"]}┌─ 模块状态 '
          f'{"─" * max(0, cols - 18)}┐{_RST}')

        modules = d.get('modules', {})
        # 动态标签: JSON 内的 module_labels 优先，后备用默认
        labels: Dict[str, str] = {}
        labels.update(_MODULE_LABEL_FALLBACK)
        labels.update(d.get('module_labels', {}))

        # 分两列显示 — 按 labels 中出现的顺序排列
        mod_keys = [k for k in labels if k in modules]
        for k in modules:
            if k not in labels and k not in (
                    'left_arm_errors', 'right_arm_errors'):
                mod_keys.append(k)

        half = (len(mod_keys) + 1) // 2
        col1 = mod_keys[:half]
        col2 = mod_keys[half:]

        for i in range(half):
            parts = []
            for col_list in (col1, col2):
                if i < len(col_list):
                    key = col_list[i]
                    label = labels.get(key, key[:10].ljust(10))
                    val = modules.get(key, 'UNKNOWN')

                    # battery 特殊处理
                    if isinstance(val, dict):
                        st = val.get('status', 'UNKNOWN')
                        pct = val.get('percentage')
                        extra = (f' {pct:.0f}%' if pct is not None
                                 else '')
                        parts.append(
                            f'  {label}  {_status_str(st)}'
                            f'{_colored(extra, "cyan")}')
                    else:
                        parts.append(
                            f'  {label}  {_status_str(val)}')
                else:
                    parts.append('')

            # 对齐两列
            left = parts[0] if parts else ''
            right = parts[1] if len(parts) > 1 else ''
            L(f'  {left:<50s}{right}')

        # 机械臂错误码
        for arm, label in [('left_arm_errors', '左臂'),
                           ('right_arm_errors', '右臂')]:
            errs = modules.get(arm)
            if errs and any(e != 0 for e in errs):
                err_str = ', '.join(
                    _colored(str(e), 'red') if e != 0
                    else _colored('0', 'gray')
                    for e in errs
                )
                L(f'  {_FG["red"]}⚠ {label}关节错误码: '
                  f'[{err_str}{_FG["red"]}]{_RST}')

        L('')

        # ═══════════════ 位姿 ═══════════════════════════════
        L(f'  {_BOLD}{_FG["white"]}┌─ 机器人位姿 (odom→base_link) '
          f'{"─" * max(0, cols - 36)}┐{_RST}')

        pose = d.get('pose')
        if pose:
            px = pose.get('x', 0.0)
            py = pose.get('y', 0.0)
            pz = pose.get('z', 0.0)
            pw = pose.get('yaw', 0.0)
            L('  X: %s m    Y: %s m    Z: %s m    Yaw: %s°' % (
                _colored(f'{px:+8.4f}', 'cyan'),
                _colored(f'{py:+8.4f}', 'cyan'),
                _colored(f'{pz:+8.4f}', 'cyan'),
                _colored(f'{pw:+7.2f}', 'magenta')))
        else:
            L(f'  {_colored("  TF 变换不可用", "yellow")}')
        L('')

        # ═══════════════ 运动一致性 ═════════════════════════
        motion = d.get('motion', {})
        consistent = motion.get('consistent', True)
        motion_icon = (
            _colored('✓ 正常', 'green') if consistent
            else _colored('✖ 偏差异常', 'red')
        )
        L(f'  {_BOLD}{_FG["white"]}┌─ 运动状态 '
          f'{"─" * max(0, cols - 18)}┐{_RST}')
        L(f'  指令速度   lin={motion.get("cmd_linear", 0):+.3f} m/s  '
          f'ang={motion.get("cmd_angular", 0):+.3f} rad/s')
        L(f'  实际速度   lin={motion.get("odom_linear", 0):+.3f} m/s  '
          f'ang={motion.get("odom_angular", 0):+.3f} rad/s')
        L(f'  一致性检查  {motion_icon}')
        L('')

        # ═══════════════ 系统资源 ═══════════════════════════
        sys_info = d.get('system', {})
        L(f'  {_BOLD}{_FG["white"]}┌─ 系统资源 '
          f'{"─" * max(0, cols - 18)}┐{_RST}')
        L(f'  CPU  {_bar(sys_info.get("cpu"), 25)}')
        L(f'  MEM  {_bar(sys_info.get("mem"), 25)}')

        gpu = sys_info.get('gpu')
        if gpu is not None:
            L(f'  GPU  {_bar(gpu, 25)}')

        net_up = sys_info.get('net_up_kbps')
        net_down = sys_info.get('net_down_kbps')
        if net_up is not None and net_down is not None:
            L(f'  NET  ↑ {_colored(f"{net_up:8.1f}", "green")} KB/s'
              f'    ↓ {_colored(f"{net_down:8.1f}", "cyan")} KB/s')
        else:
            L(f'  NET  {_colored("网卡不可用", "yellow")}')

        L('')
        L(f'  {_DIM}按 Ctrl+C 退出{_RST}')
        L(f'{_BOLD}{_FG["cyan"]}{"═" * cols}{_RST}')

        self._output(lines)

    @staticmethod
    def _output(lines) -> None:
        """清屏并输出。"""
        # 移动光标到左上角（避免闪烁，比 os.system('clear') 更流畅）
        sys.stdout.write('\033[H\033[J')
        sys.stdout.write('\n'.join(lines) + '\n')
        sys.stdout.flush()

    def destroy_node(self) -> None:
        # 恢复光标
        sys.stdout.write('\033[?25h')
        sys.stdout.flush()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = StatusMonitor()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
