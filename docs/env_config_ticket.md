# 环境变量配置工单：AI API Key

## 执行步骤

SSH 到服务器，执行以下命令：

```bash
sudo sed -i '/^Environment="AI_API_PROVIDER=/c\Environment="AI_API_PROVIDER=deepseek"' /etc/systemd/system/xhs-platform.service
sudo sed -i '/^Environment="DEEPSEEK_API_KEY=/c\Environment="DEEPSEEK_API_KEY=sk-5410870572f142ad8b1f45a1aaea10e4"' /etc/systemd/system/xhs-platform.service

# 如果以上sed没匹配到（行不存在），追加到 [Service] 段末尾
sudo sed -i '/^\[Install\]/i Environment="AI_API_PROVIDER=deepseek"\nEnvironment="DEEPSEEK_API_KEY=sk-5410870572f142ad8b1f45a1aaea10e4"' /etc/systemd/system/xhs-platform.service

sudo systemctl daemon-reload
sudo systemctl restart xhs-platform
sudo systemctl status xhs-platform
```

## 验证

```bash
sudo journalctl -u xhs-platform -n 20 --no-pager
```

日志中不应出现 AI API Key 相关的报错。
