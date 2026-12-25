# GPU 交互响应：DTBO 审核与本轮修复

本轮针对快速滑动、连续打断应用动画、锁屏上滑及应用打开路径。**源码修复和主机回放不能证明真机已稳 120 帧，也不能证明桌面已经不会重启。** 现有 `snow` 数据仍是约 53.43 / 60.87 个新画面每秒；120.419 Hz 是面板传输频率。两者的原始口径见 [24B119 图形实测](gpu-24B119.md)。

## 原厂 DT 与 DTBO 的依据

检查输入为本机 `PKX110-Coloros15.0.2.101CN01/dtbo.img`、`private/pkx110.dts` 及 `research/OnePlusOSS/`。这些原始文件按仓库规则留在本地，不随源码发布。

新增 [DTBO 审核工具](../tools/pagani_dtbo_audit.py)，只用 Python 标准库解析 Android DT table 和各个 FDT，输出 JSON，不修改镜像。可复现命令：

```bash
python3 -B tools/pagani_dtbo_audit.py \
  PKX110-Coloros15.0.2.101CN01/dtbo.img \
  --output /tmp/pagani-dtbo-audit.json
python3 -B tools/pagani_dtbo_audit_test.py
```

该本地镜像的 SHA-256 为 `4dc675e9c60f3b38abdda46636418d85c5a6e72779f7b5e062f72d6357dca478`。解析得到 4 项：索引 0、1 的 `oplus,project-id` 为 24821；索引 2、3 为 24875。每项都含 AA594 面板的 EVT 与常规配置，各有四种 1216 × 2640 时序。默认 `sa_fhd_120` 为 120 Hz，DSI 时钟为 1,096,000,000 Hz，`qcom,mdss-mdp-transfer-time-us` 为 6,800 µs。

这四项覆盖中未找到 GPU OPP、GPU/GMU 频率或 DDR 表的替换。`msm_gpu` 外部符号用于温控 `cooling-device` 引用。GPU 功率表仍需检查基础 DT；不能从 overlay 没有覆盖推断运行时没有限频。基础 DT 中也包含其他面板，不能把其中的 1440 × 3200 时序用于 13T。

开源文件对照为 OnePlusOSS `android_kernel_modules_and_devicetree_oneplus_sm8750` 的 `a14e294aec6cead2343539da77e078de8ea883f9`，本地入口为：

- `research/OnePlusOSS/graphics/sun-gpu.dtsi`：DDR 档位、GMU 两档频率、总线与 SMMU 分配。
- `research/OnePlusOSS/pagani-24821-sun-overlay.dts`：项目 24821 的板级覆盖入口。
- `research/OnePlusOSS/dsi-panel-AA594-P-7-A0020-dsc-cmd.dtsi`：1216 × 2640、120 Hz、6,800 µs 传输配置。
- `research/OnePlusOSS/gpucc-sun.c`、`gcc-sun.c`：GPUCC 和 GCC 时钟分支；对应内核源码基线为 `89541823f1bedd81224d3ba08a40046fce70de25`。

`private/pkx110.dts` 的实际芯片配置为 `Adreno830v2`、chip ID `0x44050001`、UBWC mode 5。当前 `pagani_hfi.board_check` 已对 speed bin 232 的 14 档 GPU 频率、电压等级与默认 DDR 票作逐项一致性检查；范围为 160 至 1,100 MHz。GMU 为 500 / 650 MHz，GMU 自身性能带宽为 DDR index 4（6,074,218 KiB/s 的表值）。这里的频率表不是本轮新增的超频配置。

## 与其他骁龙 8 至尊版配置的比较

