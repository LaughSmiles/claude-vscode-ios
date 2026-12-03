# mobile-bridge uniapp 客户端

Claude Code 手机桥的 **uni-app 原生壳**：安装到 iOS / Android 后，用**原生扫码**
扫 VSCode 设置面板「手机桥」tab 里的二维码，直接进入 Claude Code 手机镜像页。

**host 端零改动**：VSCode 侧二维码内容就是既有协议串
`http://<电脑IP>:7788/web/?pw=<密码>`（Phase 33/35 形态，IPv6 带方括号、隧道为
https），本 App 只做「扫码 → 解析 → web-view 加载」，镜像页全部能力
（35 个 Phase 的抽屉/同步/loading/Modes/设置同步等）原样复用。
（v16 例外：镜像页新增「右滑推箱子返回连接页」手势所需的两个静态文件
`web/mobile-ui/uni.webview.js` + `uni-swipe-back.js`，见「交互方案」一节；
host 路由是目录映射，放文件即生效，无 node 侧改动。）

```
┌──────────────────────────┐        ┌───────────────────────────────────┐
│ 手机 (uni-app 原生 App)   │        │ 电脑 VSCode (mobile-bridge host)   │
│                          │        │                                   │
│  connect 页              │        │  ⚙ 设置 → 手机桥 tab               │
│   ├ uni.scanCode 原生扫码 │ ◀─扫码─ │    二维码: http://ip:7788/web/?pw= │
│   ├ 解析(bridge-url.js)   │        │                                   │
│   └ web-view 页          │        │  HTTP :7788                        │
│     └ <web-view src=URL> │─HTTP/WS▶│   /web/*  镜像页(bundle+mobile-ui) │
│                          │        │   /mb-host /mb-poll /mb-ws        │
└──────────────────────────┘        └───────────────────────────────────┘
```

## 文件结构

```
uniapp/
├── manifest.json          # HBuilderX 配置: Vue3、Barcode(扫码)模块、
│                          # iOS 相机/本地网络权限描述、ATS(plistcmds)、
│                          # uniStatistics 关闭
├── pages.json             # 2 个页面; webview 页带原生「刷新」按钮; 全局暗色
├── index.html             # vue3 工程必须的 H5 模板(挂载点 + /main.js)
├── uni.scss               # uni-app 内置样式变量(HBuilderX vue3 编译器要求)
├── main.js / App.vue      # Vue3 createSSRApp 入口 + 全局暗色底
├── common/
│   └── bridge-url.js      # 连接串解析(纯函数, 零依赖, 被 node 单测直接加载)
└── pages/
    ├── connect/connect.vue  # 扫码 / 剪贴板导入 / 手动输入 / 最近连接历史
    └── webview/webview.vue  # web-view 加载镜像页 + 原生刷新按钮
```

## 连接串解析协议(common/bridge-url.js)

| 输入(VSCode 二维码或手输) | 归一结果 |
| --- | --- |
| `http://192.168.1.5:7788/web/?pw=abc` | 页面 `http://192.168.1.5:7788/web/?pw=abc` |
| `http://[fd00::5]:7788/web/` (Phase 35) | origin 保留方括号, 展示名去括号 |
| `https://xxx.trycloudflare.com/web/` | https 不追加端口 |
| `192.168.1.5` / `192.168.1.5:9000` | 裸主机默认端口 7788 |
| `[fd00::7]` / `[fd00::7]:8888` | IPv6 自动带括号; 缺括号带端口(歧义)报错 |

- 密码解码→重编码与服务端 `auth.js` 的 `decodeURIComponent` 往返一致（中文/空格密码实测）。
- App 端 JS 核没有 WHATWG URL / URLSearchParams, 全部手写解析; 该文件不依赖任何
  全局对象, 因此 `test-uniapp-url.js` 可直接在 node 里加载单测。

## 扫码连接流程

1. 电脑端 VSCode：Claude Code 面板 → 设置(⚙) → **手机桥** tab → 勾选
   **「二维码包含密码」** → 出二维码。
