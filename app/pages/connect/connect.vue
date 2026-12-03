<template>
  <view class="page">
    <view class="hero">
      <text class="hero-sub">扫码连接桌面 VSCode 端的 Claude Code 面板</text>
    </view>

    <button class="scan-btn" type="primary" @click="onScan">扫 码 连 接</button>
    <!-- #ifndef APP-PLUS -->
    <text class="scan-hint">H5 预览无原生扫码：请手动输入，或复制二维码内容后点「从剪贴板导入」</text>
    <!-- #endif -->

    <button class="ghost-btn" @click="onPasteImport">从剪贴板导入二维码内容</button>

    <view class="card">
      <view class="card-title"><text>手动连接</text></view>
      <view class="row">
        <input
          class="inp grow"
          v-model="manual.host"
          placeholder="电脑 IP / 主机名 / [IPv6]"
          placeholder-class="ph"
          confirm-type="done"
        />
        <input
          class="inp port"
          v-model="manual.port"
          type="number"
          placeholder="7788"
          placeholder-class="ph"
        />
      </view>
      <input
        class="inp"
        v-model="manual.pw"
        password
        placeholder="密码（未设置密码可留空）"
        placeholder-class="ph"
      />
      <button class="ghost-btn" @click="onManualConnect">连 接</button>
    </view>

    <view class="card" v-if="history.length">
      <view class="card-title"><text>最近连接</text></view>
      <view
        class="hist"
        v-for="(it, i) in history"
        :key="it.pageUrl"
      >
        <view class="hist-main" @click="onConnectHistory(it)">
          <text class="hist-host">{{ it.host }}:{{ it.port }}</text>
          <text class="hist-url">{{ it.origin }}</text>
        </view>
        <text class="hist-del" @click="onRemoveHistory(i)">删除</text>
      </view>
    </view>

    <view class="card">
      <view class="card-title" @click="helpOpen = !helpOpen">
        <text>使用说明</text>
        <text class="arr">{{ helpOpen ? '收起' : '展开' }}</text>
      </view>
      <view class="help" v-if="helpOpen">
        <text class="help-li">1. 电脑端 VSCode 安装 mobile-bridge 补丁并重启编辑器；</text>
        <text class="help-li">2. 打开 Claude Code 面板 → 设置(⚙) → 「手机桥」标签；</text>
        <text class="help-li">3. 设置端口/密码（可选），勾选「二维码包含密码」；</text>
        <text class="help-li">4. 用本 App 扫该二维码即可连接（同一局域网，或扫隧道 https 地址）；</text>
        <text class="help-li">5. 密码可改在「手动连接」里填，扫码地址没带密码时页面会跳登录。</text>
      </view>
    </view>
  </view>
</template>

<script>
import { parseBridgeText } from '@/common/bridge-url.js';

const KEY_HISTORY = 'mb_history';

export default {
  data() {
    return {
      manual: { host: '', port: '7788', pw: '' },
      history: [],
      helpOpen: false,
    };
  },
  onLoad() {
    try {
      const saved = uni.getStorageSync(KEY_HISTORY);
      if (Array.isArray(saved)) this.history = saved;
    } catch (e) { /* 存储损坏按空处理 */ }
  },
  methods: {
    onScan() {
      uni.scanCode({
        onlyFromCamera: false,
        scanType: ['qrCode'],
        success: (res) => {
          this.handleBridgeText(res && res.result);
        },
        fail: (err) => {
          const msg = (err && err.errMsg) || '';
          if (msg.indexOf('cancel') === -1) {
            uni.showToast({ title: '扫码失败：' + msg, icon: 'none' });
          }
        },
      });
    },
    onPasteImport() {
      uni.getClipboardData({
        success: (res) => {
          const txt = res && res.data ? String(res.data).trim() : '';
          if (!txt) {
            uni.showToast({ title: '剪贴板为空', icon: 'none' });
            return;
          }
          this.handleBridgeText(txt);
        },
        fail: () => uni.showToast({ title: '读取剪贴板失败', icon: 'none' }),
      });
    },
    handleBridgeText(raw) {
      const parsed = parseBridgeText(raw);
      if (!parsed.ok) {
        uni.showModal({
          title: '无法识别二维码内容',
          content: parsed.error + '\n\n原文：' + String(raw == null ? '' : raw).slice(0, 120),
          showCancel: false,
        });
        return;
      }
      this.doConnect(parsed);
    },
    onManualConnect() {
      const rawHost = this.manual.host.trim();
      if (!rawHost) {
        uni.showToast({ title: '请输入电脑 IP 或主机名', icon: 'none' });
        return;
      }
      /* 整段是 URL 就原样交给解析器；否则按 host[:port] 拼接。
       * IPv6 未加方括号时自动补上，避免 fd00::5:7788 的端口歧义。 */
      let text;
      if (/^https?:\/\//i.test(rawHost)) {
        text = rawHost;
      } else {
        let h = rawHost;
        if (h.charAt(0) === '[' && h.charAt(h.length - 1) === ']') {
          h = h.slice(1, -1);
        }
        if (h.indexOf(':') !== -1) h = '[' + h + ']';
        const port = String(this.manual.port || '').trim() || '7788';
        text = h + ':' + port;
      }
      const parsed = parseBridgeText(text, { defaultPw: this.manual.pw.trim() });
      if (!parsed.ok) {
        uni.showModal({ title: '地址不合法', content: parsed.error, showCancel: false });
        return;
      }
      this.doConnect(parsed);
    },
    onConnectHistory(it) {
      const parsed = parseBridgeText(it.pageUrl);
      if (parsed.ok) this.doConnect(parsed);
    },
    onRemoveHistory(i) {
      const it = this.history[i];
      if (!it) return;
      uni.showModal({
        title: '删除记录',
        content: '移除 ' + it.host + ':' + it.port + ' ？',
        success: (r) => {
          if (!r.confirm) return;
          this.history.splice(i, 1);
          this.saveHistory();
        },
      });
    },
    doConnect(p) {
      this.pushHistory(p);
      /* #ifdef APP-PLUS */
      uni.showLoading({ title: '连接中…', mask: true });
      uni.request({
        url: p.origin + '/mb-auth/status',
        method: 'GET',
        timeout: 5000,
        complete: (res) => {
          uni.hideLoading();
          if (res && typeof res.statusCode === 'number') {
            /* 端口可达即可(该端点有无鉴权都返 HTTP 状态)，登录交给镜像页 */
            this.gotoWebview(p);
          } else {
            uni.showModal({
              title: '连接失败',
              content: '无法访问 ' + p.origin +
                '\n\n请确认：电脑端「手机桥」已启用；手机与电脑在同一网络；IP / 端口正确。',
              confirmText: '仍要打开',
              cancelText: '返回',
              success: (r) => { if (r.confirm) this.gotoWebview(p); },
            });
          }
        },
      });
      /* #endif */
      /* #ifndef APP-PLUS */
      this.gotoWebview(p);
      /* #endif */
    },
    gotoWebview(p) {
      uni.navigateTo({
        url: '/pages/webview/webview?src=' + encodeURIComponent(p.pageUrl) +
          '&title=' + encodeURIComponent(p.host + ':' + p.port),
        fail: (e) => {
          uni.showToast({ title: '打开失败：' + ((e && e.errMsg) || ''), icon: 'none' });
        },
      });
    },
    pushHistory(p) {
      const entry = {
        origin: p.origin,
        pageUrl: p.pageUrl,
        host: p.host,
        port: p.port,
        ts: Date.now(),
      };
      this.history = [entry].concat(this.history.filter((it) => it.pageUrl !== entry.pageUrl)).slice(0, 10);
      this.saveHistory();
    },
    saveHistory() {
      try {
        uni.setStorageSync(KEY_HISTORY, this.history);
      } catch (e) { /* 写失败不影响本次连接 */ }
    },
  },
};
</script>

