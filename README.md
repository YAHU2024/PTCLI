# ptcli — Cisco Packet Tracer CLI 使用指南

> **版本**: 1.0.0 | **适用**: Packet Tracer 7.x / 8.0 | **平台**: Windows

---

## 目录

- [1. 快速开始](#1-快速开始)
- [2. 安装](#2-安装)
- [3. 命令参考](#3-命令参考)
  - [3.1 info — 查看文件信息](#31-info--查看文件信息)
  - [3.2 unpack — 解包文件到 XML](#32-unpack--解包文件到-xml)
  - [3.3 configs — 提取设备配置](#33-configs--提取设备配置)
  - [3.4 repack — 重新打包为 .pkt](#34-repack--重新打包为-pkt)
  - [3.5 modify — 修改设备配置](#35-modify--修改设备配置)
  - [3.6 launch — 启动 Packet Tracer](#36-launch--启动-packet-tracer)
  - [3.7 saves — 管理保存文件](#37-saves--管理保存文件)
  - [3.8 api — Network Controller API](#38-api--network-controller-api)
  - [3.9 ios — 交互式 Shell](#39-ios--交互式-shell)
- [4. PT 7.x vs 8.0 差异](#4-pt-7x-vs-80-差异)
- [5. 典型工作流](#5-典型工作流)
- [6. 故障排除](#6-故障排除)

---

## 1. 快速开始

```bash
# 查看帮助
ptcli --help

# 查看某个 .pkt 文件的基本信息
ptcli info "D:\path\to\file.pkt"

# 列出所有本地保存的 Packet Tracer 文件
ptcli saves

# 启动 Packet Tracer
ptcli launch

# 进入交互式 Cisco IOS 风格 Shell
ptcli ios
```

---

## 2. 安装

### 环境要求
- Python 3.8+
- pip

### 安装步骤

```bash
# 1. 进入项目目录
cd D:\YaHu\Documents\CiscoPacketTracer_CLI

# 2. 安装核心依赖
pip install click requests

# 3. （可选）安装增强依赖
pip install pycryptodome    # 硬件加速的 Twofish 解密，PT 7.x 打包/解包推荐
pip install rich              # 更美观的终端输出

# 4. 安装 ptcli 到系统 PATH
pip install -e .

# 现在可以在任意位置使用 ptcli 命令
ptcli --version
```

### 免安装用法

```bash
# 直接使用
python -m ptcli <命令>

# 或双击运行
ptcli.bat <命令>
```

---

## 3. 命令参考

### 3.1 info — 查看文件信息

显示 .pkt/.pka 文件的元数据：文件大小、PT 版本、加密格式、包含的设备列表等。

```bash
ptcli info <文件路径> [--json]
```

| 选项 | 说明 |
|------|------|
| `--json` | 以 JSON 格式输出，适合脚本处理 |

**示例：**

```bash
# 基本用法
ptcli info "C:\Users\YaHu\Cisco Packet Tracer 8.0\saves\实验1.pkt"

# 输出示例：
# File:      实验1.pkt
# Size:      47,558 bytes
# Format:    PT 8.0 (CryptoPP encrypted — use API to interact)
# Devices:   0
#
# Tip: PT 8.0 files use a different encryption...

# JSON 输出（适合脚本/管道处理）
ptcli info "实验1.pkt" --json | python -m json.tool
```

**PT 7.x 文件的额外输出：**

```
File:      lab.pka
Size:      125,430 bytes
Format:    PT 7.x (Twofish-CBC → zlib → XML)
Devices:   4

  [Router]  R1
  [Router]  R2
  [Switch]  S1
  [Switch]  S2
```

---

### 3.2 unpack — 解包文件到 XML

将 PT 7.x 的 .pkt/.pka 文件解密并解压为可读的 XML。

> **注意**: 仅支持 PT 7.x 格式。PT 8.0 文件请使用 `ptcli api` 命令。

```bash
ptcli unpack <文件路径> [输出路径] [--stdout]
```

| 参数 | 说明 |
|------|------|
| `FILE` | 要解包的 .pkt/.pka 文件路径 |
| `OUTPUT` | （可选）XML 输出路径，不指定则打印到 stdout |
| `--stdout` | 强制输出到 stdout |

**示例：**

```bash
# 输出 XML 到终端
ptcli unpack lab.pka --stdout | less

# 保存到文件
ptcli unpack lab.pka lab.xml

# 管道处理：提取特定设备信息
ptcli unpack lab.pka | grep "<NAME>"
```

**XML 结构概览（解包后）：**

```xml
<PACKETTRACER5_ACTIVITY VERSION="7.0">
  <PACKETTRACER5>
    <NAME>Router0</NAME>
    <TYPE>Router 1941</TYPE>
    <CONFIG>
      ! 这里是设备配置
      hostname Router0
      interface GigabitEthernet0/0
       ip address 192.168.1.1 255.255.255.0
      ...
    </CONFIG>
  </PACKETTRACER5>
  <PACKETTRACER5>
    <NAME>Switch0</NAME>
    ...
  </PACKETTRACER5>
  <OPTIONS>...</OPTIONS>
  <ACTIVITY>
    <INSTRUCTIONS>...</INSTRUCTIONS>
  </ACTIVITY>
</PACKETTRACER5_ACTIVITY>
```

---

### 3.3 configs — 提取设备配置

从 .pkt/.pka 文件中提取所有网络设备的配置文本。

> **注意**: 仅支持 PT 7.x 格式。PT 8.0 文件请使用 `ptcli api config`。

```bash
ptcli configs <文件路径> [-d DEVICE] [-o OUTPUT_DIR]
```

| 选项 | 说明 |
|------|------|
| `-d, --device NAME` | 只提取指定设备的配置（支持模糊匹配） |
| `-o, --output DIR` | 将配置保存到目录（每个设备一个 .cfg 文件） |

**示例：**

```bash
# 提取全部设备的配置
ptcli configs lab.pka

# 只提取包含 "Router" 的设备
ptcli configs lab.pka -d Router

# 保存到文件夹
ptcli configs lab.pka -o ./configs/

# 输出目录结构：
# ./configs/
#   Router0.cfg
#   Switch0.cfg
#   Switch1.cfg
```

---

### 3.4 repack — 重新打包为 .pkt

将修改后的 XML 文件重新加密打包为 .pkt/.pka 格式。

```bash
ptcli repack <XML文件> <输出文件>
```

**典型流程：**

```bash
# 1. 解包
ptcli unpack original.pka original.xml

# 2. 用任意编辑器修改 original.xml
notepad original.xml

# 3. 重新打包
ptcli repack original.xml modified.pka

# 4. 用 PT 打开验证
ptcli launch modified.pka
```

---

### 3.5 modify — 修改设备配置

一步完成"解包 → 修改指定设备配置 → 重新打包"。

```bash
ptcli modify <文件路径> <设备名> <配置文件> [-o OUTPUT]
```

| 选项 | 说明 |
|------|------|
| `-o, --output PATH` | 输出路径（默认覆盖原文件） |

**示例：**

```bash
# 准备新配置
echo "hostname MyNewRouter" > new_config.txt

# 修改设备配置
ptcli modify lab.pka Router0 new_config.txt -o lab_modified.pka
```

---

### 3.6 launch — 启动 Packet Tracer

查找并启动 Packet Tracer，可选择直接打开某个 .pkt 文件。

```bash
ptcli launch [文件路径] [--path-only]
```

| 选项 | 说明 |
|------|------|
| `--path-only` | 只打印 PT 可执行文件路径，不启动 |

**自动搜索顺序：**

1. `D:\Cisco Packet Tracer 8.0\bin\PacketTracer.exe`
2. `C:\Program Files\Cisco Packet Tracer *\bin\PacketTracer.exe`
3. 开始菜单快捷方式
4. 系统 PATH 变量
5. 遍历 C: 和 D: 盘根目录（深度限制 4 层）

**示例：**

```bash
# 启动 PT（空白工作区）
ptcli launch

# 启动并直接打开文件
ptcli launch "C:\Users\YaHu\Cisco Packet Tracer 8.0\saves\实验1.pkt"

# 仅查看 PT 安装位置
ptcli launch --path-only
# 输出: D:\Cisco Packet Tracer 8.0\bin\PacketTracer.exe
```

---

### 3.7 saves — 管理保存文件

列出 Packet Tracer saves 目录中的所有 .pkt/.pka 文件。

```bash
ptcli saves [--path-only] [--json]
```

| 选项 | 说明 |
|------|------|
| `--path-only` | 只打印 saves 目录路径 |
| `--json` | JSON 格式输出 |

**示例：**

```bash
# 列出所有保存的文件
ptcli saves

# 输出示例：
# Saves directory: C:\Users\YaHu\Cisco Packet Tracer 8.0\saves
#
#   实验1.pkt                             47,558B  2026-04-19 15:22
#   考核.pkt                              53,437B  2024-05-23 20:55
#   20231203147郑锋.pkt                    52,937B  2024-12-28 23:03

# JSON 输出（用于脚本）
ptcli saves --json
```

---

### 3.8 api — Network Controller API

通过 Packet Tracer 8.0 内置的 REST API 与运行中的拓扑进行交互。

> **前提条件**: 
> 1. Packet Tracer 必须正在运行
> 2. 菜单 → Preferences → Miscellaneous → 勾选 **"Allow External Network Access"**
> 3. 默认监听 `127.0.0.1:58000`

#### 3.8.1 api devices — 列出设备

```bash
ptcli api devices [--host HOST] [--port PORT]
```

```bash
# 默认连接 127.0.0.1:58000
ptcli api devices

# 自定义地址
ptcli api devices --host 192.168.1.100 --port 58000
```

#### 3.8.2 api config — 获取设备配置

```bash
ptcli api config <设备名> [--host HOST] [--port PORT]
```

```bash
# 获取 Router0 的 running-config
ptcli api config Router0

# 保存到文件
ptcli api config Router0 > router0_config.txt
```

#### 3.8.3 api send — 发送 CLI 命令

```bash
ptcli api send <设备名> <命令> [--host HOST] [--port PORT]
```

```bash
# 查看接口状态
ptcli api send Router0 "show ip interface brief"

# 查看路由表
ptcli api send Router0 "show ip route"

# 配置接口
ptcli api send Router0 "configure terminal
interface GigabitEthernet0/1
ip address 10.0.0.1 255.255.255.0
no shutdown
end"

# 查看 VLAN
ptcli api send Switch0 "show vlan brief"
```

**常用 API 命令速查：**

| 命令 | 说明 |
|------|------|
| `show running-config` | 当前运行配置 |
| `show startup-config` | 启动配置 |
| `show ip interface brief` | 接口状态摘要 |
| `show ip route` | 路由表 |
| `show vlan brief` | VLAN 列表 |
| `show mac address-table` | MAC 地址表 |
| `show cdp neighbors` | CDP 邻居 |
| `ping 192.168.1.1` | 连通性测试 |
| `traceroute 192.168.1.1` | 路由跟踪 |

---

### 3.9 ios — 交互式 Shell

启动一个模拟 Cisco IOS 风格的交互式命令行环境。

```bash
ptcli ios [文件路径] [--host HOST] [--port PORT]
```

#### Shell 模式

Shell 模拟了 Cisco IOS 的三级模式：

```
PT>                  # 用户 EXEC 模式
PT#                  # 特权 EXEC 模式
PT(config)#          # 全局配置模式
```

#### 可用命令

**基础命令：**

| 命令 | 说明 |
|------|------|
| `enable` / `en` | 进入特权模式 |
| `disable` | 退回用户模式 |
| `configure terminal` / `conf` | 进入配置模式 |
| `end` | 退出配置模式 |
| `exit` / `quit` | 退出 Shell |
| `?` / `help` | 显示帮助 |

**查看命令（show）：**

| 命令 | 说明 |
|------|------|
| `show version` | 查看 ptcli 和 PT 版本 |
| `show devices` | 列出拓扑中的所有设备 |
| `show device NAME` | 查看指定设备详情和配置 |
| `show config` / `show running-config` | 查看所有设备的配置 |
| `show links` | 查看拓扑连接 |

**文件操作：**

| 命令 | 说明 |
|------|------|
| `open PATH` | 打开一个 .pkt/.pka 文件 |
| `save [PATH]` | 保存当前文件 |
| `info` | 显示当前文件信息 |

**设备交互（需要 PT API 连接）：**

| 命令 | 说明 |
|------|------|
| `device NAME` | 选择要操作的目标设备 |
| `send COMMAND` | 向选中设备发送 CLI 命令 |
| `launch [FILE]` | 启动 Packet Tracer |

#### 完整交互演示

```
$ ptcli ios

┌──────────────────────────────────────────────────────┐
│      Cisco Packet Tracer CLI  v1.0.0                 │
│      Type '?' for help.  'exit' to quit.             │
│      Type 'enable' for privileged mode.              │
└──────────────────────────────────────────────────────┘

PT> enable
Entered privileged mode.

PT# show devices
Name                 Type            Config Size
-----------------------------------------------
Router0              Router 1941          1234
Switch0              Switch 2960           890
PC0                  PC                    120

PT# show device Router0
Device: Router0
Type:   Router 1941

--- Configuration ---
hostname Router0
interface GigabitEthernet0/0
 ip address 192.168.1.1 255.255.255.0
...

PT# configure terminal
Enter configuration commands, one per line. End with 'end'.

PT(config)# device Router0
Selected device: Router0

PT(config)# send "show running-config"
Building configuration...
!
hostname Router0
...

PT(config)# end
Exited configuration mode.

PT# exit
Exiting...
```

---

## 4. PT 7.x vs 8.0 差异

| 功能 | PT 7.x | PT 8.0 |
|------|--------|--------|
| 加密算法 | Twofish-128 CBC | CryptoPP (未公开) |
| 文件直接解包 | ✅ `ptcli unpack` | ❌ 不支持 |
| 文件信息查看 | ✅ 含设备列表 | ✅ 基本元数据 |
| 提取设备配置 | ✅ `ptcli configs` | ❌ 需用 API |
| 修改配置后写回 | ✅ `ptcli modify` | ❌ 需用 API |
| API 交互 | ❌ 无内置 API | ✅ `ptcli api` |
| 推荐交互方式 | 文件操作 | API 操作 |

**判断你的文件是哪个版本：**

```bash
ptcli info yourfile.pkt
# 看输出中的 "Format" 行
```

---

## 5. 典型工作流

### 工作流 1：批量提取学生作业中的配置（PT 7.x）

```bash
# 遍历某个目录下所有 .pka 文件，提取配置
for file in /d/学生作业/*.pka; do
    echo "=== 处理: $file ==="
    mkdir -p "./configs/$(basename "$file" .pka)"
    ptcli configs "$file" -o "./configs/$(basename "$file" .pka)"
done
```

### 工作流 2：修改 .pkt 文件中的设备配置（PT 7.x）

```bash
# 1. 导出当前配置
ptcli configs lab.pka -d Router0 > router_old.cfg

# 2. 编辑配置
notepad router_old.cfg

# 3. 写回文件
ptcli modify lab.pka Router0 router_old.cfg -o lab_v2.pka

# 4. 验证
ptcli launch lab_v2.pka
```

### 工作流 3：通过 API 自动化配置（PT 8.0）

```bash
# 1. 启动 PT
ptcli launch

# 2. 确认 API 可用（等待 PT 完全启动后）
sleep 3
ptcli api devices

# 3. 批量下发配置
ptcli api send Router0 "configure terminal
hostname Core-R1
interface GigabitEthernet0/0
 ip address 10.0.0.1 255.255.255.0
 no shutdown
end"

ptcli api send Switch0 "configure terminal
hostname Access-S1
vlan 10
 name Students
vlan 20
 name Teachers
end"

# 4. 验证
ptcli api send Router0 "show ip interface brief"
ptcli api send Switch0 "show vlan brief"

# 5. 导出最终配置
ptcli api config Router0 > final_configs/Router0.cfg
ptcli api config Switch0 > final_configs/Switch0.cfg
```

### 工作流 4：使用交互式 Shell 进行教学演示

```bash
# 启动 Shell 并加载学生文件
ptcli ios "学生实验.pkt"

# 在 Shell 中演示：
PT> enable
PT# show devices
PT# show config
PT# configure terminal
PT(config)# show device Router0
```

### 工作流 5：CI/CD 自动化检查

```bash
#!/bin/bash
# 自动化检查学生 .pka 文件是否符合要求

STUDENT_FILE="$1"
REQUIRED_DEVICES=("Router0" "Switch0" "PC0")

echo "检查文件: $STUDENT_FILE"

# 检查设备数量
DEVICE_COUNT=$(ptcli info "$STUDENT_FILE" --json | python -c "import sys,json; print(json.load(sys.stdin)['device_count'])")
if [ "$DEVICE_COUNT" -lt "${#REQUIRED_DEVICES[@]}" ]; then
    echo "❌ 设备数量不足: $DEVICE_COUNT < ${#REQUIRED_DEVICES[@]}"
    exit 1
fi

# 检查每台设备配置是否包含关键词
for device in "${REQUIRED_DEVICES[@]}"; do
    config=$(ptcli configs "$STUDENT_FILE" -d "$device")
    if ! echo "$config" | grep -q "ip address"; then
        echo "❌ $device 未配置 IP 地址"
        exit 1
    fi
done

echo "✅ 检查通过"
```

---

## 6. 故障排除

### PT 可执行文件未找到

```bash
# 查看 ptcli 搜索了哪些位置
ptcli launch --path-only

# 如果未找到，可以手动设置：
# 方法1: 将 PT 目录加入 PATH
set PATH=%PATH%;D:\Cisco Packet Tracer 8.0\bin

# 方法2: 直接使用完整路径启动
"D:\Cisco Packet Tracer 8.0\bin\PacketTracer.exe" "yourfile.pkt"
```

### API 连接失败

```
Cannot connect to Packet Tracer API.
```

**解决办法：**

1. 确认 PT 正在运行
2. 确认已启用外部访问：菜单 → **Preferences** → **Miscellaneous** → 勾选 **"Allow External Network Access"**
3. 检查端口：`netstat -an | findstr 58000`
4. 如果是首次使用，PT 可能需要重启

### PT 8.0 文件无法解包

```
Error: PT 8.0 files cannot be unpacked directly.
```

这是正常现象。PT 8.0 使用了新的加密方案。请改用 API：

```bash
# 启动 PT 并打开文件
ptcli launch yourfile.pkt

# 通过 API 交互
ptcli api devices
ptcli api config Router0
```

### 纯 Python Twofish 解密失败

如果 PT 7.x 文件解密失败，安装 `pycryptodome` 可获得更可靠的 Twofish 实现：

```bash
pip install pycryptodome
```

---

## 附录：完整命令速查表

```
ptcli --help                           # 主帮助
ptcli --version                        # 版本号

ptcli info FILE [--json]              # 文件信息
ptcli unpack FILE [OUT] [--stdout]    # 解包到 XML
ptcli configs FILE [-d DEV] [-o DIR]  # 提取设备配置
ptcli repack XML OUT                  # 重新打包
ptcli modify FILE DEV CFG [-o OUT]    # 修改设备配置

ptcli launch [FILE] [--path-only]     # 启动 PT
ptcli saves [--path-only] [--json]    # 列出保存文件

ptcli api devices [--host H] [--port P]          # API: 设备列表
ptcli api config DEVICE [--host H] [--port P]    # API: 获取配置
ptcli api send DEVICE COMMAND [--host H] [--port P]  # API: 发送命令

ptcli ios [FILE] [--host H] [--port P]           # 交互式 Shell
```

---

> **源码**: 基于 [PkaWizard](https://github.com/ferib/PkaWizard) 的协议逆向成果移植到 Python
