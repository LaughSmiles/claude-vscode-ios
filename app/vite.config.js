import path from 'path';
import { defineConfig } from 'vite';
import uni from '@dcloudio/vite-plugin-uni';

/**
 * uni-app (Vue3 / Vite) CLI 配置
 *
 * 【为什么源码不在 src/ 下】
 * 本项目原本是 HBuilderX 可视化模式工程，源码直接位于 uniapp/ 根部。
 * CLI 模式默认把 src/ 当作源码根（见 @dcloudio/vite-plugin-uni 的 initEnv：
 *   process.env.UNI_INPUT_DIR = process.env.UNI_INPUT_DIR || resolve(cwd, 'src')
 * ），但该环境变量必须在 `uni build` 启动前由外部注入才生效，
 * 因此 package.json 的 scripts 里通过 cross-env 显式指定。
 *
 * 这样「HBuilderX GUI 打开 uniapp/」与「CI 用 npm 构建」两条路共用同一份源码，无需搬文件。
 *
 * VITE_ROOT_DIR 同步指向项目根，否则 vite 的 root 会退到仓库根，
 * 导致 @/ 别名解析到错误位置（源码里是 import ... from '@/common/bridge-url.js'）。
 */
export default defineConfig({
  plugins: [uni()],
  build: {
    sourcemap: false,
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, '.'),
    },
  },
});
