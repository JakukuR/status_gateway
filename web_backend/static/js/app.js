/**
 * 机器人状态监控面板 - JavaScript
 * 处理 WebSocket 连接和数据更新
 */

// 全局变量
let socket = null;
let reconnectAttempts = 0;
const MAX_RECONNECT_ATTEMPTS = 10;
const RECONNECT_DELAY = 3000; // 3秒

// DOM 元素
const connectionStatusDot = document.getElementById('connectionStatus').querySelector('.status-dot');
const connectionStatusText = document.getElementById('connectionStatus').querySelector('.status-text');

/**
 * 状态文本翻译
 */
const statusTranslations = {
    'HEALTHY': '正常',
    'ERROR': '错误',
    'STALE': '超时',
    'ACTIVE': '活跃',
    'IDLE': '空闲',
    'UNKNOWN': '未知'
};

// 电池专用状态翻译（因为电池模块是 on_demand 类型，状态可能是 ACTIVE）
const batteryStatusTranslations = {
    'HEALTHY': '正常',
    'ERROR': '异常',
    'ACTIVE': '正常',
    'IDLE': '空闲',
    'UNKNOWN': '未知'
};

/**
 * 状态图标映射
 */
const statusIcons = {
    'HEALTHY': '✓',
    'ERROR': '✗',
    'STALE': '⏱',
    'ACTIVE': '▶',
    'IDLE': '⏸',
    'UNKNOWN': '?'
};

/**
 * 初始化 WebSocket 连接
 */
function initWebSocket() {
    try {
        // 连接到 Socket.IO 服务器
        socket = io();
        
        // 连接成功
        socket.on('connect', () => {
            console.log('WebSocket 连接成功');
            updateConnectionStatus(true);
            reconnectAttempts = 0;
        });
        
        // 连接断开
        socket.on('disconnect', () => {
            console.log('WebSocket 连接断开');
            updateConnectionStatus(false);
            attemptReconnect();
        });
        
        // 连接错误
        socket.on('connect_error', (error) => {
            console.error('WebSocket 连接错误:', error);
            updateConnectionStatus(false);
        });
        
        // 接收状态更新
        socket.on('status_update', (data) => {
            console.log('收到状态更新:', data);
            updateDashboard(data);
        });
        
    } catch (error) {
        console.error('初始化 WebSocket 失败:', error);
        updateConnectionStatus(false);
        attemptReconnect();
    }
}

/**
 * 更新连接状态显示
 */
function updateConnectionStatus(connected) {
    if (connected) {
        connectionStatusDot.classList.remove('disconnected');
        connectionStatusDot.classList.add('connected');
        connectionStatusText.textContent = '已连接';
    } else {
        connectionStatusDot.classList.remove('connected');
        connectionStatusDot.classList.add('disconnected');
        connectionStatusText.textContent = '未连接';
    }
}

/**
 * 尝试重新连接
 */
function attemptReconnect() {
    if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
        reconnectAttempts++;
        console.log(`尝试重新连接... (${reconnectAttempts}/${MAX_RECONNECT_ATTEMPTS})`);
        setTimeout(initWebSocket, RECONNECT_DELAY);
    } else {
        console.error('达到最大重连次数，停止重连');
    }
}

/**
 * 更新仪表盘
 */
function updateDashboard(data) {
    console.log('完整的数据对象:', data);
    console.log('data.battery =', data.battery);
    console.log('data.modules.battery =', data.modules?.battery);
    console.log('data.modules 中的所有键:', Object.keys(data.modules || {}));
    
    // 更新时间戳
    updateTimestamp(data.timestamp);
    
    // 更新模块状态
    updateModules(data.modules, data.module_labels);
    
    // 更新位姿信息
    updatePose(data.pose);
    
    // 更新运动状态
    updateMotion(data.motion);
    
    // 更新系统资源
    updateSystem(data.system);
    
    // 更新电池状态 - 尝试从多个位置获取
    const batteryData = data.battery || data.modules?.battery;
    console.log('使用的 battery 数据:', batteryData);
    updateBattery(batteryData);
    
    // 更新机械臂错误信息
    updateArmErrors(data.modules);
}

