from setuptools import setup, find_packages

setup(
    name="ptcli",
    version="1.0.0",
    description="Cisco Packet Tracer Command Line Interface",
    author="ptcli",
    packages=find_packages(),
    install_requires=[
        "click>=8.0.0",
        "rich>=10.0.0",
        "requests>=2.25.0",
        "pycryptodome>=3.10.0",
        "xmltodict>=0.12.0",
    ],
    entry_points={
        "console_scripts": [
            "ptcli=ptcli.cli:main",
        ],
    },
    python_requires=">=3.8",
)
