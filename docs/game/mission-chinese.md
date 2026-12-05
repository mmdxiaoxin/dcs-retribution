# DCS 任务内简体中文

从此项目生成的常规战役任务默认启用 `Simplified Chinese mission menus` 插件。它翻译 CTLD 的人员运输、货箱、JTAC 菜单和常见提示，也覆盖部分可选的 BigEye、EWRS、电子干扰、炮兵和 Skynet 菜单。未知文字保留原文；机型、单位名称、呼号、坐标、激光编码、无线电频率和回调参数不作翻译。DCS 自带菜单、任务简报、其他插件的全部文字以及无线电语音不在完整汉化范围内。

插件随 `.miz` 一起导出，不需要在 DCS 目录另装文件。已经生成的 `.miz` 不会自动更新，需要重新导出任务。战役存档在新版本中载入时，新插件默认启用；若该存档已明确关闭插件，则保留原有选择。

在 Retribution 设置窗口的 **LUA Plugins** 中，可以勾选或取消 **Simplified Chinese mission menus**。修改后重新生成任务即可切换语言。插件只影响本项目及其生成的任务，不会修改 DCS 本体或桌面程序语言。

使用无界面 CLI 创建新战役时，可在 `--config` 的 JSON 中设置开关。例如，关闭汉化：

```json
{"settings": {"plugins": {"zh_cn": false}}}
```

把 `false` 改为 `true` 可以启用汉化。对现有工作区，`settings apply` 使用的 JSON 省略外层 `settings`：

```json
{"plugins": {"zh_cn": true}}
```

然后运行 `settings apply --work-dir 工作区 --file 设置.json`，再运行 `export-mission --work-dir 工作区`。如果当前回合已经导出任务，修改设置时需加 `--invalidate-export`：这会使旧任务的结果不能用于结算该回合，应使用重新导出的任务继续。