2. 手机打开本 App → **扫码连接**（首次弹相机权限、首次连局域网弹「本地网络」权限，都点允许）。
3. 解析成功 → （App 端）先 GET `/mb-auth/status` 探活(5s 超时, 端口可达即可,
   登录交给镜像页) → 进入 web-view 页加载镜像页。
4. 扫了不带密码的二维码且服务端设了密码 → 镜像页自动跳 `/login` 登录页, 输一次即可(12h cookie)。
5. 「最近连接」保存最近 10 条(本机 storage), 点条目重连, 「删除」移除。

## iOS 安装(免费方案, 2026-09 联网核实)

> **先澄清**:iOS 云打包**没有被下线**。2026 年初社区大量 "ITMS-90725 SDK
> version issue" 上传失败是苹果 **2026-04 起强制 iOS 26 SDK 构建**的新规过渡期
> 问题,DCloud 已在 2026-03 将云端打包机升级到 **Xcode 26.3 / iOS SDK 26.2**
> (HBuilderX 5.05+,官方文档 app-env.html),云打包正常使用。
> iOS 云打包真正的要求是**必须上传你自己的签名证书**(p12 + 描述文件),苹果
> 侧从来没有"免证书"通道——没有 $99 开发者账号时,门槛在这里,以下两条免费
> 路线都用免费 Apple ID 解决签名问题。

### 通用前置

1. 注册一个**免费 Apple ID**(不交 $99,appleid.apple.com)。
2. HBuilderX(建议 5.05+,云端 SDK 26 已适配)→ 文件 → 导入 → 从本地目录导入
   → 选本 `uniapp/` 目录;manifest 若提示 appid 无效点「重新获取」。
3. Windows 装 **iTunes**(苹果官方驱动,HBuilderX 靠它识别 iPhone,装完重启
   HBuilderX)和**爱思助手**;准备一条**能传数据的原装线**(只充电的线是常见
   失败原因)。

### 免费路线 A:标准基座真机运行(推荐, 日常使用+持续改 UI)

不用云打包,HBuilderX 自带调试基座直接跑手机,改代码热刷新:

1. iPhone 开**开发者模式**(iOS 16+ 必须,iOS 15 及以下跳过):设置 → 隐私与
   安全性 → 开发者模式 → 开启 → 手机自动重启。
2. **给标准基座签名**(苹果 2022-09 起禁止免签基座,一次性操作):
   - 找到基座文件 `HBuilderX安装目录\plugins\launcher\base\iPhone_base.ipa`;
   - 爱思助手 → 工具箱 → IPA 签名 → 添加该 ipa → 底部选「**使用 Apple ID
     签名**」→ 添加自己的 Apple ID(开了双重认证的账号按爱思提示输入应用
     专用密码,在 appleid.apple.com 生成)→ 开始签名;
   - 成功后点「打开已签名 IPA 位置」,把产物**重命名为
     `iPhone_base_signed.ipa`** 放回上面的 base 目录。
3. HBuilderX → 运行 → 运行到手机或模拟器 → **运行到 iOS App 基座** → 选设备,
   自动装基座并同步本项目代码。
4. 手机首次打开会要求信任:设置 → 通用 → VPN 与设备管理 → 点你的 Apple ID →
   信任。之后绿色 HBuilder 图标里就是本项目,直接扫码连接 VSCode。

**限制**:免费 Apple ID 签名 **7 天有效**,过期后手机提示 "HBuilder 不再可用"
→ 重做第 2 步重签(几分钟);HBuilderX 升级后基座更新也要重签。
标准基座内置扫码等常用模块,本项目直接可用。

### 免费路线 B:免费证书云打包, 独立 App 图标

想要独立图标(不挂 HBuilder 基座):

1. 用**香蕉云编(yunedit.com)**或**开心上架 Appuploader**(均可免 Mac)登录
   免费 Apple ID 生成三样东西:iOS **开发证书 p12**、App ID(自定义 BundleID)、
   **开发描述文件 .mobileprovision**(勾选你手机的 UDID;UDID 可用爱思助手
   设备页或工具的获取 UDID 功能读取)。
