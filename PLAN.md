## 微信支付扫码登录 + 批量导出 Cookie（Windows / Python）

### Summary
- 用 Playwright 打开 `https://pay.weixin.qq.com/`，抓取登录二维码（必要时解码出 URL 并重新生成高清二维码）。
- 用 Windows UI 自动化驱动电脑端微信：把二维码发到「文件传输助手」→ 打开图片 → 右键点「识别图中二维码」→ 自动选择指定商家与商户号完成登录。
- 登录成功后从 Playwright 导出 `pay.weixin.qq.com` 的 cookie，按 `cookies/<商户号>.json` 保存；批量读取 CSV 逐行执行。

### Key Changes
- 新增一个命令行工具（CLI）：`python -m wxpay_cookie_bot --csv merchants.csv`
- 新增核心模块：
  - `browser`: Playwright 打开页面、抓二维码、等待登录、导出 cookies
  - `qr`: 二维码元素截图、OpenCV 解码、qrcode 生成高清图
  - `wechat_ui`: UIA 驱动微信（发图/识别/选商家/选商户号）
  - `input_csv`: 读取与规范化 CSV（列名兼容、编码兼容）
- 输出与安全：
  - cookies 统一输出到 `cookies/`（避免误提交），并配置 `.gitignore` 忽略 `cookies/` 与 `artifacts/`

### Implementation Details

#### 1) CSV 输入（批量）
- CLI 参数：`--csv <path>`
- 读取策略：
  - 默认识别列名（不区分大小写）：`company_name`/`merchant_name`/`MERCHANT_NAME` 作为“商家名”，`merchant_id`/`MERCHANT_ID` 作为“商户号”
  - 编码尝试顺序：`utf-8-sig` → `utf-8` → `gbk`
  - 清洗：去空白、跳过空行；`merchant_id` 强制转成字符串并保留原样数字
- 失败策略：单行缺字段 → 记为失败并跳过（若启用 `--continue-on-error`）

#### 2) 浏览器与二维码（Playwright）
- 每个商户号一个全新 browser context（避免 cookie 串号），顺序执行：
  - `context = browser.new_context(viewport=..., locale="zh-CN")`
  - `page.goto("https://pay.weixin.qq.com/", wait_until="domcontentloaded")`
- 抓二维码：
  - 优先用 locator 对“二维码容器/二维码图片/二维码 canvas”做 `locator.screenshot()` 得到纯二维码 PNG（比整页截图更稳）
  - 等待条件：二维码元素可见，超时默认 30s（CLI 可配 `--qr-timeout`）
- （可选但推荐）解码并重新生成高清二维码：
  - `opencv.QRCodeDetector().detectAndDecode(qr_png)` 解出 URL
  - 用 `qrcode` 生成大尺寸、白边足够的 PNG（降低微信端识别失败率）
  - 发送给微信的图片优先使用“重新生成的高清二维码”；解码失败则回退发送原截图

#### 3) 微信端全自动（UI Automation + 少量图像定位兜底）
- 依赖与总体原则：
  - 用 `uiautomation`（UIA）负责“按文字找控件并点击”（选商家/选商户号/点菜单项）
  - 用 `mss + opencv.matchTemplate` 负责“在聊天窗口里定位刚发出去的二维码缩略图”（因为消息列表里图片控件树在不同版本微信上不稳定）