/**
 * 更新时间戳
 */
function updateTimestamp(timestamp) {
    const date = new Date(timestamp * 1000);
    const timeStr = date.toLocaleString('zh-CN', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit'
    });
    document.getElementById('timestamp').textContent = `最后更新: ${timeStr}`;
}

/**
 * 更新模块状态
 */
function updateModules(modules, moduleLabels) {
    const moduleGrid = document.getElementById('moduleGrid');
    moduleGrid.innerHTML = '';
    
    for (const [key, status] of Object.entries(modules)) {
        // 跳过特殊字段
        if (key === 'left_arm_errors' || key === 'right_arm_errors') {
            continue;
        }
        
        // 处理电池状态（特殊结构）
        let moduleStatus = status;
        let moduleName = moduleLabels[key] || key;
        
        if (typeof status === 'object' && status !== null) {
            moduleStatus = status.status || 'UNKNOWN';
            if (key === 'battery') {
                moduleName = moduleLabels[key] || key;
            }
        }
        
        // 创建模块卡片
        const card = document.createElement('div');
        card.className = `module-card ${moduleStatus}`;
        
        card.innerHTML = `
            <div class="module-name">${statusIcons[moduleStatus] || '?'} ${moduleName}</div>
            <div class="module-status">${statusTranslations[moduleStatus] || moduleStatus}</div>
        `;
        
        moduleGrid.appendChild(card);
    }
}

/**
 * 更新位姿信息
 */
function updatePose(pose) {
    if (!pose) return;
    
    document.getElementById('poseX').textContent = pose.x?.toFixed(4) || '--';
    document.getElementById('poseY').textContent = pose.y?.toFixed(4) || '--';
    document.getElementById('poseZ').textContent = pose.z?.toFixed(4) || '--';
    document.getElementById('poseYaw').textContent = pose.yaw?.toFixed(2) + '°' || '--';
}

/**
 * 更新运动状态
 */
function updateMotion(motion) {
    if (!motion) return;
    
    document.getElementById('cmdLinear').textContent = motion.cmd_linear?.toFixed(3) + ' m/s' || '--';
    document.getElementById('cmdAngular').textContent = motion.cmd_angular?.toFixed(3) + ' rad/s' || '--';
    document.getElementById('odomLinear').textContent = motion.odom_linear?.toFixed(3) + ' m/s' || '--';
    document.getElementById('odomAngular').textContent = motion.odom_angular?.toFixed(3) + ' rad/s' || '--';
    
    const consistentElement = document.getElementById('motionConsistent');
    if (motion.consistent !== undefined) {
        if (motion.consistent) {
            consistentElement.textContent = '✓ 正常';
            consistentElement.className = 'status ok';
        } else {
            consistentElement.textContent = '✗ 异常';
            consistentElement.className = 'status error';
        }
    }
}

/**
 * 更新系统资源
 */
function updateSystem(system) {
    if (!system) return;
    
    // CPU
    if (system.cpu !== undefined && system.cpu !== null) {
        document.getElementById('cpuBar').style.width = system.cpu + '%';
        document.getElementById('cpuValue').textContent = system.cpu.toFixed(1) + '%';
        
        // 根据使用率改变颜色
        const cpuBar = document.getElementById('cpuBar');
        if (system.cpu > 80) {
            cpuBar.style.background = '#f44336';
        } else if (system.cpu > 60) {
            cpuBar.style.background = '#ff9800';
        }
    }
    
    // 内存
    if (system.mem !== undefined && system.mem !== null) {
        document.getElementById('memBar').style.width = system.mem + '%';
        document.getElementById('memValue').textContent = system.mem.toFixed(1) + '%';
        
        // 根据使用率改变颜色
        const memBar = document.getElementById('memBar');
        if (system.mem > 80) {
            memBar.style.background = '#f44336';
        } else if (system.mem > 60) {
            memBar.style.background = '#ff9800';
        }
    }
    
    // 网络
    document.getElementById('netUp').textContent = system.net_up_kbps?.toFixed(2) + ' KB/s' || '--';
    document.getElementById('netDown').textContent = system.net_down_kbps?.toFixed(2) + ' KB/s' || '--';
}