| 来源 | 本地固定版本 | 对本轮有用的区别 |
|---|---|---|
| 现有 13T HFI 内核 | `research/remote/dodge-kernel-6d82333/`，内核 `6d823338cce25fc60fc82036db2eb1f57197d63b` | GPU/GMU/DDR 静态表与 13T bin 232 对得上；问题包括请求响应的节流行为，不能只补最高频率。 |
| Redmi K90 | `research/20261221/iola1999-hackios-redmi-k90-annibale-99bee48b/`，`99bee48b661d5257f7e4afe9b74c2a8a39234b16` | 手势基线使用 `adreno8_speed=14`、120 Hz；普通桌面仍有起步与交帧长间隔，其他界面也没有普遍达到稳 120。其成绩不算 13T 验收。 |
| K90 较新内核 | `research/20261221/iola1999-hackios-xnu-kernel-4224b134/` | 保留同样的 100 ms governor 判定；其温控阈值明显高于本机策略，本轮不搬入。 |
| 一加 13 | `research/20261221/EriDeLee-hackios-oneplus-13-77f1026c/`，`77f1026c5d36d921771a01b636e78b986c8ff7a3` | 性能记录区分 GPU 时间、系统生成画面的延迟、首次函数特化和内存压力；即使某次 GPU 很快，也不能把缺帧全归为 GPU 主频。 |

`winter`、`manualglass`、`snow` 及已有连续打断配置在 `pagani_gx.PERF` 中均为 `(4, 6, 2)`：四个客体 CPU、GPU 最高请求 index 6 即 525 MHz、两项在途上限。525 MHz 的原厂默认 DDR 为 index 4；该 OPP 允许的总线 min/default/max 分别为 2/4/6。其他设备使用更高 GPU 请求上限的配置不能直接作为本机稳 120 的依据，本轮修复保留所选配置原有上限及对应 DDR 票。

## 修复触控请求被 100 ms 节流延迟

旧版 `adreno8_speed_tick` 在两次普通采样相隔不足 100 ms 时，只有 GPU 还停在最低 index 1 才允许交互请求立即继续。若刚好已在 index 2（222 MHz）或 index 3（342 MHz），新来的物理触控仍会直接返回，等下一次普通采样。该等待会进入快速反向、连续点按、解锁和打开应用的起步阶段；实际会占多少帧仍需真机计时。

新增 [governor 构建修改](../tools/pagani_governor.py)和[请求判定](../tools/pagani_governor.h)。在普通 100 ms 采样之间，只有既有交互信号要求升频、且已有温控与电池上限允许时，才提前走原来的 HFI 请求路径：

- 物理触控继续使用原有 `annibale_cpufreq_touched()` 及 300 ms 保持时间，请求所选配置的 GPU 上限。
- 既有 `annibale_gpu_focal_active()` 或 perfctl 提示继续只请求原有 `step_floor`，默认最低为 index 3。没有把前台合成提交一律改成满频。
- `AnnibaleGPUSubmit.inc` 在提交成功取得非零 fence 后调用 `gpuNoteSubmit(fPid)`，对前台角色延长 50 ms 标记。`annibale_gpu_submit_slot` 内部已执行本次 `adreno8_speed_tick`，因此这个标记只能影响后续调频。板级 perfctl hook 当前返回 false。
- 提前请求不改普通负载采样的起点或已统计 GPU 计数；温控逐档下降和恢复计数仍只在普通采样推进。传感器失效与过热的紧急最低档分支继续保留。
- 电池迟滞、GPU 队列排空、阻塞 HFI ACK、失败后停止调频、频率/电压/DDR 表及温控阈值沿用原有路径。先排空，再发请求，收到 ACK 后才更新已请求档位。

构建入口为 `pagani_governor.configure(root, tree, out, edit)`，应在原有 `pagani_gx.battery_guard` 和 `pagani_pace.configure` 之后调用。它只修改本次生成的开发内核副本，拒绝已改变的关键 HFI 源码结构。

## 应用冷启动的首批 GPU 提交

原 `response` 留存试验 `20261223-073748/verified.txt` 中，`PKX-WALL turns 0,0,0,1,0,0,0,0,0` 表示自动点按前就因触摸输入或触控健康检查停止。日志没有细分两者。两组 `PKX-ART cold` 都是零样本，不能从这次试验推断首帧耗时。继续保留真实触摸和设备异常时停测的保护。