2. HBuilderX → 发行 → 原生App-云打包 → iOS → 上传 p12 + 描述文件,BundleID
   与 App ID 完全一致 → 云端产出 ipa(免费证书只能打**测试包**)。
3. **爱思助手 → 应用游戏 → 导入安装**该 ipa。注意:免费签名的 ipa 用 iTunes
   装不上,也不能传蒲公英/fir 扫码分发(那是付费账号能力)。

**限制**:证书与描述文件 **7 天有效**(到期后用爱思助手 IPA 签名对旧 ipa
用 Apple ID **重签**即可,不必重新云打包);描述文件最多绑 **3 台设备**;
免费账号同时只能有 **1 个开发证书**;不能上架 App Store / TestFlight。

### 怎么选

| 场景 | 路线 |
| --- | --- |
| 自己日常用 + 还在改 UI | A(基座真机运行,热刷新,重签最省事) |
| 给自己/家人装一个独立图标长期用 | B(每周到期后爱思重签一次) |
| 未来要上架/发给别人/TestFlight | 交 $99 开通开发者账号(证书 1 年有效),打包步骤同 B |

灰色方案(共享企业证书的"轻松签/全能签"类自签商店)随时被苹果吊销,不推荐,
此处不展开。

### 参考来源(2026-09 检索)

- DCloud 官方·云端打包环境(云打包未下线,已升 Xcode 26.3/iOS SDK 26.2):
  uniapp.dcloud.net.cn/tutorial/app-env.html
- DCloud 官方·iOS 标准基座需自签 + 爱思重签 Windows 流程:
  en.uniapp.dcloud.io/tutorial/run/ios-apple-certificate-signature.html
- 爱思助手官方教程「零成本搞定!无需苹果开发者账号,HBuilderX iOS真机调试
  免费实操方法」(2026-07): i4.cn/news_detail_56114.html
- 免费 Apple ID 限制明细(7 天/1 证书/3 设备/仅爱思安装)与免 Mac 证书生成:
  juejin.cn/post/7016582619525545997

### iOS 相关配置(已写入 manifest.json)

| 配置 | 位置 | 作用 |
| --- | --- | --- |
| `Barcode` 模块 | app-plus.modules | uni.scanCode 原生扫码(带出相机权限) |
| `NSCameraUsageDescription` | distribute.ios.privacyDescription | 扫码相机权限文案 |
| `NSLocalNetworkUsageDescription` | distribute.ios.privacyDescription | iOS 14+ 本地网络权限文案 |
| `plistcmds: NSAllowsArbitraryLoads` | distribute.ios.plistcmds | ATS 放行 http/ws 明文(桥无 TLS) |

**ATS 备注**：若你的 HBuilderX 版本模板已内置该键导致 `Add` 型 plistcmds 报错，
把两条 plistcmds 换成 `"Set :NSAppTransportSecurity:NSAllowsArbitraryLoads bool true"`，
或直接删除(部分版本基座默认放行)。真机若白屏/请求失败先查这一条。

### iOS 常见问题

- **首次连接弹「本地网络」权限**：必须允许, 拒绝后局域网 IP 全部不可达（设置里可改回）。
- **切后台回来断连**：iOS 挂起 web-view 会断 WS；镜像页自带 polling 兜底自动恢复，
  不恢复点原生导航栏右上角**「刷新」**。
- **电脑端改密码后 401**：旧 cookie 失效, 镜像页会自动跳登录页输新密码, 或重新扫码。
- **IPv6 环境**：直接扫 Phase 35 的 IPv6 二维码（方括号地址）, App 端已按 RFC 3986 处理。

## Android

云打包选 Android 即可, 权限(INTERNET/CAMERA/WIFI_STATE)已写入 manifest。

## 交互方案：沉浸式 web-view + 悬浮球工具条

镜像页自带 topbar,原生导航栏在其上方冗余占一整行。webview 页**默认隐藏原生
导航栏**(`pages.json` 该页 `app-plus.titleNView:false` + `h5.titleNView:false`,
App 端同时 `popGesture:none` 防 iOS 侧滑误退),镜像页占满状态栏以下空间:

