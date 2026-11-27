# 无 Root Android 设备通过 USB（OTG）Fastboot 救砖指南

本指南适用于**手边没有电脑**、仅有一台**未 Root 的备用 Android 手机/平板（主机）**的场景，通过 USB OTG 连接处于 Fastboot 模式的目标设备，刷回预先备份的 `boot.img`（及可选 `init_boot.img`）实现无损救砖。

> **说明**：只要目标设备已解锁 Bootloader，通过 Fastboot 刷回原厂/备份的 `boot` 分区**不会清除用户数据**。

---

## 一、准备工作

### 1. 线材要求（最关键）
- **推荐组合**：**USB-C OTG 转接头**（插在备用救砖机上）+ **普通 USB-A to C 数据线**（插在目标机上）
  - 优点：物理强制区分 USB Host（主机）和从机，连接最稳定，不容易出现双向 Type-C 供电/主从协商失败。
- **备选方案**：**支持数据传输的双头 Type-C 线（C-to-C）**
  - 仅充电线无法识别设备；插线顺序应为：**先让目标机进入 Fastboot，再连接备用救砖机**。

### 2. 备用救砖机（无 Root）设置
- **OPPO / 一加 / 真我 / vivo / iQOO** 等品牌：务必先在系统设置中搜索并开启 **OTG 连接**（部分机型 10 分钟无连接会自动关闭）。
- 提前将目标机备份好的镜像下载/拷贝到备用机的下载目录，例如：
  - `/sdcard/Download/stock_boot_a.img`（或 `_b`）
  - `/sdcard/Download/stock_init_boot_a.img`（如设备存在且需要还原）
- 建议核对一次文件完整性（SHA256），确认镜像未损坏。

### 3. 目标机进入 Fastboot 模式
- 长按电源键强制重启，黑屏瞬间按住组合键（常见为 **电源键 + 音量下键**）进入 **Fastboot / Bootloader** 界面。

---

## 二、方案一：使用 Bugjaeger（最推荐，图形化 + 命令行，无需 Root）

**Bugjaeger Mobile ADB - USB OTG** 直接调用 Android 系统原生 USB Host API，无需 Root 即可执行完整 Fastboot 命令，稳定性最好。

1. 在备用救砖机上安装 **Bugjaeger Mobile ADB - USB OTG**（Google Play 包名：`eu.sisik.hackendebug`）。
2. 目标机进入 **Fastboot 模式**，通过 OTG 线连接两台设备。
3. 备用机弹出「是否允许 Bugjaeger 访问该 USB 设备？」时，点击 **确定 / 始终允许**。
   - 若使用 C-to-C 线没有弹窗，下拉备用机通知栏 → 点击 **USB 偏好设置** → 将「USB 控制方」切换为 **此设备**，然后重新插拔一次。
4. 打开 Bugjaeger，切换到顶部 **闪电图标（Fastboot）** 标签页，点击右下角进入 **Fastboot 命令行**（或使用界面内置按钮）：

```bash
# 1. 确认已识别到目标设备（应显示一串设备序列号 + fastboot）
fastboot devices

# 2. 查看当前活动槽位（A/B 机型通常返回 a 或 b）
fastboot getvar current-slot

# 3. 刷回备份的 boot 镜像（以实际文件路径和文件名替换）
# 直接刷入当前活动槽位：
fastboot flash boot /storage/emulated/0/Download/stock_boot_a.img
# （或显式指定槽位，例如 boot_a / boot_b）
# fastboot flash boot_a /storage/emulated/0/Download/stock_boot_a.img

# 4. 如果此前改动过 init_boot（如 Magisk / KSU LKM 修补过）且仍无法开机，一并刷回：
# fastboot flash init_boot /storage/emulated/0/Download/stock_init_boot_a.img

# 5. 重启设备
fastboot reboot
```

> **技巧**：在 Bugjaeger 的 Fastboot 命令行界面中，通常带有文件选择图标（回形针/文件夹图标），可直接点选 `/sdcard/Download/` 下的 `.img` 文件自动填入路径，避免手打出错。

---

## 三、方案二：使用 Termux + Termux:API（纯开源命令行，无需 Root）

如果希望完全使用开源命令行工具，可通过 `Termux` + `Termux:API` 的 `termux-usb` 接口在无 Root 环境下调用 Fastboot。

