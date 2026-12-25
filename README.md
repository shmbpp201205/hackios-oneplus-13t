# 一加 13T · HakiOS / iOS 27.2

一加 13T 国行 **PKX110 / pagani / SM8750 / Adreno 830** 的实验性移植源码。项目记录的用户态版本为 **iOS 27.2 / 24B119 / iPhone16,1**，Android 测试基线为 ColorOS 15.0.2.101 CN01。

**已有进入可操作桌面、Plus 键启动选择、独立 System/Data 卷以及中文和深色模式跨重启保留的实机记录。当前源码仍处于调试阶段，不是稳定发行版，也尚未完成跨机器完整系统构建及开机验收。**

## 当前进度 · 2026-12-25

- 启动、锁屏、桌面、设置、基础触控及 1216×2640 输出已有记录；Adreno 830 已参与 Metal、桌面和玻璃材质绘制。
- 测试机已由只读 DSU 实验推进到独立 System/Data 卷，安装过默认 Android、Plus 键选择 HakiOS 的启动选择器。独立 Data 未加密，实验仍保留约 300 秒自动返回。
- 面板传输约 120.4 Hz，**不代表新画面达到 120 FPS**。近期两段 Dawn 采样约为 52.93 和 59.93 帧/秒，仍有首开、图标资源及交互延迟。
- Glide 单次测试停在白苹果；Dawn 复用 Tempo 图形库后有一次启动及交互日志，尚不能认定偶发停滞、SpringBoard 稳定性或锁屏加号问题已经修复。
- Wi-Fi 联网、蓝牙、音频出声、充电控制、待机唤醒和长期稳定性仍未完成验收。

完整状态、证据范围与下一步见 [当前进度](docs/STATUS.md)、[独立卷及双系统开发记录](docs/pagani-dual-128.md)、[图形实测](docs/gpu-24B119.md)及[交互响应研究](docs/gpu-responsive.md)。历史只读 DSU 结果另见[实机验证](docs/validation.md)。

## 获取与构建

```bash
git clone --recurse-submodules https://github.com/shmbpp201205/hackios-oneplus-13t.git
cd hackios-oneplus-13t
bash tests/host.sh
python3 tools/source_audit.py
```

主机测试需要 Linux/WSL、Python 3.10+、Bash、C11/C++17 编译器；源码审计及新构建入口需要 Python 3.11+。不需要连接手机。

已公开可独立编译的内核和 OpenDuet **组件**入口：

```bash
python3 tools/build_source.py shim --work /tmp/pagani-shim
python3 tools/build_source.py kernel --work /tmp/pagani-kernel \
  --sdk /absolute/path/iPhoneOS16.5.sdk --llvm /usr/lib/llvm-21/bin --jobs 4
```

完整的环境、固定版本、外部输入、历史脚本限制及尚存阻断见 **[构建与复现](docs/BUILD.md)**，本次实测结果见[发布验证](docs/publication-validation.md)。

**仅拉取开源代码不能生成完整 Apple 用户态。** 构建者还需准备 SDK、匹配的系统与 dyld 输入、设备身份及厂商固件；完整打包仍存在对历史本地模板和专机存储信息的依赖。本仓库不将组件编译成功等同于完整系统可以开机。

## 源码布局

| 路径 | 内容 |
|---|---|
| `src/hakios/` | 本地 HakiOS 源码，包括 PKX110 板级配置、loader、OpenDuet、APFS、基础内核构建和用户态工具 |
| `patches/xnu-12377-base.patch` | 固定 Apple XNU 版本到实际使用的 HakiOS 基础树的完整源码差异 |
| `src/kernel-dawn/` | 与 Dawn 构建回执匹配的完整驱动生成树 |
| `src/dawn-phone.c`、`src/dawn-init-dual.c` | Dawn 的 stage0/init 生成源码 |
| `tools/`、`tests/` | 全部本地适配、源码变换、构建、打包、诊断、设备实验及主机测试源码 |
| `external/oneplus-13t-adreno-gpu` | 固定提交的完整 GPU 源码、板级参考及来源说明 |
| `external/oneplus-13t-metal-driver` | 固定提交的 Metal/AIR 驱动、完整已修改 Mesa 26.2.5 源码及来源说明 |
| `docs/` | 当前进度、构建边界、验证及历史开发记录 |

不上传编译镜像、SDK、Apple 系统文件、厂商二进制固件、手机备份、个人资源或原始私有日志。历史安装与迁移工具按原测试机条件编写，不能直接当作另一台手机的刷机教程。源码许可与署名见 [NOTICE.md](NOTICE.md) 和各上游目录。
