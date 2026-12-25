# 开发说明与上游版本

2026-12-25 已补齐原先忽略的构建源码，并加入 HakiOS 源码副本、XNU 完整基础差异和 Dawn 驱动生成树。新的独立组件构建入口及完整系统尚存阻断见 [BUILD.md](BUILD.md)，最新状态见 [STATUS.md](STATUS.md)。下文保留原分阶段工具的依赖与历史使用方式。

## 可以独立运行的测试

在仓库根目录运行 `bash tests/host.sh`。需要 Linux 或 WSL、Bash、Python 3.10 及以上版本、C11 与 C++17 编译器，无需手机、网络或 SDK。编译产物写入临时目录。

- `gpu_clocks` 检查 4,096 种时钟请求组合，以及读失败和继承状态的恢复逻辑。
- `native` 检查 1216 × 2640 BGRA 的行距、裁剪、偏移和复制边界。
- `frame` 检查拖动、松手、时间倒退和长帧统计。
- `scope` 检查并发计时与采样区间。`navbar` 对照浅色与深色系统按钮，验证标记缺失、箭头裁切和边缘取样。`gap` 另以 49,500 种相位和调度延迟组合检查提前唤醒。模拟结果需要用实机传输计数复核。
- `chart` 和 `tests/materials.py` 使用合成输入检查条纹、边缘、重复测量和错误样本排除。通过这些测试只代表判定逻辑符合预期。
- `material`、`follow` 和 `dock` 分别检查材质亮度、移动边界和翻页时的底栏变化。`panel` 与 `gap` 检查计数器回绕、扫描周期、空闲窗口以及超时回退。
- `motion`、`repeat`、`pull` 和 `sheet` 验证手势的顺序、停止条件及画面变化。`pagani_graphics_report_test.py` 拒绝缺失、重复或相互矛盾的记录，也会确认静置桌面不能通过手势测试。
- `usage` 检查 Metal 纹理用途和无法识别的标志。`unique` 检查重复绑定、索引冲突和资源表溢出后的回退。`pagani_wallpaper_test.py` 核实更改仅限于匹配的壁纸描述，原始图像和动画保持不变。
- `power`、`wireless_guard` 和 `uac` 分别检查电池状态判定、共用电源条件和 USB 音频数据处理，均不访问硬件。

## 板级补丁

