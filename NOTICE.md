# 源码来源及许可

本仓库公开一加 13T / PKX110 的 HakiOS 移植源码与开发工具，保留各文件及上游项目的许可。源码公开不代表全部硬件功能或跨机器构建已验收。

- `src/hakios/` 以 `oosexgang/hakios-xnu-kernel` 的 `f6255b626910bede2f147b91f763af359119fd9f` 为基础，包含本地修改。许可与署名见该目录的 `NOTICE.md` 和 `LICENSES/`。
- `patches/xnu-12377-base.patch` 是 Apple XNU `ac9718fb1af618d5ce8678d0dc6e8a58f252216f` 到本地 HakiOS 基础树的源码差异。XNU 及其衍生代码适用 APSL 2.0 及文件标注的其他许可；见 `LICENSES/`。
- `src/kernel-dawn/` 是 Dawn 实验内核实际使用的驱动生成树，包括 HakiOS、K90、UniXNU、一加开源驱动的修改。保留文件头及对应上游许可；来源见 `docs/development.md`。其中的 XNU 文件沿用 XNU 许可。
- `src/dawn-phone.c`、`src/dawn-init-dual.c` 是同轮引导程序生成源码，沿用 HakiOS 的 APSL 2.0。
- `external/` 中两个 Git 子模块固定到已公开的源码提交，分别保留其 `NOTICE.md`、`LICENSES/` 及 Mesa 等第三方声明。
- 原创的源码整理、构建辅助、检查脚本及本仓库文档采用 MIT，见 `LICENSES/preferred/MIT`；对第三方代码的修改沿用原有许可。

仓库不分发 Apple 系统文件、SDK、设备身份数据、厂商固件、手机备份、编译镜像或私人原始记录。保留了实验脚本中的设备布局检查及历史产物摘要；它们是开发条件，不能作为其他手机的刷写参数。