```
沉浸态(默认)                    工具条态(点悬浮球呼出)
┌────────────────────┐          ┌──────────────────────────┐
│          (···)悬浮球│ 状态栏    │ 返回 │ 刷新 │ 复制 │ 收起 │ 46px
│ ┌────────────────┐ │          ├──────────────────────────┤
│ │ 镜像页 topbar   │ │          │ ┌──────────────────────┐ │
│ │  聊天内容…      │ │          │ │ 镜像页(被工具条临时盖  │ │
│ │                │ │          │ │ 住一条, 6s 无操作自动  │ │
│ └────────────────┘ │          │ │  收起还原沉浸态)       │ │
└────────────────────┘          └──────────────────────────┘
```

| 交互 | 行为 |
| --- | --- |
| 点悬浮球(右上角半透明 ···) | 呼出顶部工具条, 球隐藏 |
| 工具条·返回 | `uni.navigateBack` 回连接页 |
| 工具条·刷新 | App 端原生 `wv.reload()`(保 cookie/历史), H5 重挂 web-view |
| 工具条·复制 | 复制完整连接串(含 `?pw=`), toast 提示含密码 |
| 工具条·收起 / 6s 无操作 | 还原沉浸态 |
| 镜像页右边缘向左拖 | 「推箱子」滑回连接页(v16, 见下一节) |
| Android 返回键 | 工具条开着→先收工具条(`onBackPress` 拦截), 再按才退页面 |
| iOS 侧滑 | 已禁用(popGesture:none), 防网页内横滑误退; 退出走工具条·返回或右滑手势 |

**平台实现**:App 端 DOM 元素盖不住原生 web-view 组件,悬浮球/工具条用
`plus.nativeObj.View` 原生层绘制(官方扫码页自定义边框同款方案,定位用
`plus.navigator.getStatusbarHeight()` 适配刘海);H5 预览端用 DOM 覆盖
(`#ifndef APP-PLUS`),交互与 App 完全一致,可 Playwright 实测。

**安全区(刘海/状态栏/底部横条)**:隐藏导航栏后镜像页会顶进状态栏——但
web-view 里是远程页面,uni 页面自己的 `padding-top` 管不到它内部,等效做法是
`uni.getSystemInfoSync()` 取 `safeAreaInsets.top / .bottom`,把**原生子
webview** `setStyle({ top, bottom })` 撑开(`applySafeArea()`,父页面本身已
避开状态栏的 rom 只补差值防双重下移;子窗口晚创建时在 onReady 轮询直到拿到)。
让出的两条用**显式着色补条**(safe-fill-top/bottom)填上,颜色对齐镜像页主题
变量(取自 `web/vscode-webview-mock/core.js` 的 darkVars):顶部 `#161b22`
与 topbar(`--vscode-sideBar-background`)同色,状态栏视觉上融入顶栏;底部
也是 `#161b22`——镜像页根容器 `.root_aqhumA` 的底色(`--app-primary-background`
→ `--vscode-sideBar-background`),webview 底边紧邻的是镜像页自身的底部留白,
补条同色才能无缝衔接(填 `#0d1117` 会在 iOS 上出现深浅接缝, 2026-09-27 实测,
`#0d1117` 只是输入卡片/用户气泡的 `--vscode-input-background`)。镜像主题改色
时这两处常量要跟着改。

**H5 已实测**(Playwright, 同一份源码):沉浸态无导航栏+球就位;点球→四键工具条;
刷新→mock 桥日志第二次 `GET /web/?pw=demo`(真重载)且 6s 自动收起生效;
返回→回连接页。**App 原生层(nativeObj.View 绘制/点击/显隐、安全区挪 webview)
需真机验证**——重点看:球的位置是否避开状态栏、镜像页 topbar 是否已让出
刘海/状态栏、输入框是否被底部 home 横条遮挡、点击热区、与键盘弹出时的表现。

