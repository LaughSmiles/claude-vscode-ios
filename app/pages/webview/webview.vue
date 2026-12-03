<template>
  <view class="wrap">
    <web-view v-if="src" :src="src" @message="onMessage"></web-view>

    <!-- #ifdef APP-PLUS -->
    <!-- 安全区补条, 颜色对齐镜像页主题(core.js darkVars):
         顶部 = topbar 底色(--vscode-sideBar-background #161b22), 状态栏视觉融入顶栏;
         底部 = 镜像页根容器底色(--app-primary-background = --vscode-sideBar-background
         #161b22, 消息区/输入卡片周围露出的都是它), 不是输入卡片自身的
         --vscode-input-background #0d1117。高度由 applySafeArea() 撑出, 未应用前为 0。 -->
    <view class="safe-fill safe-fill-top" :style="{ height: safeTop + 'px' }"></view>
    <view class="safe-fill safe-fill-bottom" :style="{ height: safeBottom + 'px' }"></view>
    <!-- #endif -->

    <!-- #ifndef APP-PLUS -->
    <!-- H5 预览: DOM 悬浮球 + 工具条。App 端 DOM 盖不住原生 web-view,
         对应交互用 plus.nativeObj.View 原生层实现(见 createNativeViews)。 -->
    <view class="ball" v-if="!toolbarOpen" :style="{ top: ballTop }" @click="openToolbar">
      <text class="ball-ic">···</text>
    </view>
    <view class="toolbar" v-if="toolbarOpen">
      <text class="tb-item" @click="onToolbarItem(0)">返回</text>
      <text class="tb-item" @click="onToolbarItem(1)">刷新</text>
      <text class="tb-item" @click="onToolbarItem(2)">复制</text>
      <text class="tb-item" @click="onToolbarItem(3)">收起</text>
    </view>
    <!-- #endif -->
  </view>
</template>

<script>
export default {
  data() {
    return {
      src: '',
      pageUrl: '',
      toolbarOpen: false,
      ballTop: '14px',
      safeTop: 0,
      safeBottom: 0,
    };
  },
  onLoad(query) {
    const src = query && query.src ? decodeURIComponent(query.src) : '';
    if (!src) {
      uni.showToast({ title: '缺少连接地址', icon: 'none' });
      setTimeout(() => uni.navigateBack({ delta: 1 }), 1200);
      return;
    }
    this.src = src;
    this.pageUrl = src;
    this._swipeBackDone = false;
  },
  onReady() {
    /* #ifdef APP-PLUS */
    try { plus.navigator.setStatusBarStyle('light'); } catch (e) { /* 部分rom不支持 */ }
    /* 安全区: 隐藏导航栏后内容会顶进状态栏/刘海, 把子 webview 整体下移。
     * web-view 是远程页面, uni 页面的 padding 管不到它内部, 只能挪原生窗口。 */
    this.applySafeArea();
    this._safeRetry = 0;
    this._safeTimer = setInterval(() => {
      /* web-view 子窗口可能晚于 onReady 创建, 拿到为止(最多 ~3s) */
      if (this.applySafeArea() || ++this._safeRetry > 15) clearInterval(this._safeTimer);
    }, 200);
    this.createNativeViews();
    /* #endif */
    /* #ifndef APP-PLUS */
    /* H5: 若页面头仍在(旧版本 h5.titleNView 不生效), 悬浮球下移避让 */
    this.$nextTick(() => {
      if (document.querySelector('.uni-page-head')) this.ballTop = '60px';
    });
    /* H5 预览: 镜像页在跨源 iframe 里, uni-swipe-back.js 手势完成后用原生
     * postMessage({__mb_swipe_back}) 通知本页。校验 origin 必须等于连接串
     * origin, 防无关页面注入假消息。App 端不走这里 (SDK → @message)。 */
    try { this._expectOrigin = new URL(this.pageUrl).origin; } catch (e) { this._expectOrigin = ''; }
    this._h5SwipeBack = (ev) => {
      if (!ev || !ev.data || !ev.data.__mb_swipe_back) return;
      if (this._expectOrigin && ev.origin && ev.origin !== this._expectOrigin) return;
      this.onSwipeBack();
    };
    window.addEventListener('message', this._h5SwipeBack);
    /* #endif */
  },
  onBackPress() {
    /* Android 返回键: 工具条开着先收工具条, 再按才退页面 */
    if (this.toolbarOpen) {
      this.closeToolbar();
      return true;
    }
    return false;
  },
  onUnload() {
    this.destroyNativeViews();
    /* #ifndef APP-PLUS */
    if (this._h5SwipeBack) {
      window.removeEventListener('message', this._h5SwipeBack);
      this._h5SwipeBack = null;
    }
    /* #endif */
  },
  methods: {
    /* ---------- 安全区(getSystemInfoSync → 挪子 webview) ---------- */
    applySafeArea() {
      /* #ifdef APP-PLUS */
      try {
        const sys = uni.getSystemInfoSync();
        const ins = sys.safeAreaInsets || {};
        /* 刘海屏 safeAreaInsets.top > statusBarHeight 的机型以安全区为准 */
        const top = (typeof ins.top === 'number' && ins.top > 0) ? ins.top : (sys.statusBarHeight || 0);
        const bottom = (typeof ins.bottom === 'number' && ins.bottom > 0) ? ins.bottom : 0;
        if (top <= 0 && bottom <= 0) return true;
        const page = this.$scope && this.$scope.$getAppWebview
          ? this.$scope.$getAppWebview()
          : null;
        if (!page || !page.children) return false;
        const wv = page.children()[0];
        if (!wv || typeof wv.setStyle !== 'function') return false;
        /* 父页面若本身已避开状态栏(getStyle().top>0, 部分rom非沉浸), 只补差值防双重下移 */
        let pageTop = 0;
        try { pageTop = parseInt(page.getStyle().top, 10) || 0; } catch (e2) { /* 取不到按 0 */ }
        const style = {};
        const wantTop = Math.max(0, top - pageTop);
        if (wantTop > 0) {
          style.top = wantTop + 'px';
          this.safeTop = wantTop;
        }
        if (bottom > 0) {
          style.bottom = bottom + 'px'; /* 底部 home 横条区露出暗色底 */
          this.safeBottom = bottom;
        }
        wv.setStyle(style);
        return true;
      } catch (e) {
        return false;
      }
      /* #endif */
      /* #ifndef APP-PLUS */
      return true;
      /* #endif */
    },
    /* ---------- App 原生覆盖层(plus.nativeObj.View, 官方扫码页同款方案) ---------- */
    /* #ifdef APP-PLUS */
    createNativeViews() {
      try {
        const sb = plus.navigator.getStatusbarHeight() || 20;
        const w = window.innerWidth || 375;
        /* 悬浮球: 右上角半透明圆, 点按呼出工具条 */
        this._ball = new plus.nativeObj.View('mbBall', {
          top: (sb + 10) + 'px',
          left: (w - 54) + 'px',
          width: '40px',
          height: '40px',
        });
        this._ball.draw([
          { tag: 'rect', id: 'bg', position: { top: '0px', left: '0px', width: '100%', height: '100%' },
            rectStyles: { color: 'rgba(33,38,45,0.65)', radius: '20px' } },
          { tag: 'font', id: 'ic', position: { top: '0px', left: '0px', width: '100%', height: '100%' },
            textStyles: { size: '18px', color: '#e6edf3', align: 'center', verticalAlign: 'center' },
            content: '···' },
        ]);
        this._ball.addEventListener('click', () => this.openToolbar());
        /* 工具条: 状态栏下方一条, 四等分 [返回|刷新|复制|收起] */
        this._bar = new plus.nativeObj.View('mbToolbar', {
          top: sb + 'px',
          left: '0px',
          width: '100%',
          height: '46px',
        });
        const items = ['返回', '刷新', '复制', '收起'];
        const nodes = [{
          tag: 'rect', id: 'bg', position: { top: '0px', left: '0px', width: '100%', height: '100%' },
          rectStyles: { color: 'rgba(22,27,34,0.97)' },
        }];
        for (let i = 0; i < items.length; i++) {
          nodes.push({
            tag: 'font', id: 't' + i,
            position: { top: '0px', left: (i * 25) + '%', width: '25%', height: '100%' },
            textStyles: { size: '15px', color: '#e6edf3', align: 'center', verticalAlign: 'center' },
            content: items[i],
          });
        }
        this._bar.draw(nodes);
        this._bar.addEventListener('click', (e) => {
          const idx = Math.max(0, Math.min(3, Math.floor((e.clientX / (window.innerWidth || 375)) * 4)));
          this.onToolbarItem(idx);
        });
        this._bar.hide();
      } catch (e) {
        /* nativeObj 不可用时退化为无悬浮球(仍可系统返回键退出) */
      }
    },
    /* #endif */
    destroyNativeViews() {
      if (this._autoHide) { clearTimeout(this._autoHide); this._autoHide = null; }
      if (this._safeTimer) { clearInterval(this._safeTimer); this._safeTimer = null; }
      /* #ifdef APP-PLUS */
      try { if (this._ball) { this._ball.close(); this._ball = null; } } catch (e) { /* 已销毁 */ }
      try { if (this._bar) { this._bar.close(); this._bar = null; } } catch (e) { /* 已销毁 */ }
      /* #endif */
    },
    /* ---------- 工具条状态 ---------- */
    openToolbar() {
      this.toolbarOpen = true;
      /* #ifdef APP-PLUS */
      try { if (this._bar) this._bar.show(); if (this._ball) this._ball.hide(); } catch (e) { /* 已销毁 */ }
      /* #endif */
      if (this._autoHide) clearTimeout(this._autoHide);
      this._autoHide = setTimeout(() => this.closeToolbar(), 6000);
    },
    closeToolbar() {
      this.toolbarOpen = false;
      /* #ifdef APP-PLUS */
      try { if (this._bar) this._bar.hide(); if (this._ball) this._ball.show(); } catch (e) { /* 已销毁 */ }
      /* #endif */
      if (this._autoHide) { clearTimeout(this._autoHide); this._autoHide = null; }
    },
    onToolbarItem(idx) {
      if (idx === 0) { this.closeToolbar(); this.onBack(); }
      else if (idx === 1) { this.closeToolbar(); this.reload(); }
      else if (idx === 2) this.copyUrl();
      else this.closeToolbar();
    },
    onBack() {
      uni.navigateBack({ delta: 1, fail: () => { /* 已是根页面 */ } });
    },
    copyUrl() {
      uni.setClipboardData({
        data: this.pageUrl,
        success: () => uni.showToast({ title: '链接已复制(含密码)', icon: 'none' }),
        fail: () => uni.showToast({ title: '复制失败', icon: 'none' }),
      });
    },
    reload() {
      /* App 端优先用原生 webview 的 reload(保留历史/cookie)；
       * 拿不到原生句柄(H5/低版本)则卸载重挂 web-view 组件。 */
      /* #ifdef APP-PLUS */
      try {
        const page = this.$scope && this.$scope.$getAppWebview
          ? this.$scope.$getAppWebview()
          : null;
        const wv = page && page.children ? page.children()[0] : null;
        if (wv && typeof wv.reload === 'function') {
          wv.reload();
          return;
        }
      } catch (e) { /* 落到组件级重挂 */ }
      /* #endif */
      const s = this.src;
      this.src = '';
      this.$nextTick(() => { this.src = s; });
    },
    onMessage(e) {
      /* 镜像页 uni-swipe-back.js 右滑「推箱子」完成 → 回连接页。
       * uni.webview.js 的 postMessage 在 App 端实时触发本事件,
       * detail.data 是历次上报 data 的数组 (旧版本可能给单对象, 兼容)。 */
      const arr = e && e.detail ? e.detail.data : null;
      const list = Array.isArray(arr) ? arr : (arr ? [arr] : []);
      if (list.some((it) => it && it.__mb_swipe_back)) this.onSwipeBack();
    },
    onSwipeBack() {
      /* SDK 与 H5 parent 双通道可能同时到达, 只放行第一次 */
      if (this._swipeBackDone) return;
      this._swipeBackDone = true;
      /* 真页面转场: 当前页(镜像)向左滑出, 连接页随之从右侧进来 —— 与
       * 右→左的手势同向。navigateBack 的 animationType 只接受**关闭**
       * 动画 (slide-out-left / pop-out / fade-out / none), slide-in-*
       * 是 navigateTo 的值, 传错会被忽略 (v16.2 修正: 之前误写 slide-in-left)。
       * 注意: 窗体动画**仅 App 端支持**(uni 官方文档 + 本机 H5 实测: 该
       * 版本 uni-h5 不实现页面转场, navigateBack 时上一页 DOM 直接销毁,
       * 900ms 全元素采样零 transform 变化)。所以 H5 预览端是硬切, 拖拽
       * 期间只有右缘进度条作视觉反馈; 真机 App 才有真页面滑动。 */
      uni.navigateBack({
        delta: 1,
        animationType: 'slide-out-left',
        animationDuration: 260,
        fail: () => { this._swipeBackDone = false; },
      });
    },
  },
};
</script>

<style scoped>
.wrap {
  background-color: #0d1117;
}
.safe-fill {
  position: fixed;
  left: 0;
  width: 100%;
  z-index: 0;
}
.safe-fill-top {
  top: 0;
  background-color: #161b22; /* 镜像页 topbar: --vscode-sideBar-background */
}
.safe-fill-bottom {
  bottom: 0;
  /* 镜像页根容器底色(.root_aqhumA → --app-primary-background →
     --vscode-sideBar-background)。webview 底边紧邻的是镜像页自身的
     底部留白(此色), 补条必须同色才能在 iOS home 横条区无缝衔接;
     填 #0d1117 会在接缝处出现深浅两段(2026-09-27 实测)。 */
  background-color: #161b22;
}
/* H5 预览专用(App 端为原生层) */
.ball {
  position: fixed;
  right: 12px;
  width: 40px;
  height: 40px;
  border-radius: 20px;
  background-color: rgba(33, 38, 45, 0.65);
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: center;
  z-index: 9999;
}
.ball-ic {
  color: #e6edf3;
  font-size: 20px;
  line-height: 40px;
}
.toolbar {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 46px;
  background-color: rgba(22, 27, 34, 0.97);
  display: flex;
  flex-direction: row;
  align-items: center;
  z-index: 9999;
}
.tb-item {
  flex: 1;
  height: 46px;
  line-height: 46px;
  text-align: center;
  color: #e6edf3;
  font-size: 15px;
}
</style>