[PKX110 补丁](../patches/pkx110-hakios.patch)基于 [oosexgang/hakios-xnu-kernel 的 f6255b6](https://github.com/oosexgang/hakios-xnu-kernel/tree/f6255b626910bede2f147b91f763af359119fd9f)。在全新的工作目录中，从本仓库根目录执行以下命令即可检查补丁。若已有同名目录，请使用独立的干净副本。

```bash
git clone --no-checkout https://github.com/oosexgang/hakios-xnu-kernel.git upstream/hakios-xnu-kernel
git -C upstream/hakios-xnu-kernel checkout --detach f6255b626910bede2f147b91f763af359119fd9f
git -C upstream/hakios-xnu-kernel apply --check ../../patches/pkx110-hakios.patch
```

确认基线无本地修改后，可在这份副本中应用补丁并运行启动监督测试。以下命令仅修改本地源码目录。

```bash
git -C upstream/hakios-xnu-kernel apply ../../patches/pkx110-hakios.patch
python3 tools/pagani_supervision_test.py
```

- 补丁于 2026 年 12 月 15 日整理，共修改 17 个文件并新增 3 个文件。涉及 CPU 拓扑、显示行距、设备树解析、内存布局、只读 DSU、定时回退、日志和系统卷选择。
- `board.dts` 保留初始配置，默认关闭 GPU、Metal 等外设。实机图形测试另有分阶段的驱动配置。单独应用补丁无法复现桌面。
- 测试机专属的 DSU 元数据、系统身份文件、厂商固件和内存镜像均未打包。补丁中的只读检查依赖这些本地输入，不能直接移用其他设备的地址、容量或扇区信息。

## 源码入口与依赖

- [GPU 构建](../tools/pagani_gpu_build.py)、[板级接口](../tools/pagani_gpu_port.c)和[图形测试配置](../tools/pagani_gx.py)对应 Adreno 830 的逐阶段验证。内核驱动以 [iola1999/hackios-xnu-kernel 的 6d82333](https://github.com/iola1999/hackios-xnu-kernel/tree/6d823338cce25fc60fc82036db2eb1f57197d63b) 为基础。
- [AIR 后端](../tools/pagani_air.sh)和 [Metal 插件](../tools/pagani_metal.sh)使用 Mesa 26.2.5、[K90 驱动源码](https://github.com/iola1999/hackios-xnu-kernel/tree/1e00295c2870e527caf521e83193e4ae8af2c464)和[配套用户态代码](https://github.com/iola1999/hackios-xnu-userland/tree/324c6859409a4719b1ea8fccbaeb1d33a7e8b205)。同平台图形表现参考 [Redmi K90](https://github.com/iola1999/hackios-redmi-k90-annibale/tree/5ba0a3a7dd37b9aae961c045429f3f562aa30fce)。
- [帧时间采集](../tools/pagani_pace.py)、[Metal 回读](../tools/pagani_metal_test.m)、[材质测试图](../tools/pagani_chart.m)和[证据解析](../tools/pagani_result.py)分别用于定位流畅度和画面正确性问题。`glide.json` 中的频率为驱动请求值，`framebuffer_fps` 为采样时段内帧缓冲区更新速率。
- [触控](../tools/pagani_touch.c)、[按键](../tools/pagani_buttons.h)及[电池采样](../tools/pagani_gauge.c)参考 [UniXNU-OnePlus13T](https://github.com/Shad0w23333/UniXNU-OnePlus13T/tree/8c1829588f75490093c74d42143305d292c26114)。寄存器与时钟配置对照一加官方 [SM8750 模块及设备树](https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750/tree/a14e294aec6cead2343539da77e078de8ea883f9)和[内核源码](https://github.com/OnePlusOSS/android_kernel_oneplus_sm8750/tree/89541823f1bedd81224d3ba08a40046fce70de25)。
- [无线联合构建](../tools/pagani_combo.py)和 AIR 实验版参考 [EriDeLee 的一加 13 移植](https://github.com/EriDeLee/hackios-oneplus-13/tree/43eddce1ea1234d231efff0bfc595d36b7a70a52)，另参考 [wuxianlin 的一加 13 设备适配](https://github.com/wuxianlin/hakios_devices_dodge/tree/a13be6fe2fc40fbb902229fea040fef010f9b9d7)。这些项目的测试结果未计入本机验收。

## 24B119 图形专项

- [GPU 交互响应修复](gpu-responsive.md)记录本机 DTBO 与同平台配置对照、保留温控的触控升频修复、UI 完成队列与资源回收修复，以及快速滑动、连续打断、解锁和启动的独立验收入口。
- [Redmi K90 的手势测试](https://github.com/iola1999/hackios-redmi-k90-annibale/blob/99bee48b661d5257f7e4afe9b74c2a8a39234b16/docs/analysis/2026-12-09-ui-gestures-120hz-baseline.md)提供了翻页和下拉的坐标与时长。[K90 图形用户态](https://github.com/iola1999/hackios-xnu-userland/tree/e7ff60d76d153ba756780c225d0e89a61a535e0c)和[一加 13 移植](https://github.com/EriDeLee/hackios-oneplus-13/tree/77f1026c5d36d921771a01b636e78b986c8ff7a3)用于对照 Metal 提交、纹理同步和显示路径。测试保留一加 13T 的面板参数、频率上限与温控。
- [壁纸匹配](../tools/pagani_wallpaper.py)、[纹理用途](../tools/pagani_usage.h)、[分批读取](../tools/pagani_batch.h)、[空闲窗口](../tools/pagani_gap.h)和[图形报告](../tools/pagani_graphics_report.py)对应[一加 13T 实测](gpu-24B119.md)。渲染和刷新率的结论分别使用同一台设备上的绘制与面板计数。
- `pagani_stream_test.c` 和 `pagani_batch_test.c` 需要本地 Mesa 的 `util/xxhash.h`，因此没有加入不依赖 SDK 的默认测试。分别验证了 32 KiB 分段读取，以及两路和三路并行下的别名、尾块、短读和映射失效。
- [Metal 调用耗时](../tools/pagani_scope.py)按客体开机时间统计函数特化、管线创建和合成器提交。只保留次数、耗时总和和峰值。多线程可以重叠，耗时总和不能直接视作一帧耗时。[减少重复诊断](../tools/pagani_stitch.py)和[延迟生成错误文本](../tools/pagani_labels.py)参考了一加 13 移植的 `patch_dodge_metal.py`。后者在构建时对照原始 AIR 代码的返回值和错误文本。
- [平面检查](../tools/pagani_stage.py)和[同次绘制的资源绑定](../tools/pagani_compact.h)参考一加 13 的 `patch_dodge_bindings.py`。只处理已经通过验证的直接资源，每次绘制重新判断。主机[平面对照](../tools/pagani_stage_test.py)使用编译时的 Mesa 源码，[绑定回放](../tools/pagani_compact_test.c)检查偏移、稀疏槽位、默认采样器、绑定顺序和错误。设备不需要保留编译时的源文件。
- [显示线程计时](../tools/pagani_wait.py)分别测量取锁、等待完成和缓存同步。[硬件计时](../tools/pagani_retire.h)使用 GMU 已有的提交完成通知，只匹配上下文 1 和完整序号。两者可能重叠，不应相加。计时不参与画面放行，仍由原有 GPU 完成判断、表面所有权和 DSI 状态决定。
- [大纹理分块](../tools/pagani_slices.h)在 `pieces` 试验中将 1 至 32 MiB 的独占只读输入按 512 KiB 分组。每个工作线程通过系统接口每次最多读 32 KiB，最多四路并行。串行读取和并行检查使用相同的分块顺序和内容指纹。任何分块未读全都不能判定为命中，工作表溢出则回到原有串行检查。提交和写回仍按原顺序执行。
- [分块测试](../tools/pagani_slices_test.c)在构建 AIR 时用所选 Mesa 源码的 `util/xxhash.h` 执行，需要 Clang、ASan 和 UBSan。另用压力测试检查底栏 14 个数值的紧凑格式和两组计时记录。`texture_windows` 的时间段分别为客体开机后第 112 至 128 秒和第 188 至 204 秒，包含松手动画及其他合成器更新。它只用于观察提交开销。
- [实机拖动计时](../tools/pagani_retire.h)在 `glacier` 和 `freedrag` 中按递增的完成序号匹配触摸移动时的显示目标提交，最多取前 512 个。计时记录不完整、重复、被覆盖或不属于目标上下文时，不给出这一组的平均值。`all_intervals` 说明硬件计时是否覆盖全部移动间隔。
- [图形报告](../tools/pagani_graphics_report.py)分别核对主队列响应、面板传输和画面复制。若独立的显示与触摸计数有效，但无法确认全程稳定或所有复制都在空闲期，相关硬件计时仅作为 `touch_diagnostics` 输出。请检查 `missing_main_queue_s`、`transfer_overlap` 和 `pages.counters`，不要将这些试验用于对比翻页帧率。
- [显示复制对照](../tools/pagani_transfer.h)在单层原生画面、写入完成、地址对齐、范围互不重叠和传输空闲的条件全部满足时，先预热 96 帧，再按原路径、预取、预取、原路径的次序各测 512 帧。预取只读取已验证的源区间。原有目标地址、像素顺序、亮度判断和显示寄存器保持不变。[ARM64 回放](../tools/pagani_transfer_arm.sh)在 QEMU 内用 4 种对齐组合验证全部像素、源内容和边界字节。主机和虚拟机回放不计为面板实测。
- `transfer_probe.paired` 表示两组计数齐全，`complete` 还要求五分钟内的每次复制均满足空闲期检查。`winter` 和 `manualglass` 在本次启动内决定后续复制路径。启用预取需平均用时至少减少 2%，两组均无跨窗，且第 95 百分位上界、峰值、超过或等于 1.6 毫秒的次数均未增加，预取峰值低于 1.8 毫秒。后续预取一旦达到 1.8 毫秒、跨窗或计时异常就退回原路径。`adaptive_ok` 另要求选择记录有效且未在选用后退回。任何一项计数都不能代替完整的画面质量检查。
- `snow` 在同一临时启动里测试复制选择、两组动态材质、两组六次桌面翻页和七次控制中心手势。为适应固定的保留日志容量，复制统计按预热、原路径、预取、后续选择四组写成一条 `PKX-FX tx`，省去可选的控制中心提交汇总。体验版仍用独立的 `PKX-BAND`。解析时拒绝两种格式混用、重复记录、字段不全或计数矛盾。运行 `python3 -B tools/pagani_gx_log_test.py` 可检查日志容量不足时是否保留所需字段。

## 构建范围与许可

- 原分阶段集成脚本依赖已准备好的 XNU 构建树、交叉编译工具链、SDK、驱动源文件及本机采样。`private/`、`research/`、`upstream/` 和 `/tmp/ios27-24B119` 表示原开发环境中的本地目录。新入口 `tools/build_source.py` 从公开的固定源码编译内核与 OpenDuet 组件，避免历史日志依赖；完整系统打包尚未通用化。
- `pagani_audit.py`、`pagani_gx_log_test.py` 和 `pagani_metal_evidence_test.py` 会读取本地原始记录。公开统计无法替代这些输入。设备部署与迁移实验源码本次已补齐，但仍绑定原机条件，不能作为通用刷写步骤。
- 相关上游代码及其修改保留各自的许可和署名。请参阅 [HakiOS 上游说明](https://github.com/oosexgang/hakios-xnu-kernel/blob/f6255b626910bede2f147b91f763af359119fd9f/NOTICE.md)、[APSL 2.0](../LICENSES/other/APSL-2.0) 和 [MIT 许可文本](../LICENSES/preferred/MIT)。仓库未分发 Apple 系统文件、专有着色器、SDK 或厂商二进制固件。