- 关键步骤（每个商户号循环一次）：
  1. **定位并激活微信主窗口**
     - 通过 `ClassName="WeChatMainWndForPC"` 获取窗口；找不到则提示用户先登录微信并保持主窗口可见
     - `SetActive()` 置前，防止键鼠落到别处
  2. **进入「文件传输助手」会话**
     - 优先：在会话列表中找 `Name="文件传输助手"` 的项直接点击
     - 兜底：点击搜索框（Name 含“搜索”）输入 `文件传输助手` 并回车打开
  3. **发送二维码图片**
     - 用 `pywin32` 把 PNG 以 `CF_DIB` 写入剪贴板
     - 点击输入框 → `Ctrl+V` 粘贴 → `Enter` 发送
  4. **定位刚发送的二维码缩略图并打开预览**
     - 取微信主窗口 BoundingRect，用 `mss` 截图
     - 在截图的“聊天区域下半部分”做模板匹配（模板=发送的二维码图；多尺度匹配范围例如 0.5–1.2）
     - 匹配分数阈值默认 `>=0.75`（CLI 可配 `--match-threshold`）
     - 点击匹配中心点打开图片预览（必要时双击）
  5. **右键并点击「识别图中二维码」**
     - 在预览图中心位置 `RightClick`
     - 用 UIA 查找弹出的菜单项：
       - 先精确找 `Name="识别图中二维码"`
       - 找不到则遍历当前菜单项，匹配“包含 `识别` 且包含 `二维码`”的项并点击
  6. **自动选择商家与商户号**
     - 等待出现“微信支付官网登录/请选择登录商家/选择登录收款商户号”等文本所在的 UI 容器（超时默认 30s）
     - 第一页（选商家）：按 CSV 的商家名精确匹配文本控件并点击；找不到则滚轮下翻重试（最多 N 次，如 20）
     - 第二页（选商户号）：按 `merchant_id` 文本匹配并点击对应列表项；同样支持滚动查找
     - 若出现“确认登录/登录/授权”等按钮（按包含 `确认` 或 `登录` 关键字匹配）则点击
  7. **清理窗口（稳定性）**
     - 关闭图片预览窗口（如果存在）以避免堆积
     - 保持微信主窗口仍在前台直到浏览器确认登录成功

#### 4) 登录成功判定与 Cookie 导出
- Playwright 侧等待“已登录”：
  - 条件组合（任一满足即成功）：
    - 二维码元素消失/不可见
    - URL 从首页变为后台路径（包含 `core`/`home`/`index` 等关键段）
    - 页面出现“退出/退出登录”等文本
  - 超时默认 90s（CLI `--login-timeout`）
- 导出 cookies：
  - `context.cookies()` 获取全部 cookies
  - 过滤域名：`pay.weixin.qq.com` 及其子域（可选保留 `.weixin.qq.com` 相关如果确实写入同 context）
  - 写入 `cookies/<merchant_id>.json`：
    - `merchant_id`
    - `company_name`
    - `saved_at`（本地时间 ISO 字符串）
    - `cookies`（Playwright 原始结构）
- 批量模式下：每行导出完成后 `context.close()`，继续下一行

#### 5) 运行参数（对外接口）
- 最小命令：
  - `python -m wxpay_cookie_bot --csv merchants.csv`
- 重要参数：
  - `--out-dir cookies`（默认 `cookies`）
  - `--continue-on-error`（批量不中断）
  - `--headful/--headless`（默认 headful，便于调试；全自动建议 headful）
  - `--artifacts-dir artifacts`（保存二维码、截图、日志）
  - `--match-threshold 0.75`、`--max-scroll 20`、`--qr-timeout`、`--login-timeout`

#### 6) 依赖与安装（Windows）
- `playwright` + `python -m playwright install chromium`
- `uiautomation`（UIA）
- `pywin32`（剪贴板）
- `mss`（窗口截图）
- `opencv-python`（二维码解码 + 模板匹配）
- `pillow`（图片处理）
- `qrcode`（重建高清二维码）
- （可选）`rich`（更清晰的日志）

### Test Plan
- `--csv` 解析自检：打印解析到的行数、首行字段、缺失行统计
- 单条冒烟：CSV 只放 1 行，跑通从二维码 → 微信识别 → 登录 → `cookies/<id>.json` 生成
- 批量小样：3–5 行，确认每行都生成独立 JSON，且 artifacts 中能看到每次的二维码截图与关键阶段截图
- 失败回放：故意填一个不存在的商户号，验证能在超时后落盘 artifacts 并继续下一行（开启 `--continue-on-error`）

### Assumptions / Defaults
- 运行环境：Windows；电脑端微信已登录；微信界面语言为中文且存在「文件传输助手」
- 执行期间用户不操作鼠标键盘（避免焦点被抢导致误点）
- 微信/微信支付页面 UI 可能变动：实现会提供关键字匹配与滚动查找兜底，并在失败时保存 artifacts 便于快速调参