`--gx=response --cold-start` 单独生成 `gx-response-cold`。它沿用原 `response` 的 Metal、内存、温控和 GPU 上限。原厂 DTBO 没有替换 OPP，基础树 bin 232 的 525 MHz 档对应 DDR 4。K90 的 index 14 未引入。和一加 13 的性能分析一样，首次函数特化、应用主线程和 GPU 执行需分别计时。

本次把进程角色查询移到提交前，复用同一次查询结果。角色表中每个 PID 驻留期间第一次以角色 0 或 1 尝试提交时，开启一次全局 50 ms 提示，让本次调频就能请求配置上限。这个时间沿用原前台提示长度，尚未真机调参。角色查询、后台提交、前后台切换或同一 PID 重复提交不会续期。表项被淘汰后重新登记可以再次触发，提交失败也会消耗首次机会。这个信号只能近似标识冷启动。普通前台提示仍在非零 fence 后更新，实际降频沿用 500 ms 低负载迟滞。

主机对照在触摸后 400 ms、当前 342 MHz、无额外负载时回放同一前台提交。原版保持 342 MHz，候选在常规和提前采样两条路径均请求 525 MHz / DDR 4。尚需在相同根卷、无外部触摸的环境下采到有效的 `turns`、`cold`、`starts`，再对照首个新画面延迟、动画间隔与退出记录。

本机 WSL 复现命令如下。QEMU 复用 `gx-response` 已校验的虚拟根卷，独立保存新内核的回执。

```bash
python3 -B tools/pagani_governor_integration_test.py
python3 -B tools/pagani_gpu_build.py --touch --gauge --survey --endurance \
  --language --keys-cx --gmu --hfi --gx=response --cold-start
python3 -B tools/pagani_candidate_qemu.py response --cold-start
```

## 主机验证范围

`pagani_governor_test.c` 检查了 818,720 组交互请求、当前档位、上限和 floor 的组合，并拒绝非法状态。`pagani_governor_integration_test.py` 编译实际生成的 HFI governor 函数，以假时钟、温度、队列和 ACK 回放：100 ms 内从非最低档响应触摸、全部 14 档的 DDR 对应、前台 floor、温控采样节奏、电池迟滞、排空失败重试、ACK 失败停止及原有空闲降频。回放分别采用上游阈值与本机 `HOT=565 / COOL=515 / CUT=610`，UBSan 检查通过。

DTBO 测试使用自造 FDT 与 Android DT table，核对面板字段、GPU 覆盖提取，以及 13 种截断或损坏输入的拒绝。静态解析不会应用 overlay，也不替代最终活动设备树和面板寄存器检查。

这些结果只证明修复后的请求路径与边界符合预期。原有报告中合成器纹理准备、GPU 执行和 CPU 最后复制仍可能占用一个 120 Hz 周期的大部分时间；应用主线程阻塞、内存不足与桌面进程重启也有独立原因。需要按同一镜像、同一手势取得新画面间隔和进程存活证据后，再判断本轮三项目标是否通过。

## 合成完成回调与资源回收

[QoS 构建修改](../tools/pagani_qos.py)只调整 Metal 驱动在 `backboardd` 和 `SpringBoard` 中自行创建的串行 handler、eventwait 队列及 completion 工作线程，使 UI 完成通知使用 `USER_INTERACTIVE`。调用方指定的 completion queue 保持原值；队列属性或创建失败时沿用普通串行队列，线程 QoS 设置失败时不修改原线程。它不改变 GPU 提交顺序、fence 等待或显示放行条件。

[FIFO completion 修改](../tools/pagani_completion.py)把工作项最后一次 command buffer `release` 移到每项自己的 `@autoreleasepool` 内。这样析构阶段生成的临时对象也能在本项结束时回收，避免长驻工作线程反复完成动画时积存临时资源。链表的 next 捕获、FIFO 调用顺序与工作项释放顺序保持不变。

