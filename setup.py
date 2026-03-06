import os
from glob import glob
from setuptools import setup

package_name = 'status_gateway'

setup(
    name=package_name,
    version='1.0.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
         ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.py')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
    ],
    install_requires=['setuptools', 'psutil'],
    zip_safe=True,
    maintainer='Robotics Team',
    maintainer_email='user@example.com',
    description='Robot status aggregation and JSON publishing node',
    license='MIT',
    entry_points={
        'console_scripts': [
            'status_gateway = status_gateway.status_gateway_node:main',
            'status_monitor = status_gateway.status_monitor:main',
        ],
    },
)