<style scoped>
.page {
  min-height: 100vh;
  background-color: #0d1117;
  padding: 24rpx 28rpx 60rpx;
  box-sizing: border-box;
}
.hero {
  padding: 40rpx 8rpx 32rpx;
  display: flex;
  flex-direction: column;
}
.hero-title {
  color: #e6edf3;
  font-size: 44rpx;
  font-weight: 700;
}
.hero-sub {
  margin-top: 12rpx;
  color: #8b949e;
  font-size: 26rpx;
}
.scan-btn {
  background-color: #1f6feb;
  color: #ffffff;
  font-size: 32rpx;
  border-radius: 14rpx;
}
.scan-hint {
  display: block;
  margin-top: 14rpx;
  color: #d29922;
  font-size: 24rpx;
  line-height: 34rpx;
}
.ghost-btn {
  margin-top: 20rpx;
  background-color: #21262d;
  color: #c9d1d9;
  font-size: 28rpx;
  border-radius: 12rpx;
}
.card {
  margin-top: 28rpx;
  background-color: #161b22;
  border: 1rpx solid #30363d;
  border-radius: 14rpx;
  padding: 22rpx 22rpx 26rpx;
}
.card-title {
  display: flex;
  flex-direction: row;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 18rpx;
}
.card-title text:first-child {
  color: #e6edf3;
  font-size: 30rpx;
  font-weight: 600;
}
.arr {
  color: #8b949e;
  font-size: 24rpx;
}
.row {
  display: flex;
  flex-direction: row;
}
.inp {
  /* 框架默认 uni-input{height:1.4em;overflow:hidden}: 纵向 padding 会在
     border-box 下把一行字裁到只剩边缘(文字"看不见"的根因), 显式给高、
     纵向 padding 置 0, 垂直居中由 .uni-input-wrapper 的 justify-content 完成 */
  height: 88rpx;
  padding: 0 20rpx;
  background-color: #0d1117;
  border: 1rpx solid #30363d;
  border-radius: 10rpx;
  color: #e6edf3;
  font-size: 28rpx;
  margin-bottom: 16rpx;
  box-sizing: border-box;
  width: 100%;
}
.inp.grow {
  flex: 1;
  margin-right: 14rpx;
}
.inp.port {
  width: 180rpx;
  flex: none;
}
.ph {
  color: #6e7681;
}
.hist {
  display: flex;
  flex-direction: row;
  align-items: center;
  padding: 14rpx 4rpx;
  border-bottom: 1rpx solid #21262d;
}
.hist:last-of-type {
  border-bottom: none;
}
.hist-main {
  flex: 1;
  display: flex;
  flex-direction: column;
}
.hist-host {
  color: #e6edf3;
  font-size: 28rpx;
}
.hist-url {
  margin-top: 4rpx;
  color: #8b949e;
  font-size: 22rpx;
}
.hist-del {
  color: #f85149;
  font-size: 24rpx;
  padding: 8rpx 10rpx;
}
.help {
  display: flex;
  flex-direction: column;
}
.help-li {
  color: #8b949e;
  font-size: 25rpx;
  line-height: 44rpx;
}
</style>