主机检查覆盖 40 组进程角色与失败回退、4 项源码锚点与事务修改测试、128,000 项并发 FIFO 回放。完整修改后的 Metal 实现已用 ARM64 / iPhoneOS 16.5 SDK 做语法检查并实际链接。原有有界 AIR 图像缓存继续使用 `budget` 配置；没有通过跳过纹理内容检查、GPU 完成等待或缓存同步换取计数。

## 本机候选与验收入口

新配置 `response` 使用 13 GiB 客体内存窗口、原有 525 MHz GPU 请求上限、修复后的 Metal 与 governor，专门复测 13 个已核实图标的两轮连续启动与返回。`responsepages` 用于快速滑动对照。旧试验及其固定镜像校验值保留。

Metal 的 `responsive` 构建策略在所有源码修改完成后启用 QoS，并产生 `graphics.json`。本地 overlay 构建器的 `--responsive-driver` 接口逐项校验回执中的驱动、AIR、Info.plist 与固定 archive 源码，再拷贝入系统根镜像。候选的内核、phone/virt 根镜像和引导器仍需分别固定校验值，不能用回执绕过整包验证。

`pagani_candidate_qemu.py` 使用候选自己的内核和虚拟根镜像，检查 13 GiB 映射、35 项启动检查、界面进程启动和定时回退。QEMU 禁用物理 GPU，因此它只证明配对镜像能启动，不能证明触控、面板、帧率或物理 GPU 稳定。打包后仍须通过本地 `pagani_trial.py --verify-build` 的完整检查。

2026 年 12 月 23 日本机构建的两份候选均已通过上述配对 QEMU 与整包校验：

| 候选 | 内核 SHA-256 | 完整临时启动镜像 SHA-256 |
|---|---|---|
| `response` | `c370c72698643e7dd471e5236a1895e00ad987f570e454552718bfdb087f6b20` | `8fef7f387d341730843cbd5a4c57f387ece30508ec3e6d84365852834857f338` |
| `responsepages` | `5e6c27ac1e09079aad860284b61ac43638e89ec0ec1af35042c838c14a897871` | `fe5a4849078e1d6584085a53611dfdcb03349dba3da1fb2eca2d9c4150952d21` |

本地清单位于 `private/ios27-24B119/build/dsu-gx-<候选>/manifest.json`。只核对这两份文件可运行 `python -B private/graphics-1221/responsive.py <候选> --verify`；去掉 `--verify` 才会调用原有息屏、温度和只读校验入口及独占设备锁。原体验版入口没有改为这些尚待实测的候选。

[交互验收报告](../tools/pagani_interaction_report.py)从本次 `verified.txt` 重新解析，不接受旧报告替代原始日志：

```bash
python3 -B tools/pagani_interaction_report.py <本次试验目录> \
  --output <本次试验目录>/interaction.json --require-pass
```

三项场景分别验收，缺少证据即为 `unverified`，观测到超时或退出即为 `failed`。120 帧预算为 8,334 µs，连续新输出速率至少 119 Hz，不能使用面板传输频率代替：

- 快速滑动：两组完整手势，分别有至少 120 个新画面间隔，含短暂停顿及松手后的连续输出。
- 连续打断：13 个已核实应用的两轮启动与返回均可见完成；冷启动、后续启动、首个输出和动画间隔分开，必须保留应用退出及界面进程存活证据。
- 解锁与启动：至少三次独立且已确认的锁屏到主屏幕过渡，再核对上述启动计时。仅首次自动上滑的一次样本不能通过本项。

`responsepages` 的首次解锁采集通过 overlay 的 `--observe-unlock` 显式启用。[采集接口](../tools/pagani_unlock.py)提供 `observer(copied_source, project_root)`，其命令行形式为 `--observer <复制的home.m> <项目根目录>`；根卷构建只修改隔离副本，再用原有离线 Home 编译配置和 `-I<项目根目录>/tools` 编译。内核构建在普通 GPU helpers 后调用 `configure(root, tree, out, edit)`，引导器启用 `HAKIOS_PAGANI_INTERACTION` 以保留独立日志预算。现有 `response` 根卷不接入此 observer。

