# 开发说明与上游版本

## 可以独立运行的测试

在仓库根目录运行 `bash tests/host.sh`。需要 Linux 或 WSL、Bash、Python 3.10 及以上版本、C11 与 C++17 编译器，无需手机、网络或 SDK。编译产物写入临时目录。

- `gpu_clocks` 检查 4,096 种时钟请求组合，以及读失败和继承状态的恢复逻辑。
- `native` 检查 1216 × 2640 BGRA 的行距、裁剪、偏移和复制边界。
- `frame` 检查拖动、松手、时间倒退和长帧统计。
- `chart` 和 `tests/materials.py` 使用合成输入检查条纹、边缘、重复测量和错误样本排除。通过这些测试只代表判定逻辑符合预期。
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

## 构建范围与许可

- 除上面的离线测试和补丁检查外，集成脚本还依赖已准备好的 XNU 构建树、交叉编译工具链、SDK、驱动源文件及本机采样。`private/`、`research/`、`upstream/` 和 `/tmp/ios27-24B119` 表示开发环境中的本地目录。
- `pagani_audit.py`、`pagani_gx_log_test.py` 和 `pagani_metal_evidence_test.py` 会读取本地原始记录。公开的统计文件无法替代这些输入，也没有提供自动刷写或部署步骤。
- 相关上游代码及其修改保留各自的许可和署名。请参阅 [HakiOS 上游说明](https://github.com/oosexgang/hakios-xnu-kernel/blob/f6255b626910bede2f147b91f763af359119fd9f/NOTICE.md)、[APSL 2.0](../LICENSES/other/APSL-2.0) 和 [MIT 许可文本](../LICENSES/preferred/MIT)。仓库未分发 Apple 系统文件、专有着色器、SDK 或厂商二进制固件。
