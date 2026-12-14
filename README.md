# enterprise-chain-video

企業鏈鏈看的 IG 封面與自動發文排程（公開）。

- `ig/`：直式封面（1080×1920），IG 發文時由 API 從這裡抓。
- `.github/workflows/ig-post.yml`：GitHub Actions 每 10 分鐘檢查一次私人排程 repo，時間到就用 Instagram 官方 API 發文。影片和文案放在私人 repo，不在這裡。

這裡沒有任何密碼或 token。token 只存在 repo 的 Actions secrets 裡（IG_ACCESS_TOKEN、IG_USER_ID、QUEUE_PAT）。
