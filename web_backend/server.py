#!/usr/bin/env python3
"""
ROS 2 状态可视化后端服务器
订阅 /robot_status_json 话题并通过 WebSocket 推送数据到前端
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from flask import Flask, render_template
from flask_socketio import SocketIO
import threading
import json

app = Flask(__name__)
app.config['SECRET_KEY'] = 'ros2_status_secret_key'
socketio = SocketIO(app, cors_allowed_origins='*')


@app.route('/')
def index():
    """主页路由"""
    return render_template('index.html')


class StatusWebBackend(Node):
    """ROS 2 节点，订阅状态并推送到 WebSocket"""
    
    def __init__(self):
        super().__init__('status_web_backend')
        
        # 订阅 /robot_status_json 话题
        self.subscription = self.create_subscription(
            String,
            '/robot_status_json',
            self.status_callback,
            10
        )
        self.subscription  # 防止未使用警告
        
        self.get_logger().info('Status Web Backend 节点已启动')
        self.get_logger().info('订阅话题: /robot_status_json')
    
    def status_callback(self, msg):
        """接收到状态消息时回调"""
        try:
            # 解析 JSON 数据
            status_data = json.loads(msg.data)
            
            # 通过 WebSocket 推送到前端
            socketio.emit('status_update', status_data)
            
        except json.JSONDecodeError as e:
            self.get_logger().error(f'JSON 解析错误: {e}')
        except Exception as e:
            self.get_logger().error(f'处理状态数据时出错: {e}')


def run_flask():
    """运行 Flask 服务器"""
    socketio.run(app, host='0.0.0.0', port=5000, debug=False)


def main(args=None):
    """主函数"""
    # 初始化 ROS 2
    rclpy.init(args=args)
    
    # 创建 ROS 2 节点
    status_backend = StatusWebBackend()
    
    # 在独立线程中运行 Flask 服务器
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    
    print('=' * 60)
    print('ROS 2 状态可视化服务器已启动')
    print('=' * 60)
    print('WebSocket 服务器地址: ws://localhost:5000')
    print('前端页面访问地址: http://localhost:5000')
    print('=' * 60)
    
    try:
        # 运行 ROS 2 节点
        rclpy.spin(status_backend)
    except KeyboardInterrupt:
        pass
    finally:
        # 清理
        status_backend.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