采集保留首次自动上滑原有的 31 个输入事件和调度，使用真实 DOWN/UP 时间、唯一且已完成的 native backboardd 输出，以及 observer 对可见锁屏视图和 Home 的静态像素标记确认过渡；亮屏本身不算解锁。窗口类、枚举 selector、遮挡或输出来源无法确认时，只记录 `PKX-ART unlockdiag` 原因，不生成完成记录；确认完成才输出 `PKX-ART unlock`。当前 producer 最多收集首次自动解锁的一个 cycle，尚不支持手动反复锁屏解锁；报告不得为其他 cycle 补值，因此即使这次采样良好，仍不足三次验收所需证据。

完整验收还要求同次只读 DSU、测试前后存储及启动组件核对、零存储写入/错误、Metal 错误计数和两条 UI 主队列定时响应均有证据。这些入口依赖本机的 SDK、固件、系统卷和测试机备份，仓库仍不是可直接刷入的完整系统。

## 设备树校验基线的保存

本轮首次真机准备在重启前发现：旧清理操作已删除校验器引用的 `20261215-084524/live.dtb`，因此没有启动候选。随后从 2026 年 12 月 21 日已完成试验留存的 `initial.dtb` 恢复持久参考；其完整 SHA-256 为 `ebe572b258dc72b690b3ae5a4ee18f525a0dd0260a39a47eb88e37bb4751c8e4`，与当时 `dsu-gx-fast/20261221-083922/events.log` 中成功执行旧基线比对的记录一致，该试验也保留了前后 GPT、14 个启动组件与 APFS 核对记录。

[参考树校验](../tools/pagani_live_dt_reference.py)固定上述历史文件及去除原有可变字段后的摘要，只允许原实现已接受的 `normal/reboot` 和每次启动的 RPC 标识变化，不从当前手机采样生成新基线。旧参考若重新出现，仍必须匹配原固定摘要并与持久参考的静态字段一致。只有旧采样、新采样、参考树三者校验均通过后才原子替换采样文件；读失败、校验失败或并发修改均拒绝写回。16 项自包含测试覆盖这些边界；迁移来源及事件日志摘要保存在本机 `private/pkx110-live-reference.migration.json`。

## 手测反馈与下一轮目标

`coldmanual` 试验 `e68742c7a0bb` 的 `verified.txt` 摘要为 `7879b90fe1d067b25196533fcf3922bca26b37a7341da46bc16396e84d31b77c`。硬件合成和两条 UI 主队列通过原有检查。DSU 读 83,255 次，写入与错误均为零，返回安卓后 GPT、14 个启动组件及完整 APFS 校验通过。进程 338、449 各有一条进入后台后的退出记录，原因字段为 `0xdeadfa11`。没有把这两条记录归因为 GPU，也不能从 UI 存活推断应用留存正常。

本次面板传输为 120.389 Hz。旧版混合拖动计数共 671 个间隔、12,548,129 µs，折算 53.47 次/秒，P95 桶上界 34 ms，最长 257.620 ms。旧版未对物理拖动逐个核实合成器 fence，且含多个场景，不能当作桌面单项帧率。表面等待平均 6.776 ms，包含锁、完成等待及缓存同步。9,220 次原生复制中有 23 次跨入传输期。温控或电池上限生效计数 133，未发生调频排空失败或 ACK 错误。

| 后续目标 | 下次手测重点 |
|---|---|
| 应用打开、返回桌面 | 同一应用各测首次和再次启动，分别观察过渡开始、中段、结束及连续打断 |
| 控制中心首次下拉 | 解锁后先做第一次下拉，再重复两次，单列首次长停顿，继续检查首次特化和纹理准备 |
| 桌面连续滑动 | 连续来回翻页，分别看拖动和松手的新画面间隔，目标 120 帧/秒，检查跨窗和撕裂 |
| 切后台和多任务 | 上滑停留、切换两个应用、再切回来，区分动画停顿、进程退出与重新加载 |

