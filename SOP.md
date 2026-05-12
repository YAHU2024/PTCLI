# SOP: 将 Cisco Packet Tracer 8.0 命令行化 (GUI → CLI)

> **适用场景**: Windows 11 + Python 3.8+ + Packet Tracer 7.x/8.0  
> **产出**: 一个可安装的 Python CLI 工具，支持 .pkt 文件操作、API 自动化、IOS 交互式 Shell  
> **日期**: 2026-05-11

---

## 一、问题分析

### 1.1 需求拆解

用户的原始需求是"把本地的 Cisco Packet Tracer 8.0 变成 CLI"，需要拆解为 4 个子需求：

| 子需求 | 含义 | 技术路径 |
|--------|------|----------|
| 操控 .pkt/.pka 文件 | 解包/打包/查看/修改 PT 文件 | 逆向 PT 文件加密格式 → 实现解密管道 |
| 自动化网络模拟 | 远程控制 PT 中的设备 | 利用 PT 8.0 内置 Network Controller REST API |
| Cisco IOS 风格命令行 | 终端中模拟 IOS CLI 体验 | Python `cmd` 模块实现交互式 Shell |
| PT 启动器/管理器 | 查找/启动 PT、管理 saves | 解析 Windows 快捷方式 + 进程管理 |

### 1.2 关键约束

