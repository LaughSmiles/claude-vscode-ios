/**
 * mobile-bridge uniapp 客户端 —— 连接串解析(纯函数, 零依赖)。
 *
 * 输入来源:
 *   1. VSCode 设置面板「手机桥」tab 的二维码原文(Phase 33):
 *        http://192.168.1.5:7788/web/?pw=<encodeURIComponent后的密码>
 *        http://[fd00::5]:7788/web/?pw=...   (Phase 35 IPv6, 方括号字面量)
 *        https://xxx.trycloudflare.com/web/  (Phase 33 隧道, https 无端口)
 *   2. 手动输入: 192.168.1.5 / 192.168.1.5:9000 / [fd00::5]:9000 / 完整 URL
 *
 * 运行环境: uni-app App 端(iOS JavaScriptCore / Android v8)与 H5。
 * App 端 JS 核没有 WHATWG URL / URLSearchParams, 全部手写解析。
 * 本文件同时被 node 单测(../test-uniapp-url.js)以剥离 export 的方式加载,
 * 因此不得 import 任何模块、不得使用浏览器/uni 全局对象。
 */

export const DEFAULT_PORT = 7788;
export const BRIDGE_PATH = '/web/';

/** 从 a=1&b=2 形式的 query 里取值; 值按 host 端 auth.js 同款规则解码(+当空格, 失败保留原文)。 */
function findQueryValue(query, key) {
  if (!query) return '';
  var parts = query.split('&');
  for (var i = 0; i < parts.length; i++) {
    var seg = parts[i];
    if (!seg) continue;
    var eq = seg.indexOf('=');
    var k = eq === -1 ? seg : seg.slice(0, eq);
    if (k !== key) continue;
    var v = eq === -1 ? '' : seg.slice(eq + 1);
    try {
      v = decodeURIComponent(v.replace(/\+/g, ' '));
    } catch (e) { /* 残缺转义序列: 保留原文, 交给服务端判定 */ }
    return v;
  }
  return '';
}

/**
 * 解析 authority 段([v6]:port | host:port | host)。
 * host 统一带回方括号(IPv6), port 未给出时返回 ''。
 */
function parseAuthority(authority) {
  var m6 = /^\[([0-9A-Za-z:.]+)\](?::(\d{1,5}))?$/.exec(authority);
  if (m6) return { host: '[' + m6[1] + ']', port: m6[2] || '' };
  var idx = authority.lastIndexOf(':');
  if (idx !== -1 && /^\d{1,5}$/.test(authority.slice(idx + 1))) {
    return { host: authority.slice(0, idx), port: authority.slice(idx + 1) };
  }
  if (/^[^\[\]\s:]+$/.test(authority)) return { host: authority, port: '' };
  return null;
}

/**
 * 解析连接串 → 规范的镜像页地址。
 * @param {string} raw   扫码原文或手输文本
 * @param {object} [opts] defaultPort: 裸主机无端口时的端口(默认 7788);
 *                        defaultPw: 输入串未带 pw 时的兜底密码(手动连接用)
 * @returns {object} ok:false + error, 或
 *        { ok:true, scheme, origin, pageUrl, host(展示用,无方括号), port, pw }
 */
export function parseBridgeText(raw, opts) {
  opts = opts || {};
  var text = String(raw == null ? '' : raw).trim();
  if (!text) return { ok: false, error: '内容为空' };

  var scheme, host, port, query, explicitPort;

  var mUrl = /^(https?):\/\/([^\/\s?#]+)(\/[^\s?#]*)?(?:\?([^#\s]*))?(?:#.*)?$/i.exec(text);
  if (mUrl) {
    scheme = mUrl[1].toLowerCase();
    var auth = parseAuthority(mUrl[2]);
    if (!auth || !auth.host) return { ok: false, error: '地址主机部分无法识别: ' + mUrl[2] };
    host = auth.host;
    port = auth.port;
    query = mUrl[4] || '';
    explicitPort = !!port;
    if (!explicitPort) port = scheme === 'https' ? '443' : '80';
  } else {
    /* 裸主机分支: [v6] / [v6]:port / host:port / host。
     * 不带 scheme 时无歧义(VSCode 端口 1024-65535, 默认 7788)。 */
    var mBare6 = /^\[([0-9A-Za-z:.]+)\](?::(\d{1,5}))?$/.exec(text);
    var mBare4 = /^([^\[\]\s:?#]+):(\d{1,5})$/.exec(text);
    var mHost = /^([^\[\]\s:\/?#$]+)$/.exec(text);
    if (mBare6) { host = '[' + mBare6[1] + ']'; port = mBare6[2] || ''; }
    else if (mBare4) { host = mBare4[1]; port = mBare4[2]; }
    else if (mHost) { host = mHost[1]; port = ''; }
    else return { ok: false, error: '无法识别的地址格式' };
    scheme = 'http';
    explicitPort = !!port;
    if (!explicitPort) port = String(opts.defaultPort || DEFAULT_PORT);
    query = '';
  }

  var n = parseInt(port, 10);
  if (!(n >= 1 && n <= 65535)) return { ok: false, error: '端口不合法: ' + port };
  /* IPv6 已带方括号(内层允许冒号), 其余只允许字母数字/点/横线/下划线 */
  if (!/^\[[0-9A-Za-z:.]+\]$|^[0-9A-Za-z._\-]+$/.test(host)) {
    return { ok: false, error: '主机名不合法: ' + host };
  }

  var isStdPort = (scheme === 'https' && port === '443') || (scheme === 'http' && port === '80');
  var origin = scheme + '://' + host + ((!explicitPort && isStdPort) ? '' : ':' + port);

  var pw = findQueryValue(query, 'pw');
  if (!pw && opts.defaultPw) pw = String(opts.defaultPw);
  var pageUrl = origin + BRIDGE_PATH + (pw ? '?pw=' + encodeURIComponent(pw) : '');

  return {
    ok: true,
    scheme: scheme,
    origin: origin,
    pageUrl: pageUrl,
    host: host.replace(/^\[/, '').replace(/\]$/, ''),
    port: n,
    pw: pw,
  };
}
