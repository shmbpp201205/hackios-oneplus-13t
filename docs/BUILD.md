# 构建与复现

## 获取源码

```bash
git clone --recurse-submodules https://github.com/shmbpp201205/hackios-oneplus-13t.git
cd hackios-oneplus-13t
# 已有克隆：
git submodule update --init --recursive
```

`external/oneplus-13t-adreno-gpu` 固定到 `9ea4bdefe082726c1bcc5401aec1430af3694634`；`external/oneplus-13t-metal-driver` 固定到 `821b06f59e5fdfbca6c5a573038e442649cd9ba2`，包含 GPU 驱动、Metal、完整已修改 Mesa 26.2.5 及各自清单。GitHub 的 ZIP 下载不含子模块内容。

`src/hakios/` 是本地 HakiOS 源码副本，`src/hakios-manifest.json` 逐文件记录摘要。`patches/xnu-12377-base.patch` 保存原基础构建树的完整源码差异；`src/kernel-dawn/` 是与 Dawn 历史构建回执匹配的完整驱动生成树，避免复现者被旧实机日志及临时目录阻断。`tools/` 保留所有阶段的构建与试验源码；历史脚本并不全是可移植构建入口。

## 无手机的检查

Linux/WSL，Bash、Python 3.10+、C11 和 C++17 编译器：

```bash
bash tests/host.sh
python3 tools/source_audit.py
```

`source_audit.py` 需要 Python 3.11+，核对源码清单、必要文件和子模块提交。测试输出不等于实机通过。

维护源码时，先将预期文件 `git add` 到暂存区，再运行 `python3 tools/source_audit.py --update-manifest` 并提交两个更新后的清单。该操作按暂存区的文件列表读取工作区内容，不会将子模块或本地镜像展开加入清单。

## 编译公开源码中的组件

使用 Linux 文件系统作为工作目录；WSL 建议放在 `/tmp` 或用户主目录，不在 `/mnt/c`、`/mnt/d` 下生成内核目标文件。下面的入口不连接手机、不刷写分区，输出均在 `--work` 目录。

OpenDuet 组件需要 Python 3.11+、Clang、LLD、LLVM objcopy：

```bash
python3 tools/build_source.py shim --work /tmp/pagani-shim
```

内核需要 Python 3.11+（本机验证使用 3.14）、LLVM/Clang 21，以及 Git、make、C/C++、flex、bison、m4、gawk、perl、autoconf、automake、curl、xz 和本地 `iPhoneOS16.5.sdk`：

```bash
python3 tools/build_source.py kernel \
  --work /tmp/pagani-kernel \
  --sdk /absolute/path/iPhoneOS16.5.sdk \
  --llvm /usr/lib/llvm-21/bin \
  --jobs 4
```

首次运行将获取固定版本 Apple XNU 和上游脚本固定的宿主依赖，在新目录应用基础差异并重新编译基础内核，再编译、链接 Dawn 驱动。不会读取原开发机的 `private/wsl-builddir.txt`、`BUILD` 或历史实机日志。输出为：

- `dawn/xnu-pagani-a830.kernel`：去除调试信息的内核组件。
- `dawn/build.json`：本次摘要、大小及编译单元数量，`boot_verified` 保持 `false`。
- `dawn/compile.log`、`dawn/link.log`、`deps/build.log`：诊断记录。

可选 `--xnu-origin /path/to/git-repository` 从本地 Git 库获取同一固定 Apple 提交；`--stage1 DIR` 复用外部源码依赖及宿主工具；`--macos26-sdk DIR` 指定本地 DriverKit 头文件来源。这些选项不复用已编译内核或其目标文件。SDK 及依赖不在本仓库内，部分首次准备步骤需要网络。构建工具会恢复 Linux 可执行权限，避免 Windows 克隆导致权限丢失。

**内核组件和 OpenDuet 组件不是完整可开机镜像。** LLVM 链接布局以及 loader 的后处理也必须随最终打包一起核对；单独把内核输出装入手机不属于已验证流程。

## 完整系统的外部输入与尚存阻断

完整系统不可能仅由本仓库的开源代码生成：Apple 用户态和厂商固件不由本项目实现。它们需要由构建者提供。本仓库不包含编译镜像，也不把外部二进制输入当作源码分发。

| 输入 / 条件 | 原流程的用途 | 当前状态 |
|---|---|---|
| iPhoneOS16.5 SDK、DriverKit 头文件、LLVM 21 | 交叉编译、IIG 兼容头、链接 | 接口与固定来源保留在 HakiOS 构建工具中；SDK 需外部准备 |
| 24B119 的 SystemOS、OS/App Cryptex、匹配设备树与 BuildManifest | 根文件系统、系统身份、应用与资源 | `pagani_unpack.py`、`pagani_full_system.py` 及 HakiOS 工具保留；未提供通用全流程入口 |
| 对应用户态的兼容 dyld 缓存及处理工具 | 启动 Apple 用户态 | 原流程读取本地 `cache-verified.json`；生成与兼容性仍需重新整理、验证 |
| PKX110 的 Adreno 固件和设备树 | GMU、SQE、AQE、ZAP 及硬件核对 | 提取与校验源码已公开，二进制需从自己的设备取得 |
| 本机 GPT、boot 备份、DSU 元数据或独立卷布局 | 只读系统选择、Data 边界、Android 回退 | 设备绑定输入；不能借用原测试机的地址和摘要作为通用配置 |
| bootstrap、overlay、图形构建回执 | stage0/init、插件、资源挂载、最终打包 | 原工具仍引用诸如 `overlay.ax2nb0rx`、`offscreen.4Ej7s4Qc` 的历史模板；Dawn 的 stage0/init 生成源码已另存 `src/`，模板准备尚未改成通用流程 |
| Tempo/Dawn 图形库与系统卷的精确配对 | 最近一次启动对照 | 图形源码完整保留；当前子模块快照、最新变换工具与历史二进制之间不是逐字节等价承诺 |

原流程包括 `pagani_build.sh`、`pagani_air.sh`、`pagani_metal.sh`、`pagani_metal_overlay.py`、`pagani_dual_init.py`、`pagani_dual_efi.py`、`pagani_dual_pack.py`。`docs/pagani-dual-128.md` 记录了它们实际用过的顺序及失败情况。它们保留历史路径、布局检查、摘要及运行限制；本次没有为了让脚本“跑过”而删除这些校验。

设备工具中的序列号改从 `PAGANI_SERIAL` 或未入库的 `private/device-serial.txt` 读取。序列号配置不代表其他布局条件已经满足。历史迁移和安装脚本会修改分区，源码公开不构成将其用于另一台手机的安装步骤。

## 端到端验收尚需完成

需要从空工作区和明确列出的外部输入重建系统卷、引导卷、内核、EFI 与选择器；记录每步工具版本、输入输出摘要和打包回读结果；随后在匹配的测试机上先临时启动，验证锁屏、桌面、触控、Android 回退与持久化。最近的 Glide 失败和 Dawn 单次记录均不足以替代这项验收。

截至本次发布，**不声称别人拉取源码后已经能够可靠构建并启动完整成品**。组件编译的实际结果记录在 [发布验证](publication-validation.md)，实机进度见 [STATUS.md](STATUS.md)。