## 右滑「推箱子」返回连接页(v16, 2026-09-28)

镜像页内从**右边缘**(~28px)按下向左拖,右缘一条细进度条随进度生长(过阈值
变蓝)+ 贴边提示胶囊「继续拖动…」→「松手打开「手机桥」」;松手推进度
**≥40%**(或短距快扫: 位移 ≥60px 且松手前 ~120ms 内速度 ≥0.5px/ms)→ 交给
壳层做**真实页面转场**回连接页;不够 → 进度条与提示淡出,镜像页无损。

**为什么手势必须做在镜像页里**:App 端 web-view 是原生组件,uniapp 壳层收不到
它上面的 touch(与「DOM 盖不住原生 web-view」同一限制);`plus.nativeObj.View`
只有 click 没有 touchmove,做不了逐帧跟随。骨架与 `draw.js` v15 DrawerLayout
三段式(边缘命中→实时跟随→松手按比例结算)同款,命中区一左一右互不相干;
document 级 passive 监听、零 preventDefault(Phase 13 教训),横向不与原生滚动
打架靠 mobile-ui.css 已有的 `touch-action: pan-y`。输入框/contentEditable 上
起手不触发(同 draw.js),touchcancel 回弹。

### v16.2: 去掉假遮罩,换真实页面

初版(v16)拖拽时盖的是一块**仿手机桥样式的全屏假遮罩**,盖满后才换真页面 ——
滑动过程中用户看到的并不是真页面。现改为**右缘细进度条 + 提示胶囊**,不遮挡
镜像页;松手后由壳层 `uni.navigateBack({animationType:'slide-out-left'})` 做
真实页面转场(当前页向左滑出,连接页随之从右侧进来,与手势同向)。

> **平台限制(重要,已实测)**:uni 的**窗体动画仅 App 端支持**。H5 端该版本
> uni-h5 不实现页面转场 —— navigateBack 时上一页 DOM 直接销毁(实测 DOM 里
> 同时只有 1 个 `uni-page`),900ms 全元素采样零 transform 变化。因此
> **H5 预览端是硬切**,拖拽期间只有右缘进度条作视觉反馈;**真机 App 才有
> 真页面滑动**。想改变方向改 `slide-out-left` 为 `slide-out-right` 即可。
>
> `navigateBack` 的 animationType 只接受**关闭**动画
> (`slide-out-left/right/top/bottom`、`pop-out`、`fade-out`、`none`、`auto`),
> `slide-in-*` 是 `navigateTo` 的值, 传错会被静默忽略(v16.2 已修正)。

| 涉及文件 | 角色 |
| --- | --- |
| `web/mobile-ui/uni-swipe-back.js`(新增) | 手势本体 + 右缘进度条/提示胶囊,参数集中在文件顶部(EDGE_PX/COMPLETE_RATIO/FLICK_*/SPRING_MS 可调) |
| `web/mobile-ui/uni.webview.js`(vendor) | 官方 uni-webview-js@0.0.3,提供 App 端 `uni.postMessage` 通道(unpkg 下载,离线可用) |
| `web/index.html` | draw.js 之后加载上述两个文件(头部注释 11/12) |
| `uniapp/pages/webview/webview.vue` | `onMessage` 识别 `__mb_swipe_back` → `navigateBack({animationType:'slide-out-left'})`;H5 另监听 `window.message`(校验 origin=连接串 origin) |

**返回通道三重保险**(镜像页侧两路并发,壳层 `_swipeBackDone` 幂等防抖):
① App: SDK `uni.postMessage` → 壳层 `@message` 实时触发;② H5: 跨源
`parent.postMessage` → 壳层 window message 监听;③ 派发后壳层 1.2s 未 pop
(通道全部失效)手势侧自动弹回自愈。SDK 桥未就绪时手势侧最多等 600ms。

**激活范围**:仅 uni-app 容器内 —— App 端(UA 含 uni-app/Html5Plus)或 H5 预览
iframe(parent !== window);纯手机浏览器直接访问镜像页时脚本不绑定任何监听。
`/login` 登录页无此手势(走系统返回键)。