### 1. 安装依赖
> **注意**：`Termux` 与 `Termux:API` 必须来自**同一发布渠道**（推荐均从 **F-Droid** 或 **GitHub Releases** 安装，切勿与 Google Play 版本混装，否则签名不一致会导致权限调用失败）。

在 Termux 中执行：
```bash
pkg update && pkg upgrade -y
pkg install -y termux-api android-tools
termux-setup-storage
```

如果内置 `fastboot` 无法自动拉起 USB 授权弹窗，可安装开源适配版 [`nohajc/termux-adb`](https://github.com/nohajc/termux-adb)（提供内置 `termux-usb` 转发的 `termux-adb` 与 `termux-fastboot`）：
```bash
curl -s https://raw.githubusercontent.com/nohajc/termux-adb/master/install.sh | bash
```

### 2. 连接并刷回镜像
1. 目标机进入 Fastboot 模式并通过 OTG 连接备用救砖机。
2. 查看并授权 USB 设备：
```bash
# 列出当前 OTG 连接的 USB 设备路径，例如 ["/dev/bus/usb/001/002"]
termux-usb -l

# 向系统申请该 USB 设备的访问权限（替换为上面查到的路径，弹窗点允许）
termux-usb -r /dev/bus/usb/001/002
```
3. 执行刷回（若安装了 `nohajc/termux-adb`，命令为 `termux-fastboot`；若使用新版官方 `android-tools` 集成版，命令为 `fastboot`）：
```bash
termux-fastboot devices
termux-fastboot getvar current-slot
termux-fastboot flash boot ~/storage/downloads/stock_boot_a.img
# 如需还原 init_boot：
# termux-fastboot flash init_boot ~/storage/downloads/stock_init_boot_a.img
termux-fastboot reboot
```

> **提示**：部分机型/系统在 Termux 下通过 `termux-usb` 运行 `fastboot` 偶尔可能出现卡住无响应；遇到该情况时直接改用 **方案一（Bugjaeger）** 即可。

---

## 四、常见问题与避坑清单

1. **始终显示 `waiting for any device` / 识别不到设备**
   - 检查备用救砖机是否已在系统设置里打开 **OTG 开关**。
   - 优先换用 **OTG 转接头 + USB-A to C 线**，排除 C-to-C 主从协商失败或纯充电线问题。
   - 确认目标机当前停留在 **Bootloader Fastboot 界面**（而非 Recovery 或黑屏关机状态）。
   - 关闭备用机上可能占着 USB 设备的其他调试工具后重新插拔。
2. **刷完 `boot` 依然卡开机 / 循环重启**
   - 检查是否刷错槽位：先执行 `fastboot getvar current-slot`，确认刷入的是当前活动槽位。
   - 若此前用 Magisk / KernelSU LKM 修补过 `init_boot`，刷入 GKI 内置 KernelSU 后可能冲突，将原厂 `init_boot` 一并刷回即可。
   - 若因某个 KernelSU / Magisk 模块导致卡开机，刷回原厂无 Root 的 `boot`（及 `init_boot`）即可正常进系统清理模块。
3. **绝对不要执行的操作**
   - **切勿执行 `fastboot flashing lock` 回锁 Bootloader**，未完全恢复官方签名分区前回锁会导致直接变砖（AVB 校验失败）。
   - 除非明确需要双清，**切勿执行 `fastboot -w` 或 `fastboot erase userdata`**。

---

## 五、附：在目标机正常时如何备份当前内核（供日后救砖）

在目标机已有 Root 的终端（Termux / `adb shell`）中执行：
```bash
su
SLOT=$(getprop ro.boot.slot_suffix)
echo "Current slot: ${SLOT:-single}"

dd if="/dev/block/by-name/boot${SLOT}" of="/sdcard/Download/stock_boot${SLOT}.img" bs=4M
[ -e "/dev/block/by-name/init_boot${SLOT}" ] && \
  dd if="/dev/block/by-name/init_boot${SLOT}" of="/sdcard/Download/stock_init_boot${SLOT}.img" bs=4M

sha256sum /sdcard/Download/stock_*boot*.img
```
备份完成后，请将生成的 `.img` 文件与 SHA256 值提前同步到**电脑、网盘或备用救砖机**中。