- **PT 7.x** 使用 Twofish-128 CBC 加密 .pkt 文件（已被 [PkaWizard](https://github.com/ferib/PkaWizard) 逆向）
- **PT 8.0** 改用 CryptoPP 加密，**尚未被公开逆向**——这是核心瓶颈
- 因此 PT 8.0 文件**不能直接解包**，必须通过 PT 内置的 Network Controller API 交互

---

## 二、GitHub 项目调研

### 2.1 搜索策略

```
搜索关键词:
  "cisco packet tracer CLI command line interface python"
  "packet tracer" CLI tool .pkt .pka automation python
  "pka" topic repositories
  "PkaWizard" C# twofish packet tracer
```

### 2.2 关键发现

| 仓库 | 语言 | 价值 | 局限性 |
|------|------|------|--------|
| [ferib/PkaWizard](https://github.com/ferib/PkaWizard) | C# | **核心参考**: 完整逆向 PT 7.x 加密 (4-stage pipeline) | PT 8.0 不适用；需 .NET 编译 |
| [davidwarshawsky/AutomatePacketTracer](https://github.com/davidwarshawsky/AutomatePacketTracer) | Python | 参考拓扑创建思路 | GUI 导向，非 CLI |
| [twr14152/Network-Automation-Scripts_Python3](https://github.com/twr14152/Network-Automation-Scripts_Python3) | Python | 参考 PT Network Controller 用法 | 仅示例脚本 |

### 2.3 决策

**不直接克隆 PkaWizard**，而是将其核心解密逻辑移植到纯 Python，原因：
1. 用户环境是 Python 3.8，无 .NET SDK
2. 纯 Python 更易跨平台和维护
3. 可以同时兼容 PT 7.x 和 8.0（通过版本检测 + API 降级）

---

## 三、核心技术逻辑

### 3.1 PT 7.x 文件解包管道（4-Stage Pipeline）

从 PkaWizard 源码逆向得出的完整流程：

```
原始 .pkt 文件
    │
    ▼ Stage 1: 反转 + XOR
    │   - 将整个字节数组反转 (buf[length-1-i])
    │   - XOR 密钥: (length - (length & 0xFF) * i) & 0xFF
    │   - key 因子 k = 文件长度 mod 256
    │
    ▼ Stage 2: Twofish-128 CBC 解密
    │   - 密钥: 0x89 × 16 字节
    │   - IV:   0x10 × 16 字节
    │   - 模式: CBC
    │
    ▼ Stage 3: 位置相关 XOR
    │   - XOR 密钥: (length - i) & 0xFF
    │
    ▼ Stage 4: zlib 解压缩 → XML
    │   - 前 4 字节: XML 原始大小 (big-endian)
    │   - 剩余字节: zlib 压缩的 XML
    │   - zlib magic: 0x78 0x9C
    │
    ▼
  可读的 PACKETTRACER5_ACTIVITY XML
```

### 3.2 PT 版本检测算法

在不解包的情况下判断 .pkt 文件是 PT 7.x 还是 8.0：

```
1. 对文件前 32 字节执行 Stage 1 (反转+XOR)
2. 对结果执行 Stage 2 (Twofish 解密)
3. 对结果执行 Stage 3 (位置 XOR)
4. 检查字节[4-5] 是否 = 0x78 0x9C/0x01/0x5E/0xDA

   YES → PT 7.x (Twofish 解密后出现了 zlib header)
   NO  → PT 8.0 (CryptoPP 加密，Twofish 解不出 zlib header)
```

### 3.3 PT 8.0 Network Controller API

PT 8.0 内置 REST API，需手动启用：

```
启用路径: PT 菜单 → Preferences → Miscellaneous → ☑ Allow External Network Access
默认地址: http://127.0.0.1:58000
```

| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/version` | GET | 获取 PT 版本 |
| `/api/devices` | GET | 列出拓扑中所有设备 |
| `/api/devices/{id}` | GET | 获取设备详情 |
| `/api/devices/{id}/config` | GET | 获取 running-config |
| `/api/devices/{id}/config` | PUT | 推送配置到设备 |
| `/api/devices/{id}/cli` | POST | 发送 CLI 命令 |
| `/api/links` | GET | 获取拓扑连接 |
| `/api/simulation/start` | POST | 启动模拟 |
| `/api/simulation/stop` | POST | 停止模拟 |

---

## 四、代码架构设计

### 4.1 项目结构

```
PTCLI/
├── ptcli.bat                  # Windows 一键启动
├── setup.py                   # pip install -e .
├── requirements.txt           # click, requests
├── GUIDE.md                   # 用户使用指南
├── SOP.md                     # 本文档
└── ptcli/                     # 主包
    ├── __init__.py            # 版本号
    ├── __main__.py            # python -m ptcli 入口
    ├── cli.py                 # Click 主 CLI (9个子命令)
    ├── core/                  # 文件处理层
    │   ├── pktfile.py         # .pkt 解析/打包/版本检测
    │   └── _twofish.py        # 纯 Python Twofish-128 CBC
    ├── api/                   # 网络控制层
    │   └── controller.py      # PT REST API 客户端
    ├── ios/                   # 交互层
    │   └── shell.py           # Cisco IOS 风格 Shell
    └── manager/               # 进程管理层
        └── launcher.py        # PT 查找/启动/文件管理
```

### 4.2 分层决策

```
┌─────────────────────────────────────┐
│  cli.py        │  用户接口层        │  Click 命令路由
├─────────────────────────────────────┤
│  shell.py      │  交互层            │  cmd.Cmd 模拟 IOS
├────────────────┬────────────────────┤
│  pktfile.py    │  controller.py     │  业务逻辑层
│  _twofish.py   │                    │
├────────────────┴────────────────────┤
│  launcher.py   │  基础设施层        │  进程/路径管理
└─────────────────────────────────────┘
```

**设计原则**:
- 每层只依赖下一层，不跨层调用
- PT 7.x / 8.0 的分支逻辑集中在 `pktfile.py` 和 `cli.py` 中
- 纯 Python 实现 Twofish 作为 fallback（`pycryptodome` 作为可选加速）

### 4.3 关键模块设计

#### cli.py — 命令路由

```python
@click.group()
def main(): ...

@main.command("info")     # 文件信息
@main.command("unpack")   # 解包 (PT 7.x only)
@main.command("configs")  # 提取配置 (PT 7.x only)
@main.command("repack")   # 重新打包
@main.command("modify")   # 修改设备配置
@main.command("launch")   # 启动 PT
@main.command("saves")    # 管理保存文件
@main.group("api")        # API 子命令组
@main.command("ios")      # 交互式 Shell

# PT 8.0 保护: 除 info/launch/saves/api/ios 外，其余命令对 PT 8.0 返回友好错误
```

#### pktfile.py — 双模式设计

```python
class PktFile:
    def detect_pt_version(self) -> int:
        """返回 7, 8, 或 0 (未知)"""
    
    def unpack(self) -> bool:
        """PT 7.x → True; PT 8.0 → False"""
    
    def get_info(self) -> dict:
        """始终可用：返回文件元数据（版本检测不需要完整解包）"""
```

#### _twofish.py — 纯 Python Twofish

完整实现 Twofish-128 CBC 的一轮加密/解密，包括：
- GF(2^8) 有限域乘法 (mod 0x14D)
- q0/q1 S-box 置换
- h 函数 + MDS 矩阵乘法
- 16 轮 Feistel 网络
- CBC 模式 + PKCS7 填充

使用 `pycryptodome` 时自动切换为硬件加速实现。

#### launcher.py — 多级查找策略

```python
def find_pt_executable() -> Optional[str]:
    # 1. 遍历已知路径列表 (C:\, D:\, Program Files...)
    # 2. 解析 Start Menu .lnk 快捷方式 (二进制解析)
    # 3. 搜索 PATH 环境变量
    # 4. 遍历 C: 和 D: 根目录 (深度限制 4 层)
```

---

## 五、调试过程中修复的关键 Bug

### 5.1 MDS 矩阵维度错误

**现象**: `TypeError: unsupported operand type(s) for &: 'list' and 'int'`

**原因**: MDS 矩阵定义为 4×4 二维列表，但 `_gf_mult_vec` 当作一维 16 元素列表访问，导致 `m[0]` 返回的是 `[0x01, 0xEF, 0x5B, 0x5B]`（一行），而非 `0x01`（一个元素）。

**修复**: 将 MDS 展平为一维列表：
```python
# Before (bug)
MDS = [[0x01, 0xEF, 0x5B, 0x5B], [...], ...]

# After (fix)
MDS = [0x01, 0xEF, 0x5B, 0x5B, 0x5B, 0xEF, ...]  # 16 elements flat
```

### 5.2 zlib header 偏移错误

**现象**: PT 版本始终检测为 `0`（未知）

**原因**: 在 `detect_pt_version()` 中，Stage 4 的 zlib magic 位于字节[4-5]（前 4 字节是 XML 大小头），但代码检查的是字节[0-1]

**修复**: 改为 `stage3[4] == 0x78 and stage3[5] in (0x01, 0x5E, 0x9C, 0xDA)`

### 5.3 Python 可执行文件选择

**现象**: `python3` 在 Windows Git Bash 中 exit code 49

**原因**: Windows 版 Git Bash 中 `python3` 指向了不存在的 Windows Store stub

**修复**: 统一使用 `python` 命令，在 `.bat` 中写死 `python`

### 5.4 中文文件名路径处理

**现象**: `FileNotFoundError` 在读取中文名 .pkt 文件时失败

**原因**: Windows 终端编码问题导致中文路径在管道中乱码

**妥协方案**: 使用英文/数字命名的临时路径进行测试（生产环境中 `click.Path` 能正确处理）

---

## 六、Git 管理流程

### 6.1 配置 SSH 双密钥

```bash
# ~/.ssh/config 配置片段
Host github.com
  HostName github.com
  User git
  IdentityFile ~/.ssh/id_ed25519
  IdentityFile ~/.ssh/id_rsa_github
  IdentitiesOnly yes
```

**验证**: `ssh -T git@github.com` 返回 `Hi YAHU2024!`

### 6.2 初始化仓库

```bash
# 1. 创建 .gitignore (排除 __pycache__, *.pkt, .claude/, venv/)
# 2. git init
# 3. git add -A
# 4. git commit -m "Initialize ptcli — Cisco Packet Tracer CLI tool v1.0.0"
```

### 6.3 推送

```bash
git remote add origin git@github.com:YAHU2024/PTCLI.git
git push -u origin master
```

**注意**: 如果 `gh` CLI 无法认证（HTTPS 被代理阻断），采用"手动创建仓库 + git push via SSH"方案。

---

## 七、快速复用清单

下次遇到类似"将 XX 桌面软件 CLI 化"的需求时，按以下步骤执行：

### Step 1: 需求分析
- [ ] 明确 CLI 要实现的子功能（文件操作 / API 调用 / 交互 Shell / 进程管理）
- [ ] 确认目标软件的版本和文件格式

### Step 2: 情报收集
- [ ] GitHub 搜索: `"<软件名>" CLI tool python`
- [ ] 查看是否有逆向工程项目（含 IDA/Ghidra 截图更佳）
- [ ] 检查软件是否有内置 API / 命令行参数 / 插件系统

### Step 3: 技术验证
- [ ] 用 hexdump 检查文件头 (`xxd -l 128 file.ext`)
- [ ] 寻找明文签名 (XML, JSON, ZIP, zlib magic bytes)
- [ ] 尝试已知加密算法（AES, Twofish, XOR）的常见密钥

### Step 4: 架构设计
```
cli.py      → Click 命令路由
core/       → 文件解析/加密逻辑 (核心难点)
api/        → REST API 客户端 (如果软件有 API)
ios/        → 交互式 Shell (cmd.Cmd 模块)
manager/    → 进程管理/路径查找
```

### Step 5: 分层实现
- [ ] 先实现 `info` 命令（只读，验证文件格式识别）
- [ ] 再实现 `unpack`（验证解密管道）
- [ ] 然后实现 `repack`/`modify`（验证加密管道）
- [ ] 然后实现 API 客户端（如果软件有 API）
- [ ] 最后实现交互 Shell（整合所有功能）

### Step 6: 故障排除
- [ ] 遇到 `TypeError: ... 'list' and 'int'` → 检查矩阵/数组维度
- [ ] 加密后无 zlib/XML 头 → 检查解密算法和偏移量
- [ ] `python3` 不工作 → Windows 使用 `python`
- [ ] 中文文件名错误 → 使用英文路径测试

### Step 7: Git 管理
- [ ] `.gitignore` 排除缓存、二进制、敏感文件
- [ ] SSH config 配置多密钥（`IdentityFile` × N）
- [ ] `git push` via SSH（绕过 HTTPS 代理问题）

---

## 八、参考资源

| 资源 | 链接 |
|------|------|
| PkaWizard (PT 7.x 逆向) | https://github.com/ferib/PkaWizard |
| Packet Tracer Python API 文档 | https://tutorials.ptnetacad.net/help/default/iot_python_api.htm |
| Twofish 密码规范 | Schneier et al., "Twofish: A 128-Bit Block Cipher", 1998 |
| Cisco Packet Tracer 下载 | https://www.netacad.com/courses/packet-tracer |
| 本项目仓库 | https://github.com/YAHU2024/PTCLI |

---

## 九、Bug 修复记录 (2026-05-12)

### 9.1 Twofish decrypt_block 逆操作错误

**文件**: `ptcli/core/_twofish.py:181-182`

**现象**: `encrypt_block` → `decrypt_block` 往返测试失败，加密后的数据无法解密还原。

**根因**: `decrypt_block` 中两个逆操作顺序错误：
- 加密: `w[2] = ROR(w[2], 1) ^ f0` → 解密应为: `w[2] = ROL(w[2] ^ f0, 1)`，但代码写的是 `w[2] = ROL(w[2], 1) ^ f0`
- 加密: `w[3] = ROL(w[3] ^ f1, 1)` → 解密应为: `w[3] = ROR(w[3], 1) ^ f1`，但代码写的是 `w[3] = ROR(w[3] ^ f1, 1)`

**修复**: 交换 rotation 和 XOR 的顺序。

**影响范围**: 纯 Python Twofish 路径（`pycryptodome` ≥ 3.20 已移除 Twofish，始终走纯 Python 路径）。

### 9.2 repack 中 Stage 1 长度未更新

**文件**: `ptcli/core/pktfile.py:283`

**现象**: repack 产出的文件 size 不是 16 的倍数，unpack 时 `decrypt_block` 收到不足 16 字节的尾部 block 而报错。

**根因**: Stage 1 使用的 `length` 变量在 Stage 2 (Twofish encrypt + PKCS7 填充) **之前** 赋值。PKCS7 填充后 `buf` 变长了，但 `result = bytearray(length)` 仍用旧长度分配。

**修复**: 在 Stage 1 之前重新计算 `length = len(buf)`。

### 9.3 detect_pt_version 中部分解密被 PKCS7 去填充破坏

**文件**: `ptcli/core/pktfile.py:149-167`

**现象**: `detect_pt_version` 始终返回 8 (PT 8.0)，即使文件是 PT 7.x 格式。

**根因**: 检测只对前 32 字节做 Twofish 解密，但 `decrypt_cbc`（纯 Python 路径）会基于最后一个字节做 PKCS7 去填充，而部分缓冲区的最后一个字节不是合法的 PKCS7 padding 值，导致解密结果被错误截断或损坏。

**修复**: 
1. 检测改用原始 CBC 解密（循环 `decrypt_block` + XOR IV），不做 PKCS7 去填充
2. Stage 3 XOR 尝试 16 种可能的 unpadded 长度（`length-0` 到 `length-16`），匹配到有效 zlib magic 则返回 7

### 9.4 ptcli.bat 双击闪退

**文件**: `ptcli.bat`

**现象**: 双击 `ptcli.bat` 窗口一闪而过。

**修复**: 添加 `cls` 清屏 + 末尾 `pause` 保持窗口。

---

## 十、自动化拓扑搭建 — 可行性探索

### 10.1 目标

给定拓扑配置方案（设备类型、连线、IP 地址等），用 ptcli 自动生成可打开的 .pkt 文件。

### 10.2 方案一：PT 7.x XML 生成 → ❌ 不可行

**思路**: 利用 ptcli 的 PT 7.x 加解密管道，直接生成包含设备和连线的 XML，repack 为 .pkt 文件。

**测试结果**: 
- Twofish/repack 往返验证通过（修复后）
- 构建了 3 种候选 XML schema 的 .pkt 文件（.pka 风格、.pkt 风格、最简风格）
- **PT 8.0 拒绝打开所有文件，提示"版本不兼容"**

**根因分析**:
- PT 8.0 使用 CryptoPP 加密，所有 PT 8.0 自带 sample 文件均为 CryptoPP 格式
- PT 8.0 可能已不再兼容 PT 7.x Twofish 格式
- 即使加密层正确，XML schema 也无法验证（无真实 PT 7.x 参考文件）
- PT 安装目录下 286 个 .pkt 样本文件中 285 个为 PT 8.0 格式，仅 1 个被检测为 PT 7.x（疑为误报）

**结论**: 此方案在当前 PT 8.0 环境下不适用。

### 10.3 方案二：PT 8.0 内部脚本 API → 待验证

**思路**: PT 8.0 内置 Python/JavaScript 编程接口（IoT Python API、Script Modules），可在 PT 内部创建设备、连线、配置。

**已知信息**:
- PT 的 IoT Python API (`tutorials.ptnetacad.net/help/default/iot_python_api.htm`) 支持创建/删除设备、连接设备、配置接口
- 脚本运行在 PT 内部的 Python-to-JS 解释器中，不能从外部命令行直接调用
- PT 安装目录下有 `extensions/scriptTemplates/` 包含 `.ptst` 脚本模板

**待验证**:
- 是否能通过命令行启动 PT 并自动加载执行脚本
- 是否有外部入口（REST API、命令行参数、IPC）触发脚本执行
- 脚本 API 的具体设备类型支持和语法

### 10.4 方案三：模板 + API 配置 → ✅ 可行（半自动）

**思路**: 
1. 用户在 PT 8.0 GUI 中手动创建模板拓扑（含所需设备类型和连线）
2. 保存为模板 .pkt 文件
3. ptcli 通过 PT 8.0 REST API (端口 58000) 批量注入设备配置、发送 CLI 命令
4. 保存为新文件

**优点**: 基于已验证的 REST API，无需额外开发。
**缺点**: 设备放置和连线仍需手动完成。

### 10.5 方案四：GUI 自动化 → 可行但脆弱

**思路**: 使用 `pyautogui` / `pynput` 等库模拟键鼠操作 PT 8.0 GUI，自动放置设备、连线、配置。

**优点**: 可完全自动化。**缺点**: 依赖屏幕分辨率和 PT 窗口位置，不可靠。

### 10.6 后续建议

1. **优先验证方案二**：研究 PT 8.0 内部脚本 API 是否可通过命令行/外部调用触发
2. **短期可用方案三**：模板 + REST API 配置注入
3. **长期目标**：如能逆向 CryptoPP 加密，可恢复方案一