**H5 已实测**(Playwright,真脚本 + 真壳层 + 真实 7788 镜像页,证据
`evidence/uniapp-swipe-back-edge.png`):拖到 60% 右缘进度条跟手生长、镜像页
内容全程可见、提示胶囊过阈值变蓝「松手打开」;松手 → 回连接页;拖 15% 停住
400ms 松手 → 淡出弹回留镜像页(vel=0.02,flick=false);从屏幕中央起手 → 不触发;
右边缘向右拖(反方向) → 不触发;弹回后再次拖拽仍可用(v16.1 修复: springBack
漏复位 dragging 导致状态机卡死);桌面浏览器鼠标拖拽可用(v16.1 mouse 回退路径)。
**App 真机待验**:① 真页面滑动方向与手感(`slide-out-left`, 反了就改
`slide-out-right`);② SDK `uni.postMessage`→`@message` 通道实时性(失效会走
1.2s 自愈弹回,表现为"松手后没跳页又弹回");③ transform 跟手流畅度与
悬浮球/工具条共存。快扫阈值(`FLICK_VEL` 0.5px/ms)体感不合随时调。

> **写 vue/JS 注释的坑(2026-09-28)**:块注释里写 `slide-out-*/pop-out` 这种
> 含 `*/` 的串会**提前闭合注释**,后面代码当代码解析 → vite 报
> `[vue/compiler-sfc] Missing semicolon`。注释里描述通配符要写成
> `slide-out-left / pop-out` 这种展开形式, 或整个注释块改 `//` 行注释。

**e2e 注意**(踩坑 2026-09-28):壳 `localhost:5173` + 镜像 `127.0.0.1:7788` 是
**跨站点** → iframe 变 OOPIF,主页面 CDP 会话的 Input.dispatchTouchEvent/
dispatchMouseEvent 都路由不进 iframe(同 127.0.0.1 站点则可以,如 5199→5198)。
CDP 每次注入 ~500ms 开销,大量 touchmove 循环会撑爆调用超时;重负载 React
镜像页上单次 dispatchEvent 约 250ms,合成序列的时间窗判定(快扫速度)会失真。
验证触摸逻辑用 iframe 内 `new TouchEvent()` 同步派发最稳;验证鼠标路径用
CDP mouse(同站点前提下)。另: uni H5 壳在 webview 路由上 `page.reload()`
会破坏路由历史栈,navigateBack 行为异常,回归测试必须从完整连接流程起跑。

## 本地验证(已完成, 证据见下)

```bash
# 1. 解析器单测 (20/20 PASS)
cd patches/mobile-bridge && node test-uniapp-url.js

# 2. manifest/pages.json JSON 合法性 + .vue SFC 真实编译 (@vue/compiler-sfc)
#    见 temp/uniapp-check/check.mjs, ALL CHECKS PASS

# 3. H5 端到端(temp/uniapp-e2e 用同一份 src 跑 uni-app CLI dev:h5 + Playwright):
#    - 手动连接 127.0.0.1:7788 → web-view src 精确为
#      http://127.0.0.1:7788/web/?pw=test123, mock 桥日志命中 GET /web/?pw=test123
#    - 模拟扫码回调 handleBridgeText('http://192.168.1.50:7788/web/?pw=<中文>')
#      → 中文密码解码重编码正确 → 导航 + 历史置顶
#    - 无效二维码 → 弹「无法识别二维码内容」且不污染历史
#    - 最近连接 storage 持久化生效
```

**未在本机覆盖的部分**(无 macOS/iOS 设备/HBuilderX, 需按上面 SOP 真机验证)：
`uni.scanCode` 原生扫码调用、App 端 web-view 原生行为(含 `$getAppWebview().children()[0].reload()`)、
ATS/权限真实弹窗、云打包产物安装。

## 与 patch 管线的关系

本目录**不参与** `apply.ps1` / `patch.ps1` 管线——它是手机端源码工程, 只被 HBuilderX
消费; host 端(extensions 目录内)不需要它的任何文件。
