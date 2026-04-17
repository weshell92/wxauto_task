# wxpay_cookie_bot

Windows 上用 Python 自动化「微信支付商户平台」扫码登录，并批量导出 `pay.weixin.qq.com` 的 Cookie。

## 免责声明

本项目会自动化操作微信 PC 客户端与浏览器，并导出登录 Cookie（敏感信息）。请确保：
- 仅在你拥有合法权限的商户账号上使用
- 遵守微信/微信支付相关服务条款与公司安全规范
- 不要把 `cookies/*.json` 分享给他人或提交到代码仓库

## 环境要求

- Windows 10/11
- 已登录的微信 PC 客户端（界面语言为中文，存在「文件传输助手」）
- Python 3.10+（推荐 3.12）

## 安装

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
python -m playwright install chromium
```

## CSV 格式

必须包含「商家名」与「商户号」两列，列名支持以下别名（不区分大小写）：
- 商家名：`company_name` / `merchant_name`
- 商户号：`merchant_id`

示例见 `merchants.sample.csv`。

## 运行

```powershell
python -m wxpay_cookie_bot --csv merchants.sample.csv
```

输出：
- `cookies/<merchant_id>.json`
- `artifacts/...`（二维码截图、关键阶段截图、日志）

## 使用建议（稳定性）

- 运行时不要操作鼠标键盘，避免焦点被抢导致误点
- 微信窗口不要最小化；建议固定在屏幕可见区域
- 若微信 UI 或微信支付页面有变动，可通过调整参数提高稳定性：
  - `--match-threshold`、`--max-scroll`、`--login-timeout`