/**
 * 更新电池状态
 */
function updateBattery(battery) {
    console.log('updateBattery 被调用, battery =', battery);
    
    if (!battery) {
        console.log('battery 数据为空，跳过更新');
        return;
    }
    
    const percentage = battery.percentage;
    const status = battery.status || 'UNKNOWN';
    
    console.log('电池数据 - 百分比:', percentage, '状态:', status);
    
    const batteryPercentElement = document.getElementById('batteryPercent');
    console.log('batteryPercent 元素:', batteryPercentElement);
    
    if (batteryPercentElement) {
        batteryPercentElement.textContent = percentage?.toFixed(1) + '%' || '--%';
        console.log('已设置电池百分比:', batteryPercentElement.textContent);
    } else {
        console.error('找不到 batteryPercent 元素!');
    }
    
    const batteryStatusElement = document.getElementById('batteryStatus');
    console.log('batteryStatus 元素:', batteryStatusElement);
    
    if (batteryStatusElement) {
        batteryStatusElement.className = 'battery-status ' + status;
        
        const statusText = batteryStatusElement.querySelector('.status-text');
        if (statusText) {
            statusText.textContent = batteryStatusTranslations[status] || statusTranslations[status] || status;
            console.log('已设置电池状态:', statusText.textContent);
        }
    } else {
        console.error('找不到 batteryStatus 元素!');
    }
    
    // 根据电量更新图标
    const batteryIcon = batteryStatusElement.querySelector('.battery-icon');
    if (percentage) {
        if (percentage < 20) {
            batteryIcon.textContent = '🪫';
        } else {
            batteryIcon.textContent = '🔋';
        }
    }
}

/**
 * 更新机械臂错误信息
 */
function updateArmErrors(modules) {
    const armErrorSection = document.getElementById('armErrorSection');
    const armErrorContent = document.getElementById('armErrorContent');
    armErrorContent.innerHTML = '';
    
    let hasErrors = false;
    
    // 检查左臂错误
    if (modules.left_arm_errors && Array.isArray(modules.left_arm_errors)) {
        const hasLeftError = modules.left_arm_errors.some(code => code !== 0);
        if (hasLeftError) {
            hasErrors = true;
            armErrorContent.innerHTML += `
                <div class="arm-error-item">
                    <div class="arm-error-title">左机械臂错误</div>
                    <div class="arm-error-codes">[${modules.left_arm_errors.join(', ')}]</div>
                </div>
            `;
        }
    }
    
    // 检查右臂错误
    if (modules.right_arm_errors && Array.isArray(modules.right_arm_errors)) {
        const hasRightError = modules.right_arm_errors.some(code => code !== 0);
        if (hasRightError) {
            hasErrors = true;
            armErrorContent.innerHTML += `
                <div class="arm-error-item">
                    <div class="arm-error-title">右机械臂错误</div>
                    <div class="arm-error-codes">[${modules.right_arm_errors.join(', ')}]</div>
                </div>
            `;
        }
    }
    
    // 显示或隐藏错误区域
    if (hasErrors) {
        armErrorSection.style.display = 'block';
    } else {
        armErrorSection.style.display = 'none';
    }
}

/**
 * 页面加载完成后初始化
 */
document.addEventListener('DOMContentLoaded', () => {
    console.log('机器人状态监控面板初始化...');
    initWebSocket();
});

/**
 * 页面卸载前清理
 */
window.addEventListener('beforeunload', () => {
    if (socket) {
        socket.disconnect();
    }
});