### cadence 手测候选

- 沿用冷启动策略，修复短触控命中当前最高档时没有清理旧降频计时的情况。触控后 300 至 600 ms 之间，已有前台提交信号且温度和电池未限档时仍可请求 525 MHz。GPU 提交不能移动触摸截止时间。原有 500 ms 降频迟滞、热保护、队列排空和 ACK 保持不变。
- 主显示层前八次等待的中断超时复查上限由 2 ms 降为 0.5 ms，之后恢复原值。实际唤醒受调度影响。最坏情况下会增加唤醒次数，需要复测耗电和温度。仍检查原始 fence、缓存同步与 DSI 窗口。没有更改显示频率、首用着色器编译或跨窗回退策略。
- 手测内核关闭自动触控，并从显示临界区移除自动测试用的图标、卡片和边界像素扫描。保留原 `response` 根卷，因此仍可能显示测试卡。物理拖动只统计新完成的原生 `backboardd` fence。`graphics.json` 的 `touch_diagnostics` 拆分表面等待，单独核对最多 512 个 GPU 执行样本。缺失触摸汇总时保留空值。手测数据只作诊断，不能充当逐场景验收。
- 本地候选路径为 `private/ios27-24B119/build/dsu-gx-cadence/`。只校验文件可运行 `python -B private/graphics-1221/responsive.py cadence --verify`。原体验版和 `coldmanual` 均保留。必须用真机确认上述四项，主机回放和虚拟启动不能证明帧率提升。

### prefetch 资源加载手测候选

`cadence` 手测记录 `e9ca1e4d8339` 中，三个设置进程从观察器加载到首次激活分别用时 1103、819、1966 ms。CollectionsPoster 在第 2 秒采样时已能找到锁屏图片层的内容。上述数据未记录图标显示完整或锁屏壁纸首次上屏的时刻。

`prefetch` 沿用 `cadence` 内核、引导器、手动触摸及 300 秒返回设置。新根卷关闭校准图和点击标记。构建时由 `tools/pagani_prefetch.py` 检查 24B119 资源，按实际屏幕映射生成只读清单。SpringBoard 在离线临时系统检查通过后投递一次低优先级串行任务。它先读锁屏背景、浮层和动画描述，再读 21 个应用图标、设置和系统符号资源，之后才处理其余壁纸和应用图库。超过 3 MiB 的资源目录只读取文件头和 BOM 索引。单次缓冲 64 KiB，总读取上限 40 MiB，经过 3 秒后停止发起下一块读取，已在进行的系统调用可能更晚返回。没有改动图像、解码器或 UI 显示顺序。

`graphics.json` 的 `resource_reads` 按组记录完成区段数、计划区段数、分组读取字节数和从任务开始累计的耗时。受返回日志容量限制，后续分组可能缺失。`preferences_activation` 只匹配同一进程的首次激活。`wallpaper.native_layers` 增加第 1 秒的采样，原有验收条件不变。缓存仍可能被回收，预读无法消除所有首次解码、进程调度或着色器编译开销。

手测时先观察开机首次出现时间文字与壁纸之间的间隔，再首次打开设置，检查首屏图标是否逐个补齐。随后比较其他系统应用的首次和再次打开。保留 `cadence` 供对照。仅校验候选文件可运行 `python -B private/graphics-1221/responsive.py prefetch --verify`。

### demand 手测候选

`prefetch` 真机试验 `c54d9ab3181c` 的手测反馈是首次进入系统仍有数秒黑屏。壁纸四段读取从开机后 27.958 秒开始，累计耗时 2054 ms。图标读取完成 5/33 段后累计已达 3126 ms，随后停止。设置首次加载记录在 80.707 秒，两个进程从观察器加载到首次激活分别耗时 1063 和 4147 ms，后者另有 `0xdeadfa11` 退出记录。无法从读取耗时推算黑屏时长，也不能据此解释进程退出。

拖动期间 551 个间隔中有 97 个达到 25 ms，P95 桶上界 34 ms。表面等待均值 7549 µs，含等待完成 6356 µs、缓存同步 1152 µs、锁等待 37 µs。512 个候选样本中匹配到 454 个 GPU 完成时间戳，平均执行 5800 µs，81 个超过 120 Hz 单帧预算。执行与等待有重叠。`partial_gpu_sample` 单独保存不完整样本，禁用测试卡时缺少 UIKit 刷新率记录也仅作诊断。

新候选关闭启动文件扫描。仅为单分区、4 KiB 块、只读 DSU 启用 2 MiB 内核缓存。连续请求最多附带 32 KiB 相邻数据，单次总量不超过 64 KiB。扩大读取失败后按原始长度重试，失败数据不入缓存。大块和非对齐请求保留原路径。混合负载可能增加总读取量。模拟的 4 MiB 连续 16 KiB 请求回放从 256 次底层请求降至 129 次，不能代替实机测速。

GPU 主显示层前 32 次完成等待的中断超时复查上限为 250 µs，之后恢复 2 ms。缓存维护循环展开 8 次，保留逐行清理失效、系统屏障、原始 fence 和温控。复查可能增加 CPU 唤醒。没有调整最高频率及电池限制。

`graphics.json` 的 `storage_intervals` 核对拖动及松手的总间隔数与至少 25 ms 的长间隔数，将出现全系统存储读取完成的间隔与其余间隔分组。未完成的读取可能跨帧，后台读取也会计入，长间隔更容易与读取重叠。只用于检查关联，不能证明因果。建议手测首次锁屏、设置首屏、首次控制中心和重复滑动，对比资源加载后是否仍卡顿。只校验本地镜像可执行 `python -B private/graphics-1221/responsive.py demand --verify`。

### adaptive 手测候选

`demand` 真机试验 `e6f48362b56a` 的黑屏明显缩短，时钟先于壁纸出现。保留只读缓存。本次有读取完成的 591 个拖动和松手间隔中有 152 个至少 25 ms，无读取完成的 2369 个间隔中有 295 个至少 25 ms。两组长间隔比例为 25.72% 和 12.45%。不能推断读取导致掉帧。匹配的 512 个 GPU 样本平均 7877 µs，236 个超过 120 Hz 单帧预算。面板传输 120.409 Hz。SpringBoard 共崩溃 3 次，整轮稳定性失败，数据仅供诊断。返回安卓后 GPT、14 个启动组件及只读系统卷校验通过。

重新审核原厂 DTBO 的四项覆盖，没有发现 GPU 功率表替换。依据 13T 基础 DT 的 bin 232，在常规上限 525 MHz、DDR 索引 4 之上，仅对新近触摸开放 607 MHz、DDR 索引 6。150 ms 请求窗口、800 ms 最小窗口起点间距、GPU 温度低于 53.5 ℃ 和电池温度低于 40 ℃ 的附加条件为本项目试验参数。实际回落取决于下一次提交或空闲检查、队列排空和 GMU 确认。保留既有温控阶梯和电池限制。关注初期升频后持续操作的发热与帧间隔。

App 资源库下拉搜索时用户观察到桌面重载。保留的两条崩溃记录均为 SIGABRT，首条包含 Objective-C 终止路径。旧日志没有保留原始异常位置。候选停用图标方法替换和周期性网格诊断。仅在离线真机 SpringBoard 记录首个未捕获异常的类型编号与最多 10 个系统返回地址，继续调用原异常处理器。`pagani_crash.py --app=SpringBoard` 可用同 PID 的崩溃记录及对应系统符号表定位。没有记录搜索文本，未证实重启已解决。手测时建议先比较启动、滑动、打开与返回，再复测 App 资源库下拉搜索。

仅校验本地文件可运行 `python -B private/graphics-1221/responsive.py adaptive --verify`。
